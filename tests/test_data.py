import pandas as pd
import pytest

from financial_agent import data


def fake_search(quotes):
    return lambda *args, **kwargs: type("Search", (), {"quotes": quotes})()


def test_only_shares_and_exact_ticker_first(monkeypatch):
    quotes = [
        {"symbol": "SAP.DE", "quoteType": "EQUITY", "longname": "SAP SE", "exchDisp": "XETRA"},
        {"symbol": "SAPX", "quoteType": "ETF"},
        {"symbol": "SAP", "quoteType": "EQUITY", "shortname": "SAP ADR"},
    ]
    monkeypatch.setattr(data.yf, "Search", fake_search(quotes))
    assert [m.symbol for m in data.find_company("sap")] == ["SAP", "SAP.DE"]


def test_exact_name_comes_before_similar_names(monkeypatch):
    quotes = [
        {"symbol": "ENR.DE", "quoteType": "EQUITY", "longname": "Siemens Energy AG"},
        {"symbol": "SIE.DE", "quoteType": "EQUITY", "longname": "Siemens Aktiengesellschaft"},
    ]
    monkeypatch.setattr(data.yf, "Search", fake_search(quotes))
    assert data.find_company("siemens")[0].symbol == "SIE.DE"


def test_refused_company_figures_are_loaded_again(monkeypatch):
    answers = [{"currency": "USD"}, {"currency": "USD", "sector": "Technology"}]
    prices = pd.DataFrame({"Close": [1.0]}, index=pd.to_datetime(["2026-12-18"]))

    class Ticker:
        news = []

        def __init__(self, symbol):
            self.symbol = symbol

        def history(self, **kwargs):
            return prices

        @property
        def info(self):
            return answers.pop(0)

    monkeypatch.setattr(data.yf, "Ticker", Ticker)
    monkeypatch.setattr(data.time, "sleep", lambda seconds: None)
    assert data.load_stock("X").info["sector"] == "Technology"


def test_unknown_company(monkeypatch):
    monkeypatch.setattr(data.yf, "Search", fake_search([]))
    with pytest.raises(data.DataError, match="No listed company"):
        data.find_company("qwertz")


def test_benchmark():
    assert data.benchmark_for("SAP.DE")[1] == "DAX"
    assert data.benchmark_for("AAPL")[1] == "S&P 500"
    assert data.benchmark_for("BRK-B")[1] == "S&P 500"
    assert data.benchmark_for("XYZ.QQ") is None


def test_news_keeps_only_https_links():
    good = {
        "content": {"title": "A", "canonicalUrl": {"url": "https://x.y"}, "pubDate": "2026-12-01T"}
    }
    bad = {"content": {"title": "B", "canonicalUrl": {"url": "javascript:alert(1)"}}}
    assert [n["title"] for n in data.parse_news([good, bad, {}])] == ["A"]


def test_prices_are_cleaned():
    index = pd.to_datetime(["2026-12-17", "2026-12-18"]).tz_localize("Europe/Berlin")
    clean = data._clean(pd.DataFrame({"Close": [1.0, None]}, index=index))
    assert list(clean.index) == [pd.Timestamp("2026-12-17")]
