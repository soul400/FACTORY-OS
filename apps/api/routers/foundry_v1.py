"""API v1 router for AI Product Foundry."""

from typing import Any
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from core.models.gateway import ModelGatewayError
from factories.product_foundry.service import (
    FOUNDRY_STAGES,
    advance_project_stage,
    create_project,
    prepare_release,
)
from infrastructure.database.models import ProductProject, ProjectArtifact, ProjectRelease
from infrastructure.database.session import get_db

router = APIRouter(prefix="/api/v1/foundry", tags=["foundry-v1"])


class ProjectCreate(BaseModel):
    slug: str = Field(..., min_length=2, max_length=81)
    name: str = Field(..., min_length=2, max_length=200)
    idea_summary: str = Field(..., min_length=3)


class StageAdvanceRequest(BaseModel):
    stage: str
    title: str = Field(..., min_length=2, max_length=250)
    file_path: str = Field(..., min_length=2, max_length=300)
    content: str | None = None
    use_model: bool = False
    model_name: str = "qwen2.5:3b"


class ReleaseCreate(BaseModel):
    version: str = "0.1.0"
    release_notes: str = ""
    test_evidence: str = ""
    security_status: str = "reviewed"


@router.get("/stages")
def list_stages() -> list[str]:
    return FOUNDRY_STAGES


@router.get("/projects")
def list_projects(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = db.query(ProductProject).order_by(ProductProject.created_at.desc()).all()
    return [
        {
            "id": p.id,
            "slug": p.slug,
            "name": p.name,
            "idea_summary": p.idea_summary,
            "current_stage": p.current_stage,
            "workspace_path": p.workspace_path,
            "git_initialized": p.git_initialized,
            "status": p.status,
            "created_at": p.created_at.isoformat(),
        }
        for p in rows
    ]


@router.post("/projects", status_code=201)
def create_project_endpoint(payload: ProjectCreate, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        p = create_project(db, **payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "id": p.id,
        "slug": p.slug,
        "name": p.name,
        "current_stage": p.current_stage,
        "workspace_path": p.workspace_path,
        "git_initialized": p.git_initialized,
    }


@router.post("/projects/{project_id}/stages", status_code=201)
def advance_stage_endpoint(project_id: str, payload: StageAdvanceRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    project = db.query(ProductProject).filter(ProductProject.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found.")
    try:
        art = advance_project_stage(db, project=project, **payload.model_dump())
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ModelGatewayError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return {"id": art.id, "stage": art.stage, "title": art.title, "file_path": art.file_path}


@router.get("/projects/{project_id}/artifacts")
def list_artifacts_endpoint(project_id: str, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = db.query(ProjectArtifact).filter(ProjectArtifact.project_id == project_id).order_by(ProjectArtifact.created_at.asc()).all()
    return [
        {
            "id": a.id,
            "stage": a.stage,
            "artifact_type": a.artifact_type,
            "title": a.title,
            "file_path": a.file_path,
            "content": a.content,
            "created_at": a.created_at.isoformat(),
        }
        for a in rows
    ]


@router.post("/projects/{project_id}/releases", status_code=201)
def prepare_release_endpoint(project_id: str, payload: ReleaseCreate, db: Session = Depends(get_db)) -> dict[str, Any]:
    project = db.query(ProductProject).filter(ProductProject.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found.")
    rel = prepare_release(db, project=project, **payload.model_dump())
    return {
        "id": rel.id,
        "version": rel.version,
        "security_status": rel.security_status,
        "approval_status": rel.approval_status,
    }


@router.get("/projects/{project_id}/releases")
def list_releases_endpoint(project_id: str, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = db.query(ProjectRelease).filter(ProjectRelease.project_id == project_id).order_by(ProjectRelease.created_at.desc()).all()
    return [
        {
            "id": r.id,
            "version": r.version,
            "release_notes": r.release_notes,
            "test_evidence": r.test_evidence,
            "security_status": r.security_status,
            "approval_status": r.approval_status,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]
