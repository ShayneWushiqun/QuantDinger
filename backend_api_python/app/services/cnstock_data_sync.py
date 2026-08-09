"""Orchestrate Tushare-primary and AkShare-supplemental A-share synchronization."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Iterable

from app.data_sources.akshare_cn_reference import (
    fetch_akshare_daily_basic_snapshot,
    fetch_akshare_trade_calendar,
)
from app.data_sources.asia_stock_kline import (
    fetch_akshare_daily_klines,
    fetch_akshare_weekly_klines,
)
from app.data_sources.tencent import normalize_cn_code
from app.data_sources.tushare_cn import TushareClient, fetch_tushare_klines, normalize_tushare_symbol
from app.data_sources.tushare_cn_reference import (
    fetch_tushare_daily_basic,
    fetch_tushare_stock_basic,
    fetch_tushare_trade_calendar,
)
from app.services.cnstock_data_repository import CNStockDataRepository
from app.services.symbol_master_sync import fetch_cn_stock_symbols


def _utc_start(value: date) -> datetime:
    return datetime.combine(value, time.min, tzinfo=timezone.utc)


def _utc_end_exclusive(value: date) -> datetime:
    return datetime.combine(value + timedelta(days=1), time.min, tzinfo=timezone.utc)


class CNStockDataSyncService:
    def __init__(
        self,
        *,
        repository: CNStockDataRepository | None = None,
        tushare_client: TushareClient | None = None,
    ) -> None:
        self.repository = repository or CNStockDataRepository()
        self.tushare_client = tushare_client or TushareClient()

    def sync_reference(
        self,
        *,
        start_date: date,
        end_date: date,
        include_delisted: bool = False,
    ) -> dict[str, Any]:
        statuses = ("L", "D", "P") if include_delisted else ("L",)
        instruments = fetch_tushare_stock_basic(
            list_statuses=statuses,
            client=self.tushare_client,
        )
        instrument_source = "tushare"
        if not instruments:
            instruments = [
                {
                    "ts_code": normalize_tushare_symbol(row.symbol),
                    "symbol": row.symbol,
                    "name": row.name,
                    "exchange": row.exchange,
                    "curr_type": row.currency,
                    "list_status": "L",
                }
                for row in fetch_cn_stock_symbols()
            ]
            instrument_source = "akshare"

        calendar = fetch_tushare_trade_calendar(
            start_date=start_date,
            end_date=end_date,
            client=self.tushare_client,
        )
        calendar_source = "tushare"
        if not calendar:
            calendar = fetch_akshare_trade_calendar(start_date=start_date, end_date=end_date)
            calendar_source = "akshare"

        return {
            "instruments": self.repository.upsert_instruments(instruments, source=instrument_source),
            "instrumentSource": instrument_source,
            "calendar": self.repository.upsert_trade_calendar(calendar, source=calendar_source),
            "calendarSource": calendar_source,
        }

    def sync_daily_basic(self, *, trade_date: date) -> dict[str, Any]:
        rows = fetch_tushare_daily_basic(
            trade_date=trade_date,
            client=self.tushare_client,
        )
        source = "tushare"
        effective_date = trade_date
        if not rows:
            effective_date = self.repository.latest_open_date(on_or_before=trade_date) or trade_date
            rows = fetch_akshare_daily_basic_snapshot(trade_date=effective_date)
            source = "akshare" if rows else "unavailable"
        return {
            "requestedTradeDate": trade_date.isoformat(),
            "tradeDate": effective_date.isoformat(),
            "rows": self.repository.upsert_daily_basic(rows, source=source),
            "source": source,
        }

    def sync_bars(
        self,
        *,
        symbols: Iterable[str],
        start_date: date,
        end_date: date,
        timeframe: str = "1D",
        provider: str = "auto",
    ) -> dict[str, Any]:
        tf = str(timeframe or "1D").upper()
        if tf not in {"1D", "1W"}:
            raise ValueError("Only 1D and 1W persistent A-share bar sync is supported")
        choice = str(provider or "auto").strip().lower()
        if choice not in {"auto", "tushare", "akshare"}:
            raise ValueError("provider must be auto, tushare, or akshare")
        start_ts = int(_utc_start(start_date).timestamp())
        end_exclusive = _utc_end_exclusive(end_date)
        end_ts = int(end_exclusive.timestamp())
        stats: dict[str, Any] = {"requested": 0, "stored": 0, "failed": [], "providers": {}}
        for raw_symbol in dict.fromkeys(str(item).strip() for item in symbols if str(item).strip()):
            symbol = normalize_tushare_symbol(raw_symbol)
            if not symbol:
                stats["failed"].append({"symbol": raw_symbol, "reason": "invalid_symbol"})
                continue
            stats["requested"] += 1
            rows: list[dict[str, Any]] = []
            source = ""
            if choice in {"auto", "tushare"}:
                rows = fetch_tushare_klines(
                    symbol,
                    tf,
                    10000,
                    before_time=end_ts,
                    after_time=start_ts,
                    client=self.tushare_client,
                    adjustment="qfq",
                )
                source = "tushare" if rows else ""
            if not rows and choice in {"auto", "akshare"}:
                code = normalize_cn_code(symbol)
                if tf == "1D":
                    rows = fetch_akshare_daily_klines(
                        tencent_code=code,
                        limit=10000,
                        before_time=end_ts,
                        after_time=start_ts,
                        adjustment="qfq",
                    )
                else:
                    rows = fetch_akshare_weekly_klines(
                        is_hk=False,
                        tencent_code=code,
                        limit=10000,
                        before_time=end_ts,
                    )
                    rows = [row for row in rows if int(row["time"]) >= start_ts]
                source = "akshare" if rows else ""
            if not rows:
                stats["failed"].append({"symbol": symbol, "reason": "no_data"})
                continue
            stored = self.repository.upsert_bars(
                symbol=symbol,
                timeframe=tf,
                adjustment="qfq",
                rows=rows,
                source=source,
                coverage_start=_utc_start(start_date),
                coverage_end=end_exclusive,
            )
            stats["stored"] += stored
            stats["providers"][source] = int(stats["providers"].get(source) or 0) + 1
        return stats

    def coverage(self) -> dict[str, Any]:
        return self.repository.coverage()
