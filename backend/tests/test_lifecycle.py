"""Copying a project keeps its documents and their numbering."""


def _create_requirement(client, auth, project_id, title):
    response = client.post(f"/projects/{project_id}/requirements",
                           json={"title": title, "description": title}, headers=auth)
    assert response.status_code == 200, response.text
    return response.json()


def _create_blueprint(client, auth, project_id, name):
    response = client.post(f"/projects/{project_id}/blueprints",
                           json={"name": name, "description": name, "dsl_content": f"# {name}"},
                           headers=auth)
    assert response.status_code == 200, response.text
    return response.json()


def _copy(client, auth, project_id, **body):
    response = client.post(f"/lifecycle/project/{project_id}/copy",
                           json={"new_name": "Test project copy", **body}, headers=auth)
    assert response.status_code == 200, response.text
    return response.json()


def test_new_documents_in_a_copy_do_not_reuse_copied_ids(client, auth, project):
    originals = [_create_requirement(client, auth, project["id"], t)["req_id"] for t in ("Sign in", "Sign out")]
    original_bp = _create_blueprint(client, auth, project["id"], "Auth")["bp_id"]

    copy_id = _copy(client, auth, project["id"])["new_project_id"]
    added = _create_requirement(client, auth, copy_id, "Reset password")["req_id"]
    added_bp = _create_blueprint(client, auth, copy_id, "Billing")["bp_id"]

    response = client.get(f"/projects/{copy_id}/requirements", headers=auth)
    req_ids = [r["req_id"] for r in response.json()]
    assert sorted(req_ids) == sorted(originals + [added])
    assert len(set(req_ids)) == 3
    assert added_bp != original_bp


def _work_orders(client, auth, blueprint_id):
    response = client.get(f"/blueprints/{blueprint_id}/work-orders", headers=auth)
    assert response.status_code == 200, response.text
    return response.json()


def test_work_orders_are_copied_when_asked_and_point_at_the_copied_requirements(client, auth, project):
    requirement = _create_requirement(client, auth, project["id"], "Sign in")
    blueprint = _create_blueprint(client, auth, project["id"], "Auth")
    response = client.post(f"/blueprints/{blueprint['id']}/work-orders",
                           json={"title": "Login form", "description": "Build it",
                                 "requirement_ids": [requirement["id"]]},
                           headers=auth)
    assert response.status_code == 200, response.text
    original = response.json()

    without = _copy(client, auth, project["id"])
    (bp_without,) = client.get(f"/projects/{without['new_project_id']}/blueprints", headers=auth).json()
    assert _work_orders(client, auth, bp_without["id"]) == []

    result = _copy(client, auth, project["id"], include_work_orders=True)
    assert result["work_orders_copied"] == 1
    copy_id = result["new_project_id"]
    (copied_req,) = client.get(f"/projects/{copy_id}/requirements", headers=auth).json()
    (copied_bp,) = client.get(f"/projects/{copy_id}/blueprints", headers=auth).json()
    (copied_wo,) = _work_orders(client, auth, copied_bp["id"])
    assert copied_wo["id"] != original["id"]
    assert copied_wo["title"] == "Login form"
    assert copied_wo["wo_id"] == original["wo_id"]
    assert copied_wo["requirement_ids"] == [copied_req["id"]]

    response = client.post(f"/blueprints/{copied_bp['id']}/work-orders",
                           json={"title": "Logout button", "description": "Build it"}, headers=auth)
    assert response.status_code == 200, response.text
    assert response.json()["wo_id"] != original["wo_id"]


AUTH_DSL = """## Component: Auth_Service
**Depends on:** #User_Store

## Component: User_Store
**Technology:** SQLite
"""


def _graph_ids(client, auth, project_id):
    graph = client.get(f"/knowledge-graph/project/{project_id}", headers=auth).json()
    return sorted(n["id"] for n in graph["nodes"]), sorted((e["source"], e["target"]) for e in graph["edges"])


def test_a_copy_keeps_each_document_whole_and_gets_its_own_graph(client, auth, project):
    requirement = client.post(
        f"/projects/{project['id']}/requirements",
        json={"title": "Sign in", "description": "Sign in",
              "acceptance_criteria": ["users can sign in"]},
        headers=auth,
    ).json()
    assert requirement["ears_warnings"]
    response = client.post(f"/projects/{project['id']}/blueprints",
                           json={"name": "Auth", "description": "Auth", "dsl_content": AUTH_DSL,
                                 "constraints": ["No third party identity provider"]},
                           headers=auth)
    assert response.status_code == 200, response.text
    original = response.json()
    response = client.put(f"/projects/{project['id']}/blueprints/{original['id']}",
                          json={"name": "Auth", "description": "Auth", "dsl_content": AUTH_DSL,
                                "constraints": ["No third party identity provider"]},
                          headers=auth)
    assert response.json()["version"] == 2

    copy_id = _copy(client, auth, project["id"])["new_project_id"]

    (copied_req,) = client.get(f"/projects/{copy_id}/requirements", headers=auth).json()
    assert copied_req["ears_warnings"] == requirement["ears_warnings"]
    assert copied_req["created_by"] == requirement["created_by"]

    (copied,) = client.get(f"/projects/{copy_id}/blueprints", headers=auth).json()
    assert copied["constraints"] == ["No third party identity provider"]
    assert copied["version"] == 2
    assert sorted(n["name"] for n in copied["parsed_nodes"]) == ["Auth_Service", "User_Store"]
    assert all(n["id"].startswith(f"{copy_id}:") for n in copied["parsed_nodes"])
    assert all(n["blueprint_id"] == copied["id"] for n in copied["parsed_nodes"])

    nodes, edges = _graph_ids(client, auth, copy_id)
    assert nodes == sorted([f"{copy_id}:component:auth-service", f"{copy_id}:component:user-store",
                            copied_req["id"]])
    assert edges == [(f"{copy_id}:component:auth-service", f"{copy_id}:component:user-store")]

    # Deleting the copied blueprint leaves the original project's graph alone.
    assert client.delete(f"/projects/{copy_id}/blueprints/{copied['id']}", headers=auth).status_code == 200
    original_nodes, _ = _graph_ids(client, auth, project["id"])
    assert f"{project['id']}:component:auth-service" in original_nodes
