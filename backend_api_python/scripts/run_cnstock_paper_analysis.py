"""Run a no-broker A-share Strategy API V2 simulation and print its analysis."""

from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta
import json
from pathlib import Path
import sys
from typing import Any

from dotenv import load_dotenv


BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))
load_dotenv(BACKEND_ROOT / ".env", override=False)

from app.data_sources.tushare_cn import normalize_tushare_symbol  # noqa: E402
from app.services.strategy_v2 import StrategyV2BacktestService  # noqa: E402


def build_strategy_code(symbol: str) -> str:
    ts_code = normalize_tushare_symbol(symbol)
    if not ts_code:
        raise ValueError(f"Invalid A-share symbol: {symbol}")
    instrument = f"CNStock:{ts_code}"
    return f'''\
def initialize(context):
    g.symbol = "{instrument}"
    context.set_universe([g.symbol])
    context.set_benchmark(g.symbol)
    context.subscribe(frequency="1d")
    context.set_warmup(90)
    context.set_metadata(name="A-share dual MA paper analysis", live_trading=False)

def handle_data(context, data):
    fast_period = int(context.params.get("fast_period", 20))
    slow_period = int(context.params.get("slow_period", 60))
    target_pct = float(context.params.get("target_pct", 0.95))
    bars = get_history(slow_period + 2, "1d", "close", g.symbol)
    if len(bars) < slow_period + 1:
        return
    close = bars["close"]
    fast = float(close.tail(fast_period).mean())
    slow = float(close.tail(slow_period).mean())
    order_target_percent(
        g.symbol,
        target_pct if fast > slow else 0.0,
        reason="dual_ma_regime",
    )
'''


def summarize_result(result: dict[str, Any], *, symbol: str) -> dict[str, Any]:
    positions = result.get("positions") or {}
    open_position = next(
        (
            value
            for value in positions.values()
            if abs(float((value or {}).get("amount") or 0.0)) > 1e-12
        ),
        None,
    )
    executions = result.get("executions") or []
    latest_execution = executions[-1] if executions else None
    return {
        "mode": "paper-analysis",
        "liveTrading": False,
        "symbol": normalize_tushare_symbol(symbol),
        "providerPriority": [
            "postgresql_cache",
            "tushare",
            "akshare",
            "twelve_data",
            "tencent",
            "yfinance",
        ],
        "resultStatus": result.get("resultStatus"),
        "simulatedState": "long" if open_position else "cash",
        "metrics": {
            "totalReturnPct": result.get("totalReturn"),
            "benchmarkReturnPct": result.get("benchmarkTotalReturn"),
            "excessReturnPct": result.get("excessReturn"),
            "annualizedReturnPct": result.get("annualizedReturn"),
            "maxDrawdownPct": result.get("maxDrawdown"),
            "sharpeRatio": result.get("sharpeRatio"),
            "winRatePct": result.get("winRate"),
            "totalTrades": result.get("totalTrades"),
            "totalExecutions": result.get("totalExecutions"),
            "totalCommission": result.get("totalCommission"),
            "finalEquity": result.get("finalEquity"),
        },
        "latestExecution": latest_execution,
        "dataProvenance": result.get("dataProvenance"),
        "executionAssumptions": result.get("executionAssumptions"),
        "audit": result.get("audit"),
    }


def run_analysis(
    *,
    symbol: str,
    start_date: datetime,
    end_date: datetime,
    initial_capital: float,
    fast_period: int,
    slow_period: int,
    target_pct: float,
    commission: float,
    slippage: float,
    service: StrategyV2BacktestService | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    if fast_period >= slow_period:
        raise ValueError("fast_period must be smaller than slow_period")
    engine = service or StrategyV2BacktestService(
        data_source="cnstock_multi_source_router",
    )
    _, result = engine.run(
        user_id=1,
        code=build_strategy_code(symbol),
        start_date=start_date,
        end_date=end_date,
        initial_capital=initial_capital,
        commission=commission,
        slippage=slippage,
        params={
            "fast_period": fast_period,
            "slow_period": slow_period,
            "target_pct": target_pct,
        },
        persist=False,
        strategy_name="A-share dual MA paper analysis",
    )
    return summarize_result(result, symbol=symbol), result


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    today = date.today()
    parser = argparse.ArgumentParser(
        description="Run an A-share paper strategy analysis without placing orders.",
    )
    parser.add_argument("--symbol", default="600519.SH", help="A-share code, e.g. 600519.SH")
    parser.add_argument("--start", default=(today - timedelta(days=730)).isoformat())
    parser.add_argument("--end", default=today.isoformat())
    parser.add_argument("--capital", type=float, default=100_000.0)
    parser.add_argument("--fast-period", type=int, default=20)
    parser.add_argument("--slow-period", type=int, default=60)
    parser.add_argument("--target-pct", type=float, default=0.95)
    parser.add_argument("--commission", type=float, default=0.0005)
    parser.add_argument("--slippage", type=float, default=0.001)
    parser.add_argument("--output", type=Path, help="Optional path for the full JSON report")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    start = datetime.strptime(args.start, "%Y-%m-%d")
    end = datetime.strptime(args.end, "%Y-%m-%d").replace(hour=23, minute=59, second=59)
    summary, result = run_analysis(
        symbol=args.symbol,
        start_date=start,
        end_date=end,
        initial_capital=args.capital,
        fast_period=args.fast_period,
        slow_period=args.slow_period,
        target_pct=args.target_pct,
        commission=args.commission,
        slippage=args.slippage,
    )
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps({"summary": summary, "result": result}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
