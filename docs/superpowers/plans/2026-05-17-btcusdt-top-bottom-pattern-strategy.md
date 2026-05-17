# BTCUSDT Top/Bottom Pattern Strategy Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the first QuantDinger signal/paper strategy for BTCUSDT 15m double-bottom and double-top neckline breakout plus retest confirmation.

**Architecture:** Add one self-contained indicator strategy example under `docs/examples/`. Add focused tests that execute the strategy through the existing `BacktestService._execute_indicator` path with synthetic OHLCV data. Keep executable pattern detection limited to double bottom/double top; triple top/bottom and head-and-shoulders remain documented extension patterns.

**Tech Stack:** Python, pandas, pytest, QuantDinger indicator scripts with `# @param` and `# @strategy` annotations.

---

### Task 1: Failing Runtime Tests

**Files:**
- Create: `backend_api_python/tests/test_btcusdt_top_bottom_pattern_strategy.py`
- Later create: `docs/examples/btcusdt_top_bottom_pattern_signal.py`

- [ ] **Step 1: Write failing tests**

```python
"""Runtime checks for the BTCUSDT top/bottom pattern strategy example."""

from pathlib import Path

import pandas as pd

from app.services.backtest import BacktestService
from app.services.indicator_code_quality import analyze_indicator_code_quality


ROOT = Path(__file__).resolve().parents[2]
STRATEGY_PATH = ROOT / "docs" / "examples" / "btcusdt_top_bottom_pattern_signal.py"


def _load_strategy_code() -> str:
    return STRATEGY_PATH.read_text(encoding="utf-8")


def _run_strategy(df: pd.DataFrame):
    code = _load_strategy_code()
    service = BacktestService()
    return service._execute_indicator(
        code,
        df,
        {
            "indicator_params": {
                "use_momentum_filter": False,
                "volume_multiplier": 1.0,
                "night_start_hour": 19,
                "night_end_hour": 3,
            }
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
        ("2026-05-17 21:00:00+08:00", 94, 96, 89.2, 91, 130),
        ("2026-05-17 21:15:00+08:00", 91, 95, 90, 94, 120),
        ("2026-05-17 21:30:00+08:00", 94, 101, 93, 100.5, 180),
        ("2026-05-17 21:45:00+08:00", 100.5, 104, 100, 103, 220),
    ])

    signals = _run_strategy(df)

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
        ("2026-05-17 20:45:00+08:00", 106, 112.2, 105, 111, 130),
        ("2026-05-17 21:00:00+08:00", 111, 112, 106, 108, 120),
        ("2026-05-17 21:15:00+08:00", 108, 109, 101, 102, 130),
        ("2026-05-17 21:30:00+08:00", 102, 103, 99, 100.5, 200),
        ("2026-05-17 21:45:00+08:00", 100.5, 101, 96, 97, 220),
    ])

    signals = _run_strategy(df)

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
        ("2026-05-17 12:00:00+08:00", 94, 96, 89.2, 91, 130),
        ("2026-05-17 12:15:00+08:00", 91, 95, 90, 94, 120),
        ("2026-05-17 12:30:00+08:00", 94, 101, 93, 100.5, 180),
        ("2026-05-17 12:45:00+08:00", 100.5, 104, 100, 103, 220),
    ])

    signals = _run_strategy(df)

    assert int(signals["buy"].sum()) == 0
    assert int(signals["sell"].sum()) == 0


def test_pattern_strategy_quality_hints_are_clean():
    hints = analyze_indicator_code_quality(_load_strategy_code())
    codes = {hint["code"] for hint in hints}

    assert "DECLARED_PARAMS_NOT_READ_VIA_PARAMS_GET" not in codes
    assert "UNKNOWN_STRATEGY_KEY" not in codes
    assert "MISSING_OUTPUT" not in codes
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend_api_python && ../.venv/bin/python -m pytest tests/test_btcusdt_top_bottom_pattern_strategy.py -q`

Expected: FAIL because `docs/examples/btcusdt_top_bottom_pattern_signal.py` does not exist.

### Task 2: Strategy Example Implementation

**Files:**
- Create: `docs/examples/btcusdt_top_bottom_pattern_signal.py`
- Test: `backend_api_python/tests/test_btcusdt_top_bottom_pattern_strategy.py`

- [ ] **Step 1: Implement the strategy**

Create an indicator script that:

- Declares the name/description.
- Declares all tunable parameters with `# @param`.
- Declares signal/paper risk defaults with `# @strategy`.
- Detects confirmed swing pivots without future leakage by only using pivots whose right-side confirmation bars already closed.
- Emits `df["buy"]` for double-bottom neckline breakout followed by a successful retest/reclaim.
- Emits `df["sell"]` for double-top neckline breakdown followed by a failed retest/rejection.
- Applies Asia/Shanghai `19:00-03:00` signal filter.
- Draws neckline/target/stop reference plots and signal markers.

- [ ] **Step 2: Run tests to verify green**

Run: `cd backend_api_python && ../.venv/bin/python -m pytest tests/test_btcusdt_top_bottom_pattern_strategy.py -q`

Expected: all tests PASS.

### Task 3: Existing Quality Tests

**Files:**
- Existing: `backend_api_python/tests/test_indicator_code_quality.py`
- Existing: `docs/examples/btcusdt_top_bottom_pattern_signal.py`

- [ ] **Step 1: Run focused quality tests**

Run: `cd backend_api_python && ../.venv/bin/python -m pytest tests/test_indicator_code_quality.py tests/test_btcusdt_top_bottom_pattern_strategy.py -q`

Expected: all tests PASS.

- [ ] **Step 2: Review git diff**

Run: `git diff -- docs/examples/btcusdt_top_bottom_pattern_signal.py backend_api_python/tests/test_btcusdt_top_bottom_pattern_strategy.py`

Expected: only the new strategy file and new tests are changed.
