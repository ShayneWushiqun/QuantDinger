# ============================================================
# BTCUSDT 15m 二次探底/探顶结构策略（Signal/Paper 研究版）
# BTCUSDT 15m Second-Touch Structure Signal Strategy
# ============================================================
#
# 设计边界:
# - 不追 neckline 突破; 在第二次探底/探顶右侧确认后入场。
# - 双底做多: 第二低点不能有效跌破第一低点,止损放在第一低点下方缓冲。
# - 双顶做空: 第二高点不能有效突破第一高点,止损放在第一高点上方缓冲。
# - 使用 4 路信号表达结构入场和平仓; 只用于 signal/paper 回测,不直接实盘。
# ============================================================

my_indicator_name = "BTCUSDT 15m 二次探底探顶结构策略"
my_indicator_description = (
    "双底不追 neckline,在第二次探底不破前低并右侧确认后做多;"
    "双顶在第二次探顶不破前高并右侧确认后做空。"
    "止损使用前低/前高结构失效位,止盈按保证金收益目标折算。"
)

# === Pattern parameters ===
# @param swing_left_bars int 1 左侧 pivot 确认 K 数
# @param swing_right_bars int 1 右侧 pivot 确认 K 数
# @param min_leg_bars int 4 两个顶/底之间的最小间隔
# @param max_leg_bars int 48 两个顶/底之间的最大间隔,默认允许约 12 小时结构
# @param max_pattern_bars int 96 形态最大跨度
# @param prior_trend_lookback_bars int 32 前置趋势检查窗口
# @param min_prior_move_pct float 0.012 前置上涨/下跌最小幅度
# @param level_tolerance_pct float 0.0025 第二底/顶与第一底/顶的同级别允许偏差
# @param false_break_tolerance_pct float 0.001 第二底/顶允许轻微假破比例
# @param second_touch_confirm_pct float 0.001 第二底/顶右侧确认最小反弹/回落比例
# @param max_entry_distance_pct float 0.004 入场距离第二底/顶的最大比例,防止追高/追空
# @param min_middle_rebound_pct float 0.012 W/M 中间反弹/回落的最小幅度
# @param min_second_leg_retrace_pct float 0.6 第二次探底/探顶相对中间波动的最小回踩比例
# @param early_touch_entry_enabled bool true 当前 K 线回踩/探顶触碰结构位后允许下一根开盘入场
# @param use_night_filter bool false 是否只在东八区夜间寻找形态
# @param volume_period int 20 成交量均线周期
# @param min_retest_volume_multiplier float 1.0 第二底/顶确认时最低成交量倍数
# @param night_start_hour int 19 东八区夜间开始小时
# @param night_end_hour int 3 东八区夜间结束小时

# === Exit parameters ===
# @param stop_buffer_pct float 0.0003 结构止损缓冲比例
# @param max_structural_risk_pct float 0.006 入场价到结构止损的最大价格风险
# @param leverage_for_target int 50 用于把保证金收益目标折算成价格涨跌幅
# @param target_margin_return_pct float 0.0 目标保证金收益,0 表示不设固定止盈
# @param max_hold_bars int 48 最大持仓 K 数
# @param rejection_exit_enabled bool false 浮盈后遇到长影线拒绝则提前离场
# @param min_rejection_profit_pct float 0.02 触发长影线离场前的最小浮盈价格比例
# @param min_rejection_wick_range_pct float 0.45 长影线占整根 K 线的最小比例
# @param min_rejection_wick_body_ratio float 1.5 长影线相对实体的最小倍数

# === Platform defaults ===
# 主要出场由 close_long/close_short 结构信号处理; 平台硬止损仅作为兜底保护。
# @strategy stopLossPct 1.0
# @strategy takeProfitPct 0
# @strategy entryPct 0.1
# @strategy trailingEnabled false
# @strategy tradeDirection both

df = df.copy()


def _param_bool(value, default=False):
    if value is None:
        return bool(default)
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in ["true", "1", "yes", "y", "on"]:
        return True
    if text in ["false", "0", "no", "n", "off"]:
        return False
    return bool(default)


swing_left_bars = int(params.get("swing_left_bars", 1))
swing_right_bars = int(params.get("swing_right_bars", 1))
min_leg_bars = int(params.get("min_leg_bars", 4))
max_leg_bars = int(params.get("max_leg_bars", 48))
max_pattern_bars = int(params.get("max_pattern_bars", 96))
prior_trend_lookback_bars = int(params.get("prior_trend_lookback_bars", 32))
min_prior_move_pct = float(params.get("min_prior_move_pct", 0.012))
level_tolerance_pct = float(params.get("level_tolerance_pct", 0.0025))
false_break_tolerance_pct = float(params.get("false_break_tolerance_pct", 0.001))
second_touch_confirm_pct = float(params.get("second_touch_confirm_pct", 0.001))
max_entry_distance_pct = float(params.get("max_entry_distance_pct", 0.004))
min_middle_rebound_pct = float(params.get("min_middle_rebound_pct", 0.012))
min_second_leg_retrace_pct = float(params.get("min_second_leg_retrace_pct", 0.6))
early_touch_entry_enabled = _param_bool(params.get("early_touch_entry_enabled", True), True)
use_night_filter = _param_bool(params.get("use_night_filter", False), False)
volume_period = int(params.get("volume_period", 20))
min_retest_volume_multiplier = float(params.get("min_retest_volume_multiplier", 1.0))
night_start_hour = int(params.get("night_start_hour", 19))
night_end_hour = int(params.get("night_end_hour", 3))

stop_buffer_pct = float(params.get("stop_buffer_pct", 0.0003))
max_structural_risk_pct = float(params.get("max_structural_risk_pct", 0.006))
leverage_for_target = int(params.get("leverage_for_target", 50))
target_margin_return_pct = float(params.get("target_margin_return_pct", 0.0))
max_hold_bars = int(params.get("max_hold_bars", 48))
rejection_exit_enabled = _param_bool(params.get("rejection_exit_enabled", False), False)
min_rejection_profit_pct = float(params.get("min_rejection_profit_pct", 0.02))
min_rejection_wick_range_pct = float(params.get("min_rejection_wick_range_pct", 0.45))
min_rejection_wick_body_ratio = float(params.get("min_rejection_wick_body_ratio", 1.5))

swing_left_bars = max(1, swing_left_bars)
swing_right_bars = max(1, swing_right_bars)
min_leg_bars = max(2, min_leg_bars)
max_leg_bars = max(min_leg_bars, max_leg_bars)
max_pattern_bars = max(min_leg_bars + swing_left_bars + swing_right_bars + 1, max_pattern_bars)
prior_trend_lookback_bars = max(4, prior_trend_lookback_bars)
volume_period = max(1, volume_period)
leverage_for_target = max(1, leverage_for_target)
max_hold_bars = max(1, max_hold_bars)
target_price_pct = max(0.0, target_margin_return_pct / leverage_for_target)
max_structural_risk_pct = max(0.0, max_structural_risk_pct)
min_middle_rebound_pct = max(0.0, min_middle_rebound_pct)
min_second_leg_retrace_pct = max(0.0, min(1.0, min_second_leg_retrace_pct))
min_rejection_profit_pct = max(0.0, min_rejection_profit_pct)
min_rejection_wick_range_pct = max(0.0, min(1.0, min_rejection_wick_range_pct))
min_rejection_wick_body_ratio = max(0.0, min_rejection_wick_body_ratio)

open_s = df["open"].astype(float)
high_s = df["high"].astype(float)
low_s = df["low"].astype(float)
close_s = df["close"].astype(float)
volume_s = df["volume"].astype(float)
volume_ma = volume_s.rolling(volume_period, min_periods=1).mean()


def _shanghai_night_mask(frame):
    if "time" not in frame.columns:
        return pd.Series(False, index=frame.index)
    parsed = pd.to_datetime(frame["time"], errors="coerce", utc=True)
    if parsed.isna().all():
        return pd.Series(False, index=frame.index)
    local_time = parsed.dt.tz_convert("Asia/Shanghai")
    hour = local_time.dt.hour
    if night_start_hour <= night_end_hour:
        return ((hour >= night_start_hour) & (hour < night_end_hour)).fillna(False)
    return ((hour >= night_start_hour) | (hour < night_end_hour)).fillna(False)


def _is_swing_low(idx):
    start = idx - swing_left_bars
    end = idx + swing_right_bars + 1
    if start < 0 or end > len(df):
        return False
    return bool(low_s.iloc[idx] <= low_s.iloc[start:end].min())


def _is_swing_high(idx):
    start = idx - swing_left_bars
    end = idx + swing_right_bars + 1
    if start < 0 or end > len(df):
        return False
    return bool(high_s.iloc[idx] >= high_s.iloc[start:end].max())


def _prior_down_move_ok(low_idx):
    start = max(0, low_idx - prior_trend_lookback_bars)
    if start >= low_idx:
        return False
    prior_high = float(high_s.iloc[start:low_idx + 1].max())
    low_price = float(low_s.iloc[low_idx])
    return bool((prior_high - low_price) / max(prior_high, 1e-12) >= min_prior_move_pct)


def _prior_up_move_ok(high_idx):
    start = max(0, high_idx - prior_trend_lookback_bars)
    if start >= high_idx:
        return False
    prior_low = float(low_s.iloc[start:high_idx + 1].min())
    high_price = float(high_s.iloc[high_idx])
    return bool((high_price - prior_low) / max(prior_low, 1e-12) >= min_prior_move_pct)


def _near_level(v1, v2, tolerance_pct):
    base = max(abs(float(v1)), abs(float(v2)), 1e-12)
    return abs(float(v1) - float(v2)) <= base * tolerance_pct


def _double_bottom_shape_ok(low1_idx, low2_idx, low1, low2):
    if low2_idx - low1_idx <= 1:
        return False, np.nan
    neckline = float(high_s.iloc[low1_idx + 1:low2_idx].max())
    bottom = min(low1, low2)
    if (neckline - bottom) / max(bottom, 1e-12) < min_middle_rebound_pct:
        return False, neckline
    rebound = max(neckline - low1, 1e-12)
    retrace = (neckline - low2) / rebound
    if retrace < min_second_leg_retrace_pct:
        return False, neckline
    return True, neckline


def _double_top_shape_ok(high1_idx, high2_idx, high1, high2):
    if high2_idx - high1_idx <= 1:
        return False, np.nan
    neckline = float(low_s.iloc[high1_idx + 1:high2_idx].min())
    top = max(high1, high2)
    if (top - neckline) / max(top, 1e-12) < min_middle_rebound_pct:
        return False, neckline
    pullback = max(high1 - neckline, 1e-12)
    retrace = (high2 - neckline) / pullback
    if retrace < min_second_leg_retrace_pct:
        return False, neckline
    return True, neckline


def _has_upper_rejection(idx):
    candle_range = float(high_s.iloc[idx] - low_s.iloc[idx])
    if candle_range <= 0:
        return False
    body = abs(float(close_s.iloc[idx] - open_s.iloc[idx]))
    upper_wick = float(high_s.iloc[idx] - max(open_s.iloc[idx], close_s.iloc[idx]))
    return bool(
        upper_wick / candle_range >= min_rejection_wick_range_pct
        and upper_wick >= body * min_rejection_wick_body_ratio
    )


def _has_lower_rejection(idx):
    candle_range = float(high_s.iloc[idx] - low_s.iloc[idx])
    if candle_range <= 0:
        return False
    body = abs(float(close_s.iloc[idx] - open_s.iloc[idx]))
    lower_wick = float(min(open_s.iloc[idx], close_s.iloc[idx]) - low_s.iloc[idx])
    return bool(
        lower_wick / candle_range >= min_rejection_wick_range_pct
        and lower_wick >= body * min_rejection_wick_body_ratio
    )


def _long_exit_target_hit(high_value):
    return bool(target_price_pct > 0 and high_value >= active_target)


def _short_exit_target_hit(low_value):
    return bool(target_price_pct > 0 and low_value <= active_target)


night_mask = _shanghai_night_mask(df)
swing_lows = []
swing_highs = []

open_long = pd.Series(False, index=df.index)
close_long = pd.Series(False, index=df.index)
open_short = pd.Series(False, index=df.index)
close_short = pd.Series(False, index=df.index)

buy = pd.Series(False, index=df.index)
sell = pd.Series(False, index=df.index)
long_stop_line = pd.Series(np.nan, index=df.index)
short_stop_line = pd.Series(np.nan, index=df.index)
target_line = pd.Series(np.nan, index=df.index)
neckline_line = pd.Series(np.nan, index=df.index)

position = None
entry_price = 0.0
entry_idx = -1
active_stop = np.nan
active_target = np.nan
last_long_pattern = None
last_short_pattern = None

for i in range(len(df)):
    confirmed_idx = i - swing_right_bars
    if confirmed_idx >= 0:
        if _is_swing_low(confirmed_idx):
            swing_lows.append(confirmed_idx)
        if _is_swing_high(confirmed_idx):
            swing_highs.append(confirmed_idx)

    close_now = float(close_s.iloc[i])
    high_now = float(high_s.iloc[i])
    low_now = float(low_s.iloc[i])

    if position == "long":
        long_stop_line.iloc[i] = active_stop
        target_line.iloc[i] = active_target
        reject_exit = (
            rejection_exit_enabled
            and high_now >= entry_price * (1 + min_rejection_profit_pct)
            and _has_upper_rejection(i)
        )
        if low_now <= active_stop or _long_exit_target_hit(high_now) or reject_exit or i - entry_idx >= max_hold_bars:
            close_long.iloc[i] = True
            position = None
            active_stop = np.nan
            active_target = np.nan
        continue

    if position == "short":
        short_stop_line.iloc[i] = active_stop
        target_line.iloc[i] = active_target
        reject_exit = (
            rejection_exit_enabled
            and low_now <= entry_price * (1 - min_rejection_profit_pct)
            and _has_lower_rejection(i)
        )
        if high_now >= active_stop or _short_exit_target_hit(low_now) or reject_exit or i - entry_idx >= max_hold_bars:
            close_short.iloc[i] = True
            position = None
            active_stop = np.nan
            active_target = np.nan
        continue

    if use_night_filter and not bool(night_mask.iloc[i]):
        continue
    if i <= swing_left_bars + swing_right_bars:
        continue
    if volume_s.iloc[i] < volume_ma.iloc[i] * min_retest_volume_multiplier:
        continue

    if early_touch_entry_enabled:
        for low1_idx in reversed(swing_lows):
            if i - low1_idx < min_leg_bars:
                continue
            if i - low1_idx > max_leg_bars:
                continue
            low1 = float(low_s.iloc[low1_idx])
            low2 = low_now
            if low2 < low1 * (1 - false_break_tolerance_pct):
                continue
            if not _near_level(low1, low2, level_tolerance_pct):
                continue
            if not _prior_down_move_ok(low1_idx):
                continue
            shape_ok, neckline = _double_bottom_shape_ok(low1_idx, i, low1, low2)
            if not shape_ok:
                continue
            if close_now < low2 * (1 + second_touch_confirm_pct):
                continue
            if close_now > low2 * (1 + max_entry_distance_pct):
                continue
            pattern_id = ("touch", low1_idx, i, round(low1, 8), round(low2, 8))
            if pattern_id == last_long_pattern:
                continue
            stop = min(low1, low2) * (1 - stop_buffer_pct)
            if (close_now - stop) / max(close_now, 1e-12) > max_structural_risk_pct:
                continue
            target = close_now * (1 + target_price_pct) if target_price_pct > 0 else np.nan
            open_long.iloc[i] = True
            buy.iloc[i] = True
            long_stop_line.iloc[i] = stop
            target_line.iloc[i] = target
            neckline_line.iloc[i] = neckline
            position = "long"
            entry_price = close_now
            entry_idx = i + 1
            active_stop = stop
            active_target = target if target_price_pct > 0 else np.inf
            last_long_pattern = pattern_id
            break

        if position == "long":
            continue

        for high1_idx in reversed(swing_highs):
            if i - high1_idx < min_leg_bars:
                continue
            if i - high1_idx > max_leg_bars:
                continue
            high1 = float(high_s.iloc[high1_idx])
            high2 = high_now
            if high2 > high1 * (1 + false_break_tolerance_pct):
                continue
            if not _near_level(high1, high2, level_tolerance_pct):
                continue
            if not _prior_up_move_ok(high1_idx):
                continue
            shape_ok, neckline = _double_top_shape_ok(high1_idx, i, high1, high2)
            if not shape_ok:
                continue
            if close_now > high2 * (1 - second_touch_confirm_pct):
                continue
            if close_now < high2 * (1 - max_entry_distance_pct):
                continue
            pattern_id = ("touch", high1_idx, i, round(high1, 8), round(high2, 8))
            if pattern_id == last_short_pattern:
                continue
            stop = max(high1, high2) * (1 + stop_buffer_pct)
            if (stop - close_now) / max(close_now, 1e-12) > max_structural_risk_pct:
                continue
            target = close_now * (1 - target_price_pct) if target_price_pct > 0 else np.nan
            open_short.iloc[i] = True
            sell.iloc[i] = True
            short_stop_line.iloc[i] = stop
            target_line.iloc[i] = target
            neckline_line.iloc[i] = neckline
            position = "short"
            entry_price = close_now
            entry_idx = i + 1
            active_stop = stop
            active_target = target if target_price_pct > 0 else -np.inf
            last_short_pattern = pattern_id
            break

    if position is not None:
        continue

    recent_lows = [p for p in swing_lows if p < i and i - p <= max_pattern_bars]
    for p2_pos in range(len(recent_lows) - 1, 0, -1):
        low2_idx = recent_lows[p2_pos]
        if i != low2_idx + swing_right_bars:
            continue
        for p1_pos in range(p2_pos - 1, -1, -1):
            low1_idx = recent_lows[p1_pos]
            if low2_idx - low1_idx < min_leg_bars:
                continue
            if low2_idx - low1_idx > max_leg_bars:
                continue
            low1 = float(low_s.iloc[low1_idx])
            low2 = float(low_s.iloc[low2_idx])
            if low2 < low1 * (1 - false_break_tolerance_pct):
                continue
            if not _near_level(low1, low2, level_tolerance_pct):
                continue
            if not _prior_down_move_ok(low1_idx):
                continue
            shape_ok, neckline = _double_bottom_shape_ok(low1_idx, low2_idx, low1, low2)
            if not shape_ok:
                continue
            if close_now < low2 * (1 + second_touch_confirm_pct):
                continue
            if close_now > low2 * (1 + max_entry_distance_pct):
                continue
            pattern_id = (low1_idx, low2_idx, round(low1, 8), round(low2, 8))
            if pattern_id == last_long_pattern:
                continue
            stop = min(low1, low2) * (1 - stop_buffer_pct)
            if (close_now - stop) / max(close_now, 1e-12) > max_structural_risk_pct:
                continue
            target = close_now * (1 + target_price_pct) if target_price_pct > 0 else np.nan
            open_long.iloc[i] = True
            buy.iloc[i] = True
            long_stop_line.iloc[i] = stop
            target_line.iloc[i] = target
            neckline_line.iloc[i] = neckline
            position = "long"
            entry_price = close_now
            entry_idx = i + 1
            active_stop = stop
            active_target = target if target_price_pct > 0 else np.inf
            last_long_pattern = pattern_id
            break
        if position == "long":
            break

    if position is not None:
        continue

    recent_highs = [p for p in swing_highs if p < i and i - p <= max_pattern_bars]
    for p2_pos in range(len(recent_highs) - 1, 0, -1):
        high2_idx = recent_highs[p2_pos]
        if i != high2_idx + swing_right_bars:
            continue
        for p1_pos in range(p2_pos - 1, -1, -1):
            high1_idx = recent_highs[p1_pos]
            if high2_idx - high1_idx < min_leg_bars:
                continue
            if high2_idx - high1_idx > max_leg_bars:
                continue
            high1 = float(high_s.iloc[high1_idx])
            high2 = float(high_s.iloc[high2_idx])
            if high2 > high1 * (1 + false_break_tolerance_pct):
                continue
            if not _near_level(high1, high2, level_tolerance_pct):
                continue
            if not _prior_up_move_ok(high1_idx):
                continue
            shape_ok, neckline = _double_top_shape_ok(high1_idx, high2_idx, high1, high2)
            if not shape_ok:
                continue
            if close_now > high2 * (1 - second_touch_confirm_pct):
                continue
            if close_now < high2 * (1 - max_entry_distance_pct):
                continue
            pattern_id = (high1_idx, high2_idx, round(high1, 8), round(high2, 8))
            if pattern_id == last_short_pattern:
                continue
            stop = max(high1, high2) * (1 + stop_buffer_pct)
            if (stop - close_now) / max(close_now, 1e-12) > max_structural_risk_pct:
                continue
            target = close_now * (1 - target_price_pct) if target_price_pct > 0 else np.nan
            open_short.iloc[i] = True
            sell.iloc[i] = True
            short_stop_line.iloc[i] = stop
            target_line.iloc[i] = target
            neckline_line.iloc[i] = neckline
            position = "short"
            entry_price = close_now
            entry_idx = i + 1
            active_stop = stop
            active_target = target if target_price_pct > 0 else -np.inf
            last_short_pattern = pattern_id
            break
        if position == "short":
            break

df["open_long"] = open_long.fillna(False).astype(bool)
df["close_long"] = close_long.fillna(False).astype(bool)
df["open_short"] = open_short.fillna(False).astype(bool)
df["close_short"] = close_short.fillna(False).astype(bool)
df["buy"] = buy.fillna(False).astype(bool)
df["sell"] = sell.fillna(False).astype(bool)

buy_marks = [low_s.iloc[i] * 0.995 if df["open_long"].iloc[i] else None for i in range(len(df))]
sell_marks = [high_s.iloc[i] * 1.005 if df["open_short"].iloc[i] else None for i in range(len(df))]
close_long_marks = [high_s.iloc[i] * 1.003 if df["close_long"].iloc[i] else None for i in range(len(df))]
close_short_marks = [low_s.iloc[i] * 0.997 if df["close_short"].iloc[i] else None for i in range(len(df))]

output = {
    "name": my_indicator_name,
    "plots": [
        {"name": "Structure Stop Long", "data": long_stop_line.ffill().fillna(0).tolist(), "color": "#EF5350", "overlay": True},
        {"name": "Structure Stop Short", "data": short_stop_line.ffill().fillna(0).tolist(), "color": "#EF5350", "overlay": True},
        {"name": "Target", "data": target_line.ffill().fillna(0).tolist(), "color": "#42A5F5", "overlay": True},
        {"name": "Reference Neckline", "data": neckline_line.ffill().fillna(0).tolist(), "color": "#FFB300", "overlay": True},
    ],
    "signals": [
        {"type": "buy", "text": "2B", "data": buy_marks, "color": "#00E676"},
        {"type": "sell", "text": "2T", "data": sell_marks, "color": "#FF5252"},
        {"type": "sell", "text": "XL", "data": close_long_marks, "color": "#42A5F5"},
        {"type": "buy", "text": "XS", "data": close_short_marks, "color": "#42A5F5"},
    ],
}
