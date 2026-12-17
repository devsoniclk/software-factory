"""Connecting a GitHub repo must not leave the access token on disk or let the
branch name be read as a git option."""

import base64
import subprocess

import pytest

from backend.api import code_index
from backend.config.settings import settings

TOKEN = "ghp_exampletoken1234567890"

# git_calls patches subprocess.run globally, so test setup uses the real one.
_real_run = subprocess.run


@pytest.fixture()
def git_calls(tmp_path, monkeypatch):
    """Record git calls; run `remote set-url` for real, pretend clone and pull worked."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(settings, "data_dir", tmp_path / "1024Studio")
    calls = []
    real_run = subprocess.run

    def fake_run(argv, **kwargs):
        calls.append({"argv": argv, "env": kwargs.get("env") or {}})
        if "remote" in argv:
            return real_run(argv, **kwargs)
        return subprocess.CompletedProcess(argv, 0, stdout="", stderr="")

    monkeypatch.setattr(code_index.subprocess, "run", fake_run)
    return calls


def _connect(client, auth, project, **body):
    payload = {"repo_url": "https://github.com/octo/widgets", "token": TOKEN, **body}
    return client.post(
        f"/repositories/project/{project['id']}/connect-github", json=payload, headers=auth
    )


def test_clone_url_and_argv_carry_no_token(client, auth, project, git_calls):
    response = _connect(client, auth, project)
    assert response.status_code == 200, response.text

    [clone] = [c for c in git_calls if "clone" in c["argv"]]
    assert TOKEN not in " ".join(clone["argv"])
    assert "https://github.com/octo/widgets.git" in clone["argv"]

    header = base64.b64encode(f"x-access-token:{TOKEN}".encode()).decode()
    assert f"AUTHORIZATION: basic {header}" in clone["env"].values()


def test_a_branch_that_looks_like_an_option_is_rejected(client, auth, project, git_calls):
    response = _connect(client, auth, project, branch="--upload-pack=touch /tmp/pwned")
    assert response.status_code == 422
    assert git_calls == []


def test_reconnecting_scrubs_a_token_left_by_an_older_clone(client, auth, project, git_calls, tmp_path):
    clone_dir = tmp_path / "1024Studio" / "repos" / "Test_project" / "widgets"
    clone_dir.mkdir(parents=True)
    _real_run(["git", "init", "-q", str(clone_dir)], check=True)
    _real_run(
        ["git", "-C", str(clone_dir), "remote", "add", "origin",
         f"https://{TOKEN}@github.com/octo/widgets.git"],
        check=True,
    )

    response = _connect(client, auth, project)
    assert response.status_code == 200, response.text
    assert TOKEN not in (clone_dir / ".git" / "config").read_text()
