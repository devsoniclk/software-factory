"""Project exports name the downloaded file after the project."""

from urllib.parse import unquote

import pytest


def _create(client, auth, name):
    response = client.post("/projects", json={"name": name, "description": "x"}, headers=auth)
    assert response.status_code == 200, response.text
    return response.json()["id"]


@pytest.mark.parametrize("kind,extension", [("markdown", "md"), ("html", "html"), ("pdf", None)])
@pytest.mark.parametrize("name", ["කොළඹ ගල් වෙළඳාම", "東京 Gems", "Ruby 💎", "Kandy’s list"])
def test_export_works_for_names_outside_latin1(client, auth, kind, extension, name):
    project_id = _create(client, auth, name)

    response = client.get(f"/export/project/{project_id}/{kind}", headers=auth)

    assert response.status_code == 200, response.text
    disposition = response.headers["content-disposition"]
    disposition.encode("ascii")
    encoded = disposition.split("filename*=UTF-8''", 1)[1]
    stem = unquote(encoded).rsplit(".", 1)[0]
    assert stem == name.replace(" ", "_")
    if extension:
        assert encoded.endswith(f".{extension}")


def test_export_filename_cannot_break_out_of_its_quotes(client, auth):
    project_id = _create(client, auth, 'Say "hi"; filename=evil.exe')

    response = client.get(f"/export/project/{project_id}/markdown", headers=auth)

    assert response.status_code == 200, response.text
    disposition = response.headers["content-disposition"]
    plain = disposition.split('filename="', 1)[1].split('"', 1)[0]
    assert plain == "Say__hi___filename_evil.exe.md"
    assert disposition.count('"') == 2
