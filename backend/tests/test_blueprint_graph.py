"""A blueprint's components leave the knowledge graph with the blueprint."""

AUTH_DSL = """## Component: Auth_Service
**Depends on:** #User_Store

## Component: User_Store
**Technology:** SQLite
"""

BILLING_DSL = """## Component: Billing_Service
**Depends on:** #User_Store

## Component: User_Store
**Technology:** SQLite
"""


def _blueprint(client, auth, pid, name, dsl):
    response = client.post(
        f"/projects/{pid}/blueprints",
        json={"name": name, "description": name, "dsl_content": dsl},
        headers=auth,
    )
    assert response.status_code == 200, response.text
    return response.json()["id"]


def _graph(client, auth, pid):
    graph = client.get(f"/knowledge-graph/project/{pid}", headers=auth).json()
    nodes = sorted(n["id"].split(":", 1)[1] for n in graph["nodes"])
    edges = sorted((e["source"].split(":", 1)[1], e["target"].split(":", 1)[1]) for e in graph["edges"])
    return nodes, edges


def test_deleting_a_blueprint_removes_the_nodes_only_it_declares(client, auth, project):
    pid = project["id"]
    auth_bp = _blueprint(client, auth, pid, "Auth", AUTH_DSL)
    _blueprint(client, auth, pid, "Billing", BILLING_DSL)
    nodes, _ = _graph(client, auth, pid)
    assert nodes == ["component:auth-service", "component:billing-service", "component:user-store"]

    assert client.delete(f"/projects/{pid}/blueprints/{auth_bp}", headers=auth).status_code == 200

    nodes, edges = _graph(client, auth, pid)
    assert nodes == ["component:billing-service", "component:user-store"]
    assert edges == [("component:billing-service", "component:user-store")]


def _update(client, auth, pid, bp_id, name, dsl):
    response = client.put(
        f"/projects/{pid}/blueprints/{bp_id}",
        json={"name": name, "description": name, "dsl_content": dsl},
        headers=auth,
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_editing_a_blueprint_removes_the_nodes_its_dsl_no_longer_declares(client, auth, project):
    pid = project["id"]
    auth_bp = _blueprint(client, auth, pid, "Auth", AUTH_DSL + "\n## Component: Session_Cache\n")
    _blueprint(client, auth, pid, "Billing", BILLING_DSL)

    updated = _update(client, auth, pid, auth_bp, "Auth", "## Component: Auth_Service\n")
    assert [n["name"] for n in updated["parsed_nodes"]] == ["Auth_Service"]

    nodes, edges = _graph(client, auth, pid)
    # Session_Cache is gone; User_Store stays because Billing declares it too.
    assert nodes == ["component:auth-service", "component:billing-service", "component:user-store"]
    assert edges == [("component:billing-service", "component:user-store")]

    updated = _update(client, auth, pid, auth_bp, "Auth", "")
    assert updated["parsed_nodes"] == []
    nodes, _ = _graph(client, auth, pid)
    assert nodes == ["component:billing-service", "component:user-store"]
