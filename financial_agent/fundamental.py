"""Fundamental analysis: score a company's valuation, growth, profitability and balance sheet.

Each figure is placed on a line between fixed points, for example a P/E of 25 scores 0 and
a P/E of 10 scores +1. The points are rules of thumb, chosen by hand and listed here.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Rule:
    group: str
    name: str
    weight: float
    points: tuple[tuple[float, float], ...]
    text: str


RULES = {
    "pe": Rule("Valuation", "P/E ratio", 0.20,
               ((10, 1), (18, 0.3), (25, 0), (40, -0.7), (60, -1)),
               "The share costs {:.1f} times yearly earnings."),
    "peg": Rule("Valuation", "PEG ratio", 0.08,
                ((0.8, 1), (1.5, 0.3), (2, 0), (3, -1)),
                "P/E divided by expected growth is {:.2f} (below 1.5 is attractive)."),
    "fcf_yield": Rule("Valuation", "Free cash flow yield", 0.12,
                      ((-0.02, -1), (0, -0.7), (0.03, 0), (0.08, 1)),
                      "Free cash flow is {:.1%} of the company's market value."),
    "revenue_growth": Rule("Growth", "Revenue growth", 0.15,
                           ((-0.10, -1), (0, -0.3), (0.05, 0.1), (0.20, 1)),
                           "Revenue changed {:+.1%} from a year earlier."),
    "earnings_growth": Rule("Growth", "Earnings growth", 0.13,
                            ((-0.25, -1), (0, -0.2), (0.10, 0.3), (0.30, 1)),
                            "Earnings changed {:+.1%} from a year earlier."),
    "roe": Rule("Profitability", "Return on equity", 0.12,
                ((0, -1), (0.08, 0), (0.20, 1)),
                "The company earns {:.1%} a year on shareholders' money."),
    "margin": Rule("Profitability", "Net profit margin", 0.08,
                   ((-0.05, -1), (0, -0.5), (0.08, 0.2), (0.20, 1)),
                   "{:.1%} of revenue is left as profit."),
    "debt_to_equity": Rule("Balance sheet", "Debt to equity", 0.08,
                           ((0.3, 1), (1, 0.2), (2, -0.5), (4, -1)),
                           "Debt is {:.2f} times shareholders' equity."),
    "current_ratio": Rule("Balance sheet", "Current ratio", 0.04,
                          ((0.6, -1), (1, -0.2), (1.5, 0.4), (2, 0.8)),
                          "Short-term assets cover short-term bills {:.2f} times."),
}  # fmt: skip


def metrics(info: dict) -> dict[str, float | None]:
    """Pick the figures to score out of Yahoo's company data. Unusable figures become None."""
    get = lambda key: _number(info.get(key))  # noqa: E731
    out: dict[str, float | None] = dict.fromkeys(RULES)

    # Expected earnings first. If only past earnings exist, use those.
    forward, trailing = get("forwardPE"), get("trailingPE")
    out["pe"] = next((v for v in (forward, trailing) if v is not None and v > 0), None)
    peg = get("trailingPegRatio")
    out["peg"] = peg if peg is not None and peg > 0 else None
    out["revenue_growth"] = get("revenueGrowth")
    out["earnings_growth"] = get("earningsGrowth")
    out["roe"] = get("returnOnEquity")
    out["margin"] = get("profitMargins")

    # A bank's debt is its raw material, so these figures say nothing about its health.
    if info.get("sector") != "Financial Services":
        debt = get("debtToEquity")
        out["debt_to_equity"] = debt / 100 if debt is not None else None  # Yahoo sends percent
        out["current_ratio"] = get("currentRatio")
        cash, value = get("freeCashflow"), get("marketCap")
        same_currency = info.get("financialCurrency") == info.get("currency")
        if cash is not None and value and same_currency:
            out["fcf_yield"] = cash / value
    return out


def score(values: dict[str, float | None], loss_making: bool = False) -> dict[str, float]:
    """Score each available figure from -1 (weak) to +1 (strong)."""
    result = {}
    for key, rule in RULES.items():
        value = values.get(key)
        if value is not None:
            xs, ys = zip(*rule.points, strict=True)
            result[key] = float(np.interp(value, xs, ys))
    if loss_making and "pe" not in result:
        result["pe"] = -1.0  # no earnings to value the share by
    return result


def is_loss_making(info: dict) -> bool:
    eps = [_number(info.get(k)) for k in ("forwardEps", "trailingEps")]
    known = [e for e in eps if e is not None]
    return bool(known) and all(e <= 0 for e in known)


def total(result: dict[str, float], min_coverage: float = 0.5) -> tuple[float | None, float]:
    """Return (weighted average, share of the total weight that had data)."""
    coverage = sum(RULES[k].weight for k in result)
    if coverage < min_coverage:
        return None, coverage
    return sum(RULES[k].weight * s for k, s in result.items()) / coverage, coverage


def explain(key: str, value: float | None) -> str:
    if value is None:
        return "The company makes a loss, so there are no earnings to value the share by."
    return RULES[key].text.format(value)


def _number(value: object) -> float | None:
    """Yahoo sometimes sends None, 'Infinity' or a string instead of a number."""
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None
