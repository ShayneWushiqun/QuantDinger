"""
中国A股数据源 — 多层 fallback

有 TUSHARE_TOKEN:
  日/周线 → PostgreSQL 本地缓存 → Tushare Pro（主，前复权）→ AkShare → 其他 fallback

无 TUSHARE_TOKEN:
  分钟/小时 → AkShare → Twelve Data/yfinance
  日/周线 → PostgreSQL 本地缓存 → AkShare → Twelve Data/腾讯/yfinance
"""

from __future__ import annotations

from typing import Dict, List, Any, Optional

from app.data_sources.base import BaseDataSource
from app.data_sources.tushare_cn import fetch_tushare_klines
from app.data_sources.tencent import normalize_cn_code, fetch_quote, parse_quote_to_ticker, fetch_kline, tencent_kline_rows_to_dicts
from app.data_sources.asia_stock_kline import (
    normalize_chart_timeframe,
    fetch_twelvedata_klines,
    fetch_yfinance_klines,
    fetch_akshare_daily_klines,
    fetch_akshare_minute_klines,
    fetch_akshare_weekly_klines,
)
from app.services.cnstock_data_repository import (
    load_cached_cnstock_klines,
    store_cached_cnstock_klines,
)
from app.utils.logger import get_logger

logger = get_logger(__name__)


class CNStockDataSource(BaseDataSource):
    """A股数据源（Tushare + TwelveData + Tencent + yfinance + AkShare）。"""

    name = "CNStock/Tushare-first"

    def get_ticker(self, symbol: str) -> Dict[str, Any]:
        code = normalize_cn_code(symbol)
        parts = fetch_quote(code)
        if not parts:
            return {"last": 0, "symbol": code}
        t = parse_quote_to_ticker(parts)
        return {
            "last": t.get("last", 0),
            "change": t.get("change", 0),
            "changePercent": t.get("changePercent", 0),
            "high": t.get("high", 0),
            "low": t.get("low", 0),
            "open": t.get("open", 0),
            "previousClose": t.get("previousClose", 0),
            "name": t.get("name", ""),
            "symbol": code,
        }

    def get_kline(
        self,
        symbol: str,
        timeframe: str,
        limit: int,
        before_time: Optional[int] = None,
        after_time: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        tf = normalize_chart_timeframe(timeframe)
        lim = max(int(limit or 300), 1)

        # Tier 0: persistent local data populated by the A-share sync command.
        if tf in ("1D", "1W"):
            cached = load_cached_cnstock_klines(
                symbol,
                tf,
                lim,
                before_time=before_time,
                after_time=after_time,
            )
            if cached:
                return self.filter_and_limit(
                    cached,
                    limit=lim,
                    before_time=before_time,
                    after_time=after_time,
                    truncate=(after_time is None),
                )

        # Tier 1: Tushare Pro for adjusted daily/weekly research and simulation.
        rows = fetch_tushare_klines(
            symbol,
            tf,
            lim,
            before_time=before_time,
            after_time=after_time,
        )
        if rows:
            store_cached_cnstock_klines(
                symbol,
                tf,
                rows,
                source="tushare",
                before_time=before_time,
                after_time=after_time,
            )
            return self.filter_and_limit(
                rows,
                limit=lim,
                before_time=before_time,
                after_time=after_time,
                truncate=(after_time is None),
            )

        code = normalize_cn_code(symbol)

        # Tier 2: AkShare supplements Tushare and can fill larger local datasets.
        if tf == "1D":
            rows = fetch_akshare_daily_klines(
                tencent_code=code,
                limit=lim,
                before_time=before_time,
                after_time=after_time,
                adjustment="qfq",
            )
        elif tf == "1W":
            rows = fetch_akshare_weekly_klines(
                is_hk=False,
                tencent_code=code,
                limit=lim,
                before_time=before_time,
            )
        elif tf in ("1m", "5m", "15m", "30m", "1H", "4H"):
            rows = fetch_akshare_minute_klines(
                is_hk=False,
                tencent_code=code,
                timeframe=tf,
                limit=lim,
                before_time=before_time,
            )
        else:
            rows = []
        if rows:
            if tf in ("1D", "1W"):
                store_cached_cnstock_klines(
                    symbol,
                    tf,
                    rows,
                    source="akshare",
                    before_time=before_time,
                    after_time=after_time,
                )
            return self.filter_and_limit(
                rows,
                limit=lim,
                before_time=before_time,
                after_time=after_time,
                truncate=(after_time is None),
            )

        # Tier 3: Twelve Data (paid, most reliable for intraday data)
        rows = fetch_twelvedata_klines(
            is_hk=False, tencent_code=code, timeframe=tf, limit=lim, before_time=before_time
        )
        if rows:
            return self.filter_and_limit(
                rows,
                limit=lim,
                before_time=before_time,
                after_time=after_time,
                truncate=(after_time is None),
            )

        # Tier 4: Tencent for daily/weekly (fast, free)
        if tf in ("1D", "1W"):
            tf_map = {"1D": "day", "1W": "week"}
            period = tf_map.get(tf, "day")
            raw_rows = fetch_kline(code, period=period, count=lim, adj="qfq")
            out = tencent_kline_rows_to_dicts(raw_rows)
            if out:
                return self.filter_and_limit(
                    out,
                    limit=lim,
                    before_time=before_time,
                    after_time=after_time,
                    truncate=(after_time is None),
                )

        # Tier 5: yfinance (works when Yahoo not rate-limited)
        rows = fetch_yfinance_klines(
            is_hk=False, tencent_code=code, timeframe=tf, limit=lim, before_time=before_time
        )
        if rows:
            return self.filter_and_limit(
                rows,
                limit=lim,
                before_time=before_time,
                after_time=after_time,
                truncate=(after_time is None),
            )

        return []
