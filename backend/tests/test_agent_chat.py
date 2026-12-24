"""The persistent agent chat keeps its newest messages in view."""

import pytest

from backend.services.llm_client import llm_client


@pytest.fixture()
def stub_chat(monkeypatch):
    async def chat_text(messages, agent_type=None, **kwargs):
        return "noted"

    monkeypatch.setattr(llm_client, "chat_text", chat_text)


def test_history_shows_the_latest_messages_in_order(client, auth, project, stub_chat):
    url = f"/agent-chat/project/{project['id']}"
    for n in range(30):
        response = client.post(f"{url}/message", json={"message": f"question {n}"}, headers=auth)
        assert response.status_code == 200, response.text

    history = client.get(f"{url}/history", headers=auth).json()
    assert len(history) == 50
    assert history[-2]["content"] == "question 29"
    assert history[-1]["role"] == "assistant"
    assert history[0]["content"] == "question 5"

    latest = client.get(f"{url}/history", params={"limit": 2}, headers=auth).json()
    assert [m["content"] for m in latest] == ["question 29", "noted"]
