"""Agent hooks: event triggered automations."""


def _create(client, auth, project_id, **body):
    payload = {"name": "notify", "event_type": "wo_completed", "action": "notify", **body}
    return client.post(f"/hooks/project/{project_id}", json=payload, headers=auth)


def test_a_hook_needs_a_known_event_and_action(client, auth, project):
    assert _create(client, auth, project["id"], event_type="wo_finished").status_code == 422
    assert _create(client, auth, project["id"], action="deploy").status_code == 422
    assert client.get(f"/hooks/project/{project['id']}", headers=auth).json() == []

    created = _create(client, auth, project["id"])
    assert created.status_code == 200, created.text
    url = f"/hooks/{created.json()['id']}"
    assert client.patch(url, json={"event_type": "wo_finished"}, headers=auth).status_code == 422
    assert client.patch(url, json={"action": "deploy"}, headers=auth).status_code == 422

    response = client.patch(url, json={"event_type": "qa_failed", "action": "run_qa"}, headers=auth)
    assert response.status_code == 200, response.text
    assert (response.json()["event_type"], response.json()["action"]) == ("qa_failed", "run_qa")


def test_a_hook_needs_an_existing_project(client, auth):
    assert _create(client, auth, "no-such-project").status_code == 404
