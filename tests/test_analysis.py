import json

import pandas as pd
import pytest

from financial_agent import backtest
from financial_agent.analysis import analyse, confidence, performance, signal_for
from tests.conftest import WEAK


def test_clear_cases(stock):
    good = analyse(stock(0.4))
    bad = analyse(stock(-0.4, WEAK))
    assert (good.signal, good.confidence) == ("BUY", "High")
    assert (bad.signal, bad.confidence) == ("SELL", "High")


def test_disagreement_is_low_confidence(stock):
    result = analyse(stock(-0.4))
    assert result.confidence == "Low"
    assert "disagree" in result.summary


@pytest.mark.parametrize(
    ("score", "signal"),
    [(0.25, "BUY"), (0.24, "HOLD"), (-0.24, "HOLD"), (-0.25, "SELL"), (None, "NO SIGNAL")],
)
def test_thresholds(score, signal):
    assert signal_for(score) == signal


@pytest.mark.parametrize("weight", [0, 0.3, 1])
def test_reasons_add_up_to_the_score(stock, weight):
    result = analyse(stock(), weight)
    assert sum(r.impact for r in result.reasons) == pytest.approx(result.score)


def test_missing_company_figures_give_no_signal(stock):
    result = analyse(stock(info={}))
    assert result.signal == "NO SIGNAL"
    assert "company figures" in result.summary


def test_new_listing_gives_no_signal(stock):
    result = analyse(stock(days=30))
    assert result.signal == "NO SIGNAL"
    assert result.performance.keys() == {"1 month"}


def test_result_is_valid_json(stock):
    json.dumps(analyse(stock()).to_dict(), allow_nan=False)


def test_confidence_needs_both_sides():
    assert confidence(None, 0.5, 1) == "None"


def test_performance():
    close = pd.Series([100.0, 110.0], index=pd.to_datetime(["2025-12-18", "2026-12-18"]))
    assert performance(close)["1 year"] == pytest.approx(0.1)


def test_backtest_trades_the_day_after_the_signal(stock, monkeypatch):
    data = stock(days=700)
    index = data.prices.index
    score = pd.Series(0.0, index=index)
    score.iloc[10], score.iloc[20] = 1.0, -1.0
    monkeypatch.setattr(backtest.technical, "total", lambda frame: score)
    test = backtest.run(data, cost=0)
    close = data.prices["Close"]
    assert test.trades == 2
    assert test.curve["Signal"].iloc[-1] == pytest.approx(close.iloc[20] / close.iloc[10])
    assert test.curve["Buy and hold"].iloc[-1] == pytest.approx(close.iloc[-1] / close.iloc[0])


def test_backtest_needs_history(stock):
    assert backtest.run(stock(days=250)) is None
