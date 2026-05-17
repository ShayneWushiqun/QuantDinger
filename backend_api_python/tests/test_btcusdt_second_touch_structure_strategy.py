"""Runtime checks for the BTCUSDT second-touch structure strategy example."""

from pathlib import Path

import pandas as pd

from app.services.backtest import BacktestService
from app.services.indicator_code_quality import analyze_indicator_code_quality


ROOT = Path(__file__).resolve().parents[2]
STRATEGY_PATH = ROOT / "docs" / "examples" / "btcusdt_second_touch_structure_signal.py"


def _load_strategy_code() -> str:
    return STRATEGY_PATH.read_text(encoding="utf-8")


def _run_strategy(df: pd.DataFrame, indicator_params=None):
    params = {
        "night_start_hour": 19,
        "night_end_hour": 3,
        "min_retest_volume_multiplier": 0.0,
        "min_prior_move_pct": 0.01,
        "target_margin_return_pct": 1.0,
        "leverage_for_target": 50,
        "max_hold_bars": 20,
        "max_entry_distance_pct": 0.04,
        "max_structural_risk_pct": 0.04,
    }
    if indicator_params:
        params.update(indicator_params)
    service = BacktestService()
    return service._execute_indicator(
        _load_strategy_code(),
        df,
        {"indicator_params": params},
    )


def _df(rows):
    return pd.DataFrame(
        rows,
        columns=["time", "open", "high", "low", "close", "volume"],
    )


def test_double_bottom_enters_on_second_touch_before_neckline_breakout():
    df = _df([
        ("2026-05-17 19:00:00+08:00", 102, 103, 101, 102, 100),
        ("2026-05-17 19:15:00+08:00", 102, 102, 98, 99, 110),
        ("2026-05-17 19:30:00+08:00", 99, 100, 94, 95, 120),
        ("2026-05-17 19:45:00+08:00", 95, 96, 89, 90, 130),
        ("2026-05-17 20:00:00+08:00", 90, 94, 88, 92, 120),
        ("2026-05-17 20:15:00+08:00", 92, 96, 91, 95, 100),
        ("2026-05-17 20:30:00+08:00", 95, 98, 94, 97, 100),
        ("2026-05-17 20:45:00+08:00", 97, 97, 92, 93, 100),
        ("2026-05-17 21:00:00+08:00", 93, 94, 88.4, 90.5, 140),
        ("2026-05-17 21:15:00+08:00", 90.5, 92, 90.2, 91.1, 150),
        ("2026-05-17 21:30:00+08:00", 91.1, 94, 91.0, 93.0, 150),
    ])

    signals = _run_strategy(df)

    assert bool(signals["open_long"].iloc[9]) is True
    assert int(signals["open_long"].sum()) == 1
    assert int(signals["open_short"].sum()) == 0
    assert df["close"].iloc[9] < 98


def test_double_bottom_closes_when_first_low_buffer_breaks():
    df = _df([
        ("2026-05-17 19:00:00+08:00", 102, 103, 101, 102, 100),
        ("2026-05-17 19:15:00+08:00", 102, 102, 98, 99, 110),
        ("2026-05-17 19:30:00+08:00", 99, 100, 94, 95, 120),
        ("2026-05-17 19:45:00+08:00", 95, 96, 89, 90, 130),
        ("2026-05-17 20:00:00+08:00", 90, 94, 88, 92, 120),
        ("2026-05-17 20:15:00+08:00", 92, 96, 91, 95, 100),
        ("2026-05-17 20:30:00+08:00", 95, 98, 94, 97, 100),
        ("2026-05-17 20:45:00+08:00", 97, 97, 92, 93, 100),
        ("2026-05-17 21:00:00+08:00", 93, 94, 88.4, 90.5, 140),
        ("2026-05-17 21:15:00+08:00", 90.5, 92, 90.2, 91.1, 150),
        ("2026-05-17 21:30:00+08:00", 91.1, 91.5, 87.8, 88.0, 160),
    ])

    signals = _run_strategy(df, {"stop_buffer_pct": 0.001})

    assert bool(signals["open_long"].iloc[9]) is True
    assert bool(signals["close_long"].iloc[10]) is True


def test_double_bottom_skips_entry_when_structure_stop_is_too_far():
    df = _df([
        ("2026-05-17 19:00:00+08:00", 102, 103, 101, 102, 100),
        ("2026-05-17 19:15:00+08:00", 102, 102, 98, 99, 110),
        ("2026-05-17 19:30:00+08:00", 99, 100, 94, 95, 120),
        ("2026-05-17 19:45:00+08:00", 95, 96, 89, 90, 130),
        ("2026-05-17 20:00:00+08:00", 90, 94, 88, 92, 120),
        ("2026-05-17 20:15:00+08:00", 92, 96, 91, 95, 100),
        ("2026-05-17 20:30:00+08:00", 95, 98, 94, 97, 100),
        ("2026-05-17 20:45:00+08:00", 97, 97, 92, 93, 100),
        ("2026-05-17 21:00:00+08:00", 93, 94, 88.4, 90.5, 140),
        ("2026-05-17 21:15:00+08:00", 90.5, 92, 90.2, 91.1, 150),
    ])

    signals = _run_strategy(df, {"max_structural_risk_pct": 0.005})

    assert int(signals["open_long"].sum()) == 0


def test_double_bottom_does_not_pair_with_stale_previous_low():
    df = _df([
        ("2026-05-17 19:00:00+08:00", 104, 105, 103, 104, 100),
        ("2026-05-17 19:15:00+08:00", 104, 104, 98, 99, 110),
        ("2026-05-17 19:30:00+08:00", 99, 100, 92, 93, 120),
        ("2026-05-17 19:45:00+08:00", 93, 96, 90, 94, 130),
        ("2026-05-17 20:00:00+08:00", 94, 98, 93, 97, 120),
        ("2026-05-17 20:15:00+08:00", 97, 101, 96, 100, 110),
        ("2026-05-17 20:30:00+08:00", 100, 103, 99, 102, 110),
        ("2026-05-17 20:45:00+08:00", 102, 104, 101, 103, 110),
        ("2026-05-17 21:00:00+08:00", 103, 103, 98, 99, 110),
        ("2026-05-17 21:15:00+08:00", 99, 100, 95, 96, 110),
        ("2026-05-17 21:30:00+08:00", 96, 97, 90.3, 91.0, 140),
        ("2026-05-17 21:45:00+08:00", 91.0, 92.8, 90.6, 91.4, 150),
    ])

    signals = _run_strategy(df, {"max_leg_bars": 4})

    assert int(signals["open_long"].sum()) == 0


def test_double_bottom_closes_at_margin_return_target():
    df = _df([
        ("2026-05-17 19:00:00+08:00", 102, 103, 101, 102, 100),
        ("2026-05-17 19:15:00+08:00", 102, 102, 98, 99, 110),
        ("2026-05-17 19:30:00+08:00", 99, 100, 94, 95, 120),
        ("2026-05-17 19:45:00+08:00", 95, 96, 89, 90, 130),
        ("2026-05-17 20:00:00+08:00", 90, 94, 88, 92, 120),
        ("2026-05-17 20:15:00+08:00", 92, 96, 91, 95, 100),
        ("2026-05-17 20:30:00+08:00", 95, 98, 94, 97, 100),
        ("2026-05-17 20:45:00+08:00", 97, 97, 92, 93, 100),
        ("2026-05-17 21:00:00+08:00", 93, 94, 88.4, 90.5, 140),
        ("2026-05-17 21:15:00+08:00", 90.5, 92, 90.2, 91.1, 150),
        ("2026-05-17 21:30:00+08:00", 91.1, 93.2, 91.0, 92.5, 150),
    ])

    signals = _run_strategy(df)

    assert bool(signals["open_long"].iloc[9]) is True
    assert bool(signals["close_long"].iloc[10]) is True


def test_double_bottom_closes_on_upper_wick_rejection_after_bounce():
    df = _df([
        ("2026-05-17 19:00:00+08:00", 102, 103, 101, 102, 100),
        ("2026-05-17 19:15:00+08:00", 102, 102, 98, 99, 110),
        ("2026-05-17 19:30:00+08:00", 99, 100, 94, 95, 120),
        ("2026-05-17 19:45:00+08:00", 95, 96, 89, 90, 130),
        ("2026-05-17 20:00:00+08:00", 90, 94, 88, 92, 120),
        ("2026-05-17 20:15:00+08:00", 92, 96, 91, 95, 100),
        ("2026-05-17 20:30:00+08:00", 95, 98, 94, 97, 100),
        ("2026-05-17 20:45:00+08:00", 97, 97, 92, 93, 100),
        ("2026-05-17 21:00:00+08:00", 93, 94, 88.4, 90.5, 140),
        ("2026-05-17 21:15:00+08:00", 90.5, 92, 90.2, 91.1, 150),
        ("2026-05-17 21:30:00+08:00", 91.1, 92.5, 91.0, 91.5, 150),
    ])

    signals = _run_strategy(df)

    assert bool(signals["open_long"].iloc[9]) is True
    assert bool(signals["close_long"].iloc[10]) is True


def test_double_top_enters_on_second_touch_before_neckline_breakdown():
    df = _df([
        ("2026-05-17 19:00:00+08:00", 90, 91, 89, 90, 100),
        ("2026-05-17 19:15:00+08:00", 90, 95, 90, 94, 110),
        ("2026-05-17 19:30:00+08:00", 94, 100, 93, 99, 120),
        ("2026-05-17 19:45:00+08:00", 99, 106, 98, 105, 130),
        ("2026-05-17 20:00:00+08:00", 105, 112, 104, 111, 140),
        ("2026-05-17 20:15:00+08:00", 111, 111, 106, 107, 120),
        ("2026-05-17 20:30:00+08:00", 107, 108, 103, 104, 100),
        ("2026-05-17 20:45:00+08:00", 104, 109, 103, 108, 110),
        ("2026-05-17 21:00:00+08:00", 108, 111.5, 107, 110.4, 140),
        ("2026-05-17 21:15:00+08:00", 110.4, 110.6, 108.5, 109.2, 150),
        ("2026-05-17 21:30:00+08:00", 109.2, 109.3, 106, 107.2, 150),
    ])

    signals = _run_strategy(df)

    assert bool(signals["open_short"].iloc[9]) is True
    assert int(signals["open_short"].sum()) == 1
    assert int(signals["open_long"].sum()) == 0
    assert df["close"].iloc[9] > 104


def test_double_top_skips_entry_when_structure_stop_is_too_far():
    df = _df([
        ("2026-05-17 19:00:00+08:00", 90, 91, 89, 90, 100),
        ("2026-05-17 19:15:00+08:00", 90, 95, 90, 94, 110),
        ("2026-05-17 19:30:00+08:00", 94, 100, 93, 99, 120),
        ("2026-05-17 19:45:00+08:00", 99, 106, 98, 105, 130),
        ("2026-05-17 20:00:00+08:00", 105, 112, 104, 111, 140),
        ("2026-05-17 20:15:00+08:00", 111, 111, 106, 107, 120),
        ("2026-05-17 20:30:00+08:00", 107, 108, 103, 104, 100),
        ("2026-05-17 20:45:00+08:00", 104, 109, 103, 108, 110),
        ("2026-05-17 21:00:00+08:00", 108, 111.5, 107, 110.4, 140),
        ("2026-05-17 21:15:00+08:00", 110.4, 110.6, 108.5, 109.2, 150),
    ])

    signals = _run_strategy(df, {"max_structural_risk_pct": 0.005})

    assert int(signals["open_short"].sum()) == 0


def test_second_touch_strategy_quality_hints_are_clean():
    hints = analyze_indicator_code_quality(_load_strategy_code())
    codes = {hint["code"] for hint in hints}

    assert "DECLARED_PARAMS_NOT_READ_VIA_PARAMS_GET" not in codes
    assert "UNKNOWN_STRATEGY_KEY" not in codes
    assert "MISSING_OUTPUT" not in codes
