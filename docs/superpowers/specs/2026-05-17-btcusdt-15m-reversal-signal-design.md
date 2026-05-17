# BTCUSDT 15m Reversal Signal Strategy Design

## Goal

Build a first-version QuantDinger strategy for OKX BTCUSDT perpetual/futures trading research. The strategy runs in signal/paper mode only. It must not place live orders in this version.

The strategy looks for reversal opportunities on 15-minute BTCUSDT candles:

- Long after oversold conditions, a long lower wick, and volume expansion.
- Short after overbought conditions, a long upper wick, and volume expansion.

## Scope

In scope:

- Add one QuantDinger-compatible Python strategy example.
- Emit `buy` and `sell` boolean signals.
- Expose tunable parameters with `# @param`.
- Declare default risk settings with `# @strategy`.
- Validate the code with existing indicator quality/runtime checks.
- Keep the intended execution path as `execution_mode=signal` / paper.

Out of scope:

- Live OKX order routing.
- Credential setup.
- Cloud deployment.
- TradingView webhook integration.
- Automatic optimization or parameter search.

## Strategy Logic

The first version uses a conservative reversal model.

Long setup:

- RSI is below the oversold threshold.
- The candle has a long lower wick relative to its full high-low range.
- Current volume is above recent average volume by a configurable multiplier.
- The candle closes in the upper portion of its range, showing rejection of lower prices.
- The EMA trend filter is not strongly bearish, unless oversold reversal mode allows the setup.

Short setup:

- RSI is above the overbought threshold.
- The candle has a long upper wick relative to its full high-low range.
- Current volume is above recent average volume by a configurable multiplier.
- The candle closes in the lower portion of its range, showing rejection of higher prices.
- The EMA trend filter is not strongly bullish, unless overbought reversal mode allows the setup.

Signal de-duplication:

- `buy` only fires on the first bar where the long setup becomes true.
- `sell` only fires on the first bar where the short setup becomes true.

## Default Parameters

Initial tunable defaults:

- `rsi_period`: 14
- `rsi_oversold`: 30
- `rsi_overbought`: 70
- `volume_period`: 20
- `volume_multiplier`: 1.5
- `wick_ratio_min`: 0.45
- `close_reclaim_ratio`: 0.55
- `ema_fast_period`: 20
- `ema_slow_period`: 60
- `trend_tolerance_pct`: 0.01

These defaults are deliberately conservative enough for a first paper run. They are expected to change after backtests and sample review.

## Risk Defaults

The strategy declares platform defaults via `# @strategy`:

- `entryPct`: 0.2
- `stopLossPct`: 0.02
- `takeProfitPct`: 0.05
- `trailingEnabled`: true
- `trailingStopPct`: 0.015
- `trailingActivationPct`: 0.03
- `tradeDirection`: both

Leverage is not declared in `# @strategy`; QuantDinger handles leverage separately in the backtest/strategy UI.

## Data And Execution

Target research setup:

- Market: Crypto
- Exchange: OKX
- Symbol: BTCUSDT
- Timeframe: 15m
- Execution mode: signal/paper only

The strategy file itself remains exchange-agnostic. OKX, BTCUSDT, timeframe, leverage, and execution mode are selected in QuantDinger UI or API when running backtests or paper strategies.

## Safety Rules

- Do not enable live execution in this version.
- Do not include API keys, account IDs, or credentials in the strategy file.
- Do not depend on TradingView alerts.
- Do not assume backtest fills equal live fills.
- Use paper/signal results and manual sample review before considering OKX live mode.

## Validation

Implementation should be checked with:

- Existing indicator code quality analysis.
- A small synthetic OHLCV runtime check to confirm `buy` and `sell` are generated without errors.
- QuantDinger backtest or UI paper run against BTCUSDT 15m data.

Success criteria:

- The strategy code parses cleanly.
- `buy` and `sell` columns are boolean series.
- Long signals require oversold + lower wick + volume expansion.
- Short signals require overbought + upper wick + volume expansion.
- No live order path is touched.
