# BTCUSDT 15m W-Bottom / M-Top Signal Strategy Design

## Goal

Build a first-version QuantDinger strategy for OKX BTCUSDT perpetual/futures trading research. The strategy runs in signal/paper mode only. It must not place live orders in this version.

The strategy looks for higher-quality structural reversal opportunities on 15-minute BTCUSDT candles:

- Long after a confirmed W-bottom structure.
- Short after a confirmed M-top structure.

This replaces the earlier single-candle lower-wick/upper-wick reversal idea. Long wicks with high volume can still appear inside strong continuation trends, so they should be treated only as supporting evidence inside a larger W/M structure, not as direct entries.

The intended research profile is high-leverage, small-margin contract trading:

- Example account size: 1000 USDT.
- Example margin per trade: 100 USDT.
- Example leverage: 50x, configured in QuantDinger UI/backtest settings, not in `# @strategy`.
- Example notional exposure: 5000 USDT per 100 USDT margin.

With this profile, BTCUSDT moving 1% in favor of the position produces about 50 USDT gross profit before fees and slippage. BTCUSDT moving 3% in favor produces about 150 USDT gross profit before fees and slippage. Stops must therefore be much tighter than low-leverage spot-style settings.

The strategy favors low frequency and high quality. One or two good opportunities per day is acceptable if the pattern quality and risk/reward are better.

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

The first version uses a W-bottom / M-top structure model.

W-bottom long setup:

- Identify a first swing low (`low1`).
- Identify a rebound high between the two lows. This is the long neckline.
- Identify a second swing low (`low2`) at least several candles after `low1`.
- `low2` must not meaningfully break below `low1`; a small fake break is allowed if price reclaims quickly.
- RSI at `low2` should be stronger than RSI at `low1`, or at least not materially weaker.
- MACD bearish momentum should be fading around the second low.
- Entry requires confirmation: close above the neckline, or a successful pullback/retest of the neckline after breakout.
- Breakout should happen with volume above recent average.

M-top short setup:

- Identify a first swing high (`high1`).
- Identify a pullback low between the two highs. This is the short neckline.
- Identify a second swing high (`high2`) at least several candles after `high1`.
- `high2` must not meaningfully break above `high1`; a small fake breakout is allowed if price rejects quickly.
- RSI at `high2` should be weaker than RSI at `high1`, or at least not materially stronger.
- MACD bullish momentum should be fading around the second high.
- Entry requires confirmation: close below the neckline, or a failed retest of the neckline after breakdown.
- Breakdown should happen with volume above recent average.

Signal de-duplication:

- `buy` only fires on the first confirmed W-bottom breakout/retest.
- `sell` only fires on the first confirmed M-top breakdown/retest.

Time-of-day filter:

- Primary trading window is Asia/Shanghai time `19:00-03:00`.
- Signals outside this window are ignored in the first version.

## Default Parameters

Initial tunable defaults:

- `rsi_period`: 14
- `rsi_oversold`: 30
- `rsi_overbought`: 70
- `swing_left_bars`: 3
- `swing_right_bars`: 3
- `min_leg_bars`: 6
- `max_pattern_bars`: 96
- `neckline_break_buffer_pct`: 0.001
- `low_tolerance_pct`: 0.005
- `high_tolerance_pct`: 0.005
- `rsi_divergence_min`: 0.0
- `volume_period`: 20
- `volume_multiplier`: 1.3
- `ema_fast_period`: 20
- `ema_slow_period`: 60
- `trend_tolerance_pct`: 0.01
- `first_take_profit_pct`: 0.01
- `first_take_profit_size_pct`: 0.5
- `second_take_profit_pct`: 0.02
- `hard_stop_pct`: 0.005
- `trailing_activation_pct`: 0.008
- `trailing_stop_pct`: 0.004
- `max_hold_bars`: 32
- `liquidity_lookback`: 96
- `night_start_hour`: 19
- `night_end_hour`: 3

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
- Time failure: if the move does not develop within 24-32 candles, close the position.
- Exhaustion exit: if price rallies into a recent high-volume resistance area or prior swing/liquidity zone, close the remaining long.
- Failure exit: if price falls back below the W-bottom neckline after breakout, close the long.

Short exit rules:

- Hard stop: close the short if BTCUSDT trades about 0.5% above entry.
- First take profit: close 50% of the short at about +1% favorable move.
- Second take profit: close the remaining 50% at about +2% favorable move.
- Trailing protection: after +0.8% unrealized profit, trail by about 0.4%.
- Time failure: if the move does not develop within 24-32 candles, close the position.
- Exhaustion exit: if price sells off into a recent high-volume support area or prior swing/liquidity zone, close the remaining short.
- Failure exit: if price reclaims the M-top neckline after breakdown, close the short.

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
- Long signals require confirmed W-bottom neckline breakout or retest.
- Short signals require confirmed M-top neckline breakdown or failed retest.
- Signals only fire inside the Asia/Shanghai `19:00-03:00` trading window.
- No live order path is touched.
