# Tushare A 股模拟策略分析

当前实现只做研究、回测和模拟持仓分析，不连接券商，也不会提交真实订单。

## 配置

在 `backend_api_python/.env` 中配置：

```dotenv
SHOW_CN_STOCK=true
TUSHARE_TOKEN=你的_Tushare_Token
TUSHARE_ENABLED=true
TUSHARE_ADJ=qfq
```

也可以在管理员设置页的 **Data Sources** 中填写 `Tushare Pro Token`。Token 只保存在后端环境配置中，不应提交到 Git。

日线和周线优先使用 Tushare Pro；Tushare 未配置或请求失败时，仍会依次尝试 Twelve Data、腾讯、yfinance 和 AkShare。分钟线暂时沿用现有数据源，不使用 Tushare。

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
