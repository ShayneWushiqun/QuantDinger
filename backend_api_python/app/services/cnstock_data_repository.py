"""PostgreSQL-backed A-share reference data and OHLCV cache."""

from __future__ import annotations

from datetime import date, datetime, timezone
import os
from pathlib import Path
from threading import Lock
from typing import Any, Iterable, Optional

from app.data_sources.tushare_cn import normalize_tushare_symbol
from app.utils.db import get_db_connection
from app.utils.logger import get_logger

logger = get_logger(__name__)

DAILY_BASIC_FIELDS = (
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


def _enabled() -> bool:
    return str(os.getenv("CN_STOCK_LOCAL_CACHE_ENABLED", "true")).strip().lower() not in {
        "0",
        "false",
        "no",
        "off",
    }


def _utc_datetime(value: Any) -> datetime:
    parsed = value if isinstance(value, datetime) else datetime.fromtimestamp(int(value), tz=timezone.utc)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _date_or_none(value: Any) -> date | None:
    raw = str(value or "").strip()
    if not raw:
        return None
    for pattern in ("%Y%m%d", "%Y-%m-%d"):
        try:
            return datetime.strptime(raw, pattern).date()
        except ValueError:
            continue
    return None


def _number_or_none(value: Any) -> float | None:
    try:
        parsed = float(value)
        return parsed if parsed == parsed and abs(parsed) != float("inf") else None
    except (TypeError, ValueError):
        return None


class CNStockDataRepository:
    _schema_ready = False
    _schema_lock = Lock()

    @classmethod
    def ensure_schema(cls) -> None:
        if cls._schema_ready:
            return
        with cls._schema_lock:
            if cls._schema_ready:
                return
            schema_path = Path(__file__).resolve().parents[2] / "migrations" / "20260809_cnstock_local_data.sql"
            sql = schema_path.read_text(encoding="utf-8")
            with get_db_connection() as db:
                cur = db.cursor()
                try:
                    cur.execute(sql)
                finally:
                    cur.close()
                db.commit()
            cls._schema_ready = True

    def load_bars(
        self,
        *,
        symbol: str,
        timeframe: str,
        adjustment: str,
        limit: int,
        after_time: int,
        before_time: int,
    ) -> list[dict[str, Any]]:
        self.ensure_schema()
        ts_code = normalize_tushare_symbol(symbol)
        if not ts_code:
            return []
        start = _utc_datetime(after_time)
        end = _utc_datetime(before_time)
        if not self.has_coverage(
            symbol=ts_code,
            timeframe=timeframe,
            adjustment=adjustment,
            start=start,
            end=end,
        ):
            return []
        with get_db_connection() as db:
            cur = db.cursor()
            cur.execute(
                """
                SELECT bar_time, open, high, low, close, volume
                FROM qd_cnstock_bars
                WHERE ts_code = ? AND timeframe = ? AND adjustment = ?
                  AND bar_time >= ? AND bar_time < ?
                ORDER BY bar_time
                """,
                (ts_code, timeframe, adjustment, start, end),
            )
            rows = cur.fetchall() or []
            cur.close()
        return [
            {
                "time": int(_utc_datetime(row["bar_time"]).timestamp()),
                "open": float(row["open"]),
                "high": float(row["high"]),
                "low": float(row["low"]),
                "close": float(row["close"]),
                "volume": float(row.get("volume") or 0.0),
            }
            for row in rows
        ]

    def has_coverage(
        self,
        *,
        symbol: str,
        timeframe: str,
        adjustment: str,
        start: datetime,
        end: datetime,
    ) -> bool:
        self.ensure_schema()
        with get_db_connection() as db:
            cur = db.cursor()
            cur.execute(
                """
                SELECT 1
                FROM qd_cnstock_cache_ranges
                WHERE ts_code = ? AND timeframe = ? AND adjustment = ?
                  AND range_start <= ? AND range_end >= ?
                LIMIT 1
                """,
                (symbol, timeframe, adjustment, start, end),
            )
            row = cur.fetchone()
            cur.close()
        return bool(row)

    def upsert_bars(
        self,
        *,
        symbol: str,
        timeframe: str,
        adjustment: str,
        rows: Iterable[dict[str, Any]],
        source: str,
        coverage_start: datetime | None = None,
        coverage_end: datetime | None = None,
    ) -> int:
        self.ensure_schema()
        ts_code = normalize_tushare_symbol(symbol)
        values = []
        for row in rows:
            try:
                values.append((
                    ts_code,
                    timeframe,
                    adjustment,
                    _utc_datetime(row["time"]),
                    float(row["open"]),
                    float(row["high"]),
                    float(row["low"]),
                    float(row["close"]),
                    float(row.get("volume") or 0.0),
                    source,
                ))
            except (KeyError, TypeError, ValueError, OverflowError):
                continue
        if not ts_code or not values:
            return 0
        with get_db_connection() as db:
            cur = db.cursor()
            cur.executemany(
                """
                INSERT INTO qd_cnstock_bars
                  (ts_code, timeframe, adjustment, bar_time, open, high, low, close, volume, source)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (ts_code, timeframe, adjustment, bar_time) DO UPDATE SET
                  open = EXCLUDED.open,
                  high = EXCLUDED.high,
                  low = EXCLUDED.low,
                  close = EXCLUDED.close,
                  volume = EXCLUDED.volume,
                  source = EXCLUDED.source,
                  updated_at = NOW()
                """,
                values,
            )
            if coverage_start is not None and coverage_end is not None:
                cur.execute(
                    """
                    INSERT INTO qd_cnstock_cache_ranges
                      (ts_code, timeframe, adjustment, range_start, range_end, source)
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT (ts_code, timeframe, adjustment, range_start, range_end) DO UPDATE SET
                      source = EXCLUDED.source,
                      updated_at = NOW()
                    """,
                    (
                        ts_code,
                        timeframe,
                        adjustment,
                        _utc_datetime(coverage_start),
                        _utc_datetime(coverage_end),
                        source,
                    ),
                )
            db.commit()
            cur.close()
        return len(values)

    def upsert_trade_calendar(self, rows: Iterable[dict[str, Any]], *, source: str) -> int:
        self.ensure_schema()
        values = []
        for row in rows:
            cal_date = _date_or_none(row.get("cal_date"))
            if cal_date is None:
                continue
            values.append((
                str(row.get("exchange") or "SSE"),
                cal_date,
                int(row.get("is_open") or 0),
                _date_or_none(row.get("pretrade_date")),
                source,
            ))
        if not values:
            return 0
        with get_db_connection() as db:
            cur = db.cursor()
            cur.executemany(
                """
                INSERT INTO qd_cnstock_trade_calendar
                  (exchange, cal_date, is_open, pretrade_date, source)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT (exchange, cal_date) DO UPDATE SET
                  is_open = EXCLUDED.is_open,
                  pretrade_date = EXCLUDED.pretrade_date,
                  source = EXCLUDED.source,
                  updated_at = NOW()
                """,
                values,
            )
            db.commit()
            cur.close()
        return len(values)

    def upsert_instruments(self, rows: Iterable[dict[str, Any]], *, source: str) -> int:
        self.ensure_schema()
        values = []
        for row in rows:
            ts_code = normalize_tushare_symbol(str(row.get("ts_code") or row.get("symbol") or ""))
            if not ts_code:
                continue
            code, suffix = ts_code.split(".", 1)
            exchange = str(row.get("exchange") or "").upper()
            if exchange in {"", "CN"}:
                exchange = suffix
            values.append((
                ts_code,
                code,
                str(row.get("name") or ""),
                str(row.get("area") or ""),
                str(row.get("industry") or ""),
                str(row.get("market") or ""),
                exchange,
                str(row.get("curr_type") or row.get("currency") or "CNY"),
                str(row.get("list_status") or "L"),
                _date_or_none(row.get("list_date")),
                _date_or_none(row.get("delist_date")),
                str(row.get("is_hs") or ""),
                source,
            ))
        if not values:
            return 0
        with get_db_connection() as db:
            cur = db.cursor()
            cur.executemany(
                """
                INSERT INTO qd_cnstock_instruments
                  (ts_code, symbol, name, area, industry, market, exchange, currency,
                   list_status, list_date, delist_date, is_hs, source)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (ts_code) DO UPDATE SET
                  name = EXCLUDED.name,
                  area = EXCLUDED.area,
                  industry = EXCLUDED.industry,
                  market = EXCLUDED.market,
                  exchange = EXCLUDED.exchange,
                  currency = EXCLUDED.currency,
                  list_status = EXCLUDED.list_status,
                  list_date = EXCLUDED.list_date,
                  delist_date = EXCLUDED.delist_date,
                  is_hs = EXCLUDED.is_hs,
                  source = EXCLUDED.source,
                  updated_at = NOW()
                """,
                values,
            )
            cur.execute(
                """
                SELECT 1
                FROM information_schema.columns
                WHERE table_schema = 'public' AND table_name = 'qd_market_symbols'
                  AND column_name = 'market_type'
                LIMIT 1
                """
            )
            modern_symbol_schema = bool(cur.fetchone())
            symbol_values = [
                (value[1], value[2], "CN", value[7], 0 if value[8] == "D" else 1)
                for value in values
            ]
            if modern_symbol_schema:
                cur.executemany(
                    """
                    INSERT INTO qd_market_symbols
                      (market, symbol, name, exchange, currency, market_type, asset_class,
                       is_active, is_hot, sort_order)
                    VALUES ('CNStock', ?, ?, ?, ?, 'spot', 'equity', ?, 0, 0)
                    ON CONFLICT (market, symbol, exchange, market_type, instrument_id) DO UPDATE SET
                      name = EXCLUDED.name,
                      currency = EXCLUDED.currency,
                      asset_class = 'equity',
                      is_active = EXCLUDED.is_active
                    """,
                    symbol_values,
                )
            else:
                # Pre-v5 installations used a simpler symbol table. Keep the
                # data sync usable before the next full application migration.
                cur.executemany(
                    """
                    INSERT INTO qd_market_symbols
                      (market, symbol, name, exchange, currency, is_active, is_hot, sort_order)
                    VALUES ('CNStock', ?, ?, ?, ?, ?, 0, 0)
                    ON CONFLICT DO NOTHING
                    """,
                    symbol_values,
                )
            db.commit()
            cur.close()
        return len(values)

    def upsert_daily_basic(self, rows: Iterable[dict[str, Any]], *, source: str) -> int:
        self.ensure_schema()
        values = []
        for row in rows:
            ts_code = normalize_tushare_symbol(str(row.get("ts_code") or ""))
            trade_date = _date_or_none(row.get("trade_date"))
            if not ts_code or trade_date is None:
                continue
            normalized = [_number_or_none(row.get(field)) for field in DAILY_BASIC_FIELDS]
            if source == "tushare":
                # Tushare expresses shares in 10k shares and market values in
                # 10k CNY. Persist normalized shares/CNY for all providers.
                for field in ("total_share", "float_share", "free_share", "total_mv", "circ_mv"):
                    index = DAILY_BASIC_FIELDS.index(field)
                    if normalized[index] is not None:
                        normalized[index] *= 10_000.0
            values.append((
                ts_code,
                trade_date,
                *normalized,
                source,
            ))
        if not values:
            return 0
        with get_db_connection() as db:
            cur = db.cursor()
            cur.executemany(
                f"""
                INSERT INTO qd_cnstock_daily_basic
                  (ts_code, trade_date, {', '.join(DAILY_BASIC_FIELDS)}, source)
                VALUES ({', '.join(['?'] * (len(DAILY_BASIC_FIELDS) + 3))})
                ON CONFLICT (ts_code, trade_date) DO UPDATE SET
                  {', '.join(f'{field} = EXCLUDED.{field}' for field in DAILY_BASIC_FIELDS)},
                  source = EXCLUDED.source,
                  updated_at = NOW()
                """,
                values,
            )
            db.commit()
            cur.close()
        return len(values)

    def load_daily_basic(self, *, symbol: str, end_date: Any) -> list[dict[str, Any]]:
        self.ensure_schema()
        ts_code = normalize_tushare_symbol(symbol)
        if not ts_code:
            return []
        with get_db_connection() as db:
            cur = db.cursor()
            cur.execute(
                f"""
                SELECT trade_date, {', '.join(DAILY_BASIC_FIELDS)}
                FROM qd_cnstock_daily_basic
                WHERE ts_code = ? AND trade_date <= ?
                ORDER BY trade_date
                """,
                (ts_code, end_date),
            )
            rows = cur.fetchall() or []
            cur.close()
        return rows

    def latest_open_date(self, *, on_or_before: date) -> date | None:
        self.ensure_schema()
        with get_db_connection() as db:
            cur = db.cursor()
            cur.execute(
                """
                SELECT MAX(cal_date) AS cal_date
                FROM qd_cnstock_trade_calendar
                WHERE is_open = 1 AND cal_date <= ?
                """,
                (on_or_before,),
            )
            row = cur.fetchone() or {}
            cur.close()
        return row.get("cal_date")

    def coverage(self) -> dict[str, Any]:
        self.ensure_schema()
        with get_db_connection() as db:
            cur = db.cursor()
            result: dict[str, Any] = {}
            for key, table, date_column in (
                ("instruments", "qd_cnstock_instruments", "updated_at"),
                ("calendar", "qd_cnstock_trade_calendar", "cal_date"),
                ("dailyBasic", "qd_cnstock_daily_basic", "trade_date"),
                ("bars", "qd_cnstock_bars", "bar_time"),
            ):
                cur.execute(
                    f"SELECT COUNT(*) AS rows, MIN({date_column}) AS first, MAX({date_column}) AS last FROM {table}"
                )
                result[key] = cur.fetchone() or {"rows": 0, "first": None, "last": None}
            cur.close()
        return result


def load_cached_cnstock_klines(
    symbol: str,
    timeframe: str,
    limit: int,
    *,
    before_time: Optional[int],
    after_time: Optional[int],
    adjustment: str = "qfq",
) -> list[dict[str, Any]]:
    if not _enabled() or after_time is None or before_time is None:
        return []
    try:
        return CNStockDataRepository().load_bars(
            symbol=symbol,
            timeframe=timeframe,
            adjustment=adjustment,
            limit=limit,
            after_time=after_time,
            before_time=before_time,
        )
    except Exception as exc:
        logger.debug("A-share local cache read unavailable for %s: %s", symbol, exc)
        return []


def store_cached_cnstock_klines(
    symbol: str,
    timeframe: str,
    rows: Iterable[dict[str, Any]],
    *,
    source: str,
    before_time: Optional[int],
    after_time: Optional[int],
    adjustment: str = "qfq",
) -> int:
    if not _enabled() or after_time is None or before_time is None:
        return 0
    try:
        return CNStockDataRepository().upsert_bars(
            symbol=symbol,
            timeframe=timeframe,
            adjustment=adjustment,
            rows=rows,
            source=source,
            coverage_start=_utc_datetime(after_time) if after_time is not None else None,
            coverage_end=_utc_datetime(before_time) if before_time is not None else None,
        )
    except Exception as exc:
        logger.debug("A-share local cache write unavailable for %s: %s", symbol, exc)
        return 0
