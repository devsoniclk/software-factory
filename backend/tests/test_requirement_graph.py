"""A requirement's node in the knowledge graph follows the requirement."""


def _requirement(client, auth, pid, title="Users can sign in"):
    response = client.post(f"/projects/{pid}/requirements", json={"title": title}, headers=auth)
    assert response.status_code == 200, response.text
    return response.json()["id"]


def test_deleting_a_requirement_removes_its_node_and_edges(client, auth, project):
    pid = project["id"]
    kept = _requirement(client, auth, pid, "Kept")
    gone = _requirement(client, auth, pid, "Gone")
    for source, target in ((kept, gone), (gone, kept)):
        response = client.post(
            "/knowledge-graph/edges",
            json={"source_id": source, "target_id": target, "relationship": "related_to"},
            headers=auth,
        )
        assert response.status_code == 200

    assert client.delete(f"/projects/{pid}/requirements/{gone}", headers=auth).status_code == 200

    graph = client.get(f"/knowledge-graph/project/{pid}", headers=auth).json()
    assert [n["id"] for n in graph["nodes"]] == [kept]
    assert graph["edges"] == []
    assert client.get(f"/knowledge-graph/neighbors/{kept}", headers=auth).json()["edges"] == []
