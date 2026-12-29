"""Command line entry point for ub04check."""

from __future__ import annotations

import argparse
import datetime as dt
import sys
from typing import List, Optional, Sequence

from . import __version__
from .check import ERROR, WARNING, ClaimError, build_report, parse_date, read_rows
from .render import build_html, render_csv, render_json, render_text

FAIL_LEVELS = ("error", "warning", "never")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ub04check",
        description="Check a facility claim file for the field problems that bounce a UB-04.",
    )
    parser.add_argument("claims", nargs="?", help="CSV file of claims, one row per revenue line")
    parser.add_argument("--as-of", dest="as_of", metavar="YYYY-MM-DD",
                        help="treat this date as today (default: the real today)")
    parser.add_argument("--format", choices=("text", "json", "csv"), default="text",
                        help="what to print to stdout (default: text)")
    parser.add_argument("--html", metavar="PATH",
                        help="also write a self-contained HTML dashboard to PATH")
    parser.add_argument("--fail-on", choices=FAIL_LEVELS, default="error",
                        help="exit 1 when a finding at this level exists (default: error)")
    parser.add_argument("--quiet", action="store_true",
                        help="print nothing on success, only the exit code")
    parser.add_argument("--version", action="version", version=f"ub04check {__version__}")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.claims:
        parser.print_usage(sys.stderr)
        print("ub04check: error: a claims CSV is required", file=sys.stderr)
        return 2

    try:
        as_of = parse_date(args.as_of) if args.as_of else dt.date.today()
    except ValueError as exc:
        print(f"ub04check: error: {exc}", file=sys.stderr)
        return 2

    try:
        rows = read_rows(args.claims)
    except (OSError, ClaimError) as exc:
        print(f"ub04check: error: {exc}", file=sys.stderr)
        return 2

    report = build_report(rows, as_of=as_of)
    counts = report.counts()

    if not args.quiet:
        if args.format == "json":
            print(render_json(report))
        elif args.format == "csv":
            sys.stdout.write(render_csv(report))
        else:
            print(render_text(report))

    if args.html:
        try:
            with open(args.html, "w", encoding="utf-8") as handle:
                handle.write(build_html(report, source=args.claims))
        except OSError as exc:
            print(f"ub04check: error: could not write {args.html}: {exc}", file=sys.stderr)
            return 2
        if not args.quiet:
            print(f"\ndashboard written to {args.html}")

    if args.fail_on == "never":
        return 0
    if args.fail_on == "warning":
        return 1 if (counts.get(ERROR, 0) or counts.get(WARNING, 0)) else 0
    return 1 if counts.get(ERROR, 0) else 0


def run(argv: Optional[Sequence[str]] = None) -> int:
    """Alias kept for symmetry with __main__."""
    return main(argv)


def _unused(argv: Optional[List[str]] = None) -> None:  # pragma: no cover - typing only
    return None
