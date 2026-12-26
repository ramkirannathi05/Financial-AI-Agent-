"""Test smart money concepts and combined signals: python research/combination_test.py

Each rule buys the stocks that show its signal, in equal parts and at most 10% in one stock.
Rules are chosen on 2001-2014 and checked on 2015-2026, and on Indian stocks, which played
no part in the choice. Trading rules and costs are the same as in strategy_test.py.
"""

from __future__ import annotations

import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

import strategy_test as base  # noqa: E402

from financial_agent import patterns, smart_money  # noqa: E402

HOLD_DAYS = 10
INDIA = """ACC AMBUJACEM ASIANPAINT AXISBANK BAJAJ-AUTO BAJFINANCE BHARATFORG BHARTIARTL BHEL BPCL
BRITANNIA CIPLA COLPAL DABUR DRREDDY EICHERMOT GAIL GRASIM HCLTECH HDFCBANK HEROMOTOCO HINDALCO
HINDPETRO HINDUNILVR ICICIBANK IDEA INFY IOC ITC JSWSTEEL KOTAKBANK LT LUPIN M&M MARUTI MRPL MTNL
NATIONALUM NTPC ONGC PNB RELIANCE SAIL SBIN SHREECEM SIEMENS SUNPHARMA TATACHEM TATACONSUM
TATAPOWER TATASTEEL TCS TITAN WIPRO ZEEL"""
GROUPS = {**base.GROUPS, "Indian stocks": ([f"{t}.NS" for t in INDIA.split()], "^BSESN", 12)}
PERIODS = {"old": base.CHOOSE, "new": base.CHECK}
EVERY = "Every stock, every day"
FIRST_DAY = {"Indian stocks": "2005-08-01"}  # Yahoo's Indian prices have large errors before


def load(name: str) -> tuple[pd.DataFrame, pd.Series]:
    tickers, index, _ = GROUPS[name]
    prices, level = base.download(name, tickers, index)
    start = FIRST_DAY.get(name)
    prices, level = prices.loc[start:], level.loc[start:]
    # A price that jumps by 40% and jumps back the next day is a data error.
    jump = prices["Close"].pct_change(fill_method=None)
    back = prices["Close"].shift(-1) / prices["Close"].shift(1) - 1
    wrong = (jump.abs() > 0.4) & (back.abs() < 0.15)
    for column in ("Open", "High", "Low", "Close"):
        prices[column] = prices[column].where(~wrong).ffill(limit=5)
    return prices, level


def signals(prices: pd.DataFrame, index: pd.Series) -> dict[str, pd.DataFrame]:
    """For each rule, on which days each stock should be held."""
    close, volume = prices["Close"], prices["Volume"]
    single = {s: prices.xs(s, axis=1, level=1) for s in close.columns}

    def every(detect) -> dict[str, pd.DataFrame]:
        found = {s: detect(p) for s, p in single.items()}
        names = next(iter(found.values())).columns
        return {k: pd.DataFrame({s: f[k] for s, f in found.items()}) for k in names}

    smart, chart = every(smart_money.detect), every(patterns.detect)
    trend = close > close.rolling(200).mean()
    momentum = close.shift(21) > close.shift(252)
    strength = (close / close.shift(126)).gt(index / index.shift(126), axis=0)
    macd = close.ewm(span=12).mean() - close.ewm(span=26).mean()
    rising = macd > macd.ewm(span=9).mean()
    calm = index > index.rolling(200).mean()
    market = close.notna().mul(calm, axis=0)
    structure = smart["structure"]
    entry = smart["sweep"] | smart["gap"] | smart["block"]
    candle = chart["engulfing"] | chart["hammer"]
    busy = volume > 1.5 * volume.rolling(50).mean()
    votes = sum(
        v.astype(int)
        for v in (trend, momentum, strength, rising, structure, chart["higher_highs"], market)
    )

    def lately(event: pd.DataFrame, days: int) -> pd.DataFrame:
        return event.astype(float).rolling(days, min_periods=1).max() > 0

    def hold(event: pd.DataFrame) -> pd.DataFrame:
        return lately(event, HOLD_DAYS)

    kinds = sum(lately(smart[k], 5).astype(int) for k in ("sweep", "gap", "block"))
    return {
        EVERY: close.notna(),
        "Liquidity sweep": hold(smart["sweep"]),
        "Fair value gap": hold(smart["gap"]),
        "Order block": hold(smart["block"]),
        "Break of structure": structure,
        "Two smart money signals together": hold(kinds >= 2),
        "Smart money + uptrend": hold(entry & trend),
        "Smart money + uptrend + discount": hold(entry & trend & smart["discount"]),
        "Smart money + uptrend + candle": hold(lately(entry, 3) & candle & trend),
        "Smart money + trend + structure + momentum": hold(entry & trend & structure & momentum),
        "Same + strength + rising market": hold(
            entry & trend & structure & momentum & strength & market
        ),
        "Breakout + high volume + uptrend": hold(chart["breakout"] & busy & trend),
        "Trend + structure + momentum + strength": trend & structure & momentum & strength,
        "At least 5 of 7 signals agree": votes >= 5,
        "All 7 signals agree": votes == 7,
    }


def edge(held: pd.DataFrame, close: pd.DataFrame, days: int = 20) -> tuple[float, float]:
    """Return over the next 20 days compared with the average stock on the same day.

    The second number is a t-value over calendar months. Beyond about 2 the difference is
    unlikely to be luck, if only one rule is tested. With 14 rules, about 3 is needed.
    """
    ahead = close.shift(-days - 1) / close.shift(-1) - 1
    better = ahead.sub(ahead.mean(axis=1), axis=0).where(held)
    daily = better.mean(axis=1).dropna()
    by_month = daily.groupby([daily.index.year, daily.index.month]).mean()
    return daily.mean(), by_month.mean() / by_month.std() * len(by_month) ** 0.5


def test_group(name: str) -> pd.DataFrame:
    prices, index = load(name)
    close = prices["Close"]
    daily = close.pct_change(fill_method=None)
    rows = {}
    for rule, held in signals(prices, index).items():
        held = held & close.notna()
        weights = held.div(held.sum(axis=1).clip(lower=10), axis=0)
        result = base.returns(weights, daily)
        for label, years in PERIODS.items():
            if label == "old" and name in FIRST_DAY:
                continue  # only used as a check
            growth = base.summary(result.to_frame("x"), years).iloc[0]
            gain, t = edge(held.loc[slice(*years)], close.loc[slice(*years)])
            rows[rule, label] = {**growth, "edge": gain, "t": t}
    return pd.DataFrame(rows).T


def choose(results: dict[str, pd.DataFrame]) -> str:
    """The rule that picked better than average stocks in every group, by average t-value."""
    old = {g: r.xs("old", level=1).drop(EVERY) for g, r in results.items() if g not in FIRST_DAY}
    gain = pd.DataFrame({g: r["edge"] for g, r in old.items()})
    t = pd.DataFrame({g: r["t"] for g, r in old.items()})
    return t[(gain > 0).all(axis=1)].mean(axis=1).idxmax()


def main() -> None:
    with ProcessPoolExecutor(4) as pool:
        results = dict(zip(GROUPS, pool.map(test_group, GROUPS), strict=True))
    print("Chosen on the older years:", choose(results))
    shown = {"per year": "{:.1%}", "worst fall": "{:.0%}", "edge": "{:+.2%}", "t": "{:+.1f}"}
    for label, years in PERIODS.items():
        for name, result in results.items():
            if label == "new" or name not in FIRST_DAY:
                part = result.xs(label, level=1)
                text = pd.DataFrame({c: part[c].map(f.format) for c, f in shown.items()})
                text.loc[EVERY, ["edge", "t"]] = ""
                print(f"\n{name}, {years[0][:4]} to {years[1][:4]}\n{text.to_string()}")


if __name__ == "__main__":
    main()
