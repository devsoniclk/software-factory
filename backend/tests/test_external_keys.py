"""User-managed API keys for headless automation."""

from datetime import datetime, timedelta, timezone


def _key(client, auth, **body):
    response = client.post("/api-keys", json={"name": "ci", **body}, headers=auth)
    assert response.status_code == 200, response.text
    return response.json()["key"]


def test_a_key_works_until_it_expires(client, auth):
    future = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    past = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()

    assert client.get("/projects", headers={"X-API-Key": _key(client, auth)}).status_code == 200
    assert client.get("/projects", headers={"X-API-Key": _key(client, auth, expires_at=future)}).status_code == 200
    assert client.get("/projects", headers={"X-API-Key": _key(client, auth, expires_at=past)}).status_code == 401
    assert client.get("/projects", headers={"X-API-Key": _key(client, auth, expires_at="2020-01-01")}).status_code == 401
    assert client.get("/projects", headers={"X-API-Key": _key(client, auth, expires_at="2020-01-01T00:00:00Z")}).status_code == 401


def test_an_unreadable_expiry_is_refused(client, auth):
    response = client.post("/api-keys", json={"name": "ci", "expires_at": "next week"}, headers=auth)
    assert response.status_code == 422


def test_updating_a_key_checks_the_fields(client, auth):
    created = client.post("/api-keys", json={"name": "ci"}, headers=auth).json()
    url = f"/api-keys/{created['id']}"
    for body in ({"enabled": "maybe"}, {"name": ""}, {"name": 5}):
        assert client.patch(url, json=body, headers=auth).status_code == 422, body

    response = client.patch(url, json={"enabled": "false", "name": "ci runner"}, headers=auth)
    assert response.status_code == 200, response.text
    assert response.json()["enabled"] is False
    assert response.json()["name"] == "ci runner"
    assert client.get("/projects", headers={"X-API-Key": created["key"]}).status_code == 401


def test_updating_a_hook_checks_the_fields(client, auth, project):
    created = client.post(f"/hooks/project/{project['id']}",
                          json={"name": "notify", "event_type": "wo_completed", "action": "notify"},
                          headers=auth).json()
    url = f"/hooks/{created['id']}"
    for body in ({"enabled": "maybe"}, {"name": None, "config_json": {"a": 1}}):
        assert client.patch(url, json=body, headers=auth).status_code == 422, body

    response = client.patch(url, json={"enabled": False}, headers=auth)
    assert response.status_code == 200, response.text
    assert response.json()["enabled"] is False
    assert response.json()["name"] == "notify"
