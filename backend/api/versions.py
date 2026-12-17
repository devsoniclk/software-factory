"""Document version history API."""
import json
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import func, select
from backend.models.engine import get_db
from backend.models.database import DocumentVersion
from backend.services.version_diff import field_diff

router = APIRouter(prefix="/versions", tags=["versions"])


async def next_version_number(db: AsyncSession, entity_type: str, entity_id: str) -> int:
    """One more than the highest version recorded so far.

    Counting rows instead gave a number already in use whenever a row was
    missing from the sequence.
    """
    result = await db.execute(
        select(func.max(DocumentVersion.version_number)).where(
            DocumentVersion.entity_type == entity_type,
            DocumentVersion.entity_id == entity_id,
        )
    )
    return (result.scalar() or 0) + 1


async def _find_version(db: AsyncSession, entity_type: str, entity_id: str, version_number: int):
    """The snapshot with this number; the newest one if the number was ever recorded twice."""
    result = await db.execute(
        select(DocumentVersion)
        .where(
            DocumentVersion.entity_type == entity_type,
            DocumentVersion.entity_id == entity_id,
            DocumentVersion.version_number == version_number,
        )
        .order_by(DocumentVersion.created_at.desc(), DocumentVersion.id.desc())
        .limit(1)
    )
    return result.scalars().first()


async def snapshot(
    db: AsyncSession,
    entity_type: str,
    entity_id: str,
    content: dict,
    version_number: int,
    summary: str = "",
    created_by: str = "user",
) -> DocumentVersion:
    """Record an immutable content snapshot."""
    dv = DocumentVersion(
        entity_type=entity_type,
        entity_id=entity_id,
        version_number=version_number,
        content_json=json.dumps(content),
        summary=summary,
        created_by=created_by,
    )
    db.add(dv)
    await db.commit()
    return dv


@router.get("/{entity_type}/{entity_id}")
async def list_versions(
    entity_type: str,
    entity_id: str,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(DocumentVersion)
        .where(
            DocumentVersion.entity_type == entity_type,
            DocumentVersion.entity_id == entity_id,
        )
        .order_by(DocumentVersion.version_number.desc())
        .offset(skip)
        .limit(limit)
    )
    rows = result.scalars().all()
    return [
        {
            "id": r.id,
            "entity_type": r.entity_type,
            "entity_id": r.entity_id,
            "version_number": r.version_number,
            "summary": r.summary,
            "created_by": r.created_by,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.get("/{entity_type}/{entity_id}/diff")
async def diff_versions(
    entity_type: str,
    entity_id: str,
    v1: int = Query(..., description="First version number"),
    v2: int = Query(..., description="Second version number"),
    db: AsyncSession = Depends(get_db),
):
    """Return a structured field-level diff between two versions."""
    row1 = await _find_version(db, entity_type, entity_id, v1)
    row2 = await _find_version(db, entity_type, entity_id, v2)

    if not row1:
        raise HTTPException(status_code=404, detail=f"Version {v1} not found")
    if not row2:
        raise HTTPException(status_code=404, detail=f"Version {v2} not found")

    content1 = json.loads(row1.content_json) if row1.content_json else {}
    content2 = json.loads(row2.content_json) if row2.content_json else {}

    fields = field_diff(content1, content2)
    return {"v1": v1, "v2": v2, "fields": fields}


@router.get("/{entity_type}/{entity_id}/{version_number}")
async def get_version(
    entity_type: str,
    entity_id: str,
    version_number: int,
    db: AsyncSession = Depends(get_db),
):
    row = await _find_version(db, entity_type, entity_id, version_number)
    if not row:
        raise HTTPException(status_code=404, detail="Version not found")
    return {
        "id": row.id,
        "entity_type": row.entity_type,
        "entity_id": row.entity_id,
        "version_number": row.version_number,
        "content": json.loads(row.content_json),
        "summary": row.summary,
        "created_by": row.created_by,
        "created_at": row.created_at,
    }
