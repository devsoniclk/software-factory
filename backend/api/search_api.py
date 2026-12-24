"""Global search API — full-text search across requirements, blueprints, work orders, feedback."""
from typing import Optional, List
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, or_
from backend.models.engine import get_db
from backend.models.database import Requirement, Blueprint, WorkOrder, Feedback

router = APIRouter(prefix="/search", tags=["search"])


def _contains(column, q: str):
    """Case insensitive substring match on the literal text of q.

    % and _ are LIKE wildcards, so they are escaped: a search for "user_id"
    must not also match "user-id" and a search for "_" must not match
    every row.
    """
    escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return column.ilike(f"%{escaped}%", escape="\\")


def _value(status) -> str:
    """The stored status ("draft"), not the enum's repr ("ReqStatus.DRAFT")."""
    return status.value if hasattr(status, "value") else status


@router.get("")
async def global_search(
    q: str = Query(..., min_length=1),
    project_id: Optional[str] = Query(None),
    types: Optional[str] = Query(None),  # comma-sep: "requirements,blueprints,work_orders,feedback"
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    """Full-text search across all document types."""
    include = set((types or "requirements,blueprints,work_orders,feedback").split(","))
    results = []
    query_lower = q.lower()

    if "requirements" in include:
        rq = select(Requirement)
        if project_id:
            rq = rq.where(Requirement.project_id == project_id)
        rq = rq.where(or_(
            _contains(Requirement.title, q),
            _contains(Requirement.description, q),
            _contains(Requirement.req_id, q),
        )).limit(limit)
        reqs = (await db.execute(rq)).scalars().all()
        for r in reqs:
            score = (2 if query_lower in r.title.lower() else 0) + (1 if query_lower in r.description.lower() else 0)
            results.append({
                "type": "requirement", "id": r.id, "project_id": r.project_id,
                "title": r.title, "snippet": r.description[:200],
                "meta": {"req_id": r.req_id, "status": _value(r.status), "priority": r.priority},
                "score": score,
            })

    if "blueprints" in include:
        bq = select(Blueprint)
        if project_id:
            bq = bq.where(Blueprint.project_id == project_id)
        bq = bq.where(or_(
            _contains(Blueprint.name, q),
            _contains(Blueprint.description, q),
            _contains(Blueprint.dsl_content, q),
        )).limit(limit)
        bps = (await db.execute(bq)).scalars().all()
        for b in bps:
            score = (2 if query_lower in b.name.lower() else 0) + (1 if query_lower in (b.description or "").lower() else 0)
            results.append({
                "type": "blueprint", "id": b.id, "project_id": b.project_id,
                "title": b.name, "snippet": b.description[:200],
                "meta": {"bp_id": b.bp_id},
                "score": score,
            })

    if "work_orders" in include:
        # WOs don't have project_id directly — join through blueprint
        wq = select(WorkOrder, Blueprint.project_id).join(Blueprint, WorkOrder.blueprint_id == Blueprint.id)
        if project_id:
            wq = wq.where(Blueprint.project_id == project_id)
        wq = wq.where(or_(
            _contains(WorkOrder.title, q),
            _contains(WorkOrder.description, q),
        )).limit(limit)
        rows = (await db.execute(wq)).all()
        for w, wo_project_id in rows:
            score = (2 if query_lower in w.title.lower() else 0) + (1 if query_lower in w.description.lower() else 0)
            results.append({
                "type": "work_order", "id": w.id, "project_id": wo_project_id,
                "title": w.title, "snippet": w.description[:200],
                "meta": {"wo_id": w.wo_id, "status": _value(w.status)},
                "score": score,
            })

    if "feedback" in include:
        fq = select(Feedback)
        if project_id:
            fq = fq.where(Feedback.project_id == project_id)
        fq = fq.where(_contains(Feedback.raw_text, q)).limit(limit)
        fbs = (await db.execute(fq)).scalars().all()
        for f in fbs:
            results.append({
                "type": "feedback", "id": f.id, "project_id": f.project_id,
                "title": f.raw_text[:80], "snippet": f.raw_text[:200],
                "meta": {"source": f.source, "status": f.status},
                "score": 1,
            })

    results.sort(key=lambda x: x["score"], reverse=True)
    return {"query": q, "total": len(results), "results": results[:limit]}
