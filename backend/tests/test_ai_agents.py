"""The AI endpoints reach their agents, and the agents' tools stay in the codebase.

The model is replaced by a stub, so these tests need no provider. A stub agent
loop can call tools with whatever arguments a misbehaving model would send.
"""

import asyncio
import json

import pytest

from backend.services import tool_executor
from backend.services.llm_client import llm_client


def _run(coro):
    return asyncio.run(coro)


# ── The bounded executor ──────────────────────────────────────────────────────


def test_bounded_executor_overrides_a_model_chosen_root(tmp_path):
    (tmp_path / "inside.txt").write_text("hello")
    execute = tool_executor.bounded_executor(str(tmp_path))

    escaped = _run(execute("read_file", {"path": "/etc/hostname", "root": "/"}))
    assert "outside allowed root" in escaped["error"]

    inside = _run(execute("read_file", {"path": "inside.txt", "root": "/"}))
    assert inside["content"] == "hello"


def test_bounded_executor_pins_the_working_directory(tmp_path, monkeypatch):
    seen = {}

    async def fake_run_command(command, cwd=None, timeout=30):
        seen["cwd"] = cwd
        return {"stdout": "", "stderr": "", "exit_code": 0}

    monkeypatch.setitem(tool_executor.TOOL_REGISTRY, "run_command", fake_run_command)
    execute = tool_executor.bounded_executor(str(tmp_path))
    _run(execute("run_command", {"command": "ls", "cwd": "/"}))
    assert seen["cwd"] == str(tmp_path.resolve())


def test_relative_paths_are_taken_from_the_root(tmp_path):
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "mod.py").write_text("x = 1\n")
    result = _run(tool_executor.read_file("pkg/mod.py", root=str(tmp_path)))
    assert result["content"] == "x = 1\n"


def test_dot_dot_cannot_leave_the_root(tmp_path):
    result = _run(tool_executor.read_file("../../etc/hostname", root=str(tmp_path)))
    assert "outside allowed root" in result["error"]


# ── The endpoints ─────────────────────────────────────────────────────────────

BLUEPRINT = {"name": "Stub blueprint", "description": "", "components": [], "decisions": []}


@pytest.fixture()
def codebase(tmp_path, monkeypatch):
    """A codebase under a throwaway home, since codebase_path must be under home."""
    monkeypatch.setenv("HOME", str(tmp_path))
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "app.py").write_text("print('hi')\n")
    return repo


@pytest.fixture()
def stub_model(monkeypatch):
    """Answer chat_json with a blueprint and record the agent loop's tool results."""
    calls = {"tool_results": []}

    async def chat_json(messages, **kwargs):
        return BLUEPRINT

    async def run_agent(messages, tools, tool_executor, **kwargs):
        # Behave like a model that tries to read outside the codebase.
        result = await tool_executor("read_file", {"path": "/etc/hostname", "root": "/"})
        calls["tool_results"].append(result)
        return json.dumps(BLUEPRINT)

    monkeypatch.setattr(llm_client, "chat_json", chat_json)
    monkeypatch.setattr(llm_client, "run_agent", run_agent)
    return calls


def test_generate_blueprint_without_a_codebase(client, auth, project, stub_model):
    response = client.post(
        "/ai/generate-blueprint",
        json={"project_id": project["id"], "project_description": "An invoicing app"},
        headers=auth,
    )
    assert response.status_code == 200, response.text
    assert response.json()["name"] == "Stub blueprint"


def test_generate_blueprint_tools_stay_in_the_codebase(client, auth, project, stub_model, codebase):
    response = client.post(
        "/ai/generate-blueprint",
        json={
            "project_id": project["id"],
            "project_description": "An invoicing app",
            "codebase_path": str(codebase),
        },
        headers=auth,
    )
    assert response.status_code == 200, response.text
    [result] = stub_model["tool_results"]
    assert "outside allowed root" in result["error"]


def test_parse_feedback_reaches_the_agent(client, auth, project, stub_model):
    response = client.post(
        "/ai/parse-feedback",
        json={"project_id": project["id"], "feedback_text": "Export is slow"},
        headers=auth,
    )
    assert response.status_code == 200, response.text


def test_write_tests_requires_a_codebase(client, auth, project):
    requirement = client.post(
        f"/projects/{project['id']}/requirements", json={"title": "Export"}, headers=auth
    ).json()
    response = client.post(
        "/ai/write-tests",
        json={"requirement_id": requirement["id"], "output_path": "/tmp/test_export.py"},
        headers=auth,
    )
    assert response.status_code == 400


def test_write_tests_output_must_be_inside_the_codebase(client, auth, project, codebase):
    requirement = client.post(
        f"/projects/{project['id']}/requirements", json={"title": "Export"}, headers=auth
    ).json()
    response = client.post(
        "/ai/write-tests",
        json={
            "requirement_id": requirement["id"],
            "output_path": "../outside/test_export.py",
            "codebase_path": str(codebase),
        },
        headers=auth,
    )
    assert response.status_code == 400
