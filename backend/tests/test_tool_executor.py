"""The agents' run_command tool refuses commands that leave the project or run arbitrary code."""

import asyncio
import subprocess

import pytest

from backend.services import tool_executor


def _run(coro):
    return asyncio.run(coro)


@pytest.fixture
def project(tmp_path):
    # A file beside the project stands in for anything outside it.
    (tmp_path / "secret.txt").write_text("not for the agents\n")
    root = tmp_path / "proj"
    root.mkdir()
    (root / "app.py").write_text("print('hi')\n")
    (root / "pkg").mkdir()
    (root / "pkg" / "mod.py").write_text("x = 1\n")
    (root / "routes.txt").write_text("GET /api/v1/users\n")
    return root


@pytest.mark.parametrize(
    "command",
    [
        "npx some-package",
        "python -c 'import os'",
        "python3 -cimport\\ os",
        "python -m http.server",
        "python -mpip install requests",
        "python",
        "node -e 'require(1)'",
        "node --eval=1",
        "node --require ./x.js app.js",
        "npm install left-pad",
        "npm exec cowsay",
        "find . -exec rm {} ;",
        "find . -delete",
        "find . -fprint out.txt",
        "git -c core.pager=sh status",
        "git -C .. status",
        "git config core.hooksPath x",
        "git push origin main",
        "git clone https://example.com/repo",
        "git diff --output=../outside.patch",
        "cat ../secret.txt",
        "cat pkg/../../secret.txt",
        "grep -r token ..",
        "ls ..",
        "head --lines=5 SECRET",
        "tail SECRET",
        "curl https://example.com",
    ],
)
def test_refused_commands(project, command):
    command = command.replace("SECRET", str(project.parent / "secret.txt"))
    result = _run(tool_executor.run_command(command, cwd=str(project)))
    assert "error" in result, result
    assert "exit_code" not in result


@pytest.mark.parametrize(
    "command",
    [
        "ls",
        "ls pkg",
        "cat app.py",
        "cat ./pkg/mod.py",
        "grep -rn x .",
        "grep -rn /api/v1 .",
        "find . -name '*.py'",
        "wc -l app.py",
        "python3 app.py",
        "python3 -m unittest --help",
    ],
)
def test_allowed_commands(project, command):
    result = _run(tool_executor.run_command(command, cwd=str(project)))
    assert result.get("exit_code") == 0, result


def test_git_reads_the_project(project):
    subprocess.run(["git", "init", "-q"], cwd=project, check=True)
    result = _run(tool_executor.run_command("git status --porcelain", cwd=str(project)))
    assert result["exit_code"] == 0
    assert "app.py" in result["stdout"]


def test_commands_get_no_stdin(project):
    (project / "reads_stdin.py").write_text("import sys\nprint(repr(sys.stdin.read()))\n")
    result = _run(tool_executor.run_command("python3 reads_stdin.py", cwd=str(project)))
    assert result["stdout"].strip() == "''"


def test_search_files_treats_a_dash_pattern_as_text(project):
    (project / "notes.txt").write_text("use -f../secret.txt here\n")
    result = _run(tool_executor.search_files("-f../secret.txt", ".", root=str(project)))
    assert result["count"] == 1
    assert "notes.txt" in result["matches"][0]


def test_git_add_refuses_paths_outside_the_project(project):
    subprocess.run(["git", "init", "-q"], cwd=project, check=True)
    result = _run(tool_executor.git_add(["../secret.txt"], cwd=str(project)))
    assert result["exit_code"] == -1
    assert "outside allowed root" in result["error"]


def test_git_add_treats_option_like_names_as_files(project):
    subprocess.run(["git", "init", "-q"], cwd=project, check=True)
    (project / "--all").write_text("")
    result = _run(tool_executor.git_add(["--all"], cwd=str(project)))
    assert result["exit_code"] == 0
    staged = subprocess.run(["git", "diff", "--cached", "--name-only"], cwd=project, capture_output=True, text=True)
    assert staged.stdout.split() == ["--all"]


def test_git_log_rejects_a_non_numeric_count(project):
    result = _run(tool_executor.git_log(str(project), n="1; rm -rf /"))
    assert result == {"error": "n must be a number"}
