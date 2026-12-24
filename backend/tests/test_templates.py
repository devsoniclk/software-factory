"""Project templates are served and can be applied."""


def test_templates_are_listed_and_applied(client, auth):
    response = client.get("/templates", headers=auth)
    assert response.status_code == 200, response.text
    ids = [t["id"] for t in response.json()]
    assert "web_application" in ids

    detail = client.get("/templates/web_application", headers=auth)
    assert detail.status_code == 200, detail.text
    assert len(detail.json()["requirements"]) == 10

    response = client.post("/templates/web_application/apply",
                           json={"project_name": "Shop", "project_description": "A shop"}, headers=auth)
    assert response.status_code == 200, response.text
    pid = response.json()["project_id"]
    assert client.get(f"/projects/{pid}", headers=auth).json()["name"] == "Shop"
    assert len(client.get(f"/projects/{pid}/requirements", headers=auth).json()) == 10
    assert len(client.get(f"/projects/{pid}/blueprints", headers=auth).json()) == 1

    assert client.get("/templates/no_such_template", headers=auth).status_code == 404


def test_template_requirements_get_warnings_graph_nodes_and_a_first_version(client, auth):
    response = client.post("/templates/web_application/apply",
                           json={"project_name": "Shop", "project_description": "A shop"}, headers=auth)
    assert response.status_code == 200, response.text
    pid = response.json()["project_id"]

    reqs = client.get(f"/projects/{pid}/requirements", params={"limit": 200}, headers=auth).json()
    assert len(reqs) == response.json()["requirements_created"] == 10
    # "Users can register with email/password" is not an EARS sentence.
    assert all(r["ears_warnings"] for r in reqs)

    graph = client.get(f"/knowledge-graph/project/{pid}", headers=auth).json()
    assert {n["id"] for n in graph["nodes"]} >= {r["id"] for r in reqs}

    for r in reqs:
        versions = client.get(f"/versions/requirement/{r['id']}", headers=auth).json()
        assert [v["version_number"] for v in versions] == [1], r["req_id"]
    (bp,) = client.get(f"/projects/{pid}/blueprints", headers=auth).json()
    assert [v["version_number"] for v in client.get(f"/versions/blueprint/{bp['id']}", headers=auth).json()] == [1]

    # The next requirement made by hand carries on the numbering.
    new = client.post(f"/projects/{pid}/requirements", json={"title": "Wish lists"}, headers=auth).json()
    assert new["req_id"] == "REQ-SHOP-011"
