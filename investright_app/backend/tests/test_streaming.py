"""The streaming advisor, exercised against a scripted fake model.

No network and no API key: the fake client replays the chunk shapes the Groq
SDK produces, so the tests cover how deltas and tool calls are assembled.
"""
import json
from types import SimpleNamespace as NS

import pytest

from app import agent
from app.config import settings


def text_chunk(text):
    return NS(choices=[NS(delta=NS(content=text, tool_calls=None))], usage=None, x_groq=None)


def tool_chunk(index, call_id=None, name=None, arguments=None):
    call = NS(index=index, id=call_id, function=NS(name=name, arguments=arguments))
    return NS(choices=[NS(delta=NS(content=None, tool_calls=[call]))], usage=None, x_groq=None)


def usage_chunk(total):
    return NS(choices=[], usage=NS(total_tokens=total), x_groq=None)


class FakeModel:
    """Hands back one scripted stream per call to `create`."""

    def __init__(self, *streams):
        self.streams = list(streams)
        self.calls = []
        self.chat = NS(completions=NS(create=self.create))

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return iter(self.streams.pop(0))


@pytest.fixture
def fake_model(monkeypatch):
    def install(*streams):
        model = FakeModel(*streams)
        monkeypatch.setattr(agent, "client", model)
        monkeypatch.setattr(settings, "groq_api_key", "test-key")
        return model
    return install


def names(events):
    return [e["event"] for e in events]


def test_text_answer_streams_in_order(fake_model):
    fake_model([text_chunk("Your "), text_chunk("buffer is "), text_chunk("$5"), usage_chunk(42)])
    events = list(agent.stream_agent("How am I doing?", {}, retrieval_sources=[{"type": "financial_profile"}]))

    assert names(events) == ["sources", "delta", "delta", "delta", "done"]
    assert events[0]["data"] == [{"type": "financial_profile"}]
    done = events[-1]["data"]
    assert done["answer"] == "Your buffer is ₹5"
    assert done["total_tokens"] == 42
    assert done["tool_trace"] == []


def test_tool_call_runs_the_deterministic_tool_then_answers(fake_model):
    model = fake_model(
        [
            tool_chunk(0, "call_1", "financial_analysis", '{"income": 100000, '),
            tool_chunk(0, None, None, '"expenses": 60000, "planned_investment": 10000}'),
        ],
        [text_chunk("You save ₹40,000 a month.")],
    )
    events = list(agent.stream_agent("What do I save?", {}))

    assert names(events) == ["sources", "tool_start", "tool_result", "delta", "done"]
    assert events[1]["data"] == {"tool": "financial_analysis"}
    assert events[2]["data"] == {"tool": "financial_analysis", "ok": True}

    done = events[-1]["data"]
    assert done["tool_trace"][0]["output"]["monthly_savings"] == 40000
    # The second request carries the real tool result back to the model.
    tool_message = model.calls[1]["messages"][-1]
    assert tool_message["role"] == "tool"
    assert json.loads(tool_message["content"])["monthly_savings"] == 40000


def test_unknown_tool_is_reported_not_fatal(fake_model):
    fake_model(
        [tool_chunk(0, "call_1", "commentary", "{}")],
        [text_chunk("Done.")],
    )
    events = list(agent.stream_agent("Hi", {}))
    result = next(e["data"] for e in events if e["event"] == "tool_result")
    assert result == {"tool": "commentary", "ok": False}
    assert names(events)[-1] == "done"


def test_model_failure_becomes_an_error_event(fake_model):
    model = fake_model()
    model.create = lambda **kw: (_ for _ in ()).throw(RuntimeError("rate limited"))
    model.chat = NS(completions=NS(create=model.create))
    events = list(agent.stream_agent("Hi", {}))
    assert names(events) == ["sources", "error"]
    assert "rate limited" in events[-1]["data"]["message"]


def test_without_a_key_the_stream_explains_itself(monkeypatch):
    monkeypatch.setattr(agent, "client", None)
    events = list(agent.stream_agent("Hi", {}))
    assert names(events) == ["sources", "done"]
    assert "GROQ_API_KEY" in events[-1]["data"]["answer"]


def test_tone_changes_the_system_prompt(fake_model):
    model = fake_model([text_chunk("ok")], [text_chunk("ok")])
    list(agent.stream_agent("Hi", {}, tone="straight"))
    list(agent.stream_agent("Hi", {}, tone="encourage"))
    plain, warm = (c["messages"][0]["content"] for c in model.calls)
    assert "encouraging" not in plain
    assert "encouraging" in warm


def parse_sse(body: str):
    events = []
    for block in body.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines())
        events.append((lines["event"], json.loads(lines["data"])))
    return events


def test_stream_endpoint_emits_sse_and_saves_the_turn(client, onboarded_headers, fake_model):
    fake_model([text_chunk("Hold "), text_chunk("steady.")])
    res = client.post("/api/agent/stream", json={"message": "Should I panic?"}, headers=onboarded_headers)

    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/event-stream")
    events = parse_sse(res.text)
    assert [e for e, _ in events] == ["sources", "delta", "delta", "done"]
    assert {s["type"] for s in events[0][1]} >= {"financial_profile", "risk_assessment"}
    assert events[-1][1]["answer"] == "Hold steady."

    history = client.get("/api/agent/conversations", headers=onboarded_headers).json()
    assert [(h["query"], h["response"]) for h in history] == [("Should I panic?", "Hold steady.")]


def test_stream_endpoint_requires_auth(client):
    assert client.post("/api/agent/stream", json={"message": "hi"}).status_code == 401


def test_stream_endpoint_rejects_empty_messages(client, user_headers):
    assert client.post("/api/agent/stream", json={"message": ""}, headers=user_headers).status_code == 422


def test_conversation_is_not_saved_when_the_advisor_is_unconfigured(client, onboarded_headers, monkeypatch):
    monkeypatch.setattr(agent, "client", None)
    res = client.post("/api/agent/stream", json={"message": "hello"}, headers=onboarded_headers)
    assert parse_sse(res.text)[-1][0] == "done"
    assert client.get("/api/agent/conversations", headers=onboarded_headers).json() == []
