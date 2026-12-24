"""Knowledge graph API router."""
import json
from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from backend.models.engine import get_db
from backend.services.knowledge_graph import kg
from backend.models.database import KGNode, Project, uid

router = APIRouter(prefix="/knowledge-graph", tags=["knowledge_graph"])


@router.get("/project/{project_id}")
async def get_project_graph(project_id: str, db: AsyncSession = Depends(get_db)):
    return await kg.get_graph(db, project_id)


@router.get("/neighbors/{node_id}")
async def get_neighbors(node_id: str, db: AsyncSession = Depends(get_db)):
    result = await kg.neighbors(db, node_id)
    if not result.get("node"):
        raise HTTPException(status_code=404, detail="Node not found")
    return result


class NodeCreate(BaseModel):
    id: Optional[str] = Field(None, max_length=200)
    project_id: str
    node_type: str = Field(..., max_length=50)
    title: str = Field(..., max_length=1000)
    content: str = ""
    metadata: Dict[str, Any] = Field(default_factory=dict)


class EdgeCreate(BaseModel):
    source_id: str
    target_id: str
    relationship: str = Field(..., max_length=100)
    weight: float = 1.0
    metadata: Dict[str, Any] = Field(default_factory=dict)


@router.post("/nodes")
async def create_node(body: NodeCreate, db: AsyncSession = Depends(get_db)):
    if not await db.get(Project, body.project_id):
        raise HTTPException(status_code=404, detail="Project not found")
    node = await kg.add_node(
        db,
        node_id=body.id or uid(),
        project_id=body.project_id,
        node_type=body.node_type,
        title=body.title,
        content=body.content,
        metadata=body.metadata,
    )
    return {"id": node.id, "type": node.node_type, "title": node.title}


@router.post("/edges")
async def create_edge(body: EdgeCreate, db: AsyncSession = Depends(get_db)):
    # Request connections do not enforce foreign keys, so check both ends here
    # rather than store an edge that points at nothing.
    for node_id in (body.source_id, body.target_id):
        if not await db.get(KGNode, node_id):
            raise HTTPException(status_code=404, detail=f"Node not found: {node_id}")
    edge = await kg.add_edge(
        db,
        source_id=body.source_id,
        target_id=body.target_id,
        relationship=body.relationship,
        weight=body.weight,
        metadata=body.metadata,
    )
    return {"source": edge.source_id, "target": edge.target_id, "relationship": edge.relationship}
