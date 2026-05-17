"""Runtime checks for the BTCUSDT top/bottom pattern strategy example."""

from pathlib import Path

import pandas as pd

from app.services.backtest import BacktestService
from app.services.indicator_code_quality import analyze_indicator_code_quality


ROOT = Path(__file__).resolve().parents[2]
STRATEGY_PATH = ROOT / "docs" / "examples" / "btcusdt_top_bottom_pattern_signal.py"


def _load_strategy_code() -> str:
    return STRATEGY_PATH.read_text(encoding="utf-8")


def _run_strategy(df: pd.DataFrame, indicator_params=None):
    code = _load_strategy_code()
    params = {
        "use_momentum_filter": False,
        "volume_multiplier": 1.0,
        "night_start_hour": 19,
        "night_end_hour": 3,
    }
    if indicator_params:
        params.update(indicator_params)
    service = BacktestService()
    return service._execute_indicator(
        code,
        df,
        {
            "indicator_params": params
        },
    )


def _df(rows):
    return pd.DataFrame(
        rows,
        columns=["time", "open", "high", "low", "close", "volume"],
    )


def test_double_bottom_neckline_breakout_generates_buy_signal():
    df = _df([
        ("2026-05-17 19:00:00+08:00", 100, 101, 99, 100, 100),
        ("2026-05-17 19:15:00+08:00", 100, 100, 94, 95, 110),
        ("2026-05-17 19:30:00+08:00", 95, 96, 89, 90, 130),
        ("2026-05-17 19:45:00+08:00", 90, 94, 88, 92, 140),
        ("2026-05-17 20:00:00+08:00", 92, 98, 91, 97, 120),
        ("2026-05-17 20:15:00+08:00", 97, 102, 96, 101, 130),
        ("2026-05-17 20:30:00+08:00", 101, 103, 97, 99, 110),
        ("2026-05-17 20:45:00+08:00", 99, 100, 92, 94, 120),
        ("2026-05-17 21:00:00+08:00", 94, 96, 88.3, 91, 130),
        ("2026-05-17 21:15:00+08:00", 91, 95, 90, 94, 120),
        ("2026-05-17 21:30:00+08:00", 94, 101, 93, 100.5, 180),
        ("2026-05-17 21:45:00+08:00", 100.5, 104, 100, 103, 220),
    ])

    signals = _run_strategy(df, {"require_neckline_retest": False})

    assert bool(signals["buy"].iloc[-1]) is True
    assert int(signals["buy"].sum()) == 1
    assert int(signals["sell"].sum()) == 0


def test_double_top_neckline_breakdown_generates_sell_signal():
    df = _df([
        ("2026-05-17 19:00:00+08:00", 100, 101, 99, 100, 100),
        ("2026-05-17 19:15:00+08:00", 100, 106, 99, 105, 120),
        ("2026-05-17 19:30:00+08:00", 105, 112, 104, 111, 140),
        ("2026-05-17 19:45:00+08:00", 111, 113, 107, 109, 130),
        ("2026-05-17 20:00:00+08:00", 109, 110, 101, 102, 120),
        ("2026-05-17 20:15:00+08:00", 102, 104, 99, 101, 130),
        ("2026-05-17 20:30:00+08:00", 101, 107, 100, 106, 110),
        ("2026-05-17 20:45:00+08:00", 106, 112.5, 105, 111, 130),
        ("2026-05-17 21:00:00+08:00", 111, 112, 106, 108, 120),
        ("2026-05-17 21:15:00+08:00", 108, 109, 101, 102, 130),
        ("2026-05-17 21:30:00+08:00", 102, 103, 99, 101.2, 200),
        ("2026-05-17 21:45:00+08:00", 100.5, 101, 96, 97, 220),
    ])

    signals = _run_strategy(df, {"require_neckline_retest": False})

    assert bool(signals["sell"].iloc[-1]) is True
    assert int(signals["sell"].sum()) == 1
    assert int(signals["buy"].sum()) == 0


def test_pattern_strategy_only_signals_inside_shanghai_night_window():
    df = _df([
        ("2026-05-17 10:00:00+08:00", 100, 101, 99, 100, 100),
        ("2026-05-17 10:15:00+08:00", 100, 100, 94, 95, 110),
        ("2026-05-17 10:30:00+08:00", 95, 96, 89, 90, 130),
        ("2026-05-17 10:45:00+08:00", 90, 94, 88, 92, 140),
        ("2026-05-17 11:00:00+08:00", 92, 98, 91, 97, 120),
        ("2026-05-17 11:15:00+08:00", 97, 102, 96, 101, 130),
        ("2026-05-17 11:30:00+08:00", 101, 103, 97, 99, 110),
        ("2026-05-17 11:45:00+08:00", 99, 100, 92, 94, 120),
        ("2026-05-17 12:00:00+08:00", 94, 96, 88.3, 91, 130),
        ("2026-05-17 12:15:00+08:00", 91, 95, 90, 94, 120),
        ("2026-05-17 12:30:00+08:00", 94, 101, 93, 100.5, 180),
        ("2026-05-17 12:45:00+08:00", 100.5, 104, 100, 103, 220),
    ])

    signals = _run_strategy(df)

    assert int(signals["buy"].sum()) == 0
    assert int(signals["sell"].sum()) == 0


def test_double_bottom_requires_neckline_retest_before_buy_signal():
    df = _df([
        ("2026-05-17 19:00:00+08:00", 100, 101, 99, 100, 100),
        ("2026-05-17 19:15:00+08:00", 100, 100, 94, 95, 110),
        ("2026-05-17 19:30:00+08:00", 95, 96, 89, 90, 130),
        ("2026-05-17 19:45:00+08:00", 90, 94, 88, 92, 140),
        ("2026-05-17 20:00:00+08:00", 92, 98, 91, 97, 120),
        ("2026-05-17 20:15:00+08:00", 97, 102, 96, 101, 130),
        ("2026-05-17 20:30:00+08:00", 101, 103, 97, 99, 110),
        ("2026-05-17 20:45:00+08:00", 99, 100, 92, 94, 120),
        ("2026-05-17 21:00:00+08:00", 94, 96, 88.3, 91, 130),
        ("2026-05-17 21:15:00+08:00", 91, 95, 90, 94, 120),
        ("2026-05-17 21:30:00+08:00", 94, 101, 93, 100.5, 180),
        ("2026-05-17 21:45:00+08:00", 100.5, 104, 100, 103, 220),
        ("2026-05-17 22:00:00+08:00", 103, 103.5, 100.8, 101.4, 180),
        ("2026-05-17 22:15:00+08:00", 101.4, 104.5, 101.2, 103.6, 230),
    ])

    signals = _run_strategy(df, {"require_neckline_retest": True, "retest_max_bars": 4})

    assert bool(signals["buy"].iloc[11]) is False
    assert bool(signals["buy"].iloc[12]) is True
    assert int(signals["buy"].sum()) == 1
    assert int(signals["sell"].sum()) == 0


def test_double_bottom_retest_expires_without_confirmation():
    df = _df([
        ("2026-05-17 19:00:00+08:00", 100, 101, 99, 100, 100),
        ("2026-05-17 19:15:00+08:00", 100, 100, 94, 95, 110),
        ("2026-05-17 19:30:00+08:00", 95, 96, 89, 90, 130),
        ("2026-05-17 19:45:00+08:00", 90, 94, 88, 92, 140),
        ("2026-05-17 20:00:00+08:00", 92, 98, 91, 97, 120),
        ("2026-05-17 20:15:00+08:00", 97, 102, 96, 101, 130),
        ("2026-05-17 20:30:00+08:00", 101, 103, 97, 99, 110),
        ("2026-05-17 20:45:00+08:00", 99, 100, 92, 94, 120),
        ("2026-05-17 21:00:00+08:00", 94, 96, 88.3, 91, 130),
        ("2026-05-17 21:15:00+08:00", 91, 95, 90, 94, 120),
        ("2026-05-17 21:30:00+08:00", 94, 101, 93, 100.5, 180),
        ("2026-05-17 21:45:00+08:00", 100.5, 104, 100, 103, 220),
        ("2026-05-17 22:00:00+08:00", 103, 104, 102, 103.5, 180),
        ("2026-05-17 22:15:00+08:00", 103.5, 104, 102.5, 103, 180),
        ("2026-05-17 22:30:00+08:00", 103, 104, 102.4, 103.2, 180),
        ("2026-05-17 22:45:00+08:00", 103.2, 104, 102.3, 103.4, 180),
        ("2026-05-17 23:00:00+08:00", 103.4, 105, 101.0, 104.2, 230),
    ])

    signals = _run_strategy(df, {"require_neckline_retest": True, "retest_max_bars": 3})

    assert int(signals["buy"].sum()) == 0
    assert int(signals["sell"].sum()) == 0


def test_double_top_requires_neckline_retest_before_sell_signal():
    df = _df([
        ("2026-05-17 19:00:00+08:00", 100, 101, 99, 100, 100),
        ("2026-05-17 19:15:00+08:00", 100, 106, 99, 105, 120),
        ("2026-05-17 19:30:00+08:00", 105, 112, 104, 111, 140),
        ("2026-05-17 19:45:00+08:00", 111, 113, 107, 109, 130),
        ("2026-05-17 20:00:00+08:00", 109, 110, 101, 102, 120),
        ("2026-05-17 20:15:00+08:00", 102, 104, 99, 101, 130),
        ("2026-05-17 20:30:00+08:00", 101, 107, 100, 106, 110),
        ("2026-05-17 20:45:00+08:00", 106, 112.5, 105, 111, 130),
        ("2026-05-17 21:00:00+08:00", 111, 112, 106, 108, 120),
        ("2026-05-17 21:15:00+08:00", 108, 109, 101, 102, 130),
        ("2026-05-17 21:30:00+08:00", 102, 103, 99, 101.2, 200),
        ("2026-05-17 21:45:00+08:00", 100.5, 101, 96, 97, 220),
        ("2026-05-17 22:00:00+08:00", 97, 101.1, 96.8, 100.4, 180),
        ("2026-05-17 22:15:00+08:00", 100.4, 100.8, 95, 97.5, 230),
    ])

    signals = _run_strategy(df, {"require_neckline_retest": True, "retest_max_bars": 4})

    assert bool(signals["sell"].iloc[11]) is False
    assert bool(signals["sell"].iloc[12]) is True
    assert int(signals["sell"].sum()) == 1
    assert int(signals["buy"].sum()) == 0


def test_pattern_strategy_quality_hints_are_clean():
    hints = analyze_indicator_code_quality(_load_strategy_code())
    codes = {hint["code"] for hint in hints}

    assert "DECLARED_PARAMS_NOT_READ_VIA_PARAMS_GET" not in codes
    assert "UNKNOWN_STRATEGY_KEY" not in codes
    assert "MISSING_OUTPUT" not in codes
