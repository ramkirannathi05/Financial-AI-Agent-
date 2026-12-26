"""Smart money concepts, written as exact rules for daily prices.

Traders draw these by eye, so there is no single official version. These rules follow the
common definitions. A swing point only counts once the days after it have confirmed it, so
no rule looks into the future.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

SWING = 3  # a swing high is the highest of this many days before and after it
GAP_LIFE = 20  # days a fair value gap stays valid
BLOCK_LIFE = 60  # days an order block stays valid


def detect(prices: pd.DataFrame) -> pd.DataFrame:
    """Return bullish smart money signals for each day.

    structure  the last break of structure was upwards
    sweep      liquidity sweep: fell below the last swing low, closed back above it
    gap        first return into a bullish fair value gap that holds
    block      first return into a bullish order block that holds
    discount   price is in the lower half of the last swing range
    """
    open_, high, low, close = (prices[k].to_numpy(float) for k in ("Open", "High", "Low", "Close"))
    width = 2 * SWING + 1
    swing_high = _confirmed(prices["High"], prices["High"].rolling(width).max())
    swing_low = _confirmed(prices["Low"], prices["Low"].rolling(width).min())
    atr = (prices["High"] - prices["Low"]).rolling(14).mean().to_numpy()

    days = len(close)
    out = {k: np.zeros(days, bool) for k in ("structure", "sweep", "gap", "block", "discount")}
    up = False
    broken_high = broken_low = np.nan  # each swing point can be broken only once
    gap: tuple[float, float, int] | None = None  # bottom, top, day
    block: tuple[float, float, int] | None = None
    away = False
    for i in range(2, days):
        top, bottom = swing_high[i - 1], swing_low[i - 1]
        out["sweep"][i] = low[i] < bottom < close[i]

        if gap and (close[i] < gap[0] or i - gap[2] > GAP_LIFE):
            gap = None
        if gap and low[i] <= gap[1]:
            out["gap"][i], gap = True, None
        if low[i] - high[i - 2] > 0.25 * atr[i]:
            gap = (high[i - 2], low[i], i)

        if block and (close[i] < block[0] or i - block[2] > BLOCK_LIFE):
            block = None
        if block and low[i] > block[1]:
            away = True
        elif block and away:
            out["block"][i], block = True, None

        if close[i] > top and top != broken_high:
            up, broken_high = True, top
            # The order block is the last falling day before the break.
            falling = np.flatnonzero(close[max(0, i - 20) : i] < open_[max(0, i - 20) : i])
            if falling.size:
                j = max(0, i - 20) + falling[-1]
                # Price has to leave the block before it can return to it.
                block, away = (low[j], high[j], i), low[i] > high[j]
        elif close[i] < bottom and bottom != broken_low:
            up, broken_low = False, bottom
        out["structure"][i] = up
        out["discount"][i] = close[i] < (top + bottom) / 2
    return pd.DataFrame(out, index=prices.index)


def _confirmed(values: pd.Series, extreme: pd.Series) -> np.ndarray:
    """The latest swing point that was already confirmed on each day."""
    middle = values.shift(SWING)
    return middle.where(middle == extreme).ffill().to_numpy(float)
