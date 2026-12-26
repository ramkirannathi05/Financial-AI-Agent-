"""Command line: python -m financial_agent "SAP" """

from __future__ import annotations

import argparse
import json
import sys

from . import DISCLAIMER
from .agent import AgentError, ask
from .analysis import Analysis, analyse
from .data import DataError, find_company, load_stock


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="financial_agent", description=__doc__)
    parser.add_argument("company", help="company name or ticker, for example SAP or AAPL")
    parser.add_argument("--ask", metavar="QUESTION", help="ask the AI analyst (needs an API key)")
    parser.add_argument("--json", action="store_true", help="print the full analysis as JSON")
    args = parser.parse_args(argv)
    try:
        result = analyse(load_stock(find_company(args.company)[0].symbol))
        if args.json:
            print(json.dumps(result.to_dict(), indent=2))
        else:
            print(render(result))
        if args.ask:
            print(f"\n{ask(args.ask, result)}")
    except (DataError, AgentError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


def render(a: Analysis) -> str:
    lines = [
        f"{a.name} ({a.symbol})   {a.price:,.2f} {a.currency}   {a.as_of}",
        f"Signal: {a.signal}   Confidence: {a.confidence}",
        "",
        a.summary,
        "",
        "Performance: " + "  ".join(f"{k} {v:+.1%}" for k, v in a.performance.items()),
        "",
    ]
    lines += [f"{r.score:+.2f}  {r.name:<22} {r.text}" for r in a.reasons]
    return "\n".join([*lines, "", DISCLAIMER])
