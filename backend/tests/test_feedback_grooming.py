"""Grooming turns whatever the model answers into well formed themes."""

import json

import pytest

from backend.services.llm_client import llm_client


def _groom(client, auth, project, monkeypatch, answer):
    async def chat_text(messages, **kwargs):
        return answer(messages[0]["content"])

    monkeypatch.setattr(llm_client, "chat_text", chat_text)
    response = client.post(f"/feedback-themes/project/{project['id']}/groom", headers=auth)
    assert response.status_code == 200, response.text
    return response.json()


def _add_feedback(client, auth, project, text):
    response = client.post(f"/projects/{project['id']}/feedbacks",
                           json={"raw_text": text, "source": "manual"}, headers=auth)
    assert response.status_code == 200, response.text
    return response.json()["id"]


@pytest.mark.parametrize("answer", [
    '[{"name": null, "feedback_ids": null, "color": null}]',
    '{"name": "Speed", "feedback_ids": []}',
    '{"themes": [{"name": "Speed"}]}',
    '["Speed", {"name": "Speed", "feedback_ids": [1, "zzzzzzzz"]}]',
])
def test_odd_answers_still_make_themes(client, auth, project, monkeypatch, answer):
    _add_feedback(client, auth, project, "The page is slow")
    result = _groom(client, auth, project, monkeypatch, lambda prompt: answer)
    assert result["count"] == 1, result
    (theme,) = result["themes"]
    assert theme["name"] in ("Speed", "Theme")
    assert theme["color"] == "#0071E3"
    assert theme["feedback_count"] == 0


def test_a_theme_lists_only_the_projects_feedback(client, auth, project, monkeypatch):
    fb_id = _add_feedback(client, auth, project, "The page is slow")
    answer = json.dumps([{"name": "Speed", "feedback_ids": [fb_id[:8], fb_id[:8], "abc"]}])
    result = _groom(client, auth, project, monkeypatch, lambda prompt: answer)
    (theme,) = result["themes"]
    assert json.loads(theme["feedback_ids_json"]) == [fb_id]


def test_an_answer_that_is_not_a_list_of_themes_is_reported(client, auth, project, monkeypatch):
    _add_feedback(client, auth, project, "The page is slow")
    result = _groom(client, auth, project, monkeypatch, lambda prompt: '"no themes"')
    assert result["error"] == "AI returned invalid JSON"
    assert client.get(f"/feedback-themes/project/{project['id']}", headers=auth).json() == []
