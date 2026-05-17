# ============================================================
# BTCUSDT 15m 顶底结构形态策略（Signal/Paper 第一版）
# BTCUSDT 15m Top/Bottom Pattern Signal Strategy
# ============================================================
#
# 设计边界:
# - 第一版只做双底 / 双顶的 neckline 突破 + 回踩确认信号。
# - 三重底/三重顶、头肩顶/倒头肩底使用同一类 pivot/neckline 思路,
#   但先不在本文件里启用自动识别,避免第一版过复杂。
# - 只输出 buy/sell 信号; 不写交易所凭据,不直接下实盘单。
# - 杠杆请在 QuantDinger 回测/策略面板设置,不要写进源码。
#
# 推荐研究配置:
# - 标的: BTCUSDT 合约
# - 周期: 15m
# - 执行: execution_mode=signal / paper
# - 时间窗口: 东八区 19:00-03:00
# ============================================================

my_indicator_name = "BTCUSDT 15m 顶底结构形态策略"
my_indicator_description = (
    "识别双底 neckline 突破后回踩确认做多、双顶 neckline 跌破后回抽确认做空。"
    "第一版仅用于 signal/paper 研究,适配高杠杆小保证金的低频高质量思路。"
)

# === Pattern parameters ===
# @param swing_left_bars int 1 左侧 pivot 确认 K 数
# @param swing_right_bars int 1 右侧 pivot 确认 K 数
# @param min_leg_bars int 4 两个顶/底之间的最小间隔
# @param max_pattern_bars int 96 形态最大跨度
# @param neckline_break_buffer_pct float 0.001 neckline 突破/跌破缓冲比例
# @param low_tolerance_pct float 0.005 双底两个低点允许偏差
# @param high_tolerance_pct float 0.005 双顶两个高点允许偏差
# @param volume_period int 20 成交量均线周期
# @param volume_multiplier float 1.3 突破时成交量倍数
# @param use_momentum_filter bool true 是否启用 RSI/MACD 动能过滤
# @param rsi_period int 14 RSI 周期
# @param rsi_divergence_min float 0.0 RSI 背离最小改善
# @param macd_fast int 12 MACD 快线
# @param macd_slow int 26 MACD 慢线
# @param macd_signal int 9 MACD 信号线
# @param night_start_hour int 19 东八区夜间开始小时
# @param night_end_hour int 3 东八区夜间结束小时
# @param require_neckline_retest bool true 是否要求 neckline 突破后回踩确认
# @param retest_max_bars int 8 突破后等待回踩确认的最大 K 数
# @param retest_tolerance_pct float 0.002 回踩接近 neckline 的允许偏差
# @param retest_fail_pct float 0.002 回踩失败/跌回 neckline 的失效偏差

# === Staged-exit research parameters (execution layer must handle partial close) ===
# @param first_take_profit_pct float 0.01 第一段止盈价格波动
# @param first_take_profit_size_pct float 0.5 第一段止盈仓位比例
# @param second_take_profit_pct float 0.02 第二段止盈价格波动
# @param hard_stop_pct float 0.005 高杠杆硬止损价格波动
# @param trailing_activation_pct float 0.008 跟踪止盈启动
# @param trailing_stop_pct float 0.004 跟踪止盈回撤
# @param max_hold_bars int 32 最大持仓 K 数
# @param liquidity_lookback int 96 筹码/高成交区参考窗口

# === Extension parameters (declared/read so future pattern families share knobs) ===
# @param shoulder_tolerance_pct float 0.008 头肩形态肩部允许偏差
# @param head_prominence_pct float 0.008 头部相对肩部最小突出
# @param triple_level_tolerance_pct float 0.006 三重顶底同级别允许偏差

# === Platform risk defaults ===
# 注: QuantDinger 当前回测引擎按保证金盈亏百分比解释止盈止损。
# 50x 下 0.5% 价格止损约等于 25% 保证金止损; 2% 价格止盈约等于 100% 保证金止盈。
# @strategy stopLossPct 0.25
# @strategy takeProfitPct 1.0
# @strategy entryPct 0.1
# @strategy trailingEnabled true
# @strategy trailingStopPct 0.2
# @strategy trailingActivationPct 0.4
# @strategy tradeDirection both

df = df.copy()

# === Read params ===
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
max_pattern_bars = int(params.get("max_pattern_bars", 96))
neckline_break_buffer_pct = float(params.get("neckline_break_buffer_pct", 0.001))
low_tolerance_pct = float(params.get("low_tolerance_pct", 0.005))
high_tolerance_pct = float(params.get("high_tolerance_pct", 0.005))
volume_period = int(params.get("volume_period", 20))
volume_multiplier = float(params.get("volume_multiplier", 1.3))
use_momentum_filter = _param_bool(params.get("use_momentum_filter", True), True)
rsi_period = int(params.get("rsi_period", 14))
rsi_divergence_min = float(params.get("rsi_divergence_min", 0.0))
macd_fast = int(params.get("macd_fast", 12))
macd_slow = int(params.get("macd_slow", 26))
macd_signal = int(params.get("macd_signal", 9))
night_start_hour = int(params.get("night_start_hour", 19))
night_end_hour = int(params.get("night_end_hour", 3))
require_neckline_retest = _param_bool(params.get("require_neckline_retest", True), True)
retest_max_bars = int(params.get("retest_max_bars", 8))
retest_tolerance_pct = float(params.get("retest_tolerance_pct", 0.002))
retest_fail_pct = float(params.get("retest_fail_pct", 0.002))

first_take_profit_pct = float(params.get("first_take_profit_pct", 0.01))
first_take_profit_size_pct = float(params.get("first_take_profit_size_pct", 0.5))
second_take_profit_pct = float(params.get("second_take_profit_pct", 0.02))
hard_stop_pct = float(params.get("hard_stop_pct", 0.005))
trailing_activation_pct = float(params.get("trailing_activation_pct", 0.008))
trailing_stop_pct = float(params.get("trailing_stop_pct", 0.004))
max_hold_bars = int(params.get("max_hold_bars", 32))
liquidity_lookback = int(params.get("liquidity_lookback", 96))

shoulder_tolerance_pct = float(params.get("shoulder_tolerance_pct", 0.008))
head_prominence_pct = float(params.get("head_prominence_pct", 0.008))
triple_level_tolerance_pct = float(params.get("triple_level_tolerance_pct", 0.006))

swing_left_bars = max(1, swing_left_bars)
swing_right_bars = max(1, swing_right_bars)
min_leg_bars = max(2, min_leg_bars)
max_pattern_bars = max(min_leg_bars + swing_left_bars + swing_right_bars + 1, max_pattern_bars)
volume_period = max(1, volume_period)
rsi_period = max(2, rsi_period)
retest_max_bars = max(1, retest_max_bars)
retest_tolerance_pct = max(0.0, retest_tolerance_pct)
retest_fail_pct = max(0.0, retest_fail_pct)

high_s = df["high"].astype(float)
low_s = df["low"].astype(float)
close_s = df["close"].astype(float)
volume_s = df["volume"].astype(float)


def _rsi(series, period):
    delta = series.diff()
    gain = delta.clip(lower=0)
    loss = (-delta).clip(lower=0)
    avg_gain = gain.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    avg_loss = loss.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    return (100 - (100 / (1 + rs))).fillna(50)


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
    window = low_s.iloc[start:end]
    return bool(low_s.iloc[idx] <= window.min())


def _is_swing_high(idx):
    start = idx - swing_left_bars
    end = idx + swing_right_bars + 1
    if start < 0 or end > len(df):
        return False
    window = high_s.iloc[start:end]
    return bool(high_s.iloc[idx] >= window.max())


def _level_close(a, b, mode):
    segment = close_s.iloc[a:b + 1]
    if segment.empty:
        return np.nan
    if mode == "max":
        return float(segment.max())
    return float(segment.min())


def _near_level(v1, v2, tolerance_pct):
    base = max(abs(float(v1)), abs(float(v2)), 1e-12)
    return abs(float(v1) - float(v2)) <= base * tolerance_pct


def _momentum_ok_for_long(low1, low2):
    if not use_momentum_filter:
        return True
    rsi_ok = rsi.iloc[low2] >= rsi.iloc[low1] + rsi_divergence_min
    macd_ok = macd_hist.iloc[low2] >= macd_hist.iloc[low1]
    return bool(rsi_ok or macd_ok)


def _momentum_ok_for_short(high1, high2):
    if not use_momentum_filter:
        return True
    rsi_ok = rsi.iloc[high2] <= rsi.iloc[high1] - rsi_divergence_min
    macd_ok = macd_hist.iloc[high2] <= macd_hist.iloc[high1]
    return bool(rsi_ok or macd_ok)


rsi = _rsi(close_s, rsi_period)
ema_fast = close_s.ewm(span=macd_fast, adjust=False).mean()
ema_slow = close_s.ewm(span=macd_slow, adjust=False).mean()
macd_line = ema_fast - ema_slow
macd_signal_line = macd_line.ewm(span=macd_signal, adjust=False).mean()
macd_hist = macd_line - macd_signal_line
volume_ma = volume_s.rolling(volume_period, min_periods=1).mean()
night_mask = _shanghai_night_mask(df)

swing_lows = []
swing_highs = []
buy = pd.Series(False, index=df.index)
sell = pd.Series(False, index=df.index)
long_neckline = pd.Series(np.nan, index=df.index)
short_neckline = pd.Series(np.nan, index=df.index)
pattern_target = pd.Series(np.nan, index=df.index)
pattern_stop = pd.Series(np.nan, index=df.index)

last_buy_pattern = None
last_sell_pattern = None
pending_long = None
pending_short = None


def _long_metadata(neckline, support, close_now):
    target = neckline + (neckline - support)
    stop = min(support, close_now * (1 - hard_stop_pct))
    return target, stop


def _short_metadata(neckline, resistance, close_now):
    target = neckline - (resistance - neckline)
    stop = max(resistance, close_now * (1 + hard_stop_pct))
    return target, stop

for i in range(len(df)):
    confirmed_idx = i - swing_right_bars
    if confirmed_idx >= 0:
        if _is_swing_low(confirmed_idx):
            swing_lows.append(confirmed_idx)
        if _is_swing_high(confirmed_idx):
            swing_highs.append(confirmed_idx)

    if not bool(night_mask.iloc[i]):
        continue
    if i <= swing_left_bars + swing_right_bars:
        continue

    close_now = float(close_s.iloc[i])
    close_prev = float(close_s.iloc[i - 1]) if i > 0 else close_now
    volume_confirmed = volume_s.iloc[i] >= volume_ma.iloc[i] * volume_multiplier

    if pending_long is not None:
        neckline = float(pending_long["neckline"])
        threshold = float(pending_long["threshold"])
        if i - int(pending_long["break_idx"]) > retest_max_bars:
            pending_long = None
        elif close_now < neckline * (1 - retest_fail_pct):
            pending_long = None
        else:
            if low_s.iloc[i] <= neckline * (1 + retest_tolerance_pct):
                pending_long["retested"] = True
            if bool(pending_long.get("retested")) and close_now > threshold and volume_confirmed:
                pattern_id = pending_long["pattern_id"]
                if pattern_id != last_buy_pattern:
                    buy.iloc[i] = True
                    long_neckline.iloc[i] = neckline
                    target, stop = _long_metadata(neckline, float(pending_long["support"]), close_now)
                    pattern_target.iloc[i] = target
                    pattern_stop.iloc[i] = stop
                    last_buy_pattern = pattern_id
                pending_long = None

    if pending_short is not None:
        neckline = float(pending_short["neckline"])
        threshold = float(pending_short["threshold"])
        if i - int(pending_short["break_idx"]) > retest_max_bars:
            pending_short = None
        elif close_now > neckline * (1 + retest_fail_pct):
            pending_short = None
        else:
            if high_s.iloc[i] >= neckline * (1 - retest_tolerance_pct):
                pending_short["retested"] = True
            if bool(pending_short.get("retested")) and close_now < threshold and volume_confirmed:
                pattern_id = pending_short["pattern_id"]
                if pattern_id != last_sell_pattern:
                    sell.iloc[i] = True
                    short_neckline.iloc[i] = neckline
                    target, stop = _short_metadata(neckline, float(pending_short["resistance"]), close_now)
                    pattern_target.iloc[i] = target
                    pattern_stop.iloc[i] = stop
                    last_sell_pattern = pattern_id
                pending_short = None

    if bool(buy.iloc[i]) or bool(sell.iloc[i]):
        continue
    if not volume_confirmed:
        continue

    recent_lows = [p for p in swing_lows if p < i and i - p <= max_pattern_bars]
    for p2_pos in range(len(recent_lows) - 1, 0, -1):
        low2_idx = recent_lows[p2_pos]
        for p1_pos in range(p2_pos - 1, -1, -1):
            low1_idx = recent_lows[p1_pos]
            if low2_idx - low1_idx < min_leg_bars:
                continue
            if not _near_level(low_s.iloc[low1_idx], low_s.iloc[low2_idx], low_tolerance_pct):
                continue
            neckline = _level_close(low1_idx, low2_idx, "max")
            if np.isnan(neckline) or neckline <= 0:
                continue
            threshold = neckline * (1 + neckline_break_buffer_pct)
            if close_prev <= threshold and close_now > threshold and _momentum_ok_for_long(low1_idx, low2_idx):
                pattern_id = (low1_idx, low2_idx, round(neckline, 8))
                if pattern_id != last_buy_pattern:
                    support = float(min(low_s.iloc[low1_idx], low_s.iloc[low2_idx]))
                    if require_neckline_retest:
                        pending_long = {
                            "break_idx": i,
                            "neckline": neckline,
                            "threshold": threshold,
                            "support": support,
                            "pattern_id": pattern_id,
                            "retested": False,
                        }
                    else:
                        buy.iloc[i] = True
                        long_neckline.iloc[i] = neckline
                        target, stop = _long_metadata(neckline, support, close_now)
                        pattern_target.iloc[i] = target
                        pattern_stop.iloc[i] = stop
                        last_buy_pattern = pattern_id
                break
        if bool(buy.iloc[i]):
            break

    recent_highs = [p for p in swing_highs if p < i and i - p <= max_pattern_bars]
    for p2_pos in range(len(recent_highs) - 1, 0, -1):
        high2_idx = recent_highs[p2_pos]
        for p1_pos in range(p2_pos - 1, -1, -1):
            high1_idx = recent_highs[p1_pos]
            if high2_idx - high1_idx < min_leg_bars:
                continue
            if not _near_level(high_s.iloc[high1_idx], high_s.iloc[high2_idx], high_tolerance_pct):
                continue
            neckline = _level_close(high1_idx, high2_idx, "min")
            if np.isnan(neckline) or neckline <= 0:
                continue
            threshold = neckline * (1 - neckline_break_buffer_pct)
            if close_prev >= threshold and close_now < threshold and _momentum_ok_for_short(high1_idx, high2_idx):
                pattern_id = (high1_idx, high2_idx, round(neckline, 8))
                if pattern_id != last_sell_pattern:
                    resistance = float(max(high_s.iloc[high1_idx], high_s.iloc[high2_idx]))
                    if require_neckline_retest:
                        pending_short = {
                            "break_idx": i,
                            "neckline": neckline,
                            "threshold": threshold,
                            "resistance": resistance,
                            "pattern_id": pattern_id,
                            "retested": False,
                        }
                    else:
                        sell.iloc[i] = True
                        short_neckline.iloc[i] = neckline
                        target, stop = _short_metadata(neckline, resistance, close_now)
                        pattern_target.iloc[i] = target
                        pattern_stop.iloc[i] = stop
                        last_sell_pattern = pattern_id
                break
        if bool(sell.iloc[i]):
            break

df["buy"] = buy.fillna(False).astype(bool)
df["sell"] = sell.fillna(False).astype(bool)

buy_marks = [low_s.iloc[i] * 0.995 if df["buy"].iloc[i] else None for i in range(len(df))]
sell_marks = [high_s.iloc[i] * 1.005 if df["sell"].iloc[i] else None for i in range(len(df))]

output = {
    "name": my_indicator_name,
    "plots": [
        {"name": "Long Neckline", "data": long_neckline.ffill().fillna(0).tolist(), "color": "#00BCD4", "overlay": True},
        {"name": "Short Neckline", "data": short_neckline.ffill().fillna(0).tolist(), "color": "#FF7043", "overlay": True},
        {"name": "Pattern Target", "data": pattern_target.ffill().fillna(0).tolist(), "color": "#42A5F5", "overlay": True},
        {"name": "Pattern Stop", "data": pattern_stop.ffill().fillna(0).tolist(), "color": "#EF5350", "overlay": True},
        {"name": f"RSI{rsi_period}", "data": rsi.fillna(50).tolist(), "color": "#7E57C2", "overlay": False},
        {"name": "MACD Hist", "data": macd_hist.fillna(0).tolist(), "color": "#26A69A", "overlay": False},
    ],
    "signals": [
        {"type": "buy", "text": "DB", "data": buy_marks, "color": "#00E676"},
        {"type": "sell", "text": "DT", "data": sell_marks, "color": "#FF5252"},
    ],
}
