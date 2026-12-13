"""The lifecycle the product advertises: requirement → blueprint → work order → test case."""


def test_requirement_carries_ears_feedback(client, auth, project):
    created = client.post(
        f"/projects/{project['id']}/requirements",
        json={
            "title": "Export invoices",
            "acceptance_criteria": [
                "When the user clicks export, the system shall download a CSV.",
                "export should be fast",
            ],
        },
        headers=auth,
    )
    assert created.status_code == 200, created.text
    requirement = created.json()
    assert requirement["req_id"].startswith("REQ-")

    check = client.get(
        f"/projects/{project['id']}/requirements/{requirement['id']}/ears-check",
        headers=auth,
    )
    assert check.status_code == 200
    body = check.json()
    assert body["total"] == 2
    assert body["conforming"] == 1
    assert body["warnings"][0]["text"] == "export should be fast"


def test_requirement_is_listed_for_its_project(client, auth, project):
    client.post(
        f"/projects/{project['id']}/requirements",
        json={"title": "Listed requirement"},
        headers=auth,
    )
    listed = client.get(f"/projects/{project['id']}/requirements", headers=auth)
    assert listed.status_code == 200
    assert [r["title"] for r in listed.json()] == ["Listed requirement"]


def test_blueprint_and_work_order(client, auth, project):
    blueprint = client.post(
        f"/projects/{project['id']}/blueprints",
        json={"name": "Invoice service", "description": "CSV export", "dsl_content": "# Invoice service\n"},
        headers=auth,
    )
    assert blueprint.status_code == 200, blueprint.text
    bp = blueprint.json()
    assert bp["bp_id"].startswith("BLU-")

    fetched = client.get(f"/projects/{project['id']}/blueprints/{bp['id']}", headers=auth)
    assert fetched.status_code == 200

    work_order = client.post(
        f"/blueprints/{bp['id']}/work-orders",
        json={"title": "Implement CSV writer"},
        headers=auth,
    )
    assert work_order.status_code == 200, work_order.text
    wo = work_order.json()
    assert wo["wo_id"].startswith("WO-")
    assert wo["wo_id"].endswith("-001")


def test_test_case_is_attached_to_its_requirement(client, auth, project):
    requirement = client.post(
        f"/projects/{project['id']}/requirements",
        json={"title": "Needs a test"},
        headers=auth,
    ).json()

    created = client.post(
        f"/requirements/{requirement['id']}/tests",
        json={"name": "exports an empty CSV", "test_type": "unit"},
        headers=auth,
    )
    assert created.status_code == 200, created.text

    listed = client.get(f"/projects/{project['id']}/tests", headers=auth)
    assert listed.status_code == 200
    assert [t["name"] for t in listed.json()] == ["exports an empty CSV"]


def test_requirement_for_missing_project_is_404(client, auth):
    response = client.post(
        f"/projects/nope/requirements", json={"title": "orphan"}, headers=auth
    )
    assert response.status_code == 404
