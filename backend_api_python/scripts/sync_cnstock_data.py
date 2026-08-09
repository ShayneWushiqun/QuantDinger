"""Synchronize Tushare/AkShare A-share data into the local PostgreSQL cache."""

from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta
import json
from pathlib import Path
import sys

from dotenv import load_dotenv

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))
load_dotenv(BACKEND_ROOT / ".env", override=False)

from app.services.cnstock_data_sync import CNStockDataSyncService  # noqa: E402


def _date(value: str) -> date:
    return datetime.strptime(value, "%Y-%m-%d").date()


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    today = date.today()
    parser = argparse.ArgumentParser(description="Sync A-share research data into PostgreSQL")
    parser.add_argument(
        "dataset",
        choices=("reference", "daily-basic", "bars", "coverage"),
    )
    parser.add_argument("--start", default=(today - timedelta(days=365)).isoformat())
    parser.add_argument("--end", default=today.isoformat())
    parser.add_argument("--trade-date", default=today.isoformat())
    parser.add_argument("--symbols", nargs="*", default=[])
    parser.add_argument("--timeframe", choices=("1D", "1W"), default="1D")
    parser.add_argument("--provider", choices=("auto", "tushare", "akshare"), default="auto")
    parser.add_argument("--include-delisted", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    service = CNStockDataSyncService()
    if args.dataset == "reference":
        result = service.sync_reference(
            start_date=_date(args.start),
            end_date=_date(args.end),
            include_delisted=args.include_delisted,
        )
    elif args.dataset == "daily-basic":
        result = service.sync_daily_basic(trade_date=_date(args.trade_date))
    elif args.dataset == "bars":
        if not args.symbols:
            raise SystemExit("bars requires at least one --symbols value")
        result = service.sync_bars(
            symbols=args.symbols,
            start_date=_date(args.start),
            end_date=_date(args.end),
            timeframe=args.timeframe,
            provider=args.provider,
        )
    else:
        result = service.coverage()
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
