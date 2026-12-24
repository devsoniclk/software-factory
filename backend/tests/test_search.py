"""Global search matches the literal text of the query."""


def _titles(client, auth, project_id, q):
    response = client.get(
        "/search",
        params={"q": q, "project_id": project_id, "types": "requirements"},
        headers=auth,
    )
    assert response.status_code == 200, response.text
    return sorted(item["title"] for item in response.json()["results"])


def test_like_wildcards_in_the_query_match_only_themselves(client, auth, project):
    for title in ["Store user tokens", "Cap at 100% of quota", "user_id is required", "user-id is shown"]:
        response = client.post(
            f"/projects/{project['id']}/requirements",
            json={"title": title, "description": title},
            headers=auth,
        )
        assert response.status_code == 200, response.text

    assert _titles(client, auth, project["id"], "_") == ["user_id is required"]
    assert _titles(client, auth, project["id"], "%") == ["Cap at 100% of quota"]
    assert _titles(client, auth, project["id"], "user_id") == ["user_id is required"]
    assert _titles(client, auth, project["id"], "r_t") == []
    assert _titles(client, auth, project["id"], "USER") == [
        "Store user tokens",
        "user-id is shown",
        "user_id is required",
    ]


def test_results_carry_plain_status_values_and_work_order_ids(client, auth, project):
    response = client.post(
        f"/projects/{project['id']}/requirements",
        json={"title": "Export invoices", "description": "Export invoices as PDF"},
        headers=auth,
    )
    assert response.status_code == 200, response.text
    response = client.post(
        f"/projects/{project['id']}/blueprints",
        json={"name": "Billing", "description": "Billing service", "dsl_content": "# Billing"},
        headers=auth,
    )
    assert response.status_code == 200, response.text
    blueprint = response.json()
    response = client.post(
        f"/blueprints/{blueprint['id']}/work-orders",
        json={"title": "Export invoices endpoint", "description": "Build it"},
        headers=auth,
    )
    assert response.status_code == 200, response.text
    work_order = response.json()

    response = client.get(
        "/search",
        params={"q": "Export invoices", "project_id": project["id"]},
        headers=auth,
    )
    assert response.status_code == 200, response.text
    by_type = {item["type"]: item for item in response.json()["results"]}

    assert by_type["requirement"]["meta"]["status"] == "draft"
    assert by_type["work_order"]["meta"]["status"] == "pending"
    assert by_type["work_order"]["meta"]["wo_id"] == work_order["wo_id"]
    assert by_type["work_order"]["project_id"] == project["id"]


def test_dedup_pairs_carry_plain_status_values_and_work_order_ids(client, auth, project):
    response = client.post(
        f"/projects/{project['id']}/blueprints",
        json={"name": "Auth", "description": "Auth service", "dsl_content": "# Auth"},
        headers=auth,
    )
    assert response.status_code == 200, response.text
    blueprint = response.json()
    created = []
    for title in ["Build the login form", "Build the login form page"]:
        response = client.post(
            f"/blueprints/{blueprint['id']}/work-orders",
            json={"title": title, "description": title},
            headers=auth,
        )
        assert response.status_code == 200, response.text
        created.append(response.json()["wo_id"])

    response = client.get(f"/wo-extras/project/{project['id']}/dedup", headers=auth)
    assert response.status_code == 200, response.text
    (pair,) = response.json()["pairs"]
    assert sorted([pair["wo1"]["wo_id"], pair["wo2"]["wo_id"]]) == sorted(created)
    assert pair["wo1"]["status"] == pair["wo2"]["status"] == "pending"
