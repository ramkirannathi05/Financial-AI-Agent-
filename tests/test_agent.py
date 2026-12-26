"""Runs the agent loop against a fake API server, so no key and no network are needed."""

import json

import anthropic
import httpx2
import pytest

from financial_agent import agent
from financial_agent.analysis import analyse


def client_with(replies, requests):
    def handle(request):
        requests.append(json.loads(request.content))
        status, body = replies.pop(0)
        return httpx2.Response(status, json=body)

    http = anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(handle))
    return anthropic.Anthropic(api_key="test", http_client=http, max_retries=0)


def message(content, stop):
    return 200, {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": agent.MODEL,
        "content": content,
        "stop_reason": stop,
        "stop_sequence": None,
        "usage": {"input_tokens": 1, "output_tokens": 1},
    }


def test_agent_uses_a_tool_then_answers(stock, monkeypatch):
    monkeypatch.setattr(agent, "load_stock", lambda symbol: stock(-0.4))
    call = {"type": "tool_use", "id": "t1", "name": "analyse_stock", "input": {"symbol": "X.DE"}}
    replies = [message([call], "tool_use"), message([{"type": "text", "text": "Done"}], "end_turn")]
    requests = []
    history = [{"role": "user", "content": "Hi"}, {"role": "assistant", "content": "Hello"}]
    answer = agent.ask("Compare", analyse(stock()), history, client_with(replies, requests))
    assert answer == "Done"
    assert "<analysis>" in requests[0]["messages"][0]["content"]
    assert requests[0]["messages"][-1]["content"] == "Compare"
    assert '"signal"' in json.dumps(requests[1]["messages"][-1]).replace("\\", "")


def test_bad_key_is_explained(stock):
    error = {"type": "error", "error": {"type": "authentication_error", "message": "no"}}
    with pytest.raises(agent.AgentError, match="key was not accepted"):
        agent.ask("Hi", analyse(stock()), client=client_with([(401, error)], []))


def test_refusal_is_an_error(stock):
    with pytest.raises(agent.AgentError, match="could not finish"):
        agent.ask("Hi", analyse(stock()), client=client_with([message([], "refusal")], []))
