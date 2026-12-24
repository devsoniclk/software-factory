"""The phase readiness review counts requirements and work orders by status."""

from backend.services.llm_client import llm_client


def test_phase_review_counts_items_by_their_status(client, auth, project, monkeypatch):
    prompts = []

    async def chat_text(messages, **kwargs):
        prompts.append(messages[0]["content"])
        return "Ready enough."

    monkeypatch.setattr(llm_client, "chat_text", chat_text)
    base = f"/projects/{project['id']}/requirements"

    response = client.post(base, json={"title": "Sign in", "description": "Sign in"}, headers=auth)
    assert response.status_code == 200, response.text
    approved = response.json()
    for status in ("review", "approved"):
        response = client.patch(f"{base}/{approved['id']}/status", params={"new_status": status}, headers=auth)
        assert response.status_code == 200, response.text
    response = client.post(base, json={"title": "Sign out", "description": "Sign out"}, headers=auth)
    assert response.status_code == 200, response.text

    response = client.post(
        f"/projects/{project['id']}/blueprints",
        json={"name": "Auth", "description": "Auth", "dsl_content": "# Auth"},
        headers=auth,
    )
    assert response.status_code == 200, response.text
    blueprint = response.json()
    work_orders = f"/blueprints/{blueprint['id']}/work-orders"
    for title, path in [("Login form", ["in_progress", "completed"]),
                        ("Session store", ["in_progress", "blocked"]),
                        ("Logout button", [])]:
        response = client.post(work_orders, json={"title": title, "description": title}, headers=auth)
        assert response.status_code == 200, response.text
        wo = response.json()
        for status in path:
            response = client.patch(f"{work_orders}/{wo['id']}/status", params={"new_status": status}, headers=auth)
            assert response.status_code == 200, response.text

    response = client.get(f"/wo-extras/project/{project['id']}/phase-review", headers=auth)
    assert response.status_code == 200, response.text
    assert response.json()["stats"] == {
        "requirements": {"total": 2, "approved": 1},
        "blueprints": 1,
        "work_orders": {"total": 3, "completed": 1, "blocked": 1},
    }
    (prompt,) = prompts
    assert "2 total, 1 approved" in prompt
    assert "3 total, 1 completed, 1 blocked" in prompt
    assert "Sign in (approved)" in prompt
    assert "Session store (blocked)" in prompt
    assert "Status." not in prompt
