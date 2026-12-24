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
