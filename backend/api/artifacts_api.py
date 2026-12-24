"""Artifacts API — upload files as agent context (notes, mockups, legacy docs)."""
import os
import re
from pathlib import Path
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel
from backend.models.engine import get_db
from backend.config.settings import settings
from backend.models.database import Artifact, Project, uid

router = APIRouter(prefix="/artifacts", tags=["artifacts"])

# Notes, mockups and legacy docs are small. Anything bigger was read into
# memory whole before this cap.
MAX_ARTIFACT_BYTES = 25 * 1024 * 1024
_CHUNK = 1024 * 1024
_SAFE_EXT = re.compile(r"\.[A-Za-z0-9]{1,10}")


def artifacts_dir() -> Path:
    """Where uploads are stored: under STUDIO_HOME like the database."""
    path = Path(settings.data_dir) / "artifacts"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _storage_ext(filename: str) -> str:
    """Keep a short alphanumeric extension from the client's file name, nothing else."""
    ext = os.path.splitext(os.path.basename(filename.replace("\\", "/")))[1]
    return ext.lower() if _SAFE_EXT.fullmatch(ext) else ""


def _artifact_out(a: Artifact) -> dict:
    return {
        "id": a.id, "project_id": a.project_id, "filename": a.filename,
        "content_type": a.content_type, "size_bytes": a.size_bytes,
        "description": a.description, "uploaded_at": a.uploaded_at,
        "has_text": bool(a.text_content),
        "text_preview": a.text_content[:200] if a.text_content else "",
    }


@router.get("/project/{project_id}")
async def list_artifacts(project_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Artifact).where(Artifact.project_id == project_id).order_by(Artifact.uploaded_at.desc())
    )
    return [_artifact_out(a) for a in result.scalars().all()]


@router.post("/project/{project_id}")
async def upload_artifact(
    project_id: str,
    file: UploadFile = File(...),
    description: str = Form(""),
    db: AsyncSession = Depends(get_db),
):
    if not await db.get(Project, project_id):
        raise HTTPException(404, "Project not found")

    chunks = []
    size = 0
    while chunk := await file.read(_CHUNK):
        size += len(chunk)
        if size > MAX_ARTIFACT_BYTES:
            raise HTTPException(413, f"Artifact is larger than {MAX_ARTIFACT_BYTES // (1024 * 1024)} MB")
        chunks.append(chunk)
    content = b"".join(chunks)

    artifact_id = uid()
    ext = _storage_ext(file.filename or "")
    storage_path = str(artifacts_dir() / f"{artifact_id}{ext}")
    with open(storage_path, "wb") as f:
        f.write(content)

    # Extract text for common types
    text_content = ""
    ct = (file.content_type or "").lower()
    if ct.startswith("text/") or ext in (".md", ".txt", ".rst", ".csv"):
        try:
            text_content = content.decode("utf-8", errors="replace")[:20000]
        except Exception:
            pass

    artifact = Artifact(
        id=artifact_id, project_id=project_id,
        filename=file.filename or "upload",
        content_type=file.content_type or "application/octet-stream",
        size_bytes=len(content), storage_path=storage_path,
        description=description, text_content=text_content,
    )
    db.add(artifact)
    try:
        await db.commit()
    except Exception:
        # Do not leave a file behind that no row points to
        try:
            os.remove(storage_path)
        except OSError:
            pass
        raise
    return _artifact_out(artifact)


@router.get("/{artifact_id}/text")
async def get_artifact_text(artifact_id: str, db: AsyncSession = Depends(get_db)):
    artifact = await db.get(Artifact, artifact_id)
    if not artifact:
        raise HTTPException(404, "Artifact not found")
    return {"id": artifact.id, "filename": artifact.filename, "text_content": artifact.text_content}


class ArtifactUpdate(BaseModel):
    description: Optional[str] = None
    text_content: Optional[str] = None


@router.patch("/{artifact_id}")
async def update_artifact(artifact_id: str, body: ArtifactUpdate, db: AsyncSession = Depends(get_db)):
    artifact = await db.get(Artifact, artifact_id)
    if not artifact:
        raise HTTPException(404, "Artifact not found")
    for field, value in body.model_dump(exclude_none=True).items():
        setattr(artifact, field, value)
    await db.commit()
    return _artifact_out(artifact)


@router.delete("/{artifact_id}")
async def delete_artifact(artifact_id: str, db: AsyncSession = Depends(get_db)):
    artifact = await db.get(Artifact, artifact_id)
    if not artifact:
        raise HTTPException(404, "Artifact not found")
    if artifact.storage_path and os.path.exists(artifact.storage_path):
        try:
            os.remove(artifact.storage_path)
        except OSError:
            pass
    await db.delete(artifact)
    await db.commit()
    return {"deleted": artifact_id}
