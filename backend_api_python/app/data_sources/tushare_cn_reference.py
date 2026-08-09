"""Tushare Pro reference and daily valuation datasets for A shares."""

from __future__ import annotations

from datetime import date
from typing import Any, Iterable

import requests

from app.data_sources.tushare_cn import TushareAPIError, TushareClient, normalize_tushare_symbol
from app.utils.logger import get_logger

logger = get_logger(__name__)

STOCK_BASIC_FIELDS = (
    "ts_code",
    "symbol",
    "name",
    "area",
    "industry",
    "market",
    "exchange",
    "curr_type",
    "list_status",
    "list_date",
    "delist_date",
    "is_hs",
)

DAILY_BASIC_FIELDS = (
    "ts_code",
    "trade_date",
    "close",
    "turnover_rate",
    "turnover_rate_f",
    "volume_ratio",
    "pe",
    "pe_ttm",
    "pb",
    "ps",
    "ps_ttm",
    "dv_ratio",
    "dv_ttm",
    "total_share",
    "float_share",
    "free_share",
    "total_mv",
    "circ_mv",
)


def fetch_tushare_trade_calendar(
    *,
    start_date: date,
    end_date: date,
    exchange: str = "SSE",
    client: TushareClient | None = None,
) -> list[dict[str, Any]]:
    api = client or TushareClient()
    return _safe_query(
        api,
        "trade_cal",
        params={
            "exchange": str(exchange or "SSE").upper(),
            "start_date": start_date.strftime("%Y%m%d"),
            "end_date": end_date.strftime("%Y%m%d"),
        },
        fields=("exchange", "cal_date", "is_open", "pretrade_date"),
    )


def fetch_tushare_stock_basic(
    *,
    list_statuses: Iterable[str] = ("L",),
    client: TushareClient | None = None,
) -> list[dict[str, Any]]:
    api = client or TushareClient()
    rows: list[dict[str, Any]] = []
    for status in dict.fromkeys(str(item or "").strip().upper() for item in list_statuses):
        if status not in {"L", "D", "P", "G"}:
            continue
        rows.extend(_safe_query(
            api,
            "stock_basic",
            params={"exchange": "", "list_status": status},
            fields=STOCK_BASIC_FIELDS,
        ))
    return _deduplicate(rows, "ts_code")


def fetch_tushare_daily_basic(
    *,
    trade_date: date | None = None,
    symbol: str = "",
    start_date: date | None = None,
    end_date: date | None = None,
    client: TushareClient | None = None,
) -> list[dict[str, Any]]:
    ts_code = normalize_tushare_symbol(symbol) if symbol else ""
    if symbol and not ts_code:
        return []
    api = client or TushareClient()
    return _safe_query(
        api,
        "daily_basic",
        params={
            "ts_code": ts_code,
            "trade_date": trade_date.strftime("%Y%m%d") if trade_date else "",
            "start_date": start_date.strftime("%Y%m%d") if start_date else "",
            "end_date": end_date.strftime("%Y%m%d") if end_date else "",
        },
        fields=DAILY_BASIC_FIELDS,
    )


def _safe_query(
    client: TushareClient,
    api_name: str,
    *,
    params: dict[str, Any],
    fields: Iterable[str],
) -> list[dict[str, Any]]:
    if not client.token:
        return []
    try:
        return client.query(api_name, params=params, fields=fields)
    except (requests.RequestException, TushareAPIError, TypeError, ValueError) as exc:
        logger.warning("Tushare reference fetch failed api=%s: %s", api_name, exc)
        return []


def _deduplicate(rows: Iterable[dict[str, Any]], key: str) -> list[dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for row in rows:
        value = str(row.get(key) or "").strip()
        if value:
            out[value] = row
    return list(out.values())
