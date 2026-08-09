"""Tushare Pro A-share daily data adapter.

This module intentionally uses Tushare's small HTTP contract directly instead
of adding the optional ``tushare`` SDK to the backend runtime.  It supplies
adjusted daily/weekly bars for research and simulation only; quotes and order
execution remain outside its scope.
"""

from __future__ import annotations

from bisect import bisect_right
from datetime import date, datetime, timedelta, timezone
from threading import Lock
from typing import Any, Callable, Dict, Iterable, List, Optional

import requests

from app.config.data_sources import DataSourceConfig, TushareConfig
from app.data_sources.rate_limiter import get_tushare_limiter, retry_with_backoff
from app.utils.logger import get_logger
from app.utils.resource_guard import assert_fd_available

logger = get_logger(__name__)
_request_start_lock = Lock()


class TushareAPIError(RuntimeError):
    """A safe-to-log Tushare response error that never contains the token."""


def normalize_tushare_symbol(symbol: str) -> str:
    """Normalize common QuantDinger/Tencent A-share symbols to Tushare ts_code."""
    value = str(symbol or "").strip().upper()
    if value.startswith("CNSTOCK:"):
        value = value.split(":", 1)[1]
    if value.startswith(("SH", "SZ", "BJ")) and value[2:].isdigit():
        value = f"{value[2:]}.{value[:2]}"
    if value.endswith(".SS"):
        value = f"{value[:-3]}.SH"

    if "." in value:
        code, exchange = value.rsplit(".", 1)
        if len(code) == 6 and code.isdigit() and exchange in {"SH", "SZ", "BJ"}:
            return f"{code}.{exchange}"
        return ""

    if len(value) != 6 or not value.isdigit():
        return ""
    if value.startswith("6"):
        exchange = "SH"
    elif value.startswith(("4", "8", "9")):
        exchange = "BJ"
    else:
        exchange = "SZ"
    return f"{value}.{exchange}"


class TushareClient:
    """Minimal Tushare Pro HTTP client with conservative rate limiting."""

    def __init__(
        self,
        *,
        token: str | None = None,
        base_url: str | None = None,
        timeout: int | None = None,
        post: Callable[..., Any] | None = None,
    ) -> None:
        self.token = str(token if token is not None else TushareConfig.TOKEN).strip()
        self.base_url = str(base_url or TushareConfig.BASE_URL).rstrip("/")
        self.timeout = int(timeout or TushareConfig.TIMEOUT)
        self._post = post or requests.post

    @retry_with_backoff(
        max_attempts=max(1, DataSourceConfig.RETRY_COUNT),
        base_delay=max(0.1, DataSourceConfig.RETRY_BACKOFF),
        max_delay=5.0,
        exceptions=(requests.RequestException,),
    )
    def _request(self, payload: dict[str, Any]):
        assert_fd_available("Tushare Pro")
        # Multiple Strategy V2 symbols may load concurrently.  Serializing only
        # request starts keeps this process inside the configured point limit.
        with _request_start_lock:
            limiter = get_tushare_limiter()
            limiter.min_interval = max(0.0, float(TushareConfig.MIN_INTERVAL))
            limiter.wait()
        return self._post(self.base_url, json=payload, timeout=self.timeout)

    def query(
        self,
        api_name: str,
        *,
        params: dict[str, Any],
        fields: Iterable[str],
    ) -> list[dict[str, Any]]:
        if not self.token:
            return []
        payload = {
            "api_name": str(api_name),
            "token": self.token,
            "params": {key: value for key, value in params.items() if value not in (None, "")},
            "fields": ",".join(str(field) for field in fields),
        }
        response = self._request(payload)
        try:
            response.raise_for_status()
            body = response.json()
        finally:
            close = getattr(response, "close", None)
            if callable(close):
                close()
        if not isinstance(body, dict):
            raise TushareAPIError("Tushare returned an invalid response")
        try:
            code = int(body.get("code", -1))
        except (TypeError, ValueError):
            code = -1
        if code != 0:
            message = str(body.get("msg") or "request failed").strip()
            if self.token:
                message = message.replace(self.token, "***")
            raise TushareAPIError(f"Tushare API {api_name} failed ({code}): {message[:240]}")
        data = body.get("data") or {}
        names = data.get("fields") or []
        items = data.get("items") or []
        if not isinstance(names, list) or not isinstance(items, list):
            return []
        return [
            dict(zip(names, values))
            for values in items
            if isinstance(values, (list, tuple))
        ]


def fetch_tushare_klines(
    symbol: str,
    timeframe: str,
    limit: int,
    *,
    before_time: Optional[int] = None,
    after_time: Optional[int] = None,
    client: TushareClient | None = None,
    adjustment: str | None = None,
) -> List[Dict[str, Any]]:
    """Fetch adjusted daily/weekly A-share bars in QuantDinger's normalized shape."""
    normalized_timeframe = str(timeframe or "").strip().upper()
    if normalized_timeframe not in {"1D", "1W"} or not TushareConfig.ENABLED:
        return []
    ts_code = normalize_tushare_symbol(symbol)
    if not ts_code:
        return []
    api = client or TushareClient()
    if not api.token:
        return []

    start_date, end_date = _query_date_range(
        normalized_timeframe,
        max(1, int(limit or 300)),
        after_time=after_time,
        before_time=before_time,
    )
    params = {
        "ts_code": ts_code,
        "start_date": start_date.strftime("%Y%m%d"),
        "end_date": end_date.strftime("%Y%m%d"),
    }
    try:
        price_rows = api.query(
            "daily",
            params=params,
            fields=("ts_code", "trade_date", "open", "high", "low", "close", "vol"),
        )
        mode = str(adjustment or TushareConfig.ADJ).strip().lower()
        if mode not in {"none", "qfq", "hfq"}:
            mode = "qfq"
        factors: list[dict[str, Any]] = []
        if mode != "none" and price_rows:
            factors = api.query(
                "adj_factor",
                params=params,
                fields=("ts_code", "trade_date", "adj_factor"),
            )
            if not factors:
                logger.warning(
                    "Tushare adjustment factors unavailable for %s; using the next A-share provider",
                    ts_code,
                )
                return []
    except (requests.RequestException, TushareAPIError, ValueError, TypeError) as exc:
        logger.warning("Tushare K-line fetch failed for %s: %s", ts_code, exc)
        return []

    daily = _normalize_daily_rows(price_rows, factors=factors, adjustment=mode)
    return _resample_weekly(daily) if normalized_timeframe == "1W" else daily


def _query_date_range(
    timeframe: str,
    limit: int,
    *,
    after_time: Optional[int],
    before_time: Optional[int],
) -> tuple[date, date]:
    if before_time is None:
        end_date = datetime.now(timezone.utc).date()
    else:
        end_date = datetime.fromtimestamp(max(0, int(before_time) - 1), tz=timezone.utc).date()
    if after_time is not None:
        start_date = datetime.fromtimestamp(int(after_time), tz=timezone.utc).date()
    else:
        calendar_days_per_bar = 10 if timeframe == "1W" else 2
        start_date = end_date - timedelta(days=max(90, limit * calendar_days_per_bar))
    return min(start_date, end_date), end_date


def _normalize_daily_rows(
    price_rows: Iterable[dict[str, Any]],
    *,
    factors: Iterable[dict[str, Any]],
    adjustment: str,
) -> list[dict[str, Any]]:
    parsed_factors: list[tuple[str, float]] = []
    for item in factors:
        day = str(item.get("trade_date") or "")
        try:
            factor = float(item.get("adj_factor"))
        except (TypeError, ValueError):
            continue
        if len(day) == 8 and factor > 0:
            parsed_factors.append((day, factor))
    parsed_factors.sort()
    factor_days = [item[0] for item in parsed_factors]
    factor_values = [item[1] for item in parsed_factors]
    qfq_base = factor_values[-1] if factor_values else 1.0

    out: list[dict[str, Any]] = []
    for item in price_rows:
        day = str(item.get("trade_date") or "")
        try:
            parsed_day = datetime.strptime(day, "%Y%m%d").replace(tzinfo=timezone.utc)
            prices = [float(item.get(field)) for field in ("open", "high", "low", "close")]
            volume = float(item.get("vol") or 0.0) * 100.0  # Tushare daily vol unit is one lot (100 shares).
        except (TypeError, ValueError):
            continue

        multiplier = 1.0
        if adjustment != "none":
            index = bisect_right(factor_days, day) - 1
            if index < 0:
                continue
            factor = factor_values[index]
            multiplier = factor / qfq_base if adjustment == "qfq" else factor
        open_price, high, low, close = (round(value * multiplier, 4) for value in prices)
        out.append({
            "time": int(parsed_day.timestamp()),
            "open": open_price,
            "high": high,
            "low": low,
            "close": close,
            "volume": round(volume, 2),
        })
    return sorted(out, key=lambda item: int(item["time"]))


def _resample_weekly(rows: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    buckets: dict[date, list[dict[str, Any]]] = {}
    for row in rows:
        trading_day = datetime.fromtimestamp(int(row["time"]), tz=timezone.utc).date()
        week_end = trading_day + timedelta(days=4 - trading_day.weekday())
        buckets.setdefault(week_end, []).append(row)

    out: list[dict[str, Any]] = []
    for week_end in sorted(buckets):
        group = sorted(buckets[week_end], key=lambda item: int(item["time"]))
        out.append({
            "time": int(group[-1]["time"]),
            "open": float(group[0]["open"]),
            "high": round(max(float(item["high"]) for item in group), 4),
            "low": round(min(float(item["low"]) for item in group), 4),
            "close": float(group[-1]["close"]),
            "volume": round(sum(float(item["volume"]) for item in group), 2),
        })
    return out
