"""API v1 router for Factory Registry and Factory SDK."""

from typing import Any
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from core.factories.sdk import FactoryManifest, register_factory_from_manifest, set_factory_status
from infrastructure.database.models import Factory, FactoryVersion
from infrastructure.database.session import get_db

router = APIRouter(prefix="/api/v1/factories", tags=["factories-v1"])


class StatusUpdate(BaseModel):
    status: str


@router.get("")
def list_factories(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = db.query(Factory).order_by(Factory.created_at.desc()).all()
    return [
        {
            "id": f.id,
            "slug": f.slug,
            "name": f.name,
            "factory_type": f.factory_type,
            "description": f.description,
            "status": f.status,
            "created_at": f.created_at.isoformat(),
        }
        for f in rows
    ]


@router.post("/register", status_code=201)
def register_factory_endpoint(manifest: FactoryManifest, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        factory, ver = register_factory_from_manifest(db, manifest=manifest)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "id": factory.id,
        "slug": factory.slug,
        "name": factory.name,
        "version": ver.version,
        "status": factory.status,
    }


@router.post("/{factory_id}/status")
def update_factory_status_endpoint(factory_id: str, payload: StatusUpdate, db: Session = Depends(get_db)) -> dict[str, Any]:
    factory = db.query(Factory).filter(Factory.id == factory_id).first()
    if not factory:
        raise HTTPException(status_code=404, detail="Factory not found.")
    try:
        updated = set_factory_status(db, factory=factory, status=payload.status)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"id": updated.id, "slug": updated.slug, "status": updated.status}


@router.get("/{factory_id}/versions")
def list_factory_versions(factory_id: str, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = db.query(FactoryVersion).filter(FactoryVersion.factory_id == factory_id).all()
    return [{"id": v.id, "version": v.version, "config": v.config, "created_at": v.created_at.isoformat()} for v in rows]
