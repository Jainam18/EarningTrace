#!/usr/bin/env python3
"""Normalize SEC companyfacts into v1 canonical FinancialFact records.

Deterministic only — no LLM.

Examples:
  python scripts/normalize_companyfacts.py \\
    --companyfacts data/raw/sec/AAPL/2017/companyfacts.json \\
    --fiscal-year 2017 --fiscal-period FY

  python scripts/normalize_companyfacts.py \\
    --companyfacts data/raw/sec/AAPL/2017/companyfacts.json \\
    --fiscal-year 2017 --fiscal-period Q4 \\
    --period-end 2017-09-30 \\
    --out data/normalized/AAPL/FY2017.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from earningstrace.normalization.normalize import normalize_companyfacts


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Normalize SEC company facts (v1 metrics).")
    p.add_argument("--companyfacts", type=Path, required=True, help="Path to companyfacts.json")
    p.add_argument("--fiscal-year", type=int, required=True)
    p.add_argument(
        "--fiscal-period",
        choices=["FY", "Q1", "Q2", "Q3", "Q4"],
        default="FY",
    )
    p.add_argument(
        "--period-end",
        default=None,
        help="Optional ISO date (YYYY-MM-DD). Inferred when omitted.",
    )
    p.add_argument(
        "--metrics-config",
        type=Path,
        default=ROOT / "config" / "metrics_v1.yaml",
    )
    p.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Optional output JSON path (default: stdout)",
    )
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    result = normalize_companyfacts(
        args.companyfacts,
        fiscal_year=args.fiscal_year,
        fiscal_period=args.fiscal_period,
        period_end=args.period_end,
        metrics_config=args.metrics_config,
    )
    payload = result.to_dict()
    text = json.dumps(payload, indent=2, sort_keys=True) + "\n"

    resolved = sum(1 for f in result.facts if f.status == "RESOLVED")
    unresolved = sum(1 for f in result.facts if f.status == "UNRESOLVED")
    print(
        f"Normalized {args.companyfacts} "
        f"FY{args.fiscal_year} {args.fiscal_period}: "
        f"{resolved} resolved, {unresolved} unresolved",
        file=sys.stderr,
    )

    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
        print(f"Wrote {args.out}", file=sys.stderr)
    else:
        sys.stdout.write(text)
    return 0 if unresolved == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
