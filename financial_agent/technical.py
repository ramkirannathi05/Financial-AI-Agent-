"""Technical analysis: indicators, and a score from -1 (bearish) to +1 (bullish) for each day.

Every score uses only data up to its own day, so the same code gives today's signal
and the history that the backtest replays.
"""

from __future__ import annotations

import pandas as pd

YEAR, HALF_YEAR, MONTH = 252, 126, 21

WEIGHTS = {
    "Long-term trend": 0.25,
    "Trend direction": 0.15,
    "Momentum (12 months)": 0.20,
    "Strength vs market": 0.15,
    "MACD": 0.15,
    "RSI": 0.10,
}


def rsi(close: pd.Series, window: int = 14) -> pd.Series:
    """Relative Strength Index with Wilder's smoothing."""
    change = close.diff()
    gain = change.clip(lower=0).ewm(alpha=1 / window, adjust=False, min_periods=window).mean()
    loss = -change.clip(upper=0).ewm(alpha=1 / window, adjust=False, min_periods=window).mean()
    total = gain + loss
    # A price that did not move at all has no direction, which is the neutral value 50.
    return (100 * gain / total.where(total > 0)).where(total != 0, 50.0)


def macd(close: pd.Series) -> pd.DataFrame:
    """MACD (12, 26, 9)."""
    line = close.ewm(span=12, adjust=False).mean() - close.ewm(span=26, adjust=False).mean()
    signal = line.ewm(span=9, adjust=False).mean()
    out = pd.DataFrame({"macd": line, "signal": signal, "histogram": line - signal})
    return out.where(close.expanding().count() >= 35)


def indicators(close: pd.Series, benchmark: pd.Series | None = None) -> pd.DataFrame:
    frame = pd.DataFrame({"close": close})
    frame["sma50"] = close.rolling(50).mean()
    frame["sma200"] = close.rolling(200).mean()
    frame["rsi"] = rsi(close)
    frame = frame.join(macd(close))
    frame["daily_move"] = close.diff().rolling(20).std()
    # 12-month momentum leaves out the latest month, which tends to reverse.
    frame["momentum"] = close.shift(MONTH) / close.shift(YEAR) - 1
    frame["return_6m"] = close / close.shift(HALF_YEAR) - 1
    if benchmark is None:
        frame["relative"] = float("nan")
    else:
        index = benchmark.reindex(close.index, method="ffill")
        frame["relative"] = frame["return_6m"] - (index / index.shift(HALF_YEAR) - 1)
    return frame


def scores(ind: pd.DataFrame) -> pd.DataFrame:
    """Turn indicators into scores. A missing indicator stays missing, it is not a zero."""
    out = pd.DataFrame(index=ind.index)
    out["Long-term trend"] = (ind["close"] / ind["sma200"] - 1) / 0.10
    out["Trend direction"] = (ind["sma50"] / ind["sma200"] - 1) / 0.05
    out["Momentum (12 months)"] = ind["momentum"] / 0.30
    out["Strength vs market"] = ind["relative"] / 0.15
    out["MACD"] = ind["histogram"] / (0.5 * ind["daily_move"].where(ind["daily_move"] > 0))
    # RSI only speaks at the extremes: oversold is a plus, overbought a minus.
    oversold = (30 - ind["rsi"]).clip(lower=0)
    overbought = (ind["rsi"] - 70).clip(lower=0)
    out["RSI"] = (oversold - overbought) / 15
    return out.clip(-1, 1)


def total(score_frame: pd.DataFrame, min_coverage: float = 0.6) -> pd.Series:
    """Weighted average of the available scores, or NaN on days with too little data."""
    weights = pd.Series(WEIGHTS)
    available = score_frame.notna().mul(weights).sum(axis=1)
    weighted = score_frame.mul(weights).sum(axis=1)
    return (weighted / available.where(available > 0)).where(available >= min_coverage)


def explain(ind: pd.Series, benchmark_name: str | None) -> dict[str, str]:
    """One plain sentence for each score, from the latest day's indicators."""
    text = {}
    gap = ind["close"] / ind["sma200"] - 1
    text["Long-term trend"] = f"Price is {_side(gap)} its 200-day average."
    gap = ind["sma50"] / ind["sma200"] - 1
    text["Trend direction"] = f"The 50-day average is {_side(gap)} the 200-day average."
    text["Momentum (12 months)"] = (
        f"The price changed {ind['momentum']:+.1%} over the past year, leaving out the last month."
    )
    text["Strength vs market"] = (
        f"Over 6 months the stock did {abs(ind['relative']):.1%} "
        f"{'better' if ind['relative'] >= 0 else 'worse'} than the {benchmark_name}."
    )
    text["MACD"] = (
        "Short-term momentum is rising (MACD above its signal line)."
        if ind["histogram"] > 0
        else "Short-term momentum is falling (MACD below its signal line)."
    )
    state = "overbought" if ind["rsi"] > 70 else "oversold" if ind["rsi"] < 30 else "neutral"
    text["RSI"] = f"RSI is {ind['rsi']:.0f}, which is {state}."
    return text


def risk(close: pd.Series) -> dict[str, float]:
    """Yearly volatility and the deepest fall from a peak, both over the last year."""
    year = close.tail(YEAR)
    return {
        "volatility": float(year.pct_change().std() * YEAR**0.5),
        "max_drawdown": float((year / year.cummax() - 1).min()),
    }


def _side(gap: float) -> str:
    return f"{abs(gap):.1%} {'above' if gap >= 0 else 'below'}"
