"""Deleting a project removes everything that belongs to it."""


def test_deleting_a_project_removes_its_knowledge_graph(client, auth, project):
    pid = project["id"]
    response = client.post(
        "/knowledge-graph/nodes",
        json={"project_id": pid, "node_type": "feature", "title": "Login"},
        headers=auth,
    )
    assert response.status_code == 200
    assert client.get(f"/knowledge-graph/project/{pid}", headers=auth).json()["nodes"]

    assert client.delete(f"/projects/{pid}", headers=auth).status_code == 200

    graph = client.get(f"/knowledge-graph/project/{pid}", headers=auth).json()
    assert graph["nodes"] == []


def test_deleting_a_project_clears_its_unread_notifications(client, auth, project):
    pid = project["id"]
    before = client.get("/notifications/unread-count", headers=auth).json()["count"]
    hook = client.post(
        f"/hooks/project/{pid}",
        json={"name": "Ping", "event_type": "wo_completed", "action": "notify"},
        headers=auth,
    ).json()
    assert client.post(f"/hooks/{hook['id']}/trigger", headers=auth).status_code == 200
    assert client.get("/notifications/unread-count", headers=auth).json()["count"] == before + 1

    assert client.delete(f"/projects/{pid}", headers=auth).status_code == 200

    assert client.get("/notifications/unread-count", headers=auth).json()["count"] == before
    assert client.get(f"/hooks/project/{pid}", headers=auth).json() == []


def test_deleting_a_project_still_removes_its_requirements(client, auth, project):
    pid = project["id"]
    created = client.post(
        f"/projects/{pid}/requirements",
        json={"title": "Users can sign in"},
        headers=auth,
    )
    assert created.status_code == 200, created.text
    req_id = created.json()["id"]

    assert client.delete(f"/projects/{pid}", headers=auth).status_code == 200

    assert client.get(f"/projects/{pid}", headers=auth).status_code == 404
    assert client.get(f"/projects/{pid}/requirements/{req_id}", headers=auth).status_code == 404


def test_deleting_a_missing_project_is_404(client, auth):
    assert client.delete("/projects/000000000000", headers=auth).status_code == 404
