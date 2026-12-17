"""The agent loop and the provider HTTP call, without a real provider."""

import json

import httpx
import pytest

from backend.services import llm_client as llm_module
from backend.services.llm_client import LLMClient


def _tool_call_reply(call_id: str, name: str, arguments: str) -> dict:
    return {
        "choices": [{
            "finish_reason": "tool_calls",
            "message": {
                "role": "assistant",
                "content": None,
                "tool_calls": [{"id": call_id, "type": "function", "function": {"name": name, "arguments": arguments}}],
            },
        }]
    }


def _text_reply(text: str) -> dict:
    return {"choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": text}}]}


class _ScriptedChat:
    """Stands in for LLMClient.chat, replaying replies and recording calls."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    async def __call__(self, messages, **kwargs):
        self.calls.append({"messages": [dict(m) for m in messages], **kwargs})
        return self.replies.pop(0)


async def test_out_of_iterations_asks_for_a_final_answer(monkeypatch):
    client = LLMClient()
    chat = _ScriptedChat([
        _tool_call_reply("c1", "read_file", '{"path": "a.py"}'),
        _tool_call_reply("c2", "read_file", '{"path": "b.py"}'),
        _text_reply('{"blueprint": "done"}'),
    ])
    monkeypatch.setattr(client, "chat", chat)

    async def executor(name, args):
        return {"contents": f"file {args['path']}"}

    result = await client.run_agent([{"role": "user", "content": "go"}], tools=[{"type": "function"}],
                                    tool_executor=executor, max_iterations=2)

    # Before, this returned the last tool result: {"contents": "file b.py"}
    assert result == '{"blueprint": "done"}'
    final_call = chat.calls[-1]
    assert final_call["tool_choice"] == "none"
    assert final_call["messages"][-1]["role"] == "user"
    assert "final answer" in final_call["messages"][-1]["content"]


async def test_final_answer_falls_back_to_last_assistant_text(monkeypatch):
    client = LLMClient()
    thinking = _tool_call_reply("c1", "list", "{}")
    thinking["choices"][0]["message"]["content"] = "Partial answer so far"
    chat = _ScriptedChat([thinking, _text_reply("")])
    monkeypatch.setattr(client, "chat", chat)

    async def executor(name, args):
        return "ok"

    result = await client.run_agent([{"role": "user", "content": "go"}], tools=[{}],
                                    tool_executor=executor, max_iterations=1)
    assert result == "Partial answer so far"


@pytest.mark.parametrize("bad_args", ["{not json", "[1, 2]", "42"])
async def test_bad_tool_arguments_are_reported_not_run(monkeypatch, bad_args):
    client = LLMClient()
    chat = _ScriptedChat([_tool_call_reply("c1", "write_file", bad_args), _text_reply("fixed")])
    monkeypatch.setattr(client, "chat", chat)
    ran = []

    async def executor(name, args):
        ran.append((name, args))
        return "written"

    result = await client.run_agent([{"role": "user", "content": "go"}], tools=[{}], tool_executor=executor)
    assert result == "fixed"
    assert ran == []
    tool_msg = chat.calls[1]["messages"][-1]
    assert tool_msg["role"] == "tool" and tool_msg["tool_call_id"] == "c1"
    assert "write_file" in json.loads(tool_msg["content"])["error"]


async def test_tool_results_that_are_not_json_serialisable_are_stringified(monkeypatch):
    client = LLMClient()
    chat = _ScriptedChat([_tool_call_reply("c1", "stat", "{}"), _text_reply("done")])
    monkeypatch.setattr(client, "chat", chat)

    class Odd:
        def __str__(self):
            return "odd-value"

    async def executor(name, args):
        return {"value": Odd()}

    assert await client.run_agent([{"role": "user", "content": "go"}], tools=[{}], tool_executor=executor) == "done"
    assert json.loads(chat.calls[1]["messages"][-1]["content"]) == {"value": "odd-value"}


@pytest.fixture
def mock_provider(monkeypatch):
    """Route the shared HTTP pool to a scripted handler and record sleeps."""
    sleeps = []

    async def fake_sleep(seconds):
        sleeps.append(seconds)

    monkeypatch.setattr(llm_module, "_sleep", fake_sleep)

    def install(handler):
        monkeypatch.setattr(llm_module, "_http_pool", httpx.AsyncClient(transport=httpx.MockTransport(handler)))

    yield install, sleeps


async def test_retries_rate_limits_and_honours_retry_after(mock_provider):
    install, sleeps = mock_provider
    seen = []

    def handler(request):
        seen.append(request)
        if len(seen) == 1:
            return httpx.Response(429, headers={"Retry-After": "7"})
        if len(seen) == 2:
            return httpx.Response(503)
        return httpx.Response(200, json=_text_reply("hi"))

    install(handler)
    data = await LLMClient()._http_post({"model": "m", "messages": []})
    assert data["choices"][0]["message"]["content"] == "hi"
    assert len(seen) == 3
    assert sleeps == [7.0, 2.0]


async def test_retry_after_is_capped(mock_provider):
    install, sleeps = mock_provider
    responses = iter([httpx.Response(429, headers={"Retry-After": "3600"}), httpx.Response(200, json={"ok": True})])
    install(lambda request: next(responses))
    assert await LLMClient()._http_post({}) == {"ok": True}
    assert sleeps == [llm_module._MAX_RETRY_AFTER]


async def test_gives_up_after_the_last_attempt(mock_provider):
    install, sleeps = mock_provider
    install(lambda request: httpx.Response(502))
    with pytest.raises(httpx.HTTPStatusError):
        await LLMClient()._http_post({})
    assert len(sleeps) == llm_module._MAX_ATTEMPTS - 1


async def test_client_errors_are_not_retried(mock_provider):
    install, sleeps = mock_provider
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(401)

    install(handler)
    with pytest.raises(httpx.HTTPStatusError):
        await LLMClient()._http_post({})
    assert len(calls) == 1 and sleeps == []


async def test_connection_failures_are_retried(mock_provider):
    install, sleeps = mock_provider
    calls = []

    def handler(request):
        calls.append(request)
        if len(calls) == 1:
            raise httpx.ConnectError("refused", request=request)
        return httpx.Response(200, json={"ok": True})

    install(handler)
    assert await LLMClient()._http_post({}) == {"ok": True}
    assert sleeps == [1.0]
