"""Web app: streamlit run app.py"""

from __future__ import annotations

import os

import anthropic
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from financial_agent import DISCLAIMER, backtest, technical
from financial_agent.agent import AgentError, ask
from financial_agent.analysis import BUY_ABOVE, SELL_BELOW, Analysis, analyse
from financial_agent.data import DataError, StockData, find_company, has_company_figures, load_stock

BLUE, ORANGE, AQUA, RED, GREY = "#257de0", "#f47230", "#00b894", "#ec4647", "#8a8a8a"
SIGNAL_STYLE = {
    "BUY": ("green", ":material/trending_up:"),
    "SELL": ("red", ":material/trending_down:"),
    "HOLD": ("orange", ":material/pause:"),
    "NO SIGNAL": ("gray", ":material/help:"),
}

search = st.cache_data(ttl=3600, show_spinner=False)(find_company)
load = st.cache_data(ttl=900, max_entries=50, show_spinner=False)(load_stock)


def plain(text: str) -> str:
    """Stop Streamlit from reading dollar signs as formulas."""
    return text.replace("$", r"\$")


def main() -> None:
    st.set_page_config("Financial AI Agent", ":material/monitoring:", layout="wide")
    st.title("Financial AI Agent")
    st.caption(f"Technical and fundamental analysis of a stock, with its reasons. {DISCLAIMER}")

    with st.sidebar:
        weight = (
            st.slider(
                "Weight of the price chart",
                0,
                100,
                50,
                10,
                format="%d%%",
                help="The rest goes to the company figures. Traders look more at the chart, "
                "long-term investors more at the company.",
            )
            / 100
        )
        key = st.text_input(
            "Anthropic API key (optional)",
            type="password",
            help="Turns on the AI analyst. The key stays in this browser session.",
        )

    query = st.text_input("Company name or ticker", placeholder="For example SAP, Apple or TCS.NS")
    if not query.strip():
        return
    try:
        matches = search(query)
        match = st.selectbox(
            "Listing", matches, format_func=lambda m: f"{m.name} · {m.symbol} · {m.exchange}"
        )
        with st.spinner(f"Analysing {match.name}"):
            data = load(match.symbol)
            if not has_company_figures(data.info):
                load.clear(match.symbol)  # do not keep an incomplete answer
            result = analyse(data, weight)
    except DataError as exc:
        st.error(plain(str(exc)))
        return

    show_signal(result)
    chart, reasons, found, history, news = st.tabs(
        ["Price chart", "Reasons", "Patterns", "Past signals", "News"]
    )
    with chart:
        show_chart(data)
    with reasons:
        show_reasons(result)
    with found:
        show_patterns(result)
    with history:
        show_backtest(data)
    with news:
        show_news(result)
    show_agent(result, key)


def show_signal(a: Analysis) -> None:
    color, icon = SIGNAL_STYLE[a.signal]
    with st.container(border=True):
        st.subheader(f"{plain(a.name)} :{color}-badge[{icon} {a.signal}]")
        st.write(plain(a.summary))
        cols = st.columns(4)
        cols[0].metric("Price", f"{a.price:,.2f} {a.currency}", help=f"Close of {a.as_of}")
        cols[1].metric(
            "Total score",
            _score(a.score),
            help=(f"From -1 to +1. BUY from {BUY_ABOVE:+.2f}, SELL from {SELL_BELOW:+.2f}."),
        )
        cols[2].metric(
            "Chart / company", f"{_score(a.technical_score)} / {_score(a.fundamental_score)}"
        )
        cols[3].metric(
            "Confidence",
            a.confidence,
            help=("How well the evidence agrees. It is not a probability of making money."),
        )
    cols = st.columns(6)
    figures = {
        **a.performance,
        "Volatility": a.risk["volatility"],
        "Deepest fall, 1 year": a.risk["max_drawdown"],
    }
    for col, (label, value) in zip(cols, figures.items(), strict=False):
        col.metric(label, f"{value:.0%}" if label == "Volatility" else f"{value:+.0%}")


def show_chart(data: StockData) -> None:
    ind = technical.indicators(data.prices["Close"], data.benchmark).tail(2 * technical.YEAR)
    fig = make_subplots(
        rows=3,
        shared_xaxes=True,
        row_heights=[0.6, 0.2, 0.2],
        vertical_spacing=0.06,
        subplot_titles=(
            "Price",
            "RSI (overbought above 70, oversold below 30)",
            "MACD histogram (above 0: momentum is rising)",
        ),
    )
    for column, name, color in (
        ("close", "Price", BLUE),
        ("sma50", "50-day average", ORANGE),
        ("sma200", "200-day average", AQUA),
    ):
        fig.add_scatter(
            x=ind.index,
            y=ind[column],
            name=name,
            line=dict(color=color, width=2),
            hovertemplate="%{y:,.2f}",
            row=1,
            col=1,
        )
    fig.add_scatter(
        x=ind.index,
        y=ind["rsi"],
        name="RSI",
        line=dict(color=BLUE, width=2),
        hovertemplate="%{y:.0f}",
        showlegend=False,
        row=2,
        col=1,
    )
    for level in (30, 70):
        fig.add_hline(level, line=dict(color=GREY, width=1, dash="dot"), row=2, col=1)
    fig.add_bar(
        x=ind.index,
        y=ind["histogram"],
        name="MACD histogram",
        showlegend=False,
        marker_color=[BLUE if v >= 0 else RED for v in ind["histogram"]],
        hovertemplate="%{y:.2f}",
        row=3,
        col=1,
    )
    fig.update_yaxes(title_text=data.currency, row=1, col=1)
    fig.update_yaxes(range=[0, 100], row=2, col=1)
    fig.update_layout(
        height=640,
        hovermode="x unified",
        margin=dict(t=50, b=10),
        legend=dict(orientation="h", y=1.09),
    )
    st.plotly_chart(fig)


def show_reasons(a: Analysis) -> None:
    if not a.reasons:
        st.info("There is not enough data to score this stock.")
        return
    st.caption("How many points each reason adds to or takes from the total score.")
    ordered = a.reasons[::-1]
    fig = go.Figure(
        go.Bar(
            x=[r.impact for r in ordered],
            y=[r.name for r in ordered],
            orientation="h",
            marker_color=[BLUE if r.impact >= 0 else RED for r in ordered],
            text=[f"{r.impact:+.2f}" for r in ordered],
            textposition="outside",
            cliponaxis=False,
            customdata=[r.text for r in ordered],
            hovertemplate="%{customdata}<extra></extra>",
        )
    )
    fig.update_layout(height=60 + 30 * len(ordered), margin=dict(t=10, b=10, r=50), bargap=0.4)
    st.plotly_chart(fig)
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Side": r.side,
                    "Area": r.group,
                    "Figure": r.name,
                    "Score": r.score,
                    "What it means": r.text,
                }
                for r in a.reasons
            ]
        ),
        hide_index=True,
        column_config={"Score": st.column_config.NumberColumn(format="%+.2f")},
    )
    rating = (a.analysts["rating"] or "none").replace("_", " ")
    if a.analysts["count"] and a.analysts["target_price"] and rating != "none":
        st.caption(
            plain(
                f"For comparison, {a.analysts['count']} bank analysts say “{rating}” with an "
                f"average price target of {a.analysts['target_price']:,.2f} {a.currency}. "
                "Their view does not count in the score."
            )
        )


def show_patterns(a: Analysis) -> None:
    if a.market:
        st.write(f"**Market:** {plain(a.market)}")
    for pattern in a.patterns:
        st.markdown(
            f"**{pattern['name']}** · {pattern['date']}  \n{pattern['meaning']}  \n"
            f"*How it did in our test:* {pattern['tested']}"
        )
    if not a.patterns:
        st.info("None of the known patterns appeared in the last 5 trading days.")
    st.caption(
        "Patterns do not count in the score. We tested them on US, German and Indian stocks and "
        "on funds over many years, and none earned more than simply holding."
    )


def show_backtest(data: StockData) -> None:
    test = backtest.run(data)
    if test is None:
        st.info("This stock has too little price history for a test.")
        return
    end = test.curve.iloc[-1] - 1
    st.write(
        f"Since {test.curve.index[0]:%d %b %Y}, following the chart signal returned "
        f"**{end['Signal']:+.1%}**, and simply holding the stock **{end['Buy and hold']:+.1%}**. "
        f"It made {test.trades} trades and was invested {test.days_invested:.0%} of the time."
    )
    fig = go.Figure()
    for name, color in (("Signal", BLUE), ("Buy and hold", ORANGE)):
        fig.add_scatter(
            x=test.curve.index,
            y=test.curve[name],
            name=name,
            line=dict(color=color, width=2),
            hovertemplate="%{y:.2f}",
        )
    fig.update_layout(
        height=380,
        hovermode="x unified",
        margin=dict(t=30, b=10),
        yaxis_title="Growth of 1.00",
        legend=dict(orientation="h", y=1.1),
    )
    st.plotly_chart(fig)
    st.caption(
        "This tests only the chart half of the signal, with a cost of 0.1% per trade. Past company "
        "figures are not available for free. Past results say little about future ones."
    )


def show_news(a: Analysis) -> None:
    if not a.news:
        st.info("No recent headlines found.")
    for item in a.news:
        title = plain(item["title"]).replace("[", "(").replace("]", ")")
        st.markdown(f"[{title}](<{item['url']}>)  \n{plain(item['source'])} · {item['date']}")


def show_agent(a: Analysis, key: str) -> None:
    st.subheader("Ask the AI analyst")
    if not key and not os.environ.get("ANTHROPIC_API_KEY"):
        st.info("Add an Anthropic API key in the sidebar to ask questions about this stock.")
        return
    if st.session_state.get("chat_symbol") != a.symbol:
        st.session_state.update(chat_symbol=a.symbol, chat=[])
    chat = st.session_state.chat
    for message in chat:
        st.chat_message(message["role"]).markdown(plain(message["content"]))
    question = st.chat_input(
        "For example: what is the biggest risk? How does it compare with Oracle?"
    )
    if not question:
        return
    st.chat_message("user").markdown(plain(question))
    with st.chat_message("assistant"), st.spinner("Thinking"):
        try:
            answer = ask(question, a, chat, anthropic.Anthropic(api_key=key) if key else None)
        except AgentError as exc:
            st.error(plain(str(exc)))
            return
        st.markdown(plain(answer))
    chat += [{"role": "user", "content": question}, {"role": "assistant", "content": answer}]


def _score(value: float | None) -> str:
    return "–" if value is None else f"{round(value, 2) + 0.0:+.2f}"


main()
