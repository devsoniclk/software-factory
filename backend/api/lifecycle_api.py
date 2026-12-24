"""Project lifecycle API — copy, archive, restore projects."""
import json
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel
from backend.models.engine import get_db
from backend.models.database import Project, Requirement, Blueprint, WorkOrder, Feedback, DocumentVersion, uid, now_iso
from backend.api.blueprints import _parse_and_sync
from backend.api.requirements import _sync_to_graph

router = APIRouter(prefix="/lifecycle", tags=["lifecycle"])

class CopyRequest(BaseModel):
    new_name: str
    include_requirements: bool = True
    include_blueprints: bool = True
    include_work_orders: bool = False

@router.post("/project/{project_id}/copy")
async def copy_project(project_id: str, body: CopyRequest, db: AsyncSession = Depends(get_db)):
    """Duplicate a project with all its documents into a new project."""
    src = await db.get(Project, project_id)
    if not src:
        raise HTTPException(404, "Source project not found")

    # A copy starts out active, even when it is made from an archived project.
    try:
        settings = json.loads(src.settings_json or "{}")
    except ValueError:
        settings = {}
    if isinstance(settings, dict):
        settings.pop("archived", None)
        settings.pop("archived_at", None)
        settings_json = json.dumps(settings)
    else:
        settings_json = src.settings_json

    new_project = Project(
        id=uid(), name=body.new_name,
        description=f"Copy of: {src.description}",
        template=src.template,
        settings_json=settings_json,
        product_overview_json=src.product_overview_json,
        # The copied documents keep their REQ and BLU ids, so carry the
        # counters over too or the copy's next document reuses one of them.
        req_counter=src.req_counter,
        bp_counter=src.bp_counter,
    )
    db.add(new_project)
    await db.flush()  # get new_project.id

    req_id_map = {}
    bp_id_map = {}
    new_reqs = []
    new_bps = []

    if body.include_requirements:
        reqs = (await db.execute(select(Requirement).where(Requirement.project_id == project_id))).scalars().all()
        for req in reqs:
            new_req = Requirement(
                id=uid(), project_id=new_project.id, req_id=req.req_id,
                title=req.title, description=req.description, priority=req.priority,
                status=req.status, acceptance_criteria_json=req.acceptance_criteria_json,
                ears_warnings_json=req.ears_warnings_json,
                ai_generated=req.ai_generated, created_by=req.created_by,
            )
            db.add(new_req)
            new_reqs.append(new_req)
            req_id_map[req.id] = new_req.id

    if body.include_blueprints:
        bps = (await db.execute(select(Blueprint).where(Blueprint.project_id == project_id))).scalars().all()
        for bp in bps:
            new_bp = Blueprint(
                id=uid(), project_id=new_project.id, bp_id=bp.bp_id,
                name=bp.name, description=bp.description,
                dsl_content=bp.dsl_content, decisions_json=bp.decisions_json,
                components_json=bp.components_json,
                constraints_json=bp.constraints_json,
                version=bp.version,
                wo_counter=bp.wo_counter,
            )
            db.add(new_bp)
            new_bps.append(new_bp)
            bp_id_map[bp.id] = new_bp.id

    wo_count = 0
    if body.include_work_orders and bp_id_map:
        wos = (await db.execute(
            select(WorkOrder).where(WorkOrder.blueprint_id.in_(list(bp_id_map)))
        )).scalars().all()
        for wo in wos:
            # Point the copy at the copied requirements; drop links to
            # requirements that were not copied.
            try:
                linked = json.loads(wo.requirement_ids_json or "[]")
            except ValueError:
                linked = []
            db.add(WorkOrder(
                id=uid(), blueprint_id=bp_id_map[wo.blueprint_id], wo_id=wo.wo_id,
                requirement_ids_json=json.dumps([req_id_map[r] for r in linked if r in req_id_map]),
                title=wo.title, description=wo.description, context_json=wo.context_json,
                status=wo.status, assigned_to=wo.assigned_to,
                ai_output=wo.ai_output, git_commit=wo.git_commit,
            ))
            wo_count += 1

    # Carry each copied document's version history over, so the copy can
    # still be diffed against earlier versions and its next edit gets the
    # next version number rather than starting again at 1.
    for entity_type, id_map in (("requirement", req_id_map), ("blueprint", bp_id_map)):
        if not id_map:
            continue
        versions = (await db.execute(
            select(DocumentVersion).where(
                DocumentVersion.entity_type == entity_type,
                DocumentVersion.entity_id.in_(list(id_map)),
            )
        )).scalars().all()
        for v in versions:
            db.add(DocumentVersion(
                id=uid(), entity_type=entity_type, entity_id=id_map[v.entity_id],
                version_number=v.version_number, content_json=v.content_json,
                summary=v.summary, created_by=v.created_by, created_at=v.created_at,
            ))

    await db.commit()
    # Graph node ids carry the project id, so the copy's documents get nodes
    # of their own: the DSL is parsed again for the new project and blueprint.
    for new_req in new_reqs:
        await _sync_to_graph(db, new_project.id, new_req)
    for new_bp in new_bps:
        await _parse_and_sync(new_bp, db)
    await db.refresh(new_project)
    return {
        "new_project_id": new_project.id,
        "new_project_name": new_project.name,
        "requirements_copied": len(req_id_map),
        "blueprints_copied": len(bp_id_map),
        "work_orders_copied": wo_count,
    }


@router.post("/project/{project_id}/archive")
async def archive_project(project_id: str, db: AsyncSession = Depends(get_db)):
    """Archive a project (mark as archived in settings_json)."""
    project = await db.get(Project, project_id)
    if not project:
        raise HTTPException(404, "Project not found")
    try:
        settings = json.loads(project.settings_json or "{}")
    except Exception:
        settings = {}
    settings["archived"] = True
    settings["archived_at"] = now_iso()
    project.settings_json = json.dumps(settings)
    await db.commit()
    return {"project_id": project_id, "archived": True, "archived_at": settings["archived_at"]}


@router.post("/project/{project_id}/restore")
async def restore_project(project_id: str, db: AsyncSession = Depends(get_db)):
    """Restore an archived project."""
    project = await db.get(Project, project_id)
    if not project:
        raise HTTPException(404, "Project not found")
    try:
        settings = json.loads(project.settings_json or "{}")
    except Exception:
        settings = {}
    settings.pop("archived", None)
    settings.pop("archived_at", None)
    project.settings_json = json.dumps(settings)
    await db.commit()
    return {"project_id": project_id, "archived": False}


@router.get("/project/{project_id}/status")
async def get_archive_status(project_id: str, db: AsyncSession = Depends(get_db)):
    project = await db.get(Project, project_id)
    if not project:
        raise HTTPException(404, "Project not found")
    try:
        settings = json.loads(project.settings_json or "{}")
    except Exception:
        settings = {}
    return {"project_id": project_id, "archived": settings.get("archived", False), "archived_at": settings.get("archived_at")}
