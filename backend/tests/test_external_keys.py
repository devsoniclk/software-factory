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
