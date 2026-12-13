"""The app boots, serves health, and refuses unauthenticated calls."""

from backend.config.settings import settings


def test_health_is_public(client):
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "1024-studio"


def test_security_headers_are_set(client):
    headers = client.get("/health").headers
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert headers["X-Frame-Options"] == "DENY"
    assert headers["Cache-Control"] == "no-store"


def test_projects_require_an_api_key(client):
    assert client.get("/projects").status_code == 401
    assert client.get("/projects", headers={"X-API-Key": "wrong"}).status_code == 401


def test_valid_key_is_accepted(client, auth):
    assert client.get("/projects", headers=auth).status_code == 200


def test_unknown_path_is_404_once_authenticated(client, auth):
    assert client.get("/no-such-endpoint", headers=auth).status_code == 404


def test_api_key_bootstrap_refuses_non_loopback(client):
    """The key is only handed to loopback callers; TestClient is not one."""
    assert client.get("/health/api-key").status_code == 403


def test_settings_honour_studio_home():
    """The suite runs against a throwaway directory, not the real home."""
    assert settings.db_path.endswith("data.db")
    assert "studio-tests-" in settings.db_path
