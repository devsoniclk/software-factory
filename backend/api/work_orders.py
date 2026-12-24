"""Work Orders CRUD router with status and output updates."""
import json
import re
from typing import List
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from backend.models.engine import get_db
from backend.models.database import WorkOrder, Blueprint, WOStatus, uid, now_iso, current_user
from backend.models.schemas import WorkOrderCreate, WorkOrderOutputUpdate, WorkOrderResponse
from backend.services.audit_service import audit_service

router = APIRouter(prefix="/blueprints/{blueprint_id}/work-orders", tags=["work_orders"])

project_wo_router = APIRouter(prefix="/projects/{project_id}/work-orders", tags=["work_orders"])

WO_VALID_TRANSITIONS = {
    "pending":     ["in_progress"],
    "in_progress": ["completed", "blocked"],
    "blocked":     ["in_progress"],
    "completed":   ["in_progress"],  # allow reopen
}


def _bp_prefix(name: str) -> str:
    letters = re.sub(r"[^a-zA-Z]", "", name).upper()
    return letters[:4] if letters else "WRK"


@router.post("", response_model=WorkOrderResponse)
async def create_work_order(blueprint_id: str, body: WorkOrderCreate, db: AsyncSession = Depends(get_db)):
    bp = await db.get(Blueprint, blueprint_id)
    if not bp:
        raise HTTPException(status_code=404, detail="Blueprint not found")
    bp.wo_counter = (bp.wo_counter or 0) + 1
    prefix = _bp_prefix(bp.name)
    wo_id_str = f"WO-{prefix}-{bp.wo_counter:03d}"
    wo = WorkOrder(
        id=uid(),
        blueprint_id=blueprint_id,
        wo_id=wo_id_str,
        title=body.title,
        description=body.description,
        requirement_ids_json=json.dumps(body.requirement_ids),
        context_json=json.dumps(body.context),
    )
    db.add(wo)
    await db.commit()
    await db.refresh(wo)
    await audit_service.log_create(db, "work_order", wo.id, {"title": wo.title, "blueprint_id": blueprint_id})
    return wo


@router.get("", response_model=List[WorkOrderResponse])
async def list_work_orders(
    blueprint_id: str,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(WorkOrder)
        .where(WorkOrder.blueprint_id == blueprint_id)
        .order_by(WorkOrder.created_at.desc())
        .offset(skip)
        .limit(limit)
    )
    return result.scalars().all()


@router.patch("/{wo_id}/status")
async def update_work_order_status(blueprint_id: str, wo_id: str, new_status: str = Query(...), db: AsyncSession = Depends(get_db)):
    wo = await db.get(WorkOrder, wo_id)
    if not wo or wo.blueprint_id != blueprint_id:
        raise HTTPException(status_code=404, detail="Work order not found")
    old_status = wo.status.value if hasattr(wo.status, "value") else wo.status
    allowed = WO_VALID_TRANSITIONS.get(old_status, [])
    if new_status not in allowed:
        raise HTTPException(
            status_code=400,
            detail={
                "message": f"Cannot transition from '{old_status}' to '{new_status}'",
                "allowed": allowed,
                "current": old_status,
            },
        )
    wo.status = WOStatus(new_status)
    await db.commit()
    await db.refresh(wo)
    await audit_service.log_status_change(db, "work_order", wo_id, old_status, new_status)
    return {"id": wo.id, "status": wo.status.value}


@project_wo_router.get("/pending", response_model=List[WorkOrderResponse])
async def list_pending_work_orders(
    project_id: str,
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    """Aggregate pending/in-progress/blocked work orders across every blueprint in the project."""
    bp_result = await db.execute(select(Blueprint.id).where(Blueprint.project_id == project_id))
    bp_ids = [row[0] for row in bp_result.all()]
    if not bp_ids:
        return []
    result = await db.execute(
        select(WorkOrder)
        .where(WorkOrder.blueprint_id.in_(bp_ids), WorkOrder.status != WOStatus.COMPLETED)
        .order_by(WorkOrder.created_at.desc())
        .limit(limit)
    )
    return result.scalars().all()


@router.patch("/{wo_id}/output", response_model=WorkOrderResponse)
async def update_work_order_output(blueprint_id: str, wo_id: str, body: WorkOrderOutputUpdate,
                                   db: AsyncSession = Depends(get_db)):
    wo = await db.get(WorkOrder, wo_id)
    if not wo or wo.blueprint_id != blueprint_id:
        raise HTTPException(status_code=404, detail="Work order not found")
    # Change only the fields sent, so recording a commit keeps the output.
    changes = {f: v or "" for f, v in body.model_dump(exclude_unset=True).items()}
    fields = list(changes)
    before = {f: getattr(wo, f) for f in fields}
    for f, value in changes.items():
        setattr(wo, f, value)
    await db.commit()
    await db.refresh(wo)
    if fields:
        await audit_service.log_update(db, "work_order", wo.id, before, {f: getattr(wo, f) for f in fields})
    return wo
