"""Price action: well-known chart and candle patterns, as True or False for each day.

The patterns are shown for information and do not count in the signal. In our own test
(research/README.md) none of them earned more than simply holding the same stocks.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from . import smart_money
from .technical import YEAR, rsi


@dataclass(frozen=True)
class Pattern:
    name: str
    meaning: str
    lesson: str  # what the test in research/ showed


PATTERNS = {
    "year_high": Pattern(
        "New 52-week high",
        "The price closed at its highest level in a year.",
        "Buying it and selling after a 20% fall had smaller losses, but earned less than holding.",
    ),
    "breakout": Pattern(
        "Breakout",
        "The price closed at its highest level in 55 trading days.",
        "Trading every breakout earned far less than holding.",
    ),
    "higher_highs": Pattern(
        "Higher highs and higher lows",
        "The highs and lows of the last 20 days are above those of the 20 days before.",
        "Holding only during this pattern earned less than holding all the time.",
    ),
    "dip": Pattern(
        "Dip in an uptrend",
        "The price fell sharply for a few days but is still above its 200-day average.",
        "Buying these dips earned almost nothing after costs from 2015.",
    ),
    "engulfing": Pattern(
        "Bullish engulfing candle",
        "A rising day covered the whole range between the previous day's open and close.",
        "Buying it for 5 days earned almost nothing after costs.",
    ),
    "hammer": Pattern(
        "Hammer candle",
        "After a fall, the price dropped during the day but recovered before the close.",
        "Buying it for 5 days earned almost nothing or lost money after costs.",
    ),
}


SMART_MONEY = {
    "structure": Pattern(
        "Break of structure (smart money)",
        "The price closed above its last swing high after a falling phase.",
        "The stocks did slightly worse than average over the next month in most markets.",
    ),
    "sweep": Pattern(
        "Liquidity sweep (smart money)",
        "The price fell below its last swing low and closed back above it.",
        "The stocks beat the average in India, but not in the US, Germany or funds since 2015.",
    ),
    "gap": Pattern(
        "Fair value gap (smart money)",
        "The price came back into a gap left by a strong rise, and the gap held.",
        "The stocks did about as well as any others, so it gave no advantage.",
    ),
    "block": Pattern(
        "Order block (smart money)",
        "The price came back to the last falling day before a breakout, and that level held.",
        "The stocks did slightly worse than average over the next month in most markets.",
    ),
}


def detect(prices: pd.DataFrame) -> pd.DataFrame:
    """Find each pattern on each day. `prices` needs Open, High, Low and Close."""
    open_, high, low, close = (prices[k] for k in ("Open", "High", "Low", "Close"))
    before_open, before_close = open_.shift(1), close.shift(1)
    top, bottom = high.rolling(20).max(), low.rolling(20).min()
    body = (close - open_).abs()
    upper_wick = high - open_.combine(close, max)
    lower_wick = open_.combine(close, min) - low
    return pd.DataFrame(
        {
            "year_high": close >= close.rolling(YEAR).max(),
            "breakout": close >= close.rolling(55).max(),
            "higher_highs": (top > top.shift(20)) & (bottom > bottom.shift(20)),
            "dip": (rsi(close, 2) < 10) & (close > close.rolling(200).mean()),
            "engulfing": (before_close < before_open)
            & (close > open_)
            & (close >= before_open)
            & (open_ <= before_close),
            "hammer": (body > 0)
            & (lower_wick > 2 * body)
            & (upper_wick < body)
            & (close < close.rolling(10).mean()),
        }
    )


def recent(prices: pd.DataFrame, days: int = 5) -> list[dict]:
    """The patterns seen in the last few trading days, newest first."""
    if not {"Open", "High", "Low", "Close"} <= set(prices.columns):
        return []
    smart = smart_money.detect(prices)
    smart["structure"] &= ~smart["structure"].shift(1, fill_value=False)  # only the day it turns
    seen = detect(prices).join(smart[list(SMART_MONEY)]).tail(days)
    found = [
        {
            "name": pattern.name,
            "date": seen.index[seen[key]][-1].date().isoformat(),
            "meaning": pattern.meaning,
            "tested": pattern.lesson,
        }
        for key, pattern in {**PATTERNS, **SMART_MONEY}.items()
        if seen[key].any()
    ]
    return sorted(found, key=lambda p: p["date"], reverse=True)
