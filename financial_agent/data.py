"""Market data from Yahoo Finance (through the yfinance library)."""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field

import pandas as pd
import yfinance as yf
from yfinance.exceptions import YFException, YFRateLimitError

# Main index of each market, keyed by Yahoo's ticker suffix. A plain ticker is a US listing.
BENCHMARKS = {
    "": ("^GSPC", "S&P 500"),
    "DE": ("^GDAXI", "DAX"),
    "F": ("^GDAXI", "DAX"),
    "NS": ("^NSEI", "NIFTY 50"),
    "BO": ("^BSESN", "SENSEX"),
    "L": ("^FTSE", "FTSE 100"),
    "PA": ("^FCHI", "CAC 40"),
    "AS": ("^AEX", "AEX"),
    "SW": ("^SSMI", "SMI"),
    "T": ("^N225", "Nikkei 225"),
    "HK": ("^HSI", "Hang Seng"),
}


# Legal forms that people leave out when they type a company name.
LEGAL_FORMS = re.compile(
    r"\b(aktiengesellschaft|ag|se|inc|incorporated|corp|corporation|company|co|ltd|limited|plc|"
    r"sa|nv|spa|kgaa)\b|[^\w\s]",
    re.IGNORECASE,
)


class DataError(Exception):
    """Data could not be loaded. The message is safe to show to the user."""


@dataclass(frozen=True)
class Match:
    symbol: str
    name: str
    exchange: str


@dataclass
class StockData:
    symbol: str
    name: str
    currency: str
    prices: pd.DataFrame  # daily OHLCV, adjusted for splits and dividends
    info: dict
    benchmark_name: str | None = None
    benchmark: pd.Series | None = None
    news: list[dict] = field(default_factory=list)


def benchmark_for(symbol: str) -> tuple[str, str] | None:
    """Return (ticker, name) of the home market's index, or None if we don't know it."""
    suffix = symbol.rsplit(".", 1)[1].upper() if "." in symbol else ""
    return BENCHMARKS.get(suffix)


def find_company(query: str, limit: int = 8) -> list[Match]:
    """Find listed shares by company name or ticker, best match first."""
    query = query.strip()
    if not query:
        raise DataError("Enter a company name or a ticker.")
    try:
        quotes = yf.Search(query, max_results=limit, news_count=0).quotes
    except YFRateLimitError as exc:
        raise DataError("Yahoo Finance is limiting requests. Try again in a few minutes.") from exc
    except (YFException, OSError, ValueError) as exc:
        raise DataError(f"The company search failed: {exc}") from exc

    matches = [
        Match(
            symbol=q["symbol"],
            name=q.get("longname") or q.get("shortname") or q["symbol"],
            exchange=q.get("exchDisp") or q.get("exchange") or "",
        )
        for q in quotes
        if q.get("quoteType") == "EQUITY" and q.get("symbol")
    ]
    if not matches:
        raise DataError(f"No listed company found for “{query}”.")
    # An exact ticker comes first, then an exact name: "Siemens" is not Siemens Energy.
    matches.sort(
        key=lambda m: (m.symbol.upper() != query.upper(), _short_name(m.name) != _short_name(query))
    )
    return matches


def load_stock(symbol: str, period: str = "5y") -> StockData:
    """Load prices, company figures, the home index and recent headlines for one ticker."""
    ticker = yf.Ticker(symbol)
    try:
        prices = _clean(ticker.history(period=period, auto_adjust=True))
        info = ticker.info or {}
        if not has_company_figures(info):
            # Yahoo sometimes refuses only this part. A second try often works.
            time.sleep(2)
            info = yf.Ticker(symbol).info or info
    except YFRateLimitError as exc:
        raise DataError("Yahoo Finance is limiting requests. Try again in a few minutes.") from exc
    except (YFException, OSError, ValueError) as exc:
        raise DataError(f"Could not load {symbol}: {exc}") from exc
    if prices.empty:
        raise DataError(f"Yahoo Finance has no price history for {symbol}.")

    data = StockData(
        symbol=symbol,
        name=info.get("longName") or info.get("shortName") or symbol,
        currency=info.get("currency") or "",
        prices=prices,
        info=info,
    )
    # The index and the headlines are extras: the analysis still works without them.
    index = benchmark_for(symbol)
    if index:
        try:
            closes = _clean(yf.Ticker(index[0]).history(period=period, auto_adjust=True))["Close"]
            if not closes.empty:
                data.benchmark_name, data.benchmark = index[1], closes
        except (YFException, OSError, ValueError, KeyError):
            pass
    try:
        data.news = parse_news(ticker.news or [])
    except (YFException, OSError, ValueError):
        pass
    return data


def has_company_figures(info: dict) -> bool:
    return info.get("sector") is not None or info.get("profitMargins") is not None


def parse_news(items: list[dict]) -> list[dict]:
    """Reduce Yahoo's news items to title, source, date and link."""
    parsed = []
    for item in items:
        content = item.get("content") or {}
        title = content.get("title")
        url = (content.get("canonicalUrl") or {}).get("url") or ""
        if title and url.startswith("https://"):
            parsed.append(
                {
                    "title": title,
                    "source": (content.get("provider") or {}).get("displayName") or "",
                    "date": (content.get("pubDate") or "")[:10],
                    "url": url,
                }
            )
    return parsed


def _short_name(name: str) -> str:
    return " ".join(LEGAL_FORMS.sub(" ", name).lower().split())


def _clean(prices: pd.DataFrame) -> pd.DataFrame:
    """Drop unfinished rows and time zones, so that two markets line up by calendar day."""
    if prices.empty:
        return prices
    prices = prices.dropna(subset=["Close"])
    prices.index = pd.DatetimeIndex(prices.index).tz_localize(None).normalize()
    return prices[~prices.index.duplicated(keep="last")]
