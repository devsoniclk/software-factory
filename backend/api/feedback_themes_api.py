"""Feedback themes API — group feedback items into themes, AI-groom themes."""
import json
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel, Field, field_validator
from backend.models.engine import get_db
from backend.models.database import FeedbackTheme, Feedback, uid, now_iso

router = APIRouter(prefix="/feedback-themes", tags=["feedback_themes"])

def _check_feedback_ids(value: Optional[str]) -> Optional[str]:
    """The theme list reads this back as JSON, so it has to be a list of ids."""
    if value is None:
        return value
    try:
        ids = json.loads(value)
    except ValueError:
        ids = None
    if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
        raise ValueError("feedback_ids_json must be a JSON list of feedback ids")
    return value

class ThemeBody(BaseModel):
    name: str = Field(..., min_length=1, max_length=500)
    description: str = ""
    feedback_ids_json: str = "[]"
    color: str = Field("#0071E3", max_length=20)

    _feedback_ids = field_validator("feedback_ids_json")(_check_feedback_ids)

class ThemeUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=500)
    description: Optional[str] = None
    feedback_ids_json: Optional[str] = None
    color: Optional[str] = Field(None, max_length=20)

    _feedback_ids = field_validator("feedback_ids_json")(_check_feedback_ids)

def _theme_out(t: FeedbackTheme) -> dict:
    return {"id": t.id, "project_id": t.project_id, "name": t.name, "description": t.description,
            "feedback_ids_json": t.feedback_ids_json, "ai_generated": t.ai_generated,
            "color": t.color, "created_at": t.created_at,
            "feedback_count": len(json.loads(t.feedback_ids_json or "[]"))}

@router.get("/project/{project_id}")
async def list_themes(project_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(FeedbackTheme).where(FeedbackTheme.project_id == project_id).order_by(FeedbackTheme.created_at.desc()))
    return [_theme_out(t) for t in result.scalars().all()]

@router.post("/project/{project_id}")
async def create_theme(project_id: str, body: ThemeBody, db: AsyncSession = Depends(get_db)):
    theme = FeedbackTheme(id=uid(), project_id=project_id, name=body.name, description=body.description,
                          feedback_ids_json=body.feedback_ids_json, color=body.color)
    db.add(theme)
    await db.commit()
    return _theme_out(theme)

@router.patch("/{theme_id}")
async def update_theme(theme_id: str, body: ThemeUpdate, db: AsyncSession = Depends(get_db)):
    theme = await db.get(FeedbackTheme, theme_id)
    if not theme:
        raise HTTPException(404, "Theme not found")
    for field, value in body.model_dump(exclude_none=True).items():
        setattr(theme, field, value)
    await db.commit()
    return _theme_out(theme)

@router.delete("/{theme_id}")
async def delete_theme(theme_id: str, db: AsyncSession = Depends(get_db)):
    theme = await db.get(FeedbackTheme, theme_id)
    if theme:
        await db.delete(theme)
        await db.commit()
    return {"deleted": theme_id}

@router.post("/project/{project_id}/groom")
async def groom_themes(project_id: str, db: AsyncSession = Depends(get_db)):
    """Use AI to group feedback items into themes."""
    result = await db.execute(select(Feedback).where(Feedback.project_id == project_id).limit(50))
    feedbacks = result.scalars().all()
    if not feedbacks:
        return {"themes": [], "message": "No feedback to groom"}

    items_text = "\n".join([f"- [{fb.id[:8]}] {fb.raw_text[:200]}" for fb in feedbacks])
    prompt = f"""Analyze these feedback items and group them into 3-7 themes. Each theme should capture a common pattern or topic.

Feedback items:
{items_text}

Return a JSON array of themes, each with:
- name: short theme name (3-5 words)
- description: what this theme covers (1 sentence)
- feedback_ids: array of feedback ID prefixes (first 8 chars) that belong to this theme
- color: a hex color for the theme badge

Return ONLY valid JSON, no explanation."""

    from backend.services.llm_client import llm_client
    import re
    raw = await llm_client.chat_text([{"role": "user", "content": prompt}], agent_type="theme_groomer")
    raw = re.sub(r'^```(?:json)?\n?', '', raw.strip(), flags=re.MULTILINE)
    raw = re.sub(r'\n?```$', '', raw.strip(), flags=re.MULTILINE)

    try:
        theme_data = json.loads(raw)
    except Exception:
        return {"error": "AI returned invalid JSON", "raw": raw[:500]}
    # Models often wrap the list in an object, or send one theme on its own.
    if isinstance(theme_data, dict):
        theme_data = theme_data.get("themes", [theme_data])
    if not isinstance(theme_data, list):
        return {"error": "AI returned invalid JSON", "raw": raw[:500]}

    def text(value, default: str, limit: int) -> str:
        return value.strip()[:limit] if isinstance(value, str) and value.strip() else default

    # Resolve partial IDs to full IDs, keeping only this project's feedback
    id_map = {fb.id[:8]: fb.id for fb in feedbacks}
    created = []
    for td in theme_data:
        if not isinstance(td, dict):
            continue
        prefixes = td.get("feedback_ids")
        if not isinstance(prefixes, list):
            prefixes = []
        full_ids = list(dict.fromkeys(
            id_map[pid[:8]] for pid in prefixes if isinstance(pid, str) and pid[:8] in id_map
        ))
        theme = FeedbackTheme(
            id=uid(), project_id=project_id,
            name=text(td.get("name"), "Theme", 500),
            description=text(td.get("description"), "", 10_000),
            feedback_ids_json=json.dumps(full_ids),
            ai_generated=True,
            color=text(td.get("color"), "#0071E3", 20),
        )
        db.add(theme)
        created.append(_theme_out(theme))

    await db.commit()
    return {"themes": created, "count": len(created)}
