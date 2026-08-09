from contextlib import contextmanager
from datetime import date, datetime, timezone

import pandas as pd

from app.data_sources.cn_stock import CNStockDataSource
from app.data_sources.tushare_cn_reference import (
    fetch_tushare_daily_basic,
    fetch_tushare_stock_basic,
    fetch_tushare_trade_calendar,
)
from app.services.cnstock_data_repository import CNStockDataRepository, DAILY_BASIC_FIELDS
from app.services.cnstock_data_sync import CNStockDataSyncService
from app.services.fundamental_data import FundamentalDataService


class _QueryClient:
    token = "configured"

    def __init__(self, responses):
        self.responses = responses
        self.calls = []

    def query(self, api_name, *, params, fields):
        self.calls.append((api_name, params, tuple(fields)))
        return list(self.responses.get((api_name, params.get("list_status", "")), []))


def test_tushare_reference_adapters_build_expected_queries():
    client = _QueryClient({
        ("stock_basic", "L"): [{"ts_code": "600519.SH", "name": "Kweichow Moutai"}],
        ("stock_basic", "D"): [{"ts_code": "000001.SZ", "name": "Delisted sample"}],
        ("trade_cal", ""): [{"exchange": "SSE", "cal_date": "20260807", "is_open": 1}],
        ("daily_basic", ""): [{"ts_code": "600519.SH", "trade_date": "20260807", "pe_ttm": 20}],
    })

    instruments = fetch_tushare_stock_basic(list_statuses=("L", "D"), client=client)
    calendar = fetch_tushare_trade_calendar(
        start_date=date(2026, 8, 1),
        end_date=date(2026, 8, 9),
        client=client,
    )
    daily = fetch_tushare_daily_basic(trade_date=date(2026, 8, 7), client=client)

    assert [row["ts_code"] for row in instruments] == ["600519.SH", "000001.SZ"]
    assert calendar[0]["cal_date"] == "20260807"
    assert daily[0]["pe_ttm"] == 20
    assert [call[0] for call in client.calls] == ["stock_basic", "stock_basic", "trade_cal", "daily_basic"]
    assert client.calls[2][1]["start_date"] == "20260801"
    assert client.calls[3][1]["trade_date"] == "20260807"


class _Repository:
    def __init__(self):
        self.calls = []

    def upsert_instruments(self, rows, *, source):
        rows = list(rows)
        self.calls.append(("instruments", rows, source))
        return len(rows)

    def upsert_trade_calendar(self, rows, *, source):
        rows = list(rows)
        self.calls.append(("calendar", rows, source))
        return len(rows)

    def upsert_daily_basic(self, rows, *, source):
        rows = list(rows)
        self.calls.append(("daily_basic", rows, source))
        return len(rows)

    def upsert_bars(self, **kwargs):
        rows = list(kwargs["rows"])
        self.calls.append(("bars", rows, kwargs["source"], kwargs))
        return len(rows)

    def coverage(self):
        return {"bars": {"rows": 4}}


def test_sync_service_prefers_tushare_and_persists_complete_bar_range(monkeypatch):
    repository = _Repository()
    service = CNStockDataSyncService(repository=repository, tushare_client=_QueryClient({}))
    monkeypatch.setattr(
        "app.services.cnstock_data_sync.fetch_tushare_klines",
        lambda *_args, **_kwargs: [
            {"time": 1, "open": 1, "high": 2, "low": 1, "close": 2, "volume": 3},
        ],
    )
    monkeypatch.setattr(
        "app.services.cnstock_data_sync.fetch_akshare_daily_klines",
        lambda **_kwargs: (_ for _ in ()).throw(AssertionError("AkShare fallback called")),
    )

    result = service.sync_bars(
        symbols=["600519"],
        start_date=date(2026, 1, 1),
        end_date=date(2026, 1, 31),
        timeframe="1D",
    )

    assert result["stored"] == 1
    assert result["providers"] == {"tushare": 1}
    call = next(item for item in repository.calls if item[0] == "bars")
    assert call[3]["coverage_start"] == datetime(2026, 1, 1, tzinfo=timezone.utc)
    assert call[3]["coverage_end"] == datetime(2026, 2, 1, tzinfo=timezone.utc)


def test_cnstock_reads_persistent_cache_before_external_providers(monkeypatch):
    cached = [{"time": 10, "open": 1, "high": 2, "low": 1, "close": 2, "volume": 3}]
    monkeypatch.setattr(
        "app.data_sources.cn_stock.load_cached_cnstock_klines",
        lambda *_args, **_kwargs: list(cached),
    )
    monkeypatch.setattr(
        "app.data_sources.cn_stock.fetch_tushare_klines",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("external provider called")),
    )

    rows = CNStockDataSource().get_kline(
        "600519.SH",
        "1D",
        10,
        after_time=1,
        before_time=20,
    )

    assert rows == cached


class _Cursor:
    def __init__(self):
        self.bulk = []

    def executemany(self, query, rows):
        self.bulk.append((query, list(rows)))

    def close(self):
        pass


class _Database:
    def __init__(self, cursor):
        self.cursor_value = cursor

    def cursor(self):
        return self.cursor_value

    def commit(self):
        pass


def test_repository_normalizes_tushare_share_and_market_value_units(monkeypatch):
    cursor = _Cursor()

    @contextmanager
    def connection():
        yield _Database(cursor)

    monkeypatch.setattr(CNStockDataRepository, "ensure_schema", classmethod(lambda cls: None))
    monkeypatch.setattr("app.services.cnstock_data_repository.get_db_connection", connection)
    repository = CNStockDataRepository()

    repository.upsert_daily_basic([
        {
            "ts_code": "600519.SH",
            "trade_date": "20260807",
            "total_share": 12.5,
            "total_mv": 100.5,
        },
    ], source="tushare")

    values = cursor.bulk[0][1][0]
    assert values[2 + DAILY_BASIC_FIELDS.index("total_share")] == 125_000.0
    assert values[2 + DAILY_BASIC_FIELDS.index("total_mv")] == 1_005_000.0


def test_cnstock_daily_basic_enriches_strategy_frame_point_in_time(monkeypatch):
    monkeypatch.setattr(
        CNStockDataRepository,
        "load_daily_basic",
        lambda self, **_kwargs: [
            {
                "trade_date": "2026-01-05",
                "pe": 21,
                "pe_ttm": 20,
                "pb": 3,
                "total_share": 1000,
                "total_mv": 100_000,
                "turnover_rate": 1.2,
            },
        ],
    )
    service = FundamentalDataService()
    monkeypatch.setattr(service, "_load_rows", lambda *_args, **_kwargs: [])
    frame = pd.DataFrame(
        {"open": [10, 11], "high": [10, 11], "low": [10, 11], "close": [10, 11]},
        index=pd.to_datetime(["2026-01-04", "2026-01-06"]),
    )

    enriched = service.enrich_frame(market="CNStock", symbol="600519.SH", frame=frame)

    assert pd.isna(enriched.loc["2026-01-04", "pe_ratio"])
    assert enriched.loc["2026-01-06", "pe_ratio"] == 20
    assert enriched.loc["2026-01-06", "pb_ratio"] == 3
    assert enriched.loc["2026-01-06", "market_cap"] == 100_000
