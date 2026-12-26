"""Replay the technical signal on the stock's own past and compare it with buy and hold.

Only the technical half can be tested: Yahoo gives today's company figures, not the
figures that were known on each past day, and using today's would be cheating.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from . import technical
from .analysis import BUY_ABOVE, SELL_BELOW
from .data import StockData


@dataclass
class Backtest:
    curve: pd.DataFrame  # growth of 1.00 for "Signal" and "Buy and hold"
    trades: int
    days_invested: float  # share of days, 0 to 1


def run(data: StockData, cost: float = 0.001) -> Backtest | None:
    """Buy on a BUY, sell on a SELL, otherwise keep the position. `cost` is paid per trade."""
    close = data.prices["Close"]
    score = technical.total(technical.scores(technical.indicators(close, data.benchmark)))
    first = score.first_valid_index()
    if first is None or len(score.loc[first:]) < technical.HALF_YEAR:
        return None

    score = score.loc[first:]
    wanted = pd.Series(float("nan"), index=score.index)
    wanted[score >= BUY_ABOVE] = 1.0
    wanted[score <= SELL_BELOW] = 0.0
    wanted = wanted.ffill().fillna(0.0)

    # The score is known after the close, so the position starts to earn a day later.
    held = wanted.shift(1).fillna(0.0)
    traded = held.diff().abs().fillna(0.0)
    daily = close.pct_change().loc[first:].fillna(0.0)
    daily.iloc[0] = 0.0  # both sides start from the close of the first day
    curve = pd.DataFrame(
        {
            "Signal": ((1 + daily * held) * (1 - cost * traded)).cumprod(),
            "Buy and hold": (1 + daily).cumprod(),
        }
    )
    return Backtest(curve, int(traded.sum()), float(held.mean()))
