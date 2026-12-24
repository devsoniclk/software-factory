"""The guards the middleware advertises: auth, body size, CORS, headers."""


def test_oversized_body_is_rejected(client, auth):
    oversized = "x" * (3 * 1024 * 1024)
    response = client.post(
        "/projects", json={"name": oversized}, headers=auth
    )
    assert response.status_code == 413


def _padded_ping(padding, size=64 * 1024):
    """A valid JSON-RPC ping sent in chunks, padded with `padding` spaces."""
    yield b'{"jsonrpc": "2.0", "id": 1, "method": "ping", "pad": "'
    sent = 0
    while sent < padding:
        n = min(size, padding - sent)
        sent += n
        yield b" " * n
    yield b'"}'


def test_oversized_body_without_content_length_is_rejected(client, auth):
    # A chunked body has no Content-Length header, so the limit has to be
    # enforced on the bytes that actually arrive.
    response = client.post(
        "/mcp",
        content=_padded_ping(3 * 1024 * 1024),
        headers={**auth, "Content-Type": "application/json"},
    )
    assert "content-length" not in response.request.headers
    assert response.status_code == 413


def test_small_body_without_content_length_is_accepted(client, auth):
    response = client.post(
        "/mcp",
        content=_padded_ping(1024),
        headers={**auth, "Content-Type": "application/json"},
    )
    assert "content-length" not in response.request.headers
    assert response.status_code == 200
    assert response.json() == {"jsonrpc": "2.0", "id": 1, "result": {}}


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


def test_responses_from_the_middleware_carry_the_security_headers(client, auth):
    responses = [
        client.get("/projects", headers=auth),                                   # 200 from a route
        client.get("/projects"),                                                 # 401, no API key
        client.post("/projects", json={"name": "x" * (3 * 1024 * 1024)}, headers=auth),  # 413
        client.get("/projects", headers={**auth, "Host": "evil.example:8099"}),  # 400, foreign host
    ]
    assert [r.status_code for r in responses] == [200, 401, 413, 400]
    for response in responses:
        assert response.headers.get("X-Content-Type-Options") == "nosniff", response.status_code
        assert response.headers.get("X-Frame-Options") == "DENY", response.status_code
        assert response.headers.get("Cache-Control") == "no-store", response.status_code
