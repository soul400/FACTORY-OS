"""Explicit owner authority. An enterprise request never inherits solo rights."""

from sqlalchemy import text
from core.observability.audit import operator_identity
from infrastructure.database.models import User
from fastapi import HTTPException
from core.governance.service import digest
import json


def owner(db, actor):
    user = db.get(User, actor)
    if (
        operator_identity.get() != actor
        or not user
        or not user.is_active
        or user.role != "owner"
    ):
        raise HTTPException(403, "Authenticated owner required")
    db.execute(
        text("select set_config('factory.owner',:actor,true)"), dict(actor=actor)
    )


def record(db, actor, unit, company, kind, body, parent=None):
    return (
        db.execute(
            text(
                """insert into workforce_records(actor,unit_id,company_id,kind,body,digest,parent)
        values(:a,:u,:c,:k,cast(:b as jsonb),:d,:p) returning *"""
            ),
            dict(
                a=actor,
                u=unit,
                c=company,
                k=kind,
                b=json.dumps(body),
                d=digest(db, body),
                p=parent,
            ),
        )
        .mappings()
        .one()
    )


def authorize(db, actor, unit, scope, subject, reason, mandate=None):
    owner(db, actor)
    db.execute(text("select id from factory_units where id=:u for share"), dict(u=unit))
    row = db.execute(
        text("""select * from owner_mandates where actor=:a and unit_id=:u
        and mandate_live(id,:s) and id::text=:m"""),
        dict(
            a=actor, u=unit, s=scope, m=str(mandate or db.info.get("owner_mandate", ""))
        ),
    ).first()
    if not row or len(reason.strip()) < 3:
        raise HTTPException(
            403, "Explicit current scoped owner mandate and review required"
        )
    db.execute(
        text("select set_config('factory.mandate',:m,true)"), dict(m=str(row.id))
    )
    db.info["owner_mandate"] = str(row.id)
    record(
        db,
        actor,
        unit,
        row.company_id,
        "SoloOwnerGovernance",
        dict(
            scope=scope,
            subject=str(subject),
            reason=reason,
            mandate=str(row.id),
            independent=False,
        ),
    )
    return row


def exception_review(db, actor, obj, scope, reason):
    if not db.info.get("owner_mandate"):
        return False
    authorize(db, actor, obj.unit_id, scope, obj.id, reason)
    return True
