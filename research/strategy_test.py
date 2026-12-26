"""Test well-known trading strategies honestly: python research/strategy_test.py

1. Choose the best strategy on 2001-2014 only.
2. Check that one choice on 2015-2026, which played no part in choosing it.

Decisions use the close of a day and are traded at the next close. Each trade costs 0.1%.
Strategies that pick stocks do so once a month. Cash earns nothing.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yfinance as yf

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))

from financial_agent import patterns, technical  # noqa: E402
from financial_agent.analysis import BUY_ABOVE, SELL_BELOW  # noqa: E402

COST = 0.001
CHOOSE, CHECK = ("2001-01-01", "2014-12-31"), ("2015-01-01", "2026-12-23")
HOLD_ALL = "Hold all, equal parts"

# Companies that were already large around 2005. Today's favourites would flatter every result.
US = """AAPL ABT AEP AIG ALL AMAT AMGN AXP BA BAC BAX BMY C CAT CI CL CMCSA COF COP COST CPB CSCO
CVS CVX D DD DE DIS DOW DUK EBAY EMR ETR EXC F FDX GD GE GILD GS HAL HD HIG HON HPQ IBM INTC IP ITW
JNJ JPM KO LLY LMT LOW MCD MDT MER MET MMM MO MRK MS MSFT NKE NSC ORCL OXY PEP PFE PG PRU QCOM RF
SBUX SLB SO SPG SYY T TGT TRV TWX TXN UNH UNP UPS USB VZ WFC WMB WMT WY XOM XRX YUM ADBE ADP"""
GERMANY = """ADS ALV BAS BAYN BEI BMW BOSS CBK CON DBK DTE EOAN FME FRA FRE G1A HEI HEN3 HNR1 IFX
KBX LHA LXS MBG MRK MUV2 PUM RWE SAP SIE SZG TKA TUI1 VOW3"""
FUNDS = """SPY XLB XLE XLF XLI XLK XLP XLU XLV XLY EWA EWC EWD EWG EWH EWI EWJ EWK EWL EWN EWO EWP
EWQ EWS EWT EWU EWW EWY EWZ"""
# name: (tickers, index, how many to pick each month)
GROUPS = {
    "US stocks": (US.split(), "SPY", 20),
    "German stocks": ([f"{t}.DE" for t in GERMANY.split()], "^GDAXI", 8),
    "Sector and country funds": (FUNDS.split(), "SPY", 6),
}


def download(name: str, tickers: list[str], index: str) -> tuple[pd.DataFrame, pd.Series]:
    cache = ROOT / ".cache" / f"{name}.pkl"
    if not cache.exists():
        cache.parent.mkdir(exist_ok=True)
        yf.download(
            sorted({*tickers, index}), start="1999-01-01", end="2026-12-24", auto_adjust=True
        ).to_pickle(cache)
    raw = pd.read_pickle(cache)
    prices = raw.loc[:, raw.columns.get_level_values(1).isin(tickers)]
    prices = prices.loc[:, prices.notna().any()]
    trading_day = prices["Close"].notna().mean(axis=1) > 0.4
    prices = prices[trading_day].ffill(limit=5)
    return prices, raw["Close"][index].dropna().reindex(prices.index).ffill()


def in_and_out(buy: pd.DataFrame, sell: pd.DataFrame) -> pd.DataFrame:
    """1 from a buy until the next sell, otherwise 0."""
    state = pd.DataFrame(np.nan, index=buy.index, columns=buy.columns)
    state[buy] = 1.0
    state[sell] = 0.0
    return state.ffill().fillna(0.0)


def monthly(frame: pd.DataFrame) -> pd.DataFrame:
    """Keep only the decisions of each month's last trading day."""
    days = frame.index.to_series()
    last = days.groupby([days.dt.year, days.dt.month]).max()
    return frame[frame.index.isin(last)].reindex(frame.index).ffill()


def timing(prices: pd.DataFrame, index: pd.Series) -> dict[str, pd.DataFrame]:
    """Strategies that decide for each stock when to hold it."""
    close = prices["Close"]
    score = close.apply(lambda c: technical.total(technical.scores(technical.indicators(c, index))))
    found = {s: patterns.detect(prices.xs(s, axis=1, level=1)) for s in close.columns}
    seen = {k: pd.DataFrame({s: f[k] for s, f in found.items()}) for k in patterns.PATTERNS}
    average = {n: close.rolling(n).mean() for n in (5, 20, 50, 200)}
    macd = close.ewm(span=12).mean() - close.ewm(span=26).mean()
    rsi = close.apply(technical.rsi)
    band = 2 * close.rolling(20).std()
    return {
        "Chart signal of this app": in_and_out(score >= BUY_ABOVE, score <= SELL_BELOW),
        "Above 200-day average": (close > average[200]) * 1.0,
        "Golden cross (50 over 200)": (average[50] > average[200]) * 1.0,
        "MACD cross": (macd > macd.ewm(span=9).mean()) * 1.0,
        "RSI below 30, sell above 70": in_and_out(rsi < 30, rsi > 70),
        "Bollinger band reversal": in_and_out(close < average[20] - band, close > average[20]),
        "Breakout, 55 days": in_and_out(seen["breakout"], close <= close.rolling(20).min()),
        "New 52-week high": in_and_out(
            seen["year_high"], close < close.rolling(technical.YEAR).max() * 0.8
        ),
        "Dip in an uptrend": in_and_out(seen["dip"], close > average[5]),
        "Higher highs and higher lows": seen["higher_highs"] * 1.0,
        "Bullish engulfing, 5 days": seen["engulfing"].rolling(5).max().fillna(0),
        "Hammer, 5 days": seen["hammer"].rolling(5).max().fillna(0),
    }


def rankings(close: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Strategies that compare stocks and hold the highest ranked."""
    daily = close.pct_change(fill_method=None)
    momentum = close.shift(21) / close.shift(252) - 1
    near_high = close / close.rolling(252).max()
    calm = -daily.rolling(252).std()
    rank = {
        k: f.rank(axis=1, pct=True)
        for k, f in {"momentum": momentum, "high": near_high, "calm": calm}.items()
    }
    return {
        "Momentum, 12 months": momentum,
        "Momentum, 6 months": close.shift(21) / close.shift(126) - 1,
        "Momentum per unit of risk": momentum / daily.rolling(126).std(),
        "Closest to 52-week high": near_high,
        "Lowest volatility": calm,
        "Last month's losers": -(close / close.shift(21) - 1),
        "Momentum + low volatility": rank["momentum"] + rank["calm"],
        "Momentum + high + low volatility": rank["momentum"] + rank["high"] + rank["calm"],
    }


def returns(weights: pd.DataFrame, daily: pd.DataFrame) -> pd.Series:
    traded = weights.shift(1).fillna(0.0)  # decided at one close, traded at the next
    held = traded.shift(1).fillna(0.0)
    cost = COST * (traded - held).abs().sum(axis=1)
    return (held * daily.fillna(0.0)).sum(axis=1) - cost


def test_group(name: str) -> pd.DataFrame:
    """Daily returns of every strategy in one group of stocks."""
    tickers, index_ticker, picks = GROUPS[name]
    prices, index = download(name, tickers, index_ticker)
    close = prices["Close"]
    daily = close.pct_change(fill_method=None)
    listed = close.notna()
    equal = monthly(listed.div(listed.sum(axis=1), axis=0))
    market_up = monthly(((index > index.rolling(200).mean()) * 1.0).to_frame()).iloc[:, 0]

    out = {"Index": index.pct_change(), HOLD_ALL: returns(equal, daily)}
    out[f"{HOLD_ALL} + market filter"] = returns(equal.mul(market_up, axis=0), daily)
    for strategy, state in timing(prices, index).items():
        out[strategy] = returns((state * listed).div(listed.sum(axis=1), axis=0), daily)
    for strategy, value in rankings(close).items():
        chosen = value.where(listed).rank(axis=1, ascending=False) <= picks
        weights = monthly(chosen.div(chosen.sum(axis=1).replace(0, np.nan), axis=0).fillna(0.0))
        out[strategy] = returns(weights, daily)
        out[f"{strategy} + market filter"] = returns(weights.mul(market_up, axis=0), daily)
    return pd.DataFrame(out)


def summary(daily: pd.DataFrame, years: tuple[str, str]) -> pd.DataFrame:
    part = daily.loc[years[0] : years[1]].fillna(0.0)
    growth = (1 + part).cumprod()
    return pd.DataFrame(
        {
            "per year": growth.iloc[-1] ** (252 / len(part)) - 1,
            "worst fall": (growth / growth.cummax() - 1).min(),
        }
    )


def choose(results: dict[str, pd.DataFrame]) -> str:
    """Highest yearly growth among strategies that beat holding everything in every group."""
    growth = pd.DataFrame({g: summary(r, CHOOSE)["per year"] for g, r in results.items()})
    better = growth[(growth > growth.loc[HOLD_ALL]).all(axis=1)].drop("Index", errors="ignore")
    return better.mean(axis=1).idxmax()


def main() -> None:
    results = {name: test_group(name) for name in GROUPS}
    print("Chosen on the older years:", choose(results))
    for years in (CHOOSE, CHECK):
        table = pd.concat({g: summary(r, years) for g, r in results.items()}, axis=1)
        print(f"\n{years[0][:4]} to {years[1][:4]}\n{table.map('{:.1%}'.format).to_string()}")


if __name__ == "__main__":
    main()
