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
