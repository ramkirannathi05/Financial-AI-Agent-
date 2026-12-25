import pytest

from financial_agent import fundamental
from tests.conftest import STRONG, WEAK


def test_weights_add_up():
    assert sum(r.weight for r in fundamental.RULES.values()) == pytest.approx(1)


def test_strong_beats_weak():
    strong, _ = fundamental.total(fundamental.score(fundamental.metrics(STRONG)))
    weak, _ = fundamental.total(fundamental.score(fundamental.metrics(WEAK), loss_making=True))
    assert strong > 0.6
    assert weak < -0.6


def test_debt_is_converted_from_percent():
    assert fundamental.metrics(STRONG)["debt_to_equity"] == 0.25


def test_bank_is_not_judged_by_debt():
    values = fundamental.metrics({**STRONG, "sector": "Financial Services"})
    assert values["debt_to_equity"] is values["current_ratio"] is values["fcf_yield"] is None


def test_cash_flow_in_another_currency_is_left_out():
    assert fundamental.metrics({**STRONG, "financialCurrency": "USD"})["fcf_yield"] is None


@pytest.mark.parametrize("bad", [None, "Infinity", "n/a", float("nan")])
def test_unusable_values_are_missing(bad):
    assert fundamental.metrics({**STRONG, "returnOnEquity": bad})["roe"] is None


def test_loss_making_company_gets_the_lowest_valuation_score():
    assert fundamental.is_loss_making(WEAK)
    assert fundamental.score(fundamental.metrics(WEAK), loss_making=True)["pe"] == -1


def test_too_little_data_gives_no_total():
    assert fundamental.total(fundamental.score(fundamental.metrics({"forwardPE": 12})))[0] is None
