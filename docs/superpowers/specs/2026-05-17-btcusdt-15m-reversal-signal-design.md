# BTCUSDT 15m Reversal Signal Strategy Design

## Goal

Build a first-version QuantDinger strategy for OKX BTCUSDT perpetual/futures trading research. The strategy runs in signal/paper mode only. It must not place live orders in this version.

The strategy looks for reversal opportunities on 15-minute BTCUSDT candles:

- Long after oversold conditions, a long lower wick, and volume expansion.
- Short after overbought conditions, a long upper wick, and volume expansion.

The intended research profile is high-leverage, small-margin contract trading:

- Example account size: 1000 USDT.
- Example margin per trade: 100 USDT.
- Example leverage: 50x, configured in QuantDinger UI/backtest settings, not in `# @strategy`.
- Example notional exposure: 5000 USDT per 100 USDT margin.

With this profile, BTCUSDT moving 1% in favor of the position produces about 50 USDT gross profit before fees and slippage. BTCUSDT moving 3% in favor produces about 150 USDT gross profit before fees and slippage. Stops must therefore be much tighter than low-leverage spot-style settings.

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
- `first_take_profit_pct`: 0.01
- `first_take_profit_size_pct`: 0.5
- `second_take_profit_pct`: 0.02
- `hard_stop_pct`: 0.005
- `trailing_activation_pct`: 0.008
- `trailing_stop_pct`: 0.004
- `max_hold_bars`: 12
- `liquidity_lookback`: 96

These defaults are deliberately conservative enough for a first paper run. They are expected to change after backtests and sample review.

## Risk Defaults

The strategy declares platform defaults via `# @strategy`:

- `entryPct`: 0.1
- `stopLossPct`: 0.005
- `takeProfitPct`: 0.02
- `trailingEnabled`: true
- `trailingStopPct`: 0.004
- `trailingActivationPct`: 0.008
- `tradeDirection`: both

Leverage is not declared in `# @strategy`; QuantDinger handles leverage separately in the backtest/strategy UI.

The platform-level `# @strategy` values represent protective defaults. The strategy design also tracks staged exits conceptually:

- Take 50% profit when price moves 1% in favor.
- Exit the remaining 50% when price moves 2% in favor.
- If price moves sharply into a prior liquidity/supply/demand zone, exit the remaining position instead of waiting for a larger target.
- If price moves 0.5% against the position, stop out.

If QuantDinger's current strategy runtime cannot execute partial exits directly from indicator code, the first implementation should still expose these staged-exit parameters and document that actual partial close behavior must be handled by the paper/live execution layer before live use.

## Exit Rules

Long exit rules:

- Hard stop: close the long if BTCUSDT trades about 0.5% below entry.
- First take profit: close 50% of the long at about +1%.
- Second take profit: close the remaining 50% at about +2%.
- Trailing protection: after +0.8% unrealized profit, trail by about 0.4%.
- Time failure: if the move does not develop within 12 candles, close the position.
- Exhaustion exit: if price rallies into a recent high-volume resistance area or prior swing/liquidity zone, close the remaining long.
- Failure exit: if price loses EMA20 and RSI falls back below the midline after entry, close the long.

Short exit rules:

- Hard stop: close the short if BTCUSDT trades about 0.5% above entry.
- First take profit: close 50% of the short at about +1% favorable move.
- Second take profit: close the remaining 50% at about +2% favorable move.
- Trailing protection: after +0.8% unrealized profit, trail by about 0.4%.
- Time failure: if the move does not develop within 12 candles, close the position.
- Exhaustion exit: if price sells off into a recent high-volume support area or prior swing/liquidity zone, close the remaining short.
- Failure exit: if price reclaims EMA20 and RSI rises back above the midline after entry, close the short.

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
