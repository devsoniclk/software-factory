"""Document flags and the notifications they raise."""


def _project(client, auth, name):
    response = client.post("/projects", json={"name": name}, headers=auth)
    assert response.status_code == 200, response.text
    return response.json()["id"]


def _flag_titles(client, auth, project_id):
    response = client.get("/notifications", params={"project_id": project_id}, headers=auth)
    assert response.status_code == 200, response.text
    return [n for n in response.json() if n["notification_type"] == "flag"]


def test_a_flag_notifies_only_the_project_it_belongs_to(client, auth):
    flagged, other = _project(client, auth, "Flagged"), _project(client, auth, "Other")
    req = client.post(f"/projects/{flagged}/requirements", json={"title": "Sign in"}, headers=auth).json()

    response = client.post("/flags", json={"entity_type": "requirement", "entity_id": req["id"],
                                           "reason": "Needs a security review"}, headers=auth)
    assert response.status_code == 200, response.text

    (notification,) = _flag_titles(client, auth, flagged)
    assert notification["project_id"] == flagged
    assert notification["entity_id"] == req["id"]
    assert _flag_titles(client, auth, other) == []

    assert client.delete(f"/projects/{flagged}", headers=auth).status_code == 200
    assert _flag_titles(client, auth, other) == []


def test_flags_on_each_document_type_find_their_project(client, auth, project):
    pid = project["id"]
    bp = client.post(f"/projects/{pid}/blueprints", json={"name": "Auth"}, headers=auth).json()
    wo = client.post(f"/blueprints/{bp['id']}/work-orders", json={"title": "Build it"}, headers=auth)
    assert wo.status_code == 200, wo.text
    fb = client.post(f"/projects/{pid}/feedbacks", json={"raw_text": "Slow page", "source": "manual"}, headers=auth)
    assert fb.status_code == 200, fb.text

    for entity_type, entity_id in (("blueprint", bp["id"]), ("work_order", wo.json()["id"]),
                                   ("feedback", fb.json()["id"])):
        assert client.post("/flags", json={"entity_type": entity_type, "entity_id": entity_id},
                           headers=auth).status_code == 200
    assert sorted(n["entity_type"] for n in _flag_titles(client, auth, pid)) == ["blueprint", "feedback", "work_order"]
    assert all(n["project_id"] == pid for n in _flag_titles(client, auth, pid))
