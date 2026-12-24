"""Creating graph nodes and edges through the API validates the body."""


def test_a_node_without_its_required_fields_is_a_422(client, auth, project):
    response = client.post("/knowledge-graph/nodes", json={"project_id": project["id"]}, headers=auth)
    assert response.status_code == 422, response.text


def test_a_node_in_a_missing_project_is_a_404(client, auth):
    response = client.post(
        "/knowledge-graph/nodes",
        json={"project_id": "no-such-project", "node_type": "component", "title": "Api"},
        headers=auth,
    )
    assert response.status_code == 404, response.text


def test_an_edge_without_its_required_fields_is_a_422(client, auth):
    response = client.post("/knowledge-graph/edges", json={"source_id": "a"}, headers=auth)
    assert response.status_code == 422, response.text


def test_an_edge_to_a_missing_node_is_a_404(client, auth, project):
    response = client.post(
        "/knowledge-graph/nodes",
        json={"project_id": project["id"], "node_type": "component", "title": "Api"},
        headers=auth,
    )
    assert response.status_code == 200, response.text
    node_id = response.json()["id"]

    response = client.post(
        "/knowledge-graph/edges",
        json={"source_id": node_id, "target_id": "no-such-node", "relationship": "depends_on"},
        headers=auth,
    )
    assert response.status_code == 404, response.text
    assert client.get(f"/knowledge-graph/neighbors/{node_id}", headers=auth).json()["edges"] == []
