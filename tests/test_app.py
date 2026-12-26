from streamlit.testing.v1 import AppTest

from financial_agent import data


def test_app_shows_the_signal(stock, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(data, "find_company", lambda q: [data.Match("TST.DE", "Test AG", "XETRA")])
    monkeypatch.setattr(data, "load_stock", lambda symbol: stock())
    app = AppTest.from_file("../app.py", default_timeout=30).run()
    assert not app.exception
    search = next(t for t in app.text_input if t.label.startswith("Company"))
    search.set_value("Test").run()
    assert not app.exception
    assert "BUY" in " ".join(s.value for s in app.subheader)
