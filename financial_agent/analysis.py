"""Combine both analyses into one BUY, HOLD or SELL signal with its reasons."""

from __future__ import annotations

from dataclasses import asdict, dataclass

import pandas as pd

from . import DISCLAIMER, fundamental, patterns, technical
from .data import StockData

BUY_ABOVE = 0.25
SELL_BELOW = -0.25


@dataclass(frozen=True)
class Reason:
    side: str  # "Technical" or "Fundamental"
    group: str
    name: str
    score: float  # -1 to +1
    impact: float  # points this reason adds to the total score
    text: str


@dataclass
class Analysis:
    symbol: str
    name: str
    currency: str
    price: float
    as_of: str
    signal: str  # "BUY", "HOLD", "SELL" or "NO SIGNAL"
    score: float | None
    technical_score: float | None
    fundamental_score: float | None
    confidence: str
    reasons: list[Reason]
    performance: dict[str, float]
    risk: dict[str, float]
    analysts: dict
    news: list[dict]
    patterns: list[dict]
    market: str | None
    summary: str = ""

    def to_dict(self) -> dict:
        return {**asdict(self), "disclaimer": DISCLAIMER}


def analyse(data: StockData, technical_weight: float = 0.5) -> Analysis:
    close = data.prices["Close"]
    ind = technical.indicators(close, data.benchmark)
    tech_frame = technical.scores(ind)
    tech_now = tech_frame.iloc[-1].dropna()
    tech_total = _none_if_nan(technical.total(tech_frame).iloc[-1])

    values = fundamental.metrics(data.info)
    fund_now = fundamental.score(values, fundamental.is_loss_making(data.info))
    fund_total, fund_coverage = fundamental.total(fund_now)

    total = None
    if tech_total is not None and fund_total is not None:
        total = technical_weight * tech_total + (1 - technical_weight) * fund_total

    tech_text = technical.explain(ind.iloc[-1], data.benchmark_name)
    tech_coverage = sum(technical.WEIGHTS[k] for k in tech_now.index)
    reasons = [
        Reason(
            "Technical",
            "Price",
            name,
            float(s),
            technical_weight * technical.WEIGHTS[name] * float(s) / tech_coverage,
            tech_text[name],
        )
        for name, s in tech_now.items()
    ] + [
        Reason(
            "Fundamental",
            fundamental.RULES[k].group,
            fundamental.RULES[k].name,
            s,
            (1 - technical_weight) * fundamental.RULES[k].weight * s / fund_coverage,
            fundamental.explain(k, values[k]),
        )
        for k, s in fund_now.items()
    ]
    reasons.sort(key=lambda r: abs(r.impact), reverse=True)

    result = Analysis(
        symbol=data.symbol,
        name=data.name,
        currency=data.currency,
        price=float(close.iloc[-1]),
        as_of=close.index[-1].date().isoformat(),
        signal=signal_for(total),
        score=total,
        technical_score=tech_total,
        fundamental_score=fund_total,
        confidence=confidence(tech_total, fund_total, min(tech_coverage, fund_coverage)),
        reasons=reasons,
        performance=performance(close),
        risk=technical.risk(close),
        analysts={
            "rating": data.info.get("recommendationKey"),
            "count": data.info.get("numberOfAnalystOpinions"),
            "target_price": data.info.get("targetMeanPrice"),
        },
        news=data.news,
        patterns=patterns.recent(data.prices),
        market=market_state(data),
    )
    result.summary = summarise(result)
    return result


def signal_for(score: float | None) -> str:
    if score is None:
        return "NO SIGNAL"
    if score >= BUY_ABOVE:
        return "BUY"
    if score <= SELL_BELOW:
        return "SELL"
    return "HOLD"


def confidence(tech: float | None, fund: float | None, coverage: float) -> str:
    """How well the evidence agrees. This is not a probability of making money."""
    if tech is None or fund is None:
        return "None"
    if tech * fund < 0 and min(abs(tech), abs(fund)) > 0.1:
        return "Low"
    if coverage >= 0.8 and signal_for(tech) == signal_for(fund):
        return "High"
    return "Medium"


def market_state(data: StockData) -> str | None:
    """Is the home index above its 200-day average? Large falls mostly happen below it."""
    if data.benchmark is None or len(data.benchmark) < 200:
        return None
    gap = float(data.benchmark.iloc[-1] / data.benchmark.tail(200).mean() - 1)
    where = "above" if gap >= 0 else "below"
    advice = "a calmer phase" if gap >= 0 else "a riskier phase for all stocks"
    return (
        f"The {data.benchmark_name} is {abs(gap):.1%} {where} its 200-day average, "
        f"which has usually been {advice}."
    )


def performance(close: pd.Series) -> dict[str, float]:
    """Change in price, dividends included, over common periods that the history covers."""
    last = close.index[-1]
    starts = {
        "1 month": last - pd.DateOffset(months=1),
        "6 months": last - pd.DateOffset(months=6),
        "1 year": last - pd.DateOffset(years=1),
        "3 years": last - pd.DateOffset(years=3),
    }
    return {
        label: float(close.iloc[-1] / close.loc[:start].iloc[-1] - 1)
        for label, start in starts.items()
        if close.index[0] <= start
    }


def summarise(a: Analysis) -> str:
    """Explain the signal in plain words, without any AI model."""
    if a.score is None:
        missing = [
            side
            for side, value in (
                ("price history", a.technical_score),
                ("company figures", a.fundamental_score),
            )
            if value is None
        ]
        text = f"There is no signal for {a.name}: not enough {' and '.join(missing)}."
        if a.fundamental_score is None:
            text += " Yahoo Finance sometimes holds these back, so try again in a few minutes."
        return text
    parts = [
        f"{a.name} gets a {a.signal} signal with a score of {a.score:+.2f} "
        f"on a scale from -1 to +1. The price chart looks {_mood(a.technical_score)} "
        f"and the company figures look {_mood(a.fundamental_score)}."
    ]
    if a.confidence == "Low":
        parts.append("The two sides disagree, so treat this signal with care.")
    good = [r for r in a.reasons if r.impact > 0.01][:2]
    bad = [r for r in a.reasons if r.impact < -0.01][:2]
    if good:
        parts.append("Main points in favour: " + " ".join(r.text for r in good))
    if bad:
        parts.append("Main points against: " + " ".join(r.text for r in bad))
    return " ".join(parts)


def _mood(score: float | None) -> str:
    return {"BUY": "strong", "SELL": "weak"}.get(signal_for(score), "mixed")


def _none_if_nan(value: float) -> float | None:
    return None if pd.isna(value) else float(value)
