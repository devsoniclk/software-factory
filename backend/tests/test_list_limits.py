"""List endpoints refuse limits outside their range."""

import pytest


@pytest.mark.parametrize("url", ["/search?q=a", "/notifications", "/agent-chat/project/{pid}/history"])
@pytest.mark.parametrize("limit", [-1, 0, 100000])
def test_out_of_range_limits_are_refused(client, auth, project, url, limit):
    response = client.get(url.format(pid=project["id"]), params={"limit": limit}, headers=auth)
    assert response.status_code == 422, response.text


def test_search_returns_up_to_the_limit(client, auth, project):
    for title in ("Alpha one", "Alpha two", "Alpha three"):
        client.post(f"/projects/{project['id']}/requirements", json={"title": title}, headers=auth)
    params = {"q": "Alpha", "project_id": project["id"], "types": "requirements"}
    assert len(client.get("/search", params={**params, "limit": 2}, headers=auth).json()["results"]) == 2
    assert len(client.get("/search", params=params, headers=auth).json()["results"]) == 3
