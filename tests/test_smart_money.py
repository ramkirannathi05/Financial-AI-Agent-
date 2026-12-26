import pandas as pd

from financial_agent import smart_money
from tests.conftest import make_prices


def candles(rows):
    index = pd.bdate_range("2026-01-01", periods=len(rows))
    return pd.DataFrame(rows, columns=["Open", "High", "Low", "Close"], index=index, dtype=float)


def wave():
    """Falls to a swing low of 95, rises to a swing high of 111, then drifts down."""
    down = [(p, p + 1, p - 1, p - 0.5) for p in range(110, 95, -1)]
    up = [(p, p + 1, p - 1, p + 0.5) for p in range(96, 111)]
    return [*down, *up, *[(p, p + 1, p - 1, p - 0.5) for p in range(109, 102, -1)]]


def test_sweep_needs_a_close_back_above_the_swing_low():
    assert smart_money.detect(candles([*wave(), (102, 103, 94, 100)]))["sweep"].iloc[-1]
    assert not smart_money.detect(candles([*wave(), (102, 103, 94, 94.5)]))["sweep"].iloc[-1]


def test_structure_turns_with_a_break():
    rows = [*wave(), (103, 113, 103, 112)]
    assert smart_money.detect(candles(rows))["structure"].iloc[-1]
    rows.append((100, 100, 90, 91))
    assert not smart_money.detect(candles(rows))["structure"].iloc[-1]


def test_gap_and_order_block_fire_on_the_first_return_only():
    rows = [*wave(), (104, 112, 104, 111.5), (112, 116, 111, 115), (115, 118, 114, 117)]
    rows += [(116, 117, 111.5, 113), (113, 114, 104, 112), (113, 114, 103.5, 113)]
    found = smart_money.detect(candles(rows))
    assert found["gap"].iloc[-6:].sum() == 1
    assert found["block"].iloc[-6:].sum() == 1


def test_never_uses_the_future():
    close = make_prices(0.2)["Close"]
    prices = pd.DataFrame(
        {"Open": close.shift(1), "High": close * 1.01, "Low": close * 0.99, "Close": close}
    )
    full, cut = smart_money.detect(prices), smart_money.detect(prices.iloc[:500])
    pd.testing.assert_frame_equal(full.iloc[:500], cut, check_freq=False)
