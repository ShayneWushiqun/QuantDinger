# ============================================================
# 唐奇安通道突破 + ATR 跟踪止损（加密货币趋势策略）
# Donchian Breakout + ATR Trailing Stop for Crypto
# ============================================================
#
# 设计思路:
# - 加密市场长期来看趋势性 > 均值回归,经典海龟法则的简化版本在 BTC/ETH 上
#   长期回测表现不错。这里把它做成 IndicatorStrategy 形式,
#   入场逻辑放在 buy/sell 列,止损 / 止盈交给平台引擎处理。
#
# 入场逻辑:
# - 多头: 收盘价突破过去 N 根 K 线的最高价 (排除当前 K 线)
# - 空头: 收盘价跌破过去 N 根 K 线的最低价 (排除当前 K 线)
# - 使用边缘触发 (raw & ~raw.shift(1)),避免持续触发导致重复入场
#
# 风控:
# - 通过 @strategy 把止损 / 止盈 / 跟踪止损交给平台引擎
# - ATR 仅用于可视化,实际止损是按百分比 (stopLossPct)
#   若想让止损自适应波动率,请改用 ScriptStrategy 版本 (本目录后续可拓展)
#
# 推荐使用条件:
# - 标的: BTC/USDT, ETH/USDT 等主流币 (噪音少,趋势明显)
# - 周期: 4H 或 1D (短周期假突破太多)
# - 杠杆: 不超过 3x (在产品面板里设置,不要写进脚本)
# ============================================================

my_indicator_name = "唐奇安通道突破策略"
my_indicator_description = (
    "经典海龟法则简化版:N 周期高低点突破入场,平台默认风控负责离场。"
    "适合加密 4H/1D 趋势行情。"
)

# === 用户可调参数 ===
# @param breakout_period int 20 突破窗口 (经典海龟 20/55)
# @param exit_period int 10 反向退出窗口 (用于打分,实际离场看平台风控)
# @param atr_period int 14 ATR 计算周期 (仅用于绘图)
# @param trend_filter_period int 50 长期均线过滤周期 (站上才允许做多)
# @param use_trend_filter bool true 是否启用趋势过滤

# === 平台默认风控 (用户在 UI 仍可覆盖) ===
# @strategy stopLossPct 0.04
# @strategy takeProfitPct 0.12
# @strategy entryPct 0.3
# @strategy trailingEnabled true
# @strategy trailingStopPct 0.03
# @strategy trailingActivationPct 0.05
# @strategy tradeDirection both

df = df.copy()

# === 参数读取 ===
breakout_period = int(params.get('breakout_period', 20))
exit_period = int(params.get('exit_period', 10))
atr_period = int(params.get('atr_period', 14))
trend_filter_period = int(params.get('trend_filter_period', 50))
use_trend_filter = bool(params.get('use_trend_filter', True))

# === 唐奇安通道 (使用 shift(1) 避免未来函数) ===
upper_band = df['high'].shift(1).rolling(breakout_period).max()
lower_band = df['low'].shift(1).rolling(breakout_period).min()
mid_band = (upper_band + lower_band) / 2

# === 退出通道 (用于参考,实际离场由平台风控) ===
exit_upper = df['high'].shift(1).rolling(exit_period).max()
exit_lower = df['low'].shift(1).rolling(exit_period).min()

# === ATR (波动率参考,可视化用) ===
tr_a = df['high'] - df['low']
tr_b = (df['high'] - df['close'].shift(1)).abs()
tr_c = (df['low'] - df['close'].shift(1)).abs()
tr = pd.concat([tr_a, tr_b, tr_c], axis=1).max(axis=1)
atr = tr.rolling(atr_period, min_periods=1).mean()

# === 长期趋势过滤 ===
trend_ma = df['close'].rolling(trend_filter_period, min_periods=1).mean()
in_uptrend = df['close'] > trend_ma
in_downtrend = df['close'] < trend_ma

# === 原始信号:突破上下轨 ===
raw_long = df['close'] > upper_band
raw_short = df['close'] < lower_band

if use_trend_filter:
    raw_long = raw_long & in_uptrend
    raw_short = raw_short & in_downtrend

# === 边缘触发 (只在突破当根 K 线发信号) ===
df['buy'] = (raw_long.fillna(False) & ~raw_long.shift(1).fillna(False)).astype(bool)
df['sell'] = (raw_short.fillna(False) & ~raw_short.shift(1).fillna(False)).astype(bool)

# === 信号标记 (用于 K 线图显示) ===
buy_marks = [df['low'].iloc[i] * 0.99 if df['buy'].iloc[i] else None for i in range(len(df))]
sell_marks = [df['high'].iloc[i] * 1.01 if df['sell'].iloc[i] else None for i in range(len(df))]

# === 图表输出 ===
output = {
    'name': my_indicator_name,
    'plots': [
        {'name': f'Upper({breakout_period})', 'data': upper_band.fillna(0).tolist(),
         'color': '#26A69A', 'overlay': True},
        {'name': f'Lower({breakout_period})', 'data': lower_band.fillna(0).tolist(),
         'color': '#EF5350', 'overlay': True},
        {'name': 'Mid', 'data': mid_band.fillna(0).tolist(),
         'color': '#9E9E9E', 'overlay': True},
        {'name': f'MA{trend_filter_period}', 'data': trend_ma.fillna(0).tolist(),
         'color': '#FFA726', 'overlay': True},
        {'name': f'ATR{atr_period}', 'data': atr.fillna(0).tolist(),
         'color': '#7E57C2', 'overlay': False},
    ],
    'signals': [
        {'type': 'buy', 'text': 'L', 'data': buy_marks, 'color': '#00E676'},
        {'type': 'sell', 'text': 'S', 'data': sell_marks, 'color': '#FF5252'},
    ],
}
