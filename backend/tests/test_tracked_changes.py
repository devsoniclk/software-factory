"""Tracked changes: agent-proposed edits that a person accepts or rejects."""

import pytest


@pytest.fixture()
def requirement(client, auth, project):
    response = client.post(
        f"/projects/{project['id']}/requirements",
        json={"title": "Sign in", "description": "Users sign in"},
        headers=auth,
    )
    assert response.status_code == 200, response.text
    return response.json()


def _propose(client, auth, requirement, field, after_text):
    return client.post(
        "/tracked-changes",
        json={"entity_type": "requirement", "entity_id": requirement["id"],
              "field": field, "before_text": "", "after_text": after_text},
        headers=auth,
    )


def test_accepting_a_change_updates_the_field(client, auth, project, requirement):
    response = _propose(client, auth, requirement, "title", "Sign in with a passkey")
    assert response.status_code == 200, response.text
    response = client.patch(f"/tracked-changes/{response.json()['id']}/accept", headers=auth)
    assert response.status_code == 200, response.text

    response = client.get(f"/projects/{project['id']}/requirements/{requirement['id']}", headers=auth)
    assert response.json()["title"] == "Sign in with a passkey"


@pytest.mark.parametrize("field, value", [
    ("priority", "high"),
    ("project_id", "another-project"),
    ("id", "new-id"),
    ("status", "approved"),
])
def test_a_change_to_a_field_that_is_not_editable_text_is_refused(client, auth, project, requirement, field, value):
    response = _propose(client, auth, requirement, field, value)
    assert response.status_code == 422, response.text

    response = client.get(f"/projects/{project['id']}/requirements", headers=auth)
    assert response.status_code == 200, response.text
    (listed,) = response.json()
    assert listed["id"] == requirement["id"]
    assert listed["priority"] == requirement["priority"]
    assert listed["status"] == "draft"


def test_a_rejected_change_cannot_be_accepted_later(client, auth, project, requirement):
    change = _propose(client, auth, requirement, "title", "Proposed title").json()
    response = client.patch(f"/tracked-changes/{change['id']}/reject", headers=auth)
    assert response.status_code == 200, response.text

    response = client.patch(f"/tracked-changes/{change['id']}/accept", headers=auth)
    assert response.status_code == 409, response.text
    response = client.get(f"/projects/{project['id']}/requirements/{requirement['id']}", headers=auth)
    assert response.json()["title"] == "Sign in"


def test_an_accepted_change_cannot_be_rejected_later(client, auth, requirement):
    change = _propose(client, auth, requirement, "description", "Users sign in with SSO").json()
    response = client.patch(f"/tracked-changes/{change['id']}/accept", headers=auth)
    assert response.status_code == 200, response.text

    response = client.patch(f"/tracked-changes/{change['id']}/reject", headers=auth)
    assert response.status_code == 409, response.text
    listed = client.get("/tracked-changes", params={"entity_id": requirement["id"]}, headers=auth).json()
    assert [c["status"] for c in listed] == ["accepted"]
