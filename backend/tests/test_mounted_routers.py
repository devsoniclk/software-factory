"""The analytics and ER diagram APIs the frontend calls are served."""

AUTH_DSL = """## Model: User
**Fields:** id (UUID), email (str)
**Relationships:** has many Session
"""


def test_project_analytics_and_summary(client, auth, project):
    client.post(f"/projects/{project['id']}/requirements", json={"title": "Sign in"}, headers=auth)
    response = client.get(f"/analytics/project/{project['id']}", headers=auth)
    assert response.status_code == 200, response.text
    assert client.get("/analytics/project/no-such-project", headers=auth).status_code == 404

    summary = client.get("/analytics/summary", headers=auth)
    assert summary.status_code == 200, summary.text
    assert summary.json()["total_projects"] >= 1
    assert summary.json()["total_requirements"] >= 1


def test_er_diagram_for_a_project_and_a_blueprint(client, auth, project):
    bp = client.post(f"/projects/{project['id']}/blueprints",
                     json={"name": "Auth", "dsl_content": AUTH_DSL}, headers=auth).json()
    response = client.get(f"/er-diagram/project/{project['id']}", headers=auth)
    assert response.status_code == 200, response.text
    (user,) = response.json()["entities"]
    assert [f["name"] for f in user["fields"]] == ["id", "email"]
    response = client.get(f"/er-diagram/blueprint/{bp['id']}", headers=auth)
    assert response.status_code == 200, response.text
    assert response.json()["relationships"][0]["target"] == "Session"
    assert client.get("/er-diagram/blueprint/no-such-blueprint", headers=auth).status_code == 404
