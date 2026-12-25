import numpy as np
import pandas as pd
import pytest

from financial_agent.data import StockData

STRONG = {
    "currency": "EUR",
    "financialCurrency": "EUR",
    "sector": "Technology",
    "forwardPE": 14,
    "trailingPegRatio": 1.0,
    "freeCashflow": 8e9,
    "marketCap": 100e9,
    "revenueGrowth": 0.18,
    "earningsGrowth": 0.25,
    "returnOnEquity": 0.22,
    "profitMargins": 0.21,
    "debtToEquity": 25.0,
    "currentRatio": 1.9,
    "forwardEps": 5,
    "trailingEps": 4,
}
WEAK = {
    "currency": "EUR",
    "financialCurrency": "EUR",
    "sector": "Industrials",
    "freeCashflow": -1e9,
    "marketCap": 10e9,
    "revenueGrowth": -0.12,
    "earningsGrowth": -0.4,
    "returnOnEquity": -0.1,
    "profitMargins": -0.08,
    "debtToEquity": 350.0,
    "currentRatio": 0.7,
    "forwardEps": -1,
    "trailingEps": -2,
}


def make_prices(yearly: float, days: int = 700, noise: float = 0.008) -> pd.DataFrame:
    rng = np.random.default_rng(7)
    steps = rng.normal(0, noise, days)
    steps += np.log1p(yearly) / 252 - steps.mean()
    index = pd.bdate_range(end="2026-12-18", periods=days)
    return pd.DataFrame({"Close": 100 * np.exp(steps.cumsum())}, index=index)


@pytest.fixture
def stock():
    def build(yearly=0.3, info=STRONG, days=700):
        return StockData(
            symbol="TST.DE",
            name="Test AG",
            currency="EUR",
            info=info,
            prices=make_prices(yearly, days),
            benchmark_name="DAX",
            benchmark=make_prices(0.05, days)["Close"],
        )

    return build
