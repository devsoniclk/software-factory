"""Configuration API: document templates and work order strategies."""


def test_updating_a_doc_template_checks_the_fields(client, auth):
    created = client.post("/config/doc-templates", json={"name": "PRD"}, headers=auth).json()
    url = f"/config/doc-templates/{created['id']}"
    for body in ({"name": ""}, {"name": 5}, {"body": ["a"]}, {"variables_json": {"a": 1}}):
        assert client.patch(url, json=body, headers=auth).status_code == 422, body

    response = client.patch(url, json={"name": None}, headers=auth)
    assert response.status_code == 200, response.text
    assert response.json()["name"] == "PRD"

    response = client.patch(url, json={"name": "PRD v2", "description": None}, headers=auth)
    assert response.status_code == 200, response.text
    assert response.json()["name"] == "PRD v2"
    listed = {t["id"]: t for t in client.get("/config/doc-templates", headers=auth).json()}
    assert listed[created["id"]]["name"] == "PRD v2"


def test_updating_a_wo_strategy_checks_the_fields(client, auth):
    created = client.post("/config/wo-strategies", json={"name": "By team"}, headers=auth).json()
    url = f"/config/wo-strategies/{created['id']}"
    for body in ({"name": ""}, {"name": 5}, {"prompt_addendum": {"a": 1}}):
        assert client.patch(url, json=body, headers=auth).status_code == 422, body

    response = client.patch(url, json={"name": None, "prompt_addendum": "One WO per team."}, headers=auth)
    assert response.status_code == 200, response.text
    listed = {s["id"]: s for s in client.get("/config/wo-strategies", headers=auth).json()}
    assert listed[created["id"]]["name"] == "By team"
    assert listed[created["id"]]["prompt_addendum"] == "One WO per team."


def test_a_wo_strategy_needs_a_name(client, auth):
    for body in ({}, {"name": None}, {"name": ""}):
        assert client.post("/config/wo-strategies", json=body, headers=auth).status_code == 422, body
