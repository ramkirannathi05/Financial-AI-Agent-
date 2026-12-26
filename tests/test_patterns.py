import pandas as pd

from financial_agent import patterns
from tests.conftest import make_prices


def candles(rows):
    index = pd.bdate_range("2026-01-01", periods=len(rows))
    return pd.DataFrame(rows, columns=["Open", "High", "Low", "Close"], index=index, dtype=float)


FALL = [(p, p + 1, p - 2, p - 1) for p in range(120, 100, -1)]


def test_engulfing():
    found = patterns.detect(candles([*FALL, (99, 103, 98, 102)]))["engulfing"]
    assert found.iloc[-1]
    assert not found.iloc[:-1].any()


def test_hammer_needs_a_long_lower_wick():
    assert patterns.detect(candles([*FALL, (100, 101.2, 95, 101)]))["hammer"].iloc[-1]
    assert not patterns.detect(candles([*FALL, (100, 101.2, 99, 101)]))["hammer"].iloc[-1]


def test_recent_reports_only_the_last_days():
    rising = candles([(p, p + 2, p - 1, p + 1) for p in range(100, 160)])
    assert "Breakout" in [p["name"] for p in patterns.recent(rising)]
    ended = candles([(p, p + 2, p - 1, p + 1) for p in range(100, 160)] + [(90, 91, 80, 85)] * 6)
    assert "Breakout" not in [p["name"] for p in patterns.recent(ended)]


def test_prices_without_candles_have_no_patterns():
    assert patterns.recent(make_prices(0.1)) == []


def test_patterns_never_use_the_future():
    close = make_prices(0.2)["Close"]
    prices = pd.DataFrame(
        {"Open": close.shift(1), "High": close * 1.01, "Low": close * 0.99, "Close": close}
    )
    full, cut = patterns.detect(prices), patterns.detect(prices.iloc[:500])
    pd.testing.assert_frame_equal(full.iloc[:500], cut, check_freq=False)
