"""Repository connection, indexing, and code search API."""
import asyncio
import base64
import json
import os
import pathlib
import re
import subprocess
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel, field_validator
from backend.config.settings import settings
from backend.models.engine import get_db
from backend.models.database import Project, Repository, CodeSymbol, uid
from backend.services.code_index_service import index_repository, search_symbols, answer_code_question

router = APIRouter(prefix="/repositories", tags=["code_index"])


class RepoCreate(BaseModel):
    name: str
    local_path: str
    branch: str = "main"
    include_patterns: List[str] = ["**/*.py", "**/*.ts", "**/*.tsx", "**/*.js", "**/*.jsx"]
    exclude_patterns: List[str] = ["**/node_modules/**", "**/.git/**", "**/dist/**", "**/build/**"]


class RepoUpdate(BaseModel):
    name: Optional[str] = None
    branch: Optional[str] = None
    include_patterns: Optional[List[str]] = None
    exclude_patterns: Optional[List[str]] = None


def _repo_out(r: Repository) -> dict:
    return {
        "id": r.id, "project_id": r.project_id, "name": r.name,
        "local_path": r.local_path, "branch": r.branch, "status": r.status,
        "symbol_count": r.symbol_count, "last_indexed_at": r.last_indexed_at,
        "error_message": r.error_message, "created_at": r.created_at,
        "include_patterns": json.loads(r.include_patterns_json or "[]"),
        "exclude_patterns": json.loads(r.exclude_patterns_json or "[]"),
    }


@router.get("/project/{project_id}", response_model=list)
async def list_repos(project_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Repository).where(Repository.project_id == project_id))
    return [_repo_out(r) for r in result.scalars().all()]


@router.post("/project/{project_id}")
async def create_repo(project_id: str, body: RepoCreate, db: AsyncSession = Depends(get_db)):
    repo = Repository(
        id=uid(), project_id=project_id, name=body.name, local_path=body.local_path,
        branch=body.branch,
        include_patterns_json=json.dumps(body.include_patterns),
        exclude_patterns_json=json.dumps(body.exclude_patterns),
    )
    db.add(repo)
    await db.commit()
    await db.refresh(repo)
    return _repo_out(repo)


_BRANCH_RE = re.compile(r"^[A-Za-z0-9._/-]+$")


class GithubConnect(BaseModel):
    repo_url: str
    branch: str = "main"
    token: Optional[str] = None  # PAT for private repos — used once to clone, never persisted

    @field_validator("branch")
    @classmethod
    def _branch_is_a_name(cls, value: str) -> str:
        # The branch goes on git's command line, so a value starting with "-"
        # would be read as an option (e.g. --upload-pack=<command>).
        value = value.strip()
        if not value or value.startswith("-") or ".." in value or not _BRANCH_RE.match(value):
            raise ValueError("branch must be a plain branch name")
        return value


_GITHUB_URL_RE = re.compile(r"^https://github\.com/([\w.-]+)/([\w.-]+?)(\.git)?/?$")


def _safe_slug(name: str) -> str:
    return "".join(c if c.isalnum() or c in "-_" else "_" for c in name) or "repo"


def _git_env(token: Optional[str]) -> dict:
    """Environment for a git call, carrying the token as a one-off HTTP header.

    git writes the URL it clones from into .git/config, so a token embedded
    in the URL ends up on disk in plain text. Config passed through
    GIT_CONFIG_* applies to this one process only and is not on the command
    line, so the token stays out of both the repo and the process list.
    """
    env = os.environ.copy()
    env["GIT_TERMINAL_PROMPT"] = "0"
    if token:
        basic = base64.b64encode(f"x-access-token:{token}".encode()).decode()
        index = int(env.get("GIT_CONFIG_COUNT", "0") or 0)
        env[f"GIT_CONFIG_KEY_{index}"] = "http.https://github.com/.extraheader"
        env[f"GIT_CONFIG_VALUE_{index}"] = f"AUTHORIZATION: basic {basic}"
        env["GIT_CONFIG_COUNT"] = str(index + 1)
    return env


@router.post("/project/{project_id}/connect-github")
async def connect_github(
    project_id: str,
    body: GithubConnect,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    """Clone a GitHub repository locally and register it for code indexing."""
    project = await db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    match = _GITHUB_URL_RE.match(body.repo_url.strip())
    if not match:
        raise HTTPException(status_code=400, detail="repo_url must look like https://github.com/owner/repo")
    owner, repo_name, _ = match.groups()

    clone_dir = pathlib.Path(settings.data_dir) / "repos" / _safe_slug(project.name) / _safe_slug(repo_name)
    clone_dir.parent.mkdir(parents=True, exist_ok=True)

    # The URL never carries the token, so neither .git/config nor the DB does.
    # The token travels in the environment of each git call (see _git_env).
    clone_url = f"https://github.com/{owner}/{repo_name}.git"
    env = _git_env(body.token)

    if (clone_dir / ".git").exists():
        # Clones made by earlier versions stored the token in the remote URL;
        # reset it to the clean URL so a pull also removes that copy.
        subprocess.run(
            ["git", "-C", str(clone_dir), "remote", "set-url", "origin", clone_url],
            capture_output=True, text=True, timeout=10, env=env,
        )
        result = subprocess.run(
            ["git", "-C", str(clone_dir), "pull", "--", "origin", body.branch],
            capture_output=True, text=True, timeout=60, env=env,
        )
    else:
        result = subprocess.run(
            ["git", "clone", "--branch", body.branch, "--single-branch", "--", clone_url, str(clone_dir)],
            capture_output=True, text=True, timeout=120, env=env,
        )

    if result.returncode != 0:
        safe_stderr = result.stderr.replace(body.token, "***") if body.token else result.stderr
        raise HTTPException(status_code=422, detail=f"git operation failed: {safe_stderr[:500]}")

    existing = await db.execute(
        select(Repository).where(Repository.project_id == project_id, Repository.local_path == str(clone_dir))
    )
    repo = existing.scalar_one_or_none()
    if repo:
        repo.branch = body.branch
        repo.status = "idle"
        repo.error_message = ""
    else:
        repo = Repository(
            id=uid(), project_id=project_id, name=f"{owner}/{repo_name}",
            local_path=str(clone_dir), branch=body.branch,
        )
        db.add(repo)
    await db.commit()
    await db.refresh(repo)

    background_tasks.add_task(_run_index, repo.id)

    return _repo_out(repo)


@router.patch("/{repo_id}")
async def update_repo(repo_id: str, body: RepoUpdate, db: AsyncSession = Depends(get_db)):
    repo = await db.get(Repository, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")
    if body.name is not None: repo.name = body.name
    if body.branch is not None: repo.branch = body.branch
    if body.include_patterns is not None: repo.include_patterns_json = json.dumps(body.include_patterns)
    if body.exclude_patterns is not None: repo.exclude_patterns_json = json.dumps(body.exclude_patterns)
    await db.commit()
    return _repo_out(repo)


@router.delete("/{repo_id}")
async def delete_repo(repo_id: str, db: AsyncSession = Depends(get_db)):
    repo = await db.get(Repository, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")
    await db.delete(repo)
    await db.commit()
    return {"deleted": repo_id}


@router.post("/{repo_id}/index")
async def trigger_index(repo_id: str, background_tasks: BackgroundTasks, db: AsyncSession = Depends(get_db)):
    repo = await db.get(Repository, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")
    if repo.status == "indexing":
        return {"status": "already indexing"}
    background_tasks.add_task(_run_index, repo_id)
    return {"status": "indexing started", "repo_id": repo_id}


async def _run_index(repo_id: str):
    from backend.models.engine import AsyncSessionLocal
    async with AsyncSessionLocal() as db:
        await index_repository(repo_id, db)


@router.get("/{repo_id}/status")
async def get_status(repo_id: str, db: AsyncSession = Depends(get_db)):
    repo = await db.get(Repository, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")
    return _repo_out(repo)


@router.get("/{repo_id}/search")
async def search_code(
    repo_id: str,
    q: str = Query(..., min_length=1),
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    repo = await db.get(Repository, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")
    results = await search_symbols(q, repo_id, db, limit=limit)
    return {"query": q, "repo_id": repo_id, "results": results}


@router.post("/{repo_id}/ask")
async def ask_code(repo_id: str, body: dict, db: AsyncSession = Depends(get_db)):
    question = body.get("question", "")
    if not question:
        raise HTTPException(status_code=400, detail="question is required")
    return await answer_code_question(question, repo_id, db)
