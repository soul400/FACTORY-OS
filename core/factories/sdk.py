"""Factory SDK: declarative manifest validation and dynamic factory registration without core edits."""

from typing import Any
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from core.observability.audit import record_audit_event
from infrastructure.database.models import Factory, FactoryVersion

VALID_FACTORY_STATUSES = {"Draft", "Configured", "Validating", "Ready", "Running", "Paused", "Failed", "Archived"}


class FactoryManifest(BaseModel):
    slug: str = Field(..., min_length=2, max_length=120, pattern=r"^[a-z0-9][a-z0-9\-_]+$")
    name: str = Field(..., min_length=2, max_length=200)
    factory_type: str = Field(..., min_length=2, max_length=100)
    version: str = Field(default="0.1.0", min_length=1, max_length=40)
    description: str = ""
    required_capabilities: list[str] = Field(default_factory=list)
    agent_roles: list[str] = Field(default_factory=list)
    workflows: list[dict[str, Any]] = Field(default_factory=list)
    permission_policies: dict[str, Any] = Field(default_factory=lambda: {"default": ["Read", "Analyze"]})


def register_factory_from_manifest(db: Session, *, manifest: FactoryManifest) -> tuple[Factory, FactoryVersion]:
    """Register or upgrade a factory purely from its declarative manifest."""
    factory = db.query(Factory).filter(Factory.slug == manifest.slug).first()
    if factory is None:
        factory = Factory(
            slug=manifest.slug,
            name=manifest.name,
            factory_type=manifest.factory_type,
            description=manifest.description,
            status="Ready",
        )
        db.add(factory)
        db.flush()
    else:
        factory.name = manifest.name
        factory.description = manifest.description

    existing_ver = (
        db.query(FactoryVersion)
        .filter(FactoryVersion.factory_id == factory.id, FactoryVersion.version == manifest.version)
        .first()
    )
    if existing_ver:
        raise ValueError(f"Factory '{manifest.slug}' version '{manifest.version}' is already registered.")

    ver = FactoryVersion(
        factory_id=factory.id,
        version=manifest.version,
        config=manifest.model_dump(),
    )
    db.add(ver)
    db.commit()
    db.refresh(factory)
    db.refresh(ver)

    record_audit_event(
        db,
        event_type="factory.registered",
        actor_type="user",
        actor_id="operator",
        resource_type="factory",
        resource_id=factory.id,
        outcome="success",
        details={"slug": manifest.slug, "version": manifest.version, "factory_type": manifest.factory_type},
    )
    return factory, ver


def set_factory_status(db: Session, *, factory: Factory, status: str) -> Factory:
    if status not in VALID_FACTORY_STATUSES:
        raise ValueError(f"Invalid factory status '{status}'.")
    factory.status = status
    db.commit()
    db.refresh(factory)
    return factory
