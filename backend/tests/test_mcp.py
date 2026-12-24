"""The MCP tools that coding agents call over /mcp."""

import asyncio
import json

from backend.models.database import Requirement
from backend.models.engine import AsyncSessionLocal


def _call(client, auth, name, arguments):
    response = client.post(
        "/mcp",
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/call",
              "params": {"name": name, "arguments": arguments}},
        headers=auth,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert "result" in body, body
    return json.loads(body["result"]["content"][0]["text"])


def test_search_context_finds_matches_past_the_first_rows(client, auth, project):
    async def _insert():
        async with AsyncSessionLocal() as db:
            for n in range(250):
                db.add(Requirement(project_id=project["id"], title=f"Filler {n}", description="nothing here"))
            db.add(Requirement(project_id=project["id"], title="Rotate signing keys", description="monthly"))
            await db.commit()
    asyncio.run(_insert())

    result = _call(client, auth, "search_context",
                   {"query": "signing keys", "project_id": project["id"], "types": ["requirements"]})
    assert [r["title"] for r in result["results"]] == ["Rotate signing keys"]


def test_search_context_matches_wildcards_literally(client, auth, project):
    for title in ["user_id is required", "user-id is shown"]:
        response = client.post(f"/projects/{project['id']}/requirements",
                               json={"title": title, "description": title}, headers=auth)
        assert response.status_code == 200, response.text

    result = _call(client, auth, "search_context",
                   {"query": "USER_ID", "project_id": project["id"], "types": ["requirements"]})
    assert [r["title"] for r in result["results"]] == ["user_id is required"]


def test_status_change_through_mcp_is_audited(client, auth, project):
    response = client.post(
        f"/projects/{project['id']}/blueprints",
        json={"name": "Auth", "description": "Auth", "dsl_content": "# Auth"},
        headers=auth,
    )
    assert response.status_code == 200, response.text
    response = client.post(
        f"/blueprints/{response.json()['id']}/work-orders",
        json={"title": "Login form", "description": "Build it"},
        headers=auth,
    )
    assert response.status_code == 200, response.text
    work_order = response.json()

    result = _call(client, auth, "update_work_order_status",
                   {"work_order_id": work_order["id"], "new_status": "in_progress",
                    "output": "Started on the form"})
    assert result["success"] is True

    response = client.get("/audit", params={"entity_id": work_order["id"]}, headers=auth)
    assert response.status_code == 200, response.text
    changes = [e for e in response.json() if e["action"] == "status_change"]
    assert len(changes) == 1
    assert json.loads(changes[0]["before_json"]) == {"status": "pending"}
    assert json.loads(changes[0]["after_json"]) == {"status": "in_progress"}
    assert changes[0]["actor"] == "mcp"
    updates = [e for e in response.json() if e["action"] == "update"]
    assert len(updates) == 1
    assert json.loads(updates[0]["after_json"]) == {"ai_output": "Started on the form"}
    assert updates[0]["actor"] == "mcp"


def _call_raw(client, auth, name, arguments):
    response = client.post(
        "/mcp",
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/call",
              "params": {"name": name, "arguments": arguments}},
        headers=auth,
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_bad_tool_arguments_are_a_tool_error_not_an_internal_error(client, auth):
    for name, arguments, message in [
        ("list_work_orders", {"status": "done"}, "Unknown status 'done'"),
        ("search_context", {"query": None}, "query must be a string"),
    ]:
        body = _call_raw(client, auth, name, arguments)
        assert "error" not in body, body
        assert body["result"]["isError"] is True
        assert message in json.loads(body["result"]["content"][0]["text"])["error"]


def test_list_work_orders_filters_by_a_valid_status(client, auth):
    result = _call(client, auth, "list_work_orders", {"status": "blocked"})
    assert all(wo["status"] == "blocked" for wo in result["work_orders"])


def test_malformed_requests_get_json_rpc_errors(client, auth):
    for payload, status, code in [
        ([{"jsonrpc": "2.0", "id": 1, "method": "ping"}], 400, -32600),
        ("ping", 400, -32600),
        ({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": ["list_work_orders"]}, 200, -32602),
        ({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
          "params": {"name": "list_work_orders", "arguments": "blocked"}}, 200, -32602),
    ]:
        response = client.post("/mcp", json=payload, headers=auth)
        assert response.status_code == status, response.text
        assert response.json()["error"]["code"] == code


def test_arguments_may_be_left_out_or_null(client, auth):
    for params in [{"name": "list_work_orders"}, {"name": "list_work_orders", "arguments": None}]:
        response = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                             "params": params}, headers=auth)
        assert "result" in response.json(), response.text
