"""Best-effort AkShare supplements for A-share reference datasets."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import pandas as pd

from app.data_sources.asia_stock_kline import _bypass_proxy
from app.data_sources.rate_limiter import get_akshare_limiter
from app.utils.logger import get_logger

logger = get_logger(__name__)


def fetch_akshare_trade_calendar(*, start_date: date, end_date: date) -> list[dict[str, Any]]:
    try:
        import akshare as ak  # type: ignore

        get_akshare_limiter().wait()
        with _bypass_proxy():
            frame = ak.tool_trade_date_hist_sina()
    except Exception as exc:
        logger.warning("AkShare trade calendar unavailable: %s", exc)
        return []
    if frame is None or getattr(frame, "empty", True):
        return []
    column = "trade_date" if "trade_date" in frame.columns else str(frame.columns[0])
    open_days = {
        pd.Timestamp(value).date()
        for value in frame[column]
        if start_date <= pd.Timestamp(value).date() <= end_date
    }
    rows = []
    previous: date | None = None
    current = start_date
    while current <= end_date:
        is_open = current in open_days
        rows.append({
            "exchange": "SSE",
            "cal_date": current.strftime("%Y%m%d"),
            "is_open": 1 if is_open else 0,
            "pretrade_date": previous.strftime("%Y%m%d") if previous else "",
        })
        if is_open:
            previous = current
        current += timedelta(days=1)
    return rows


def fetch_akshare_daily_basic_snapshot(*, trade_date: date) -> list[dict[str, Any]]:
    """Return the latest public valuation snapshot; historical dates are not fabricated."""
    age_days = (date.today() - trade_date).days
    if age_days < 0 or age_days > 7:
        return []
    try:
        import akshare as ak  # type: ignore
    except ImportError:
        return []
    frame = None
    source = "eastmoney"
    try:
        get_akshare_limiter().wait()
        with _bypass_proxy():
            frame = ak.stock_zh_a_spot_em()
    except Exception as exc:
        logger.debug("AkShare Eastmoney valuation snapshot unavailable: %s", exc)
        source = "tencent"
        try:
            get_akshare_limiter().wait()
            with _bypass_proxy():
                frame = ak.stock_zh_a_spot_tx()
        except Exception as fallback_exc:
            logger.warning("AkShare A-share valuation snapshot unavailable: %s", fallback_exc)
            return []
    if frame is None or getattr(frame, "empty", True):
        return []

    def value(row: Any, *names: str) -> Any:
        return next((row.get(name) for name in names if name in row), None)

    rows: list[dict[str, Any]] = []
    for item in frame.to_dict("records"):
        raw_code = str(value(item, "代码", "code") or "").lower()
        code = raw_code.removeprefix("sh").removeprefix("sz").removeprefix("bj").zfill(6)
        if len(code) != 6 or not code.isdigit():
            continue
        exchange = "SH" if code.startswith("6") else "BJ" if code.startswith(("4", "8", "9")) else "SZ"
        total_mv = value(item, "总市值", "total_mv", "zsz")
        circ_mv = value(item, "流通市值", "circ_mv", "ltsz")
        if source == "tencent":
            try:
                total_mv = float(total_mv) * 100_000_000.0
            except (TypeError, ValueError):
                total_mv = None
            try:
                circ_mv = float(circ_mv) * 100_000_000.0
            except (TypeError, ValueError):
                circ_mv = None
        rows.append({
            "ts_code": f"{code}.{exchange}",
            "trade_date": trade_date.strftime("%Y%m%d"),
            "close": value(item, "最新价", "close", "zxj"),
            "turnover_rate": value(item, "换手率", "turnover_rate", "hsl"),
            "volume_ratio": value(item, "量比", "volume_ratio", "lb"),
            "pe": value(item, "市盈率-动态", "市盈率", "pe", "pe_ttm"),
            "pe_ttm": value(item, "pe_ttm"),
            "pb": value(item, "市净率", "pb"),
            "total_mv": total_mv,
            "circ_mv": circ_mv,
        })
    return rows
