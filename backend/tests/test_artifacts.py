"""Artifact uploads stay under STUDIO_HOME, keep only a safe extension, and are capped."""

import os
from pathlib import Path

import pytest

from backend.api import artifacts_api
from backend.config.settings import settings


@pytest.fixture()
def upload(client, auth, project):
    def _upload(filename, content, project_id=None, content_type="text/plain"):
        return client.post(
            f"/artifacts/project/{project_id or project['id']}",
            files={"file": (filename, content, content_type)},
            data={"description": "test"},
            headers=auth,
        )
    return _upload


def _stored_paths():
    return set(Path(settings.data_dir, "artifacts").glob("*"))


def test_upload_is_stored_under_studio_home(upload):
    before = _stored_paths()
    response = upload("notes.md", b"# hello")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["has_text"] and body["size_bytes"] == 7

    [path] = _stored_paths() - before
    assert str(path).startswith(os.environ["STUDIO_HOME"])
    assert path.name == f"{body['id']}.md"


@pytest.mark.parametrize(
    "filename, expected",
    [
        ("diagram.PNG", ".png"),
        ("archive.tar.gz", ".gz"),
        ("weird.na me", ""),
        ("..\\..\\evil.py\\", ""),
        ("no_extension", ""),
        ("x." + "a" * 20, ""),
    ],
)
def test_storage_extension_is_sanitised(filename, expected):
    assert artifacts_api._storage_ext(filename) == expected


def test_upload_to_unknown_project_is_404(upload):
    before = _stored_paths()
    response = upload("notes.md", b"hi", project_id="no-such-project")
    assert response.status_code == 404
    assert _stored_paths() == before


def test_oversized_upload_is_refused(upload, monkeypatch):
    monkeypatch.setattr(artifacts_api, "MAX_ARTIFACT_BYTES", 1024)
    monkeypatch.setattr(artifacts_api, "_CHUNK", 256)
    before = _stored_paths()
    response = upload("big.txt", b"x" * 2048)
    assert response.status_code == 413
    assert _stored_paths() == before


def test_delete_removes_the_stored_file(client, auth, upload):
    before = _stored_paths()
    artifact = upload("todo.txt", b"buy milk").json()
    [path] = _stored_paths() - before
    response = client.delete(f"/artifacts/{artifact['id']}", headers=auth)
    assert response.status_code == 200
    assert not path.exists()


def test_upload_larger_than_the_general_body_limit_is_accepted(upload):
    # Artifacts have their own cap (MAX_ARTIFACT_BYTES); the 2 MB limit for
    # ordinary JSON bodies must not cut uploads below it.
    content = b"x" * (3 * 1024 * 1024)
    response = upload("mockup.txt", content)
    assert response.status_code == 200, response.text
    assert response.json()["size_bytes"] == len(content)
