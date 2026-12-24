"""The read only reporting summary counts a project's tests."""


def test_the_summary_counts_passed_tests(client, auth, project):
    req = client.post(f"/projects/{project['id']}/requirements", json={"title": "Sign in"}, headers=auth).json()
    tests = []
    for title in ("Valid password", "Wrong password"):
        response = client.post(f"/requirements/{req['id']}/tests", json={"name": title}, headers=auth)
        assert response.status_code == 200, response.text
        tests.append(response.json()["id"])
    response = client.patch(f"/requirements/{req['id']}/tests/{tests[0]}/status",
                            json={"status": "passed"}, headers=auth)
    assert response.status_code == 200, response.text

    for url in (f"/reporting/project/{project['id']}/summary", f"/reporting/project/{project['id']}"):
        summary = client.get(url, headers=auth).json()
        assert summary["tests"] == {"total": 2, "passed": 1, "pass_rate": 0.5}
