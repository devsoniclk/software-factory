"""Recording a work order's output and commit."""


def _work_order(client, auth, project):
    bp = client.post(f"/projects/{project['id']}/blueprints",
                     json={"name": "Auth", "description": "Auth"}, headers=auth).json()
    response = client.post(f"/blueprints/{bp['id']}/work-orders",
                           json={"title": "Login form", "description": "Build it"}, headers=auth)
    assert response.status_code == 200, response.text
    return f"/blueprints/{bp['id']}/work-orders/{response.json()['id']}/output"


def test_recording_a_commit_keeps_the_output(client, auth, project):
    url = _work_order(client, auth, project)
    response = client.patch(url, json={"ai_output": "Added the form"}, headers=auth)
    assert response.status_code == 200, response.text

    response = client.patch(url, json={"git_commit": "3f2a9c1"}, headers=auth)
    assert response.status_code == 200, response.text
    assert response.json()["ai_output"] == "Added the form"
    assert response.json()["git_commit"] == "3f2a9c1"

    response = client.patch(url, json={"ai_output": "Added the form and its tests"}, headers=auth)
    assert response.json()["ai_output"] == "Added the form and its tests"
    assert response.json()["git_commit"] == "3f2a9c1"


def test_output_fields_must_be_text(client, auth, project):
    url = _work_order(client, auth, project)
    assert client.patch(url, json={"git_commit": 123}, headers=auth).status_code == 422
    assert client.patch(url, json={"git_commit": "x" * 101}, headers=auth).status_code == 422
