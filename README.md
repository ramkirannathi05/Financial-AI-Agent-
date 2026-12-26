# Financial AI Agent

Type a company name and get a **BUY, HOLD or SELL** signal with the reasons behind it. The app
loads market data, analyses the price chart and the company's figures, and explains the result in
plain language. An AI analyst answers follow-up questions and compares stocks.

> Educational project, not financial advice.

![The app showing its signal for SAP](docs/screenshot.png)

## What it does

- **Finds the stock** by company name or ticker and lets you pick the listing.
- **Technical analysis:** 50 and 200-day averages, 12-month momentum, strength against the home
  index (DAX, S&P 500, NIFTY 50 and others), MACD and RSI.
- **Fundamental analysis:** valuation, growth, profitability and balance sheet.
- **One signal, fully explained:** you see how many points each reason adds or takes away.
- **A check on itself:** the app replays its chart signal on the stock's past and compares it with
  simply holding the stock.
- **Price patterns:** breakouts, dips, candles and smart money concepts (order blocks, fair value
  gaps, liquidity sweeps, breaks of structure), each with how it did in our test.
- **AI analyst:** Claude answers questions and uses tools to look up and analyse other companies.

## Does it beat the market?

No, and the project shows why. [29 well-known strategies](research/README.md) were tested on 25 years
of US and German prices. The best one was chosen on 2001 to 2014 and then checked on 2015 to 2026,
where it fell behind simply holding the stocks. 14 more rules, with smart money concepts and
combinations of up to 7 signals, did not beat holding either. Use the app to understand a stock, not as a promise.

## Run it

Needs Python 3.11 or newer.

```bash
pip install -r requirements.txt
streamlit run app.py
```

Or in the terminal:

```bash
python -m financial_agent "SAP"
python -m financial_agent AAPL --ask "What is the biggest risk?"
```

The analysis needs no key. For the AI analyst, paste an Anthropic API key in the sidebar or set
`ANTHROPIC_API_KEY`. It uses Claude Opus 5.6, which keeps requests for 30 days and is billed to your
key. If you host the app for others, don't set the key on the server: every visitor would use it.

## How the signal works

1. Each indicator gets a score from -1 (bad) to +1 (good). For example, a P/E of 25 scores 0 and a
   P/E of 10 scores +1.
2. The scores are averaged by weight into a technical and a fundamental score. Missing data is left
   out, not counted as zero. With too little data there is no signal.
3. Both halves count 50% by default. A slider changes that.
4. A total of +0.25 or more is a BUY, -0.25 or less is a SELL, and anything between is a HOLD.

**The rules decide, the AI explains.** The same data always gives the same signal, every point can
be traced, and the language model is told to report the signal as it is.

| File | Job |
|---|---|
| `financial_agent/data.py` | Loads prices, company figures and news from Yahoo Finance |
| `financial_agent/technical.py` | Indicators and the technical score |
| `financial_agent/fundamental.py` | Company figures and the fundamental score |
| `financial_agent/analysis.py` | Combines both into the signal and its reasons |
| `financial_agent/backtest.py` | Replays the chart signal on past prices |
| `financial_agent/agent.py` | The AI analyst and its tools |
| `financial_agent/patterns.py` | Finds price and candle patterns |
| `financial_agent/smart_money.py` | Finds smart money signals with exact rules |
| `research/strategy_test.py` | The 25-year test of 29 strategies |
| `research/combination_test.py` | The test of smart money concepts and combined signals |
| `app.py` | The web app |

## Limits

- Weights and thresholds are rules of thumb chosen by hand. They were not fitted to data, and
  the chart half did not beat holding in the test above.
- The same P/E scale is used for every industry, so fast-growing sectors look expensive.
- Only the chart half can be tested on the past. Today's company figures would leak the future.
- Data comes from Yahoo Finance through the unofficial [yfinance](https://github.com/ranaroussi/yfinance)
  library. It can be late, incomplete or briefly unavailable, and is meant for personal use.

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

The tests run without network or API key. They check, among other things, that no score uses future
prices and that the reasons add up to the total score.
