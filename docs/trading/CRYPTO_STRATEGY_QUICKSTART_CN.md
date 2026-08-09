# QuantDinger 加密策略开发上手指南

> 面向已有量化基础的开发者。读完后你能写出第一支可在 QuantDinger 回测面板里跑通的加密策略,并知道两种策略形态怎么选。

---

## 1. 先搞清楚:QuantDinger 里有两种"策略"

| 类型 | 适用场景 | 写法 |
| --- | --- | --- |
| **IndicatorStrategy** (默认) | 信号驱动:K 线收盘后看一眼,该买就买、该卖就卖。简单、清晰、跑得快。 | 像写 pandas 脚本一样,产出 `df['buy']` / `df['sell']` 两列布尔信号。**止损/止盈/跟踪止损交给平台引擎**,不用自己写。 |
| **ScriptStrategy** | 事件驱动:需要根据当前持仓状态做动态决策(反手、分批加仓、动态出场)。 | 实现 `on_init(ctx)` 与 `on_bar(ctx, bar)` 两个函数,用 `ctx.buy() / ctx.sell() / ctx.close_position()` 主动下单。 |

**对加密 + 中级开发者的建议:** 90% 的趋势/动量/均线类策略用 IndicatorStrategy 就够了。等你需要"做多时若 RSI 顶背离就只平一半仓"这种逻辑,再上 ScriptStrategy。

源码位置:
- IndicatorStrategy 执行逻辑: `backend_api_python/app/services/backtest.py`,函数 `_execute_indicator`
- ScriptStrategy 执行逻辑: `backend_api_python/app/services/strategy_script_runtime.py`,类 `StrategyScriptContext`

---

## 2. 数据流(加密)

```
CCXT (默认交易所在 .env 里设置)
    │
    ▼
CryptoDataSource.get_kline(symbol, timeframe, limit, ...)
    │  app/data_sources/crypto.py
    ▼
KlineService.get_kline(...)  (带缓存)
    │  app/services/kline.py
    ▼
BacktestService._fetch_kline_data(...)
    │  app/services/backtest.py
    ▼
DataFrame(columns=[time, open, high, low, close, volume], 整数索引)
    → 注入到你的策略脚本
```

- 支持周期: `1m, 5m, 15m, 30m, 1H, 4H, 1D, 1W`
- 回测时间范围上限:1m → 1个月,5m → 6个月,15m/30m → 1年,1H/4H/1D/1W → 3年(见 `routes/backtest.py:_backtest_range_limit`)
- 标的格式:`BTC/USDT`、`ETH/USDT:USDT`(永续合约 CCXT 写法)、`BTCUSDT` 都会被规范化

---

## 3. IndicatorStrategy:写法骨架

整段脚本会被注入到一个沙箱命名空间里执行。**你不用写 `import pandas`**,以下变量已经准备好了:

| 变量 | 类型 | 说明 |
| --- | --- | --- |
| `df` | `pd.DataFrame` | 列: `time, open, high, low, close, volume`,整数索引 0..N-1 |
| `open, high, low, close, volume` | `pd.Series` | 同上四列的快捷别名 |
| `np`, `pd` | 模块 | NumPy / pandas |
| `params` | `dict` | `# @param` 声明的默认值,与用户在 UI 上覆盖的值合并后的字典 |
| `backtest_params, leverage, initial_capital, commission, trade_direction` | 标量 | 回测面板设置 |
| `call_indicator(ref, df, params=None)` | 函数 | 复用另一个指标(按 id 或名字),最多递归 5 层 |
| `SMA, EMA, RSI, MACD, BOLL, ATR, CROSSOVER, CROSSUNDER` | 函数 | 平台内置辅助函数 |

**两件必须做的事:**

1. 写 `df = df.copy()`(代码质量检查器会警告)
2. 设置两个 boolean 列: `df['buy']`、`df['sell']`,长度必须等于 `len(df)`

**两件强烈建议做的事:**

1. 用 `raw & ~raw.shift(1)` 做"边缘触发",否则信号会持续真值,造成假回测
2. 用 `.shift(1)` 计算指标避免未来函数(尤其滚动 max/min)

**沙箱限制:**
- `exec`、`eval`、`open`、`__import__`、`subprocess`、网络 IO 都会被拒绝(`app/utils/safe_exec.py`)
- 想用其他第三方库?改业务代码里的白名单,或者把逻辑写进 `services/builtin_indicators.py` 当内置

### 元数据注释格式

```python
my_indicator_name = "我的策略"        # 必须有
my_indicator_description = "..."     # 必须有

# @param period int 20 周期长度    ← 暴露给 UI 的可调参数,4 字段:名 类型 默认 说明
# @param threshold float 0.05 阈值
# @param enable_filter bool true 是否启用过滤

# @strategy stopLossPct 0.02        ← 平台风控默认值,UI 可覆盖
# @strategy takeProfitPct 0.05
# @strategy entryPct 0.3            ← 单次开仓占资金比例
# @strategy trailingEnabled true
# @strategy trailingStopPct 0.02
# @strategy trailingActivationPct 0.04
# @strategy tradeDirection both     ← long / short / both
```

`@strategy` 的合法 key 列表见 `app/services/indicator_params.py` 的 `STRATEGY_KEYS_DEFAULT`。**`leverage` 不在里面** — 杠杆只在 UI 设置,不要写脚本里。

### 必须输出的 `output` 字典

```python
output = {
    'name': my_indicator_name,
    'plots': [
        {'name': 'SMA20', 'data': sma.tolist(), 'color': '#1890ff', 'overlay': True},
        # overlay=True 叠加在主图,False 单独副图
    ],
    'signals': [
        {'type': 'buy',  'text': 'B', 'data': buy_marks,  'color': '#00E676'},
        {'type': 'sell', 'text': 'S', 'data': sell_marks, 'color': '#FF5252'},
    ],
}
```

`buy_marks` / `sell_marks` 必须长度等于 `len(df)`,无信号位置用 `None`。

---

## 4. 一个真正可跑的加密策略

我在 `docs/examples/donchian_atr_crypto.py` 放了一个完整的趋势突破策略,经过项目代码规范校验:

- **唐奇安通道突破**:N 周期高低点突破入场(经典海龟法则简化版)
- **趋势过滤**:只在 50 周期均线之上做多 / 之下做空,过滤盘整假突破
- **风控交给平台**:跟踪止损 + 止损止盈一并启用
- **推荐使用**:`BTC/USDT` / `ETH/USDT`,周期 `4H` 或 `1D`,杠杆 ≤ 3x

这个脚本可以直接复制到 QuantDinger UI 的「指标 IDE」里运行,也可以作为参数调优的起点。

```python
# 节选 — 核心逻辑
upper_band = df['high'].shift(1).rolling(breakout_period).max()
lower_band = df['low'].shift(1).rolling(breakout_period).min()

raw_long = df['close'] > upper_band
raw_short = df['close'] < lower_band
if use_trend_filter:
    raw_long = raw_long & (df['close'] > trend_ma)
    raw_short = raw_short & (df['close'] < trend_ma)

# 边缘触发:只在突破当根 K 线发一次信号
df['buy']  = (raw_long.fillna(False)  & ~raw_long.shift(1).fillna(False)).astype(bool)
df['sell'] = (raw_short.fillna(False) & ~raw_short.shift(1).fillna(False)).astype(bool)
```

完整代码见 [donchian_atr_crypto.py](../examples/donchian_atr_crypto.py)。

---

## 5. 怎么跑回测

### 方式 A:UI(推荐)

1. 登录 → 「指标管理」→ 新建指标 → 粘贴上面的脚本
2. 「策略回测」面板:选 `市场=Crypto`,`Symbol=BTC/USDT`,`周期=4H`,`时间范围=近一年`
3. 调 `initialCapital / leverage / commission`(`commission` 默认 0.001 即 0.1%,对应 Binance 现货)
4. 点击运行,等待返回 Sharpe、最大回撤、胜率、盈亏比、净值曲线

### 方式 B:HTTP API

```bash
curl -X POST http://localhost:8888/api/backtest \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN" \
  -d '{
    "indicatorCode": "<把脚本字符串放这里>",
    "market": "Crypto",
    "symbol": "BTC/USDT",
    "timeframe": "4H",
    "startDate": "2024-01-01",
    "endDate": "2025-05-01",
    "initialCapital": 10000,
    "commission": 0.001,
    "leverage": 1,
    "tradeDirection": "both"
  }'
```

路由代码:`app/routes/backtest.py` 的 `run_backtest`。

### 返回的关键指标

| 字段 | 含义 |
| --- | --- |
| `totalReturn` | 总收益率 % |
| `annualReturn` | 简单年化(注意:**线性年化,不是复利**,见 `_calculate_metrics`) |
| `maxDrawdown` | 最大回撤 %,负数 |
| `sharpeRatio` | 年化夏普(无风险利率 2%) |
| `winRate` | 胜率 % |
| `profitFactor` | 盈亏比 = 总盈利 / 总亏损绝对值 |
| `totalTrades` / `totalProfit` / `totalCommission` | 字面意思 |

---

## 6. 何时升级到 ScriptStrategy

只在你需要下面这类逻辑时才升级:

- 持仓状态决定行为(已有多头时遇空头信号 → 反手 vs 平仓 vs 加仓)
- 分批入场 / 分批止盈
- 动态止损(根据 ATR 实时计算)
- 多标的协同(目前 ScriptStrategy 单标的,跨标的看 `docs/CROSS_SECTIONAL_STRATEGY_GUIDE_CN.md`)

骨架(完整版见 `STRATEGY_DEV_GUIDE_CN.md` §6.5):

```python
def on_init(ctx):
    ctx.log("strategy initialized")

def on_bar(ctx, bar):
    fast_len = int(ctx.param("fast_len", 10))
    bars = ctx.bars(fast_len + 5)
    if len(bars) < fast_len:
        return

    closes = [b.close for b in bars]
    fast_ma = sum(closes[-fast_len:]) / fast_len
    price = bar.close

    if not ctx.position:
        if price > fast_ma:
            ctx.buy(price=price, amount=0.25)   # amount 是资金比例
    elif ctx.position.side == "long":
        entry = float(ctx.position.entry_price)
        if price <= entry * 0.98:
            ctx.close_position()
```

`ctx` 提供的全部接口在 `app/services/strategy_script_runtime.py` 第 114-156 行(也镜像在 `backtest.py:2142-2182`),包括 `param / bars / position / balance / equity / buy / sell / close_position / log`。

---

## 7. 开发流程清单(给中级量化用)

1. **想法 → IndicatorStrategy 写法**:先用最简单的边缘触发把逻辑跑通,看胜率和 Sharpe 是不是直觉一致
2. **过拟合检查**:同一套参数在 BTC、ETH、SOL 三个标的上分别回测,Sharpe 不应差异 > 30%
3. **样本外测试**:用 2024-01 ~ 2024-12 训练参数,2025-01 ~ 当前 做样本外验证
4. **滑点 & 手续费**:加密合约 commission 实际 ~0.05%,把 `commission` 调到 0.0005 再看看是否还能盈利
5. **杠杆压力测试**:在 1x / 2x / 3x 下分别看最大回撤,看能不能扛得住
6. **升级到 ScriptStrategy** 仅当你需要动态出场逻辑
7. **接实盘前**:用 paper trading 或者最小资金跑至少 2 周,确认信号触发跟回测一致

---

## 8. 参考文件清单

| 文件 | 用途 |
| --- | --- |
| `docs/STRATEGY_DEV_GUIDE_CN.md` | 官方完整开发指南(本文档的扩展版) |
| `docs/INDICATOR_DEFINITIONS_CN.md` | 内置指标的数学定义 |
| `docs/examples/dual_ma_with_params.py` | 最简双均线 IndicatorStrategy |
| `docs/examples/multi_indicator_composite.py` | 多指标组合 + 多过滤器 |
| `docs/examples/donchian_atr_crypto.py` | **本指南配套的加密趋势策略** |
| `docs/examples/cross_sectional_momentum_rsi.py` | 多标的截面动量(进阶) |
| `app/services/builtin_indicators.py` | 4 个内置策略种子(RSI / 双均线 / MACD / 布林) |
| `app/services/backtest.py` | 回测引擎,看 `_execute_indicator`、`_calculate_metrics` |
| `app/services/strategy_script_runtime.py` | ScriptStrategy 沙箱与 `ctx` 接口 |
| `app/services/indicator_params.py` | `@param` / `@strategy` 注释解析器,合法 key 在 `STRATEGY_KEYS_DEFAULT` |
| `app/data_sources/crypto.py` | 加密 K 线获取(CCXT 封装) |

---

## 9. 常见坑

| 现象 | 原因 |
| --- | --- |
| 回测胜率 100%,但实盘亏麻 | 用了未来函数。计算指标用 `.shift(1)`,信号用 `~raw.shift(1)` 边缘触发 |
| 回测显示几千次交易 | 没做边缘触发,持续真值导致每根 K 线都开仓 |
| `params` 里读不到字段 | `# @param` 注释格式错了。必须四字段:`@param 名 类型 默认 说明`,类型只能是 `int/float/bool/str/string` |
| `output.plots[i].data` 长度报错 | `data` 必须等于 `len(df)`。`fillna(0).tolist()` 或者循环里给 `None` 占位 |
| 用了第三方库报 SafeExecError | 沙箱默认只有 numpy/pandas/math。其他库要么改白名单,要么写进 `builtin_indicators.py` |
| 跨周期回测出现奇怪滑点 | 检查 `enableMtf` — 启用后会在更小周期上模拟执行,见 `BacktestService.run_multi_timeframe` |

---

下一步建议:把 `donchian_atr_crypto.py` 拷到指标 IDE 跑一遍 BTC/USDT 4H 近一年,看回撤和 Sharpe。如果想做参数扫描或多标的对比,告诉我可以加。
