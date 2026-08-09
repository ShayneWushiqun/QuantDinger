# Tushare A 股模拟策略分析

当前实现只做研究、回测和模拟持仓分析，不连接券商，也不会提交真实订单。

## 配置

在 `backend_api_python/.env` 中配置：

```dotenv
SHOW_CN_STOCK=true
TUSHARE_TOKEN=你的_Tushare_Token
TUSHARE_ENABLED=true
TUSHARE_ADJ=qfq
CN_STOCK_LOCAL_CACHE_ENABLED=true
```

也可以在管理员设置页的 **Data Sources** 中填写 `Tushare Pro Token`。Token 只保存在后端环境配置中，不应提交到 Git。

日线和周线优先读取 PostgreSQL 本地缓存，缺少完整区间时使用 Tushare Pro，再由 AkShare 补充，最后尝试 Twelve Data、腾讯和 yfinance。分钟线暂时使用 AkShare 等现有数据源，不使用需要独立权限的 Tushare 分钟行情。

## 同步本地数据

先同步股票列表和交易日历：

```bash
cd backend_api_python
python scripts/sync_cnstock_data.py reference \
  --start 2020-01-01 \
  --end 2027-12-31
```

同步某个交易日的全市场估值、换手率和市值指标：

```bash
python scripts/sync_cnstock_data.py daily-basic --trade-date 2026-08-07
```

按标的补齐前复权日线或周线：

```bash
python scripts/sync_cnstock_data.py bars \
  --symbols 600519.SH 000001.SZ 300750.SZ \
  --start 2020-01-01 \
  --end 2026-08-08 \
  --timeframe 1D \
  --provider auto
```

`auto` 会先使用 Tushare，失败时自动改用 AkShare。也可以明确指定 `--provider tushare` 或 `--provider akshare`。查看本地覆盖情况：

```bash
python scripts/sync_cnstock_data.py coverage
```

同步结果分别保存在 `qd_cnstock_instruments`、`qd_cnstock_trade_calendar`、`qd_cnstock_daily_basic`、`qd_cnstock_bars` 和 `qd_cnstock_cache_ranges`。回测请求只有在本地缓存声明覆盖整个时间区间时才直接读取本地数据，避免把不完整的数据误当成完整历史。

## 运行模拟分析

从项目根目录执行：

```bash
cd backend_api_python
python scripts/run_cnstock_paper_analysis.py \
  --symbol 600519.SH \
  --start 2024-01-01 \
  --end 2026-08-08 \
  --capital 100000 \
  --output reports/600519-paper.json
```

默认策略是 A 股多头双均线基线：20 日均线高于 60 日均线时模拟 95% 仓位，否则保持现金。参数可以通过 `--fast-period`、`--slow-period` 和 `--target-pct` 修改。

输出包含总收益、基准收益、超额收益、年化收益、最大回撤、Sharpe、胜率、成交次数、当前模拟状态、最近一次模拟成交和数据来源。手续费与滑点是统一仿真假设；当前没有单独建模 A 股卖出印花税、涨跌停无法成交和 T+1 卖出限制，因此分析结果不能视为实盘收益承诺。

策略源码示例位于 `docs/examples/tushare_cnstock_dual_ma_paper.py`。后续定时提醒可以直接周期性调用同一个分析入口，再读取 `simulatedState`、`latestExecution` 和指标摘要决定是否发送通知。
