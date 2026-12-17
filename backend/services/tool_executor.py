"""Tool executor: file ops, subprocess (sandboxed), git operations."""
import asyncio
import json
import os
import shlex
from pathlib import Path
from typing import Any, Optional, List

MAX_FILE_BYTES = 64_000
MAX_OUTPUT_BYTES = 32_000

ALLOWED_BINARIES = {
    "python", "python3", "pytest", "ruff", "mypy",
    "npm", "node",
    "ls", "find", "grep", "cat", "head", "tail", "wc",
    "git",
}

# Each allowed binary can still run arbitrary code or reach outside the
# project through some of its options, so those are refused per binary.
# npx is not allowed at all: it downloads and runs packages from the registry.
_PYTHON_MODULES = {"pytest", "ruff", "mypy", "unittest"}
_NODE_EVAL_FLAGS = {
    "-e", "--eval", "-p", "--print", "-i", "--interactive",
    "-r", "--require", "--import", "--loader", "--experimental-loader",
}
_NPM_SUBCOMMANDS = {"test", "t", "run", "run-script", "ls", "list", "outdated"}
_FIND_ACTIONS = {
    "-exec", "-execdir", "-ok", "-okdir", "-delete",
    "-fprint", "-fprint0", "-fprintf", "-fls",
}
_GIT_SUBCOMMANDS = {
    "status", "diff", "log", "show", "branch", "rev-parse", "ls-files",
    "blame", "grep", "add", "commit", "restore", "stash", "checkout", "switch",
}
_GIT_REFUSED_OPTIONS = ("--output", "--upload-pack", "--receive-pack", "--exec", "--open-files-in-pager")


class CommandRefused(ValueError):
    """A command or one of its arguments is outside what the agents may run."""


def _looks_like_path(arg: str) -> bool:
    return arg.startswith(("/", "~", ".")) or "/" in arg


def _check_path_arg(arg: str, root: Path) -> None:
    """Refuse an argument that names a place outside root.

    Only arguments that point at something real are refused (the path or its
    parent directory exists), so a grep pattern like "/api/v1" still works.
    """
    value = arg.split("=", 1)[1] if arg.startswith("-") and "=" in arg else arg
    if not value or not _looks_like_path(value):
        return
    p = Path(os.path.expanduser(value))
    if not p.is_absolute():
        p = root / p
    resolved = p.resolve()
    try:
        resolved.relative_to(root)
        return
    except ValueError:
        pass
    if resolved.exists() or resolved.parent.exists():
        raise CommandRefused(f"'{arg}' points outside the project")


def _check_command(parts: List[str], cwd: Optional[str]) -> None:
    binary = os.path.basename(parts[0])
    if binary not in ALLOWED_BINARIES:
        raise CommandRefused(f"'{binary}' is not in the allowed command list: {sorted(ALLOWED_BINARIES)}")
    args = parts[1:]

    if binary in ("python", "python3"):
        if not args:
            raise CommandRefused("python needs a script or -m module")
        for i, a in enumerate(args):
            if a == "-c" or (a.startswith("-c") and not a.startswith("--")):
                raise CommandRefused("python -c is not allowed; put the code in a file in the project")
            if a == "-m":
                module = args[i + 1] if i + 1 < len(args) else ""
                if module not in _PYTHON_MODULES:
                    raise CommandRefused(f"python -m is limited to {sorted(_PYTHON_MODULES)}")
                break
            if a.startswith("-m"):
                if a[2:] not in _PYTHON_MODULES:
                    raise CommandRefused(f"python -m is limited to {sorted(_PYTHON_MODULES)}")
                break
            if not a.startswith("-"):
                break
    elif binary == "node":
        if not any(not a.startswith("-") for a in args):
            raise CommandRefused("node needs a script file")
        for a in args:
            if a.split("=", 1)[0] in _NODE_EVAL_FLAGS:
                raise CommandRefused(f"node {a} is not allowed; put the code in a file in the project")
    elif binary == "npm":
        sub = next((a for a in args if not a.startswith("-")), "")
        if sub not in _NPM_SUBCOMMANDS:
            raise CommandRefused(f"npm is limited to {sorted(_NPM_SUBCOMMANDS)}")
    elif binary == "find":
        for a in args:
            if a in _FIND_ACTIONS:
                raise CommandRefused(f"find {a} is not allowed")
    elif binary == "git":
        if not args or args[0].startswith("-"):
            raise CommandRefused("git options before the subcommand are not allowed")
        if args[0] not in _GIT_SUBCOMMANDS:
            raise CommandRefused(f"git is limited to {sorted(_GIT_SUBCOMMANDS)}")
        for a in args[1:]:
            if a.split("=", 1)[0] in _GIT_REFUSED_OPTIONS:
                raise CommandRefused(f"git {a} is not allowed")

    if cwd:
        root = Path(cwd).resolve()
        for a in args:
            _check_path_arg(a, root)


def _safe_path(path: str, root: str) -> Path:
    """Resolve path and enforce it stays within root. Always requires root.

    A relative path is taken relative to root, not to the server's working
    directory, because that is what the agents are told to explore.
    """
    r = Path(root).resolve()
    p = Path(path)
    if not p.is_absolute():
        p = r / p
    p = p.resolve()
    try:
        p.relative_to(r)
    except ValueError:
        raise PermissionError(f"Path '{path}' is outside allowed root '{root}'")
    return p


async def read_file(path: str, root: str) -> dict:
    try:
        p = _safe_path(path, root)
    except PermissionError as e:
        return {"error": str(e)}
    if not p.exists():
        return {"error": f"File not found: {path}"}
    if not p.is_file():
        return {"error": f"Not a regular file: {path}"}
    try:
        raw = await asyncio.to_thread(p.read_bytes)
        content = raw[:MAX_FILE_BYTES].decode("utf-8", errors="replace")
        return {"path": str(p), "content": content, "truncated": len(raw) > MAX_FILE_BYTES, "size": len(raw)}
    except Exception as e:
        return {"error": str(e)}


async def write_file(path: str, content: str, root: str) -> dict:
    try:
        p = _safe_path(path, root)
    except PermissionError as e:
        return {"error": str(e)}
    try:
        def _write():
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8")
        await asyncio.to_thread(_write)
        return {"path": str(p), "bytes_written": len(content.encode())}
    except Exception as e:
        return {"error": str(e)}


async def list_directory(path: str, root: str) -> dict:
    try:
        p = _safe_path(path, root)
    except PermissionError as e:
        return {"error": str(e)}
    if not p.exists():
        return {"error": f"Directory not found: {path}"}
    if not p.is_dir():
        return {"error": f"Not a directory: {path}"}

    def _list():
        items = []
        for item in sorted(p.iterdir()):
            entry: dict = {"name": item.name, "type": "dir" if item.is_dir() else "file"}
            if item.is_file():
                entry["size"] = item.stat().st_size
            items.append(entry)
        return items

    items = await asyncio.to_thread(_list)
    return {"path": str(p), "count": len(items), "items": items}


async def _exec(parts: List[str], cwd: Optional[str], timeout: int) -> dict:
    """Run parts without a shell, with no stdin, and with bounded output."""
    try:
        proc = await asyncio.create_subprocess_exec(
            *parts,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=cwd,
        )
        try:
            stdout_b, stderr_b = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()
            return {"error": f"Command timed out after {timeout}s", "exit_code": -1}

        stdout = stdout_b.decode("utf-8", errors="replace")[:MAX_OUTPUT_BYTES]
        stderr = stderr_b.decode("utf-8", errors="replace")[:MAX_OUTPUT_BYTES]
        return {"stdout": stdout, "stderr": stderr, "exit_code": proc.returncode}
    except FileNotFoundError:
        return {"error": f"Command not found: {parts[0]}"}
    except Exception as e:
        return {"error": str(e)}


async def run_command(command: str, cwd: Optional[str] = None, timeout: int = 30) -> dict:
    try:
        parts = shlex.split(command)
    except ValueError as e:
        return {"error": f"Invalid command: {e}"}

    if not parts:
        return {"error": "Empty command"}

    try:
        _check_command(parts, cwd)
    except CommandRefused as e:
        return {"error": str(e)}

    return await _exec(parts, cwd, timeout)


async def git_status(cwd: str) -> dict:
    r = await _exec(["git", "status", "--porcelain"], cwd, 30)
    if r.get("exit_code") != 0:
        return {"error": r.get("stderr", "git status failed")}
    lines = [l for l in r["stdout"].splitlines() if l.strip()]
    return {"cwd": cwd, "changes": lines, "clean": len(lines) == 0}


async def git_diff(cwd: str, staged: bool = False) -> dict:
    parts = ["git", "diff", "--staged"] if staged else ["git", "diff"]
    r = await _exec(parts, cwd, 30)
    return {"diff": r.get("stdout", ""), "exit_code": r.get("exit_code")}


async def git_log(cwd: str, n: int = 10) -> dict:
    try:
        n = max(1, min(int(n), 200))
    except (TypeError, ValueError):
        return {"error": "n must be a number"}
    r = await _exec(["git", "log", "--oneline", f"-{n}"], cwd, 30)
    if r.get("exit_code") != 0:
        return {"error": r.get("stderr")}
    return {"log": r["stdout"].strip()}


async def git_add(files: List[str], cwd: str) -> dict:
    try:
        for f in files:
            _safe_path(f, cwd)
    except PermissionError as e:
        return {"added": [], "exit_code": -1, "error": str(e)}
    # "--" keeps a file name such as "--all" from being read as an option.
    r = await _exec(["git", "add", "--", *files], cwd, 30)
    return {
        "added": files,
        "exit_code": r.get("exit_code"),
        "error": r.get("stderr") if r.get("exit_code") != 0 else None,
    }


async def git_commit(message: str, cwd: str) -> dict:
    r = await _exec(["git", "commit", "-m", message], cwd, 30)
    return {
        "stdout": r.get("stdout"),
        "exit_code": r.get("exit_code"),
        "error": r.get("stderr") if r.get("exit_code") != 0 else None,
    }


async def search_files(pattern: str, path: str, root: str, file_pattern: str = "*") -> dict:
    """Grep for a pattern in files under path."""
    try:
        p = _safe_path(path, root)
    except PermissionError as e:
        return {"error": str(e)}
    # -e keeps a pattern such as "-f/etc/passwd" from being read as an option.
    r = await _exec(
        ["grep", "-r", f"--include={file_pattern}", "-n", "-e", pattern, "--", str(p)],
        str(p),
        30,
    )
    lines = r.get("stdout", "").splitlines()[:200]
    return {"matches": lines, "count": len(lines)}


TOOL_REGISTRY: dict = {
    "read_file": read_file,
    "write_file": write_file,
    "list_directory": list_directory,
    "run_command": run_command,
    "git_status": git_status,
    "git_diff": git_diff,
    "git_log": git_log,
    "git_add": git_add,
    "git_commit": git_commit,
    "search_files": search_files,
}


async def execute_tool(name: str, args: dict) -> Any:
    fn = TOOL_REGISTRY.get(name)
    if fn is None:
        return {"error": f"Unknown tool: {name}. Available: {list(TOOL_REGISTRY.keys())}"}
    return await fn(**args)


# Tools that take a root the model could otherwise choose, and tools that run a
# process in a working directory the model could otherwise choose.
_ROOTED_TOOLS = {"read_file", "write_file", "list_directory", "search_files"}
_CWD_TOOLS = {"run_command", "git_status", "git_diff", "git_log", "git_add", "git_commit"}


def bounded_executor(allowed_root: str):
    """Return a tool executor confined to allowed_root.

    The model supplies every tool argument, including `root` and `cwd`, so
    execute_tool alone confines nothing. This wrapper overwrites both on every
    call, so the file tools stay under allowed_root and every process starts
    there.
    """
    root = str(Path(allowed_root).resolve())

    async def _bounded(name: str, args: dict) -> Any:
        args = dict(args or {})
        if name in _ROOTED_TOOLS:
            args["root"] = root
        if name in _CWD_TOOLS:
            args["cwd"] = root
        return await execute_tool(name, args)

    return _bounded


TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read the contents of a file from disk.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Absolute or relative path to the file"},
                    "root": {"type": "string", "description": "Root directory to restrict access (required)"},
                },
                "required": ["path", "root"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Write content to a file. Creates parent directories as needed.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "content": {"type": "string"},
                    "root": {"type": "string", "description": "Root directory to restrict access (required)"},
                },
                "required": ["path", "content", "root"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_directory",
            "description": "List files and subdirectories in a directory.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "root": {"type": "string", "description": "Root directory to restrict access (required)"},
                },
                "required": ["path", "root"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_command",
            "description": "Run a command in the project (no shell). Allowed: python or python3 with a script or -m pytest/ruff/mypy/unittest, pytest, ruff, mypy, node with a script, npm test/run/ls/outdated, ls, find (no -exec or -delete), grep, cat, head, tail, wc, and git status/diff/log/show/branch/rev-parse/ls-files/blame/grep/add/commit/restore/stash/checkout/switch. Paths must stay inside the project.",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {"type": "string", "description": "The full command string to execute"},
                    "cwd": {"type": "string", "description": "Working directory"},
                    "timeout": {"type": "integer", "default": 30, "description": "Timeout in seconds"},
                },
                "required": ["command"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "git_status",
            "description": "Get the git working tree status (modified, untracked files).",
            "parameters": {
                "type": "object",
                "properties": {"cwd": {"type": "string", "description": "Repository root"}},
                "required": ["cwd"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "git_diff",
            "description": "Show unstaged (or staged) changes as a unified diff.",
            "parameters": {
                "type": "object",
                "properties": {
                    "cwd": {"type": "string"},
                    "staged": {"type": "boolean", "default": False},
                },
                "required": ["cwd"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "git_log",
            "description": "Show recent git commit history.",
            "parameters": {
                "type": "object",
                "properties": {
                    "cwd": {"type": "string"},
                    "n": {"type": "integer", "default": 10, "description": "Number of commits to show"},
                },
                "required": ["cwd"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "git_add",
            "description": "Stage files for a git commit.",
            "parameters": {
                "type": "object",
                "properties": {
                    "files": {"type": "array", "items": {"type": "string"}},
                    "cwd": {"type": "string"},
                },
                "required": ["files", "cwd"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "git_commit",
            "description": "Create a git commit with a message.",
            "parameters": {
                "type": "object",
                "properties": {
                    "message": {"type": "string"},
                    "cwd": {"type": "string"},
                },
                "required": ["message", "cwd"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_files",
            "description": "Search for a text pattern across files in a directory (grep).",
            "parameters": {
                "type": "object",
                "properties": {
                    "pattern": {"type": "string", "description": "Pattern to search for"},
                    "path": {"type": "string", "description": "Directory to search in"},
                    "root": {"type": "string", "description": "Root directory to restrict access (required)"},
                    "file_pattern": {"type": "string", "default": "*", "description": "File glob, e.g. '*.py'"},
                },
                "required": ["pattern", "path", "root"],
            },
        },
    },
]
