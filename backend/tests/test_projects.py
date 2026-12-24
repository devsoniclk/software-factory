"""Project CRUD over the real API."""


def test_create_and_read(client, auth):
    created = client.post(
        "/projects", json={"name": "Payments", "description": "billing work"}, headers=auth
    )
    assert created.status_code == 200
    project = created.json()
    assert project["name"] == "Payments"

    fetched = client.get(f"/projects/{project['id']}", headers=auth)
    assert fetched.status_code == 200
    assert fetched.json()["description"] == "billing work"

    listed = client.get("/projects", headers=auth)
    assert any(p["id"] == project["id"] for p in listed.json())


def test_update(client, auth, project):
    updated = client.put(
        f"/projects/{project['id']}", json={"name": "Renamed"}, headers=auth
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "Renamed"


def test_delete_removes_it(client, auth):
    created = client.post("/projects", json={"name": "Temporary"}, headers=auth).json()
    assert client.delete(f"/projects/{created['id']}", headers=auth).status_code == 200
    assert client.get(f"/projects/{created['id']}", headers=auth).status_code == 404


def test_name_is_required(client, auth):
    assert client.post("/projects", json={}, headers=auth).status_code == 422


def test_unknown_project_is_404(client, auth):
    assert client.get("/projects/does-not-exist", headers=auth).status_code == 404


def test_archived_projects_do_not_shorten_a_page(client, auth):
    active = client.post("/projects", json={"name": "Active"}, headers=auth).json()
    for name in ("Archived one", "Archived two"):
        archived = client.post("/projects", json={"name": name}, headers=auth).json()
        assert client.post(f"/lifecycle/project/{archived['id']}/archive", headers=auth).status_code == 200

    page = client.get("/projects", params={"limit": 2}, headers=auth).json()
    assert len(page) == 2
    assert page[0]["id"] == active["id"]
    assert not any(p["name"].startswith("Archived") for p in page)

    everything = client.get("/projects", params={"limit": 2, "include_archived": True}, headers=auth).json()
    assert [p["name"] for p in everything] == ["Archived two", "Archived one"]
