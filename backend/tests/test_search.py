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
