from datetime import datetime
import importlib.util
from pathlib import Path

import pandas as pd

from app.services.strategy_v2 import StrategyV2BacktestService


SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "run_cnstock_paper_analysis.py"
SPEC = importlib.util.spec_from_file_location("run_cnstock_paper_analysis", SCRIPT_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


def _rising_frame(*_args, **_kwargs):
    index = pd.bdate_range("2025-01-01", periods=180)
    close = pd.Series([100.0 + index * 0.2 for index in range(len(index))], index=index)
    return pd.DataFrame({
        "open": close - 0.1,
        "high": close + 0.5,
        "low": close - 0.5,
        "close": close,
        "volume": 1_000_000.0,
    }, index=index)


def test_generated_cnstock_paper_strategy_runs_without_persistence():
    service = StrategyV2BacktestService(frame_fetcher=_rising_frame)
    summary, result = MODULE.run_analysis(
        symbol="600519",
        start_date=datetime(2025, 1, 1),
        end_date=datetime(2025, 9, 30, 23, 59, 59),
        initial_capital=100_000,
        fast_period=20,
        slow_period=60,
        target_pct=0.95,
        commission=0.0005,
        slippage=0.001,
        service=service,
    )

    assert summary["mode"] == "paper-analysis"
    assert summary["liveTrading"] is False
    assert summary["symbol"] == "600519.SH"
    assert summary["simulatedState"] == "long"
    assert result["manifest"]["markets"] == ["CNStock"]
    assert result["executionAssumptions"]["commission"] == 0.0005
    assert result["audit"]["passed"] is True


def test_cnstock_paper_analysis_rejects_inverted_periods():
    try:
        MODULE.run_analysis(
            symbol="600519.SH",
            start_date=datetime(2025, 1, 1),
            end_date=datetime(2025, 6, 1),
            initial_capital=100_000,
            fast_period=60,
            slow_period=20,
            target_pct=0.95,
            commission=0.0005,
            slippage=0.001,
        )
    except ValueError as exc:
        assert "fast_period" in str(exc)
    else:
        raise AssertionError("expected invalid periods to be rejected")
