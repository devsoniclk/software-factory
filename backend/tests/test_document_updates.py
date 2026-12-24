"""PATCH routes for QA flows, feedback themes and artifacts check their fields."""


def test_updating_a_qa_flow_checks_the_fields(client, auth, project):
    created = client.post(f"/qa-flows/project/{project['id']}", json={"name": "Checkout"}, headers=auth)
    assert created.status_code == 200, created.text
    url = f"/qa-flows/{created.json()['id']}"
    for body in ({"name": ""}, {"name": 5}, {"test_code": ["step"]}):
        assert client.patch(url, json=body, headers=auth).status_code == 422, body

    response = client.patch(url, json={"name": None, "target_url": "http://localhost:5173"}, headers=auth)
    assert response.status_code == 200, response.text
    assert response.json()["name"] == "Checkout"
    assert response.json()["target_url"] == "http://localhost:5173"


def test_a_theme_keeps_a_readable_list_of_feedback_ids(client, auth, project):
    url = f"/feedback-themes/project/{project['id']}"
    for bad in ("not json", '{"a": 1}', "[1, 2]"):
        assert client.post(url, json={"name": "Speed", "feedback_ids_json": bad}, headers=auth).status_code == 422, bad

    created = client.post(url, json={"name": "Speed", "feedback_ids_json": '["fb1"]'}, headers=auth)
    assert created.status_code == 200, created.text
    theme_url = f"/feedback-themes/{created.json()['id']}"
    for body in ({"name": ""}, {"feedback_ids_json": "not json"}, {"color": 7}):
        assert client.patch(theme_url, json=body, headers=auth).status_code == 422, body

    response = client.patch(theme_url, json={"name": None, "feedback_ids_json": '["fb1", "fb2"]'}, headers=auth)
    assert response.status_code == 200, response.text
    (theme,) = client.get(url, headers=auth).json()
    assert theme["name"] == "Speed"
    assert theme["feedback_count"] == 2


def test_updating_an_artifact_checks_the_fields(client, auth, project):
    created = client.post(f"/artifacts/project/{project['id']}",
                          files={"file": ("notes.md", b"# hello", "text/plain")},
                          data={"description": "test"}, headers=auth)
    assert created.status_code == 200, created.text
    url = f"/artifacts/{created.json()['id']}"
    for body in ({"description": ["a"]}, {"text_content": {"a": 1}}):
        assert client.patch(url, json=body, headers=auth).status_code == 422, body

    response = client.patch(url, json={"description": "Design notes", "text_content": None}, headers=auth)
    assert response.status_code == 200, response.text
    assert response.json()["description"] == "Design notes"
    assert client.get(f"{url}/text", headers=auth).json()["text_content"] == "# hello"
