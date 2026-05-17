import pandas as pd

from app.services.backtest import BacktestService


def test_flat_strategy_entry_pct_limits_position_size():
    df = pd.DataFrame(
        [
            ("2026-05-17 19:00:00", 100.0, 101.0, 99.0, 100.0, 1000.0),
            ("2026-05-17 19:15:00", 100.0, 102.0, 99.0, 101.0, 1000.0),
            ("2026-05-17 19:30:00", 101.0, 103.0, 100.0, 102.0, 1000.0),
        ],
        columns=["time", "open", "high", "low", "close", "volume"],
    )
    df["time"] = pd.to_datetime(df["time"], utc=True)
    df = df.set_index("time")
    signals = {
        "open_long": pd.Series([True, False, False], index=df.index),
        "close_long": pd.Series([False, True, False], index=df.index),
        "open_short": pd.Series([False, False, False], index=df.index),
        "close_short": pd.Series([False, False, False], index=df.index),
    }

    _, trades, _ = BacktestService()._simulate_trading(
        df,
        signals,
        initial_capital=10000,
        commission=0,
        slippage=0,
        leverage=50,
        trade_direction="both",
        strategy_config={"entryPct": 0.01},
    )

    assert trades[0]["type"] == "open_long"
    assert trades[0]["amount"] == 50.0

