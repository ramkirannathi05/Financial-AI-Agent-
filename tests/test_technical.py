import numpy as np
import pandas as pd
import pytest

from financial_agent import technical
from tests.conftest import make_prices


def series(values):
    return pd.Series(values, index=pd.bdate_range("2024-01-01", periods=len(values)), dtype=float)


def test_weights_add_up():
    assert sum(technical.WEIGHTS.values()) == pytest.approx(1)


def test_rsi_limits():
    assert technical.rsi(series(range(1, 40))).iloc[-1] == pytest.approx(100)
    assert technical.rsi(series(range(40, 1, -1))).iloc[-1] == pytest.approx(0)
    assert technical.rsi(series([5] * 40)).iloc[-1] == 50


def test_rsi_by_hand():
    # Changes +1, -1, +2 with window 2 (alpha 1/2, first change seeds the average).
    # Gains 1, .5, 1.25 and losses 0, .5, .25 give 1.25 / 1.5.
    assert technical.rsi(series([10, 11, 10, 12]), window=2).iloc[-1] == pytest.approx(
        100 * 1.25 / 1.5
    )


def test_moving_average_and_momentum():
    ind = technical.indicators(series(np.arange(1, 301)))
    assert ind["sma200"].iloc[-1] == pytest.approx(200.5)
    assert ind["momentum"].iloc[-1] == pytest.approx(279 / 48 - 1)


def test_scores_never_use_the_future():
    close = make_prices(0.2)["Close"]
    full = technical.scores(technical.indicators(close, close))
    cut = technical.scores(technical.indicators(close.iloc[:500], close.iloc[:500]))
    pd.testing.assert_frame_equal(full.iloc[:500], cut, check_freq=False)


def test_short_history_has_no_total():
    frame = technical.scores(technical.indicators(make_prices(0.2, days=100)["Close"]))
    assert technical.total(frame).isna().all()


def test_drawdown():
    assert technical.risk(series([100, 120, 60, 90]))["max_drawdown"] == pytest.approx(-0.5)
