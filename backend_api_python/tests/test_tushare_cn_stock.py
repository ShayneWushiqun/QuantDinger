from datetime import datetime, timezone

import pytest

from app.data_sources.cn_stock import CNStockDataSource
from app.data_sources.tushare_cn import (
    TushareAPIError,
    TushareClient,
    fetch_tushare_klines,
    normalize_tushare_symbol,
)


class _NoWaitLimiter:
    min_interval = 0.0

    def wait(self):
        return 0.0


class _Response:
    def __init__(self, body):
        self.body = body
        self.closed = False

    def raise_for_status(self):
        return None

    def json(self):
        return self.body

    def close(self):
        self.closed = True


def _body(fields, items):
    return {"code": 0, "msg": "", "data": {"fields": fields, "items": items}}


def test_normalize_tushare_symbol_accepts_common_a_share_formats():
    assert normalize_tushare_symbol("600519") == "600519.SH"
    assert normalize_tushare_symbol("sz000001") == "000001.SZ"
    assert normalize_tushare_symbol("CNStock:300750.SZ") == "300750.SZ"
    assert normalize_tushare_symbol("430047") == "430047.BJ"
    assert normalize_tushare_symbol("600519.SS") == "600519.SH"
    assert normalize_tushare_symbol("AAPL") == ""


def test_tushare_daily_rows_are_forward_adjusted_and_normalized(monkeypatch):
    monkeypatch.setattr(
        "app.data_sources.tushare_cn.get_tushare_limiter",
        lambda: _NoWaitLimiter(),
    )
    calls = []

    def post(_url, *, json, timeout):
        calls.append((json, timeout))
        if json["api_name"] == "daily":
            return _Response(_body(
                ["ts_code", "trade_date", "open", "high", "low", "close", "vol"],
                [
                    ["600519.SH", "20260106", 20, 22, 19, 21, 12],
                    ["600519.SH", "20260105", 10, 12, 9, 11, 10],
                ],
            ))
        return _Response(_body(
            ["ts_code", "trade_date", "adj_factor"],
            [
                ["600519.SH", "20260106", 2.0],
                ["600519.SH", "20260105", 1.0],
            ],
        ))

    client = TushareClient(token="secret", post=post)
    rows = fetch_tushare_klines(
        "600519.SH",
        "1D",
        10,
        after_time=int(datetime(2026, 1, 5, tzinfo=timezone.utc).timestamp()),
        before_time=int(datetime(2026, 1, 7, tzinfo=timezone.utc).timestamp()),
        client=client,
        adjustment="qfq",
    )

    assert [row["close"] for row in rows] == [5.5, 21.0]
    assert [row["volume"] for row in rows] == [1000.0, 1200.0]
    assert rows[0]["time"] == int(datetime(2026, 1, 5, tzinfo=timezone.utc).timestamp())
    assert [call[0]["api_name"] for call in calls] == ["daily", "adj_factor"]
    assert all(call[0]["token"] == "secret" for call in calls)


def test_tushare_weekly_bars_are_built_from_adjusted_daily_rows(monkeypatch):
    monkeypatch.setattr(
        "app.data_sources.tushare_cn.get_tushare_limiter",
        lambda: _NoWaitLimiter(),
    )

    def post(_url, *, json, timeout):
        del timeout
        if json["api_name"] == "daily":
            return _Response(_body(
                ["trade_date", "open", "high", "low", "close", "vol"],
                [
                    ["20260109", 11, 13, 10, 12, 4],
                    ["20260108", 10, 12, 9, 11, 3],
                    ["20260116", 12, 15, 11, 14, 5],
                ],
            ))
        return _Response(_body(
            ["trade_date", "adj_factor"],
            [["20260108", 1], ["20260109", 1], ["20260116", 1]],
        ))

    rows = fetch_tushare_klines(
        "600519.SH",
        "1W",
        10,
        client=TushareClient(token="secret", post=post),
    )

    assert len(rows) == 2
    assert rows[0]["open"] == 10.0
    assert rows[0]["high"] == 13.0
    assert rows[0]["low"] == 9.0
    assert rows[0]["close"] == 12.0
    assert rows[0]["volume"] == 700.0


def test_cnstock_uses_tushare_before_existing_fallbacks(monkeypatch):
    expected = [{"time": 1, "open": 1, "high": 2, "low": 1, "close": 2, "volume": 3}]
    monkeypatch.setattr(
        "app.data_sources.cn_stock.fetch_tushare_klines",
        lambda *_args, **_kwargs: list(expected),
    )
    monkeypatch.setattr(
        "app.data_sources.cn_stock.fetch_twelvedata_klines",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("fallback called")),
    )

    assert CNStockDataSource().get_kline("600519.SH", "1D", 10) == expected


def test_tushare_client_without_token_is_disabled():
    called = []
    client = TushareClient(token="", post=lambda *_args, **_kwargs: called.append(True))
    assert client.query("daily", params={}, fields=("trade_date",)) == []
    assert called == []


def test_tushare_error_never_exposes_token(monkeypatch):
    monkeypatch.setattr(
        "app.data_sources.tushare_cn.get_tushare_limiter",
        lambda: _NoWaitLimiter(),
    )
    client = TushareClient(
        token="top-secret",
        post=lambda *_args, **_kwargs: _Response({
            "code": -2001,
            "msg": "invalid token top-secret",
            "data": None,
        }),
    )

    with pytest.raises(TushareAPIError) as caught:
        client.query("daily", params={}, fields=("trade_date",))

    assert "top-secret" not in str(caught.value)
