"""The guards the middleware advertises: auth, body size, CORS, headers."""


def test_oversized_body_is_rejected(client, auth):
    oversized = "x" * (3 * 1024 * 1024)
    response = client.post(
        "/projects", json={"name": oversized}, headers=auth
    )
    assert response.status_code == 413


def test_cors_preflight_allows_the_dev_frontend(client):
    response = client.options(
        "/projects",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_cors_does_not_echo_an_unknown_origin(client):
    response = client.options(
        "/projects",
        headers={
            "Origin": "http://evil.example",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.headers.get("access-control-allow-origin") is None


def test_options_is_not_authenticated(client):
    """Preflight carries no custom headers, so auth must skip it."""
    response = client.options(
        "/projects", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST"}
    )
    assert response.status_code != 401


def test_a_foreign_host_header_is_refused(client, auth):
    """A DNS-rebinding page reaches 127.0.0.1 but sends its own domain as Host."""
    response = client.get("/projects", headers={**auth, "Host": "evil.example:8099"})
    assert response.status_code == 400


def test_the_api_key_bootstrap_refuses_a_foreign_host(client):
    response = client.get("/health/api-key", headers={"Host": "evil.example:8099"})
    assert response.status_code == 400
    assert "api_key" not in response.text


def test_loopback_host_names_are_served(client):
    for host in ("localhost:8099", "127.0.0.1:8099"):
        assert client.get("/health", headers={"Host": host}).status_code == 200
