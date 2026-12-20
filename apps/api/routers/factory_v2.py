"""Internal Factory HQ. IDs never select a client company."""

from decimal import Decimal
from datetime import datetime
from typing import Annotated
from fastapi import APIRouter, Depends, Request, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
from infrastructure.database.session import get_db
from infrastructure.database.models import (
    User,
    CompanyAssignment,
    CompanyMemory,
    Skill,
    SkillVersion,
    Task,
    AuditEvent,
    utcnow,
    new_id,
)
from core.factory.models import *
from core.factory import service as s
from core.companies.service import ScopeDenied
from apps.api.routers.managed_companies_v2 import (
    AssignmentTerms,
    AssignmentInput,
    build_assignment,
    require_assignment_idle,
    serialize_assignment,
    TaskInput,
    serialize_task,
)
from core.orchestration.queue import enqueue_task
from core.orchestration.service import cancel_task, retry_task

router = APIRouter(prefix="/api/v2/factory", tags=["factory-hq"])


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Init(Strict):
    token_limit: int = Field(gt=0, le=1000000000)
    concurrency_limit: int = Field(gt=0, le=100)


class Unit(Strict):
    parent_id: str
    kind: str = Field(pattern="^(department|team|position)$")
    code: str = Field(min_length=2, max_length=80, pattern="^[a-z0-9_-]+$")
    name_ar: str = Field(min_length=2, max_length=150)
    name_en: str = Field(min_length=2, max_length=150)
    purpose: str = Field(default="", max_length=4000)


class UnitEdit(Strict):
    name_ar: str = Field(min_length=2, max_length=150)
    name_en: str = Field(min_length=2, max_length=150)
    purpose: str = Field(default="", max_length=4000)
    archived: bool = False


class Grant(Strict):
    user_id: str
    unit_id: str
    role: str


class Account(Strict):
    username: str = Field(min_length=3, max_length=100)
    password: str = Field(min_length=12, max_length=256)


class Hire(AssignmentInput):
    unit_id: str
    position_id: str | None = None
    reason: str = Field(min_length=3, max_length=1000)


class Move(AssignmentTerms):
    unit_id: str
    position_id: str | None = None
    reason: str = Field(min_length=3, max_length=1000)


class End(Strict):
    reason: str = Field(min_length=3, max_length=1000)


class Reference(Strict):
    unit_id: str
    assignment_id: str | None = None
    title: str = Field(min_length=2, max_length=200)
    content: str = Field(min_length=1, max_length=6000)
    source: str = Field(min_length=2, max_length=500)
    previous_id: str | None = None


class SkillImport(Strict):
    unit_id: str
    name: str = Field(min_length=2, max_length=200)
    instructions: str = Field(min_length=1, max_length=6000)
    source: str = Field(min_length=2, max_length=500)
    requirements: list[Annotated[str, Field(max_length=300)]] = Field(
        default_factory=list, max_length=30
    )
    associated_tools: list[Annotated[str, Field(max_length=80)]] = Field(
        default_factory=list, max_length=3
    )
    previous_id: str | None = None


class Review(Strict):
    digest: str = Field(min_length=64, max_length=64)
    decision: str = Field(pattern="^(Approved|Rejected|Revoked)$")


class SkillGrant(Strict):
    assignment_id: str
    reference_id: str


class Budget(Strict):
    unit_id: str
    token_limit: int = Field(gt=0, le=1000000000)
    tool_limit: int | None = Field(default=None, ge=0)
    concurrency_limit: int = Field(gt=0, le=100)


class Model(Strict):
    provider: str = Field(pattern="^ollama$")
    model: str = Field(min_length=1, max_length=150)
    active: bool = True
    configuration_id: str | None = None


class Price(Strict):
    provider: str = Field(pattern="^ollama$")
    model: str = Field(min_length=1, max_length=150)
    currency: str = Field(pattern="^[A-Z]{3}$")
    per_tokens: int = Field(gt=0, le=9223372036854775807)
    input_price: Decimal = Field(ge=0, max_digits=24, decimal_places=10)
    output_price: Decimal = Field(ge=0, max_digits=24, decimal_places=10)
    source: str = Field(min_length=10, max_length=500)
    valid_from: datetime

    @field_validator("valid_from")
    @classmethod
    def aware_time(cls, value):
        if value.tzinfo is None:
            raise ValueError("Explicit UTC offset required")
        return value


def data(row):
    return {
        col.name: (
            str(getattr(row, col.name))
            if isinstance(getattr(row, col.name), Decimal)
            else getattr(row, col.name)
        )
        for col in row.__table__.columns
    }


def auth(db, r, cap, unit=None):
    try:
        return s.authorize(db, r.state.operator_id, cap, unit)
    except ScopeDenied as exc:
        raise HTTPException(403, "Factory operation not permitted") from exc


def save(db):
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Conflicting factory state") from exc


def visible(db, r, cap, unit):
    try:
        s.authorize(db, r.state.operator_id, cap, unit)
        return True
    except ScopeDenied:
        return False


def scoped_rows(db, r, cls, cap, unit_key="unit_id"):
    scope = s.factory(db)
    return [
        data(x)
        for x in db.query(cls).filter_by(company_id=scope.id).all()
        if visible(db, r, cap, getattr(x, unit_key))
    ]


@router.get("/status")
def status(request: Request, db=Depends(get_db)):
    scope = s.factory(db, False)
    user = db.get(User, request.state.operator_id)
    if not scope:
        return {"initialized": False, "can_initialize": user.role == "owner"}
    grants = (
        db.query(FactoryGrant)
        .filter_by(company_id=scope.id, user_id=user.id, revoked_at=None)
        .all()
    )
    if user.role != "owner" and not grants:
        raise HTTPException(403, "Factory access not granted")
    return {
        "initialized": True,
        "scope_id": scope.id,
        "owner": user.role == "owner",
        "grants": [data(g) for g in grants],
        "roles": s.ROLES,
    }


@router.post("/initialize")
def initialize(payload: Init, request: Request, db=Depends(get_db)):
    try:
        scope = s.initialize(db, request.state.operator_id, **payload.model_dump())
        save(db)
        return {"id": scope.id}
    except ScopeDenied as exc:
        raise HTTPException(403, "Owner required") from exc
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            409, "Existing organizational data conflicts with initialization"
        ) from exc


@router.get("/organization/chart")
def chart(request: Request, db=Depends(get_db)):
    return scoped_rows(db, request, FactoryUnit, "organization.read", "id")


@router.post("/organization/units", status_code=201)
def unit(payload: Unit, request: Request, db=Depends(get_db)):
    auth(db, request, "organization.write", payload.parent_id)
    try:
        row = s.unit_record(db, request.state.operator_id, payload.model_dump())
        save(db)
        return data(row)
    except ScopeDenied as exc:
        raise HTTPException(409, "Invalid unit relationship") from exc


@router.patch("/organization/units/{unit_id}")
def edit_unit(unit_id: str, payload: UnitEdit, request: Request, db=Depends(get_db)):
    row = auth(db, request, "organization.write", unit_id)
    if row.kind == "factory" and payload.archived:
        raise HTTPException(409, "Factory root cannot be archived")
    for k, v in payload.model_dump().items():
        setattr(row, k, v)
    from infrastructure.database.models import Department, Team, Position

    backing = {"department": Department, "team": Team, "position": Position}.get(
        row.kind
    )
    if backing:
        original = db.get(backing, row.id)
        if row.kind == "position":
            original.title = row.name_en
        else:
            original.name = row.name_en
            original.description = row.purpose
    s.audit(
        db, "unit_updated", request.state.operator_id, unit_id, payload.model_dump()
    )
    save(db)
    return data(row)


@router.get("/access/grants")
def grants(request: Request, db=Depends(get_db)):
    try:
        s.owner(db, request.state.operator_id)
    except ScopeDenied as exc:
        raise HTTPException(403, "Owner required") from exc
    return [
        data(x)
        for x in db.query(FactoryGrant).filter_by(company_id=s.factory(db).id).all()
    ]


@router.get("/access/accounts")
def accounts(request: Request, db=Depends(get_db)):
    try:
        s.owner(db, request.state.operator_id)
    except ScopeDenied as exc:
        raise HTTPException(403, "Owner required") from exc
    return [
        {"id": u.id, "username": u.username, "is_active": u.is_active}
        for u in db.query(User).filter_by(role="operator").order_by(User.username).all()
    ]


@router.post("/access/accounts", status_code=201)
def create_account(payload: Account, request: Request, db=Depends(get_db)):
    try:
        s.owner(db, request.state.operator_id)
    except ScopeDenied as exc:
        raise HTTPException(403, "Owner required") from exc
    from core.auth.service import hash_password

    user = User(
        username=payload.username,
        display_name=payload.username,
        role="operator",
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    s.audit(db, "operator_created", request.state.operator_id, s.factory(db).id)
    save(db)
    return {"id": user.id, "username": user.username}


@router.post("/access/grants", status_code=201)
def grant(payload: Grant, request: Request, db=Depends(get_db)):
    try:
        s.owner(db, request.state.operator_id)
    except ScopeDenied as exc:
        raise HTTPException(403, "Owner required") from exc
    target = auth(db, request, "organization.read", payload.unit_id)
    user = db.get(User, payload.user_id)
    if (
        not user
        or not user.is_active
        or user.role != "operator"
        or payload.role not in s.ROLES
    ):
        raise HTTPException(409, "Invalid grantee or role")
    if (payload.role == "department_manager" and target.kind != "department") or (
        payload.role == "team_supervisor" and target.kind != "team"
    ):
        raise HTTPException(409, "Role requires its organizational unit type")
    rows = []
    for cap in s.ROLES[payload.role]:
        row = FactoryGrant(
            company_id=s.factory(db).id,
            unit_id=payload.unit_id,
            user_id=user.id,
            capability=cap,
            granted_by=request.state.operator_id,
        )
        db.add(row)
        rows.append(row)
    s.audit(
        db,
        "grants_created",
        request.state.operator_id,
        payload.unit_id,
        {"role": payload.role, "user_id": user.id},
    )
    save(db)
    return [data(x) for x in rows]


@router.post("/access/grants/{grant_id}/revoke")
def revoke_grant(grant_id: str, request: Request, db=Depends(get_db)):
    try:
        s.owner(db, request.state.operator_id)
    except ScopeDenied as exc:
        raise HTTPException(403, "Owner required") from exc
    row = db.get(FactoryGrant, grant_id)
    if not row or row.company_id != s.factory(db).id:
        raise HTTPException(404, "Grant not found")
    if row.revoked_at:
        return data(row)
    row.revoked_at = utcnow()
    s.audit(
        db,
        "grant_revoked",
        request.state.operator_id,
        row.unit_id,
        {"grant_id": row.id},
    )
    save(db)
    return data(row)


@router.get("/workforce/assignments")
def assignments(request: Request, db=Depends(get_db)):
    scope = s.factory(db)
    return [
        dict(
            serialize_assignment(db.get(CompanyAssignment, x.assignment_id)),
            placement=data(x),
        )
        for x in db.query(FactoryPlacement).filter_by(company_id=scope.id).all()
        if visible(db, request, "workforce.read", x.unit_id) and not db.get(CompanyAssignment, x.assignment_id).technical_validation
    ]


@router.get("/workforce/templates")
def templates(request: Request, unit_id: str, db=Depends(get_db)):
    auth(db, request, "workforce.write", unit_id)
    from infrastructure.database.models import Agent

    q = db.query(Agent).filter_by(lifecycle_status="Active")
    if db.get(User, request.state.operator_id).role != "owner":
        q = q.filter(
            Agent.id.in_(
                db.query(CompanyAssignment.agent_id)
                .join(
                    FactoryPlacement,
                    FactoryPlacement.assignment_id == CompanyAssignment.id,
                )
                .filter(FactoryPlacement.company_id == s.factory(db).id)
            )
        )
    return [
        {"id": a.id, "name": a.name, "role": a.role}
        for a in q.order_by(Agent.name).all()
    ]


@router.get("/organization/units")
def accessible_units(request: Request, db=Depends(get_db)):
    scope = s.factory(db)
    return [
        dict(
            data(u),
            capabilities=[
                c for c in sorted(s.CAPABILITIES) if visible(db, request, c, u.id)
            ],
        )
        for u in db.query(FactoryUnit).filter_by(company_id=scope.id).all()
        if any(visible(db, request, c, u.id) for c in s.CAPABILITIES)
    ]


@router.post("/workforce/assignments", status_code=201)
def hire(payload: Hire, request: Request, db=Depends(get_db)):
    auth(db, request, "workforce.write", payload.unit_id)
    scope = s.factory(db)
    if payload.manager_assignment_id:
        manager_placement = s.placement(db, payload.manager_assignment_id)
        auth(db, request, "workforce.write", manager_placement.unit_id)
    if (
        db.get(User, request.state.operator_id).role != "owner"
        and not db.query(CompanyAssignment)
        .join(FactoryPlacement, FactoryPlacement.assignment_id == CompanyAssignment.id)
        .filter(
            FactoryPlacement.company_id == scope.id,
            CompanyAssignment.agent_id == payload.agent_id,
        )
        .first()
    ):
        raise HTTPException(
            403, "Owner must introduce a reusable template into the factory first"
        )
    try:
        row = build_assignment(
            db,
            scope.id,
            AssignmentInput(
                **payload.model_dump(exclude={"unit_id", "position_id", "reason"})
            ),
        )
        db.flush()
        db.add(
            FactoryPlacement(
                assignment_id=row.id,
                company_id=scope.id,
                unit_id=payload.unit_id,
                position_id=payload.position_id,
                actor_id=request.state.operator_id,
                reason=payload.reason,
            )
        )
        db.flush()
        db.add(
            FactoryUnit(
                id=row.id,
                company_id=scope.id,
                parent_id=payload.unit_id,
                kind="assignment",
                code="assignment-" + row.id,
                name_ar=payload.role,
                name_en=payload.role,
            )
        )
        s.audit(
            db,
            "employee_assigned",
            request.state.operator_id,
            payload.unit_id,
            {"assignment_id": row.id},
        )
        save(db)
        return serialize_assignment(row)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Assignment conflict") from exc


@router.post("/workforce/assignments/{assignment_id}/end")
def end(assignment_id: str, payload: End, request: Request, db=Depends(get_db)):
    try:
        p = s.placement(db, assignment_id)
    except ScopeDenied as exc:
        raise HTTPException(404, "Assignment not found") from exc
    auth(db, request, "workforce.write", p.unit_id)
    row = db.execute(
        select(CompanyAssignment)
        .where(CompanyAssignment.id == assignment_id)
        .with_for_update()
    ).scalar_one()
    require_assignment_idle(db, row)
    if row.ended_at:
        raise HTTPException(409, "Assignment already ended")
    row.ended_at = utcnow()
    s.audit(
        db,
        "assignment_ended",
        request.state.operator_id,
        p.unit_id,
        {"assignment_id": row.id, "reason": payload.reason},
    )
    save(db)
    return serialize_assignment(row)


@router.post("/workforce/assignments/{assignment_id}/move")
def move(assignment_id: str, payload: Move, request: Request, db=Depends(get_db)):
    p = s.placement(db, assignment_id)
    auth(db, request, "workforce.write", p.unit_id)
    auth(db, request, "workforce.write", payload.unit_id)
    row = db.execute(
        select(CompanyAssignment)
        .where(CompanyAssignment.id == assignment_id)
        .with_for_update()
    ).scalar_one()
    require_assignment_idle(db, row)
    if row.ended_at:
        raise HTTPException(409, "Assignment already ended")
    row.ended_at = utcnow()
    db.flush()
    # Moving never copies source-unit instructions, grants, manager or caps.
    # The caller explicitly chooses new terms; omitted grants are Analyze only.
    return hire(
        Hire(
            agent_id=row.agent_id,
            **payload.model_dump(),
        ),
        request,
        db,
    )


def reference_rows(db, r, kind):
    cap = "knowledge.read" if kind == "knowledge" else "skills.read"
    result = []
    for x in (
        db.query(FactoryReference)
        .filter_by(company_id=s.factory(db).id, kind=kind)
        .order_by(FactoryReference.created_at.desc())
        .all()
    ):
        if not visible(db, r, cap, x.unit_id):
            continue
        source = (
            db.get(CompanyMemory, x.memory_id)
            if kind == "knowledge"
            else db.get(SkillVersion, x.skill_version_id)
        )
        result.append(
            dict(
                data(x),
                content=source.content if kind == "knowledge" else source.instructions,
            )
        )
    return result


@router.get("/knowledge")
def knowledge(request: Request, db=Depends(get_db)):
    return reference_rows(db, request, "knowledge")


@router.get("/skills")
def skills(request: Request, db=Depends(get_db)):
    return reference_rows(db, request, "skill")


@router.get("/references/{reference_id}")
def reference_detail(reference_id: str, request: Request, db=Depends(get_db)):
    row = db.get(FactoryReference, reference_id)
    if not row or row.company_id != s.factory(db).id:
        raise HTTPException(404, "Reference not found")
    auth(
        db,
        request,
        "knowledge.read" if row.kind == "knowledge" else "skills.read",
        row.unit_id,
    )
    source = (
        db.get(CompanyMemory, row.memory_id)
        if row.kind == "knowledge"
        else db.get(SkillVersion, row.skill_version_id)
    )
    return dict(
        data(row),
        content=source.content if row.kind == "knowledge" else source.instructions,
    )


def new_reference(
    db, r, unit_id, source, kind, previous_id, assignment_id=None, **values
):
    auth(db, r, "knowledge.write" if kind == "knowledge" else "skills.write", unit_id)
    scope = s.factory(db)
    if assignment_id:
        p = s.placement(db, assignment_id)
        if unit_id not in s.ancestors(db, p.unit_id) + [assignment_id]:
            raise HTTPException(409, "Reference assignment scope mismatch")
    if previous_id:
        previous = db.get(FactoryReference, previous_id)
        if (
            not previous
            or previous.company_id != scope.id
            or previous.unit_id != unit_id
            or previous.kind != kind
        ):
            raise HTTPException(409, "Invalid prior revision")
    row = FactoryReference(
        company_id=scope.id,
        unit_id=unit_id,
        assignment_id=assignment_id,
        source=source,
        kind=kind,
        previous_id=previous_id,
        created_by=r.state.operator_id,
        digest="pending",
        **values,
    )
    row.digest = s.digest_reference(db, row)
    db.add(row)
    db.flush()
    s.audit(
        db, "reference_created", r.state.operator_id, unit_id, {"reference_id": row.id}
    )
    return row


@router.post("/knowledge", status_code=201)
def add_knowledge(payload: Reference, request: Request, db=Depends(get_db)):
    auth(db, request, "knowledge.write", payload.unit_id)
    mem = CompanyMemory(
        company_id=s.factory(db).id,
        assignment_id=payload.assignment_id,
        title=payload.title,
        content=payload.content,
        created_by_user_id=request.state.operator_id,
    )
    db.add(mem)
    db.flush()
    row = new_reference(
        db,
        request,
        payload.unit_id,
        payload.source,
        "knowledge",
        payload.previous_id,
        payload.assignment_id,
        memory_id=mem.id,
    )
    save(db)
    return data(row)


@router.post("/skills/import", status_code=201)
def import_skill(payload: SkillImport, request: Request, db=Depends(get_db)):
    auth(db, request, "skills.write", payload.unit_id)
    from core.permissions.engine import TOOL_PERMISSIONS

    if not set(payload.associated_tools) <= set(TOOL_PERMISSIONS):
        raise HTTPException(409, "Unknown tool requirement")
    if payload.previous_id:
        prior = db.get(FactoryReference, payload.previous_id)
        if (
            not prior
            or prior.kind != "skill"
            or prior.company_id != s.factory(db).id
            or prior.unit_id != payload.unit_id
        ):
            raise HTTPException(409, "Invalid prior revision")
        old = db.get(SkillVersion, prior.skill_version_id)
        skill = db.execute(
            select(Skill).where(Skill.id == old.skill_id).with_for_update()
        ).scalar_one()
        version = (
            db.query(func.max(SkillVersion.version))
            .filter_by(skill_id=skill.id)
            .scalar()
            or 0
        ) + 1
    else:
        skill = Skill(
            slug="factory-" + new_id(),
            name=payload.name,
            category="factory",
            status="Inactive",
            security_status="pending_review",
            is_imported=True,
        )
        db.add(skill)
        db.flush()
        version = 1
    v = SkillVersion(
        skill_id=skill.id,
        version=version,
        instructions=payload.instructions,
        requirements=payload.requirements,
        associated_tools=payload.associated_tools,
        manifest_json={"format": "text-only", "source": payload.source},
    )
    db.add(v)
    db.flush()
    row = new_reference(
        db,
        request,
        payload.unit_id,
        payload.source,
        "skill",
        payload.previous_id,
        skill_version_id=v.id,
    )
    save(db)
    return data(row)


@router.post("/references/{reference_id}/review")
def review(reference_id: str, payload: Review, request: Request, db=Depends(get_db)):
    row = db.execute(
        select(FactoryReference)
        .where(FactoryReference.id == reference_id)
        .with_for_update()
    ).scalar_one_or_none()
    if not row or row.company_id != s.factory(db).id:
        raise HTTPException(404, "Reference not found")
    auth(db, request, "references.review", row.unit_id)
    if (
        row.created_by == request.state.operator_id
        and db.get(User, request.state.operator_id).role != "owner"
    ):
        raise HTTPException(403, "Independent review required")
    if payload.digest != row.digest or s.digest_reference(db, row) != row.digest:
        raise HTTPException(409, "Reference digest mismatch")
    if row.state != "Pending" and not (
        row.state == "Approved" and payload.decision == "Revoked"
    ):
        raise HTTPException(409, "Review state conflict")
    row.state = payload.decision
    row.reviewed_by = request.state.operator_id
    row.reviewed_at = utcnow()
    s.audit(
        db,
        "reference_reviewed",
        request.state.operator_id,
        row.unit_id,
        {
            "reference_id": row.id,
            "decision": row.state,
            "digest": row.digest,
            "owner_self_review": row.created_by == request.state.operator_id,
        },
    )
    save(db)
    return data(row)


@router.post("/skills/grants", status_code=201)
def assign_skill(payload: SkillGrant, request: Request, db=Depends(get_db)):
    p = s.placement(db, payload.assignment_id)
    auth(db, request, "skills.write", p.unit_id)
    ref = db.get(FactoryReference, payload.reference_id)
    if (
        not ref
        or ref.company_id != p.company_id
        or ref.kind != "skill"
        or ref.state != "Approved"
        or ref.unit_id not in s.ancestors(db, p.unit_id) + [p.assignment_id]
        or ref.assignment_id not in {None, p.assignment_id}
        or s.digest_reference(db, ref) != ref.digest
    ):
        raise HTTPException(409, "Approved skill in scope required")
    version = db.get(SkillVersion, ref.skill_version_id)
    assignment = db.get(CompanyAssignment, p.assignment_id)
    if not set(version.associated_tools or []) <= set(assignment.allowed_tools):
        raise HTTPException(409, "Skill requirements exceed assignment tools")
    row = (
        db.query(FactorySkillGrant)
        .filter_by(reference_id=ref.id, assignment_id=p.assignment_id)
        .first()
    )
    if row and row.active:
        raise HTTPException(409, "Skill revision already assigned")
    if row:
        row.active = True
    else:
        row = FactorySkillGrant(
            company_id=p.company_id, reference_id=ref.id, assignment_id=p.assignment_id
        )
        db.add(row)
    s.audit(
        db,
        "skill_assigned",
        request.state.operator_id,
        p.unit_id,
        {"reference_id": ref.id, "assignment_id": p.assignment_id},
    )
    save(db)
    return data(row)


@router.get("/skills/grants")
def skill_grants(request: Request, db=Depends(get_db)):
    return [
        data(g)
        for g in db.query(FactorySkillGrant)
        .filter_by(company_id=s.factory(db).id)
        .all()
        if visible(db, request, "skills.read", s.placement(db, g.assignment_id).unit_id)
    ]


@router.post("/skills/grants/{grant_id}/revoke")
def revoke_skill_grant(grant_id: str, request: Request, db=Depends(get_db)):
    row = db.get(FactorySkillGrant, grant_id)
    if not row or row.company_id != s.factory(db).id:
        raise HTTPException(404, "Skill grant not found")
    p = s.placement(db, row.assignment_id)
    auth(db, request, "skills.write", p.unit_id)
    if row.active:
        row.active = False
        s.audit(
            db,
            "skill_grant_revoked",
            request.state.operator_id,
            p.unit_id,
            {"grant_id": row.id},
        )
        save(db)
    return data(row)


@router.get("/models/policies")
def model_get(request: Request, db=Depends(get_db)):
    auth(db, request, "resources.read")
    row = db.get(FactoryModelPolicy, s.factory(db).id)
    return data(row) if row else None


@router.put("/models/policies")
def model_set(payload: Model, request: Request, db=Depends(get_db)):
    auth(db, request, "resources.write")
    scope = s.factory(db)
    row = db.get(FactoryModelPolicy, scope.id)
    from infrastructure.database.models import ModelProvider, ModelConfiguration
    from core.config import get_settings
    from urllib.parse import urlparse

    settings = get_settings()
    url = settings.ollama_base_url.rstrip("/")
    if urlparse(url).hostname not in {"127.0.0.1", "localhost", "::1"}:
        raise HTTPException(409, "Factory requires local Ollama")
    config = (
        db.get(ModelConfiguration, payload.configuration_id)
        if payload.configuration_id
        else None
    )
    if payload.configuration_id and not config:
        raise HTTPException(409, "Unknown model configuration")
    if not config:
        provider = db.query(ModelProvider).filter_by(name="factory-ollama").first()
        if not provider:
            provider = ModelProvider(
                name="factory-ollama",
                provider_type="ollama",
                base_url=url,
                is_enabled=True,
                is_local=True,
            )
            db.add(provider)
            db.flush()
        if (
            not provider.is_enabled
            or not provider.is_local
            or provider.base_url.rstrip("/") != url
        ):
            raise HTTPException(409, "Local provider is unavailable")
        config = (
            db.query(ModelConfiguration)
            .filter_by(provider_id=provider.id, model_name=payload.model)
            .first()
        )
        if not config:
            config = ModelConfiguration(
                provider_id=provider.id, model_name=payload.model, is_available=True
            )
            db.add(config)
            db.flush()
    values = payload.model_dump()
    values["configuration_id"] = config.id
    if not row:
        row = FactoryModelPolicy(company_id=scope.id, **values)
        db.add(row)
    else:
        for k, v in values.items():
            setattr(row, k, v)
    s.audit(db, "model_policy_changed", request.state.operator_id, scope.id, values)
    save(db)
    return data(row)


@router.put("/resources/budgets")
def budget_set(payload: Budget, request: Request, db=Depends(get_db)):
    auth(db, request, "resources.write", payload.unit_id)
    from sqlalchemy import text

    db.execute(text("SELECT pg_advisory_xact_lock(1020241002)"))
    row = db.execute(
        select(FactoryBudget)
        .where(FactoryBudget.unit_id == payload.unit_id)
        .with_for_update()
    ).scalar_one_or_none()
    previous = (
        {
            "monthly_capacity": row.token_limit,
            "call_capacity": row.tool_limit,
            "concurrency": row.concurrency_limit,
        }
        if row
        else None
    )
    if not row:
        row = FactoryBudget(company_id=s.factory(db).id, **payload.model_dump())
        db.add(row)
    else:
        for k, v in payload.model_dump().items():
            setattr(row, k, v)
    s.audit(
        db,
        "budget_changed",
        request.state.operator_id,
        payload.unit_id,
        {
            "prior": previous,
            "new": {
                "monthly_capacity": payload.token_limit,
                "call_capacity": payload.tool_limit,
                "concurrency": payload.concurrency_limit,
            },
        },
    )
    save(db)
    return data(row)


@router.get("/resources/budgets")
def budgets(request: Request, db=Depends(get_db)):
    return scoped_rows(db, request, FactoryBudget, "resources.read")


@router.get("/resources/usage")
def usage(request: Request, db=Depends(get_db)):
    from core.factory.resources import active_executions

    result = []
    reservations = db.query(FactoryReservation).all()
    for x in db.query(FactoryPeriod).all():
        if not visible(db, request, "resources.read", x.unit_id):
            continue
        entries = [r for r in reservations if x.id in r.period_ids]
        known = [r.estimated_cost for r in entries if r.estimated_cost is not None]
        costs = {}
        for r in entries:
            if r.estimated_cost is not None and r.price_id:
                currency = db.get(FactoryPrice, r.price_id).currency
                costs[currency] = costs.get(currency, Decimal(0)) + r.estimated_cost
        unknown = any(r.kind == "model" and r.estimated_cost is None for r in entries)
        seconds = 0.0
        for task in db.query(Task).filter_by(company_id=s.factory(db).id).all():
            p = s.placement(db, task.assignment_id)
            if x.unit_id in s.ancestors(db, p.unit_id, allow_archived=True) + [
                task.assignment_id
            ]:
                seconds += task.elapsed_seconds
        values = data(x)
        values.pop("active")
        result.append(
            dict(
                values,
                outstanding_action_reservations=x.active,
                active_executions=active_executions(db, x.unit_id),
                execution_seconds_accounted_lifetime=seconds,
                actual_tokens=sum(
                    r.actual or 0 for r in entries if r.usage_source == "actual"
                ),
                estimated_tokens=sum(
                    r.actual or 0
                    for r in entries
                    if r.usage_source == "estimated" and r.state != "UNCERTAIN"
                ),
                uncertain_tokens=sum(
                    r.actual or 0 for r in entries if r.state == "UNCERTAIN"
                ),
                reserved_tokens=x.reserved,
                estimated_cost=(
                    None if unknown or not known or len(costs) != 1 else str(sum(known))
                ),
                cost_by_currency={k: str(v) for k, v in costs.items()},
                cost_status=(
                    "unknown"
                    if unknown or not known
                    else "mixed_currencies" if len(costs) > 1 else "estimated"
                ),
            )
        )
    return result


@router.get("/resources/ledger")
def ledger(request: Request, after: str = "", limit: int = 50, db=Depends(get_db)):
    rows = (
        db.query(FactoryLedger)
        .filter(FactoryLedger.id > after)
        .order_by(FactoryLedger.id)
        .all()
    )
    return [
        dict(
            data(x),
            unit_id=reservation_unit(db, db.get(FactoryReservation, x.reservation_id)),
        )
        for x in rows
        if reservation_visible(
            db, request, db.get(FactoryReservation, x.reservation_id)
        )
    ][: min(max(limit, 1), 100)]


@router.get("/resources/reservations")
def reservations(
    request: Request, after: str = "", limit: int = 50, db=Depends(get_db)
):
    return [
        dict(
            data(x),
            unit_id=reservation_unit(db, x),
            currency=db.get(FactoryPrice, x.price_id).currency if x.price_id else None,
            cost_status="unknown" if x.estimated_cost is None else "estimated",
        )
        for x in db.query(FactoryReservation)
        .filter(FactoryReservation.id > after)
        .order_by(FactoryReservation.id)
        .all()
        if reservation_visible(db, request, x)
    ][: min(max(limit, 1), 100)]


def reservation_unit(db, row):
    task = db.get(Task, row.task_id)
    return s.placement(db, task.assignment_id).unit_id


def reservation_visible(db, request, row):
    task = db.get(Task, row.task_id)
    return bool(
        task
        and task.company_id == s.factory(db).id
        and visible(
            db, request, "resources.read", s.placement(db, task.assignment_id).unit_id
        )
    )


@router.get("/resources/reconciliation")
def reconciliation(request: Request, db=Depends(get_db)):
    from infrastructure.database.models import ModelUsage

    result = []
    for row in (
        db.query(FactoryReservation)
        .filter(
            FactoryReservation.kind == "model", FactoryReservation.state != "RESERVED"
        )
        .all()
    ):
        if not reservation_visible(db, request, row):
            continue
        usages = db.query(ModelUsage).filter_by(execution_id=row.execution_id).all()
        recorded = sum(x.prompt_tokens + x.completion_tokens for x in usages)
        result.append(
            {
                "reservation_id": row.id,
                "ledger_tokens": row.actual,
                "execution_tokens": recorded,
                "difference": row.actual - recorded,
                "usage_source": row.usage_source,
                "cost_status": "unknown" if row.estimated_cost is None else "estimated",
            }
        )
    return result


@router.post("/resources/prices", status_code=201)
def price(payload: Price, request: Request, db=Depends(get_db)):
    try:
        s.owner(db, request.state.operator_id)
    except ScopeDenied as exc:
        raise HTTPException(403, "Owner required") from exc
    row = FactoryPrice(**payload.model_dump())
    db.add(row)
    s.audit(db, "price_recorded", request.state.operator_id, s.factory(db).id)
    save(db)
    return data(row)


@router.get("/resources/prices")
def prices(request: Request, db=Depends(get_db)):
    auth(db, request, "resources.read")
    return [
        data(p)
        for p in db.query(FactoryPrice)
        .order_by(FactoryPrice.valid_from.desc())
        .limit(100)
        .all()
    ]


@router.get("/operations/audit")
def audit_rows(request: Request, after: str = "", limit: int = 50, db=Depends(get_db)):
    rows = (
        db.query(AuditEvent)
        .filter(AuditEvent.company_id == s.factory(db).id, AuditEvent.id > after)
        .order_by(AuditEvent.id)
        .limit(min(max(limit, 1), 100))
        .all()
    )
    result = []
    for x in rows:
        unit_id = x.resource_id if x.resource_type == "factory_unit" else None
        if x.resource_type == "task":
            task = db.get(Task, x.resource_id)
            if task and task.company_id == s.factory(db).id:
                unit_id = s.placement(db, task.assignment_id).unit_id
        if unit_id and visible(db, request, "audit.read", unit_id):
            result.append(dict(data(x), unit_id=unit_id))
    return result


@router.get("/approvals")
def approval_rows(request: Request, db=Depends(get_db)):
    from infrastructure.database.models import ApprovalRequest

    pairs = (
        db.query(ApprovalRequest, Task)
        .join(Task, Task.id == ApprovalRequest.task_id)
        .filter(Task.company_id == s.factory(db).id,Task.academy_activity_id.is_(None))
        .all()
    )
    return [
        dict(
            data(a),
            objective=t.objective,
            unit_id=s.placement(db, t.assignment_id).unit_id,
        )
        for a, t in pairs
        if visible(db, request, "tasks.read", s.placement(db, t.assignment_id).unit_id)
    ]


@router.post("/approvals/{approval_id}/decide")
def approval_decide(
    approval_id: str, payload: dict, request: Request, db=Depends(get_db)
):
    from infrastructure.database.models import ApprovalRequest, Agent
    from core.permissions.engine import action_digest, TOOL_PERMISSIONS
    from core.companies.service import effective_agent
    from core.orchestration.lifecycle import lock_task, reconcile_parent
    from apps.api.routers.managed_companies_v2 import DecisionInput

    try:
        decision = DecisionInput.model_validate(payload)
    except Exception as exc:
        raise HTTPException(422, "Invalid approval decision") from exc
    a = db.get(ApprovalRequest, approval_id)
    t = db.get(Task, a.task_id) if a else None
    if not t or t.company_id != s.factory(db).id or t.academy_activity_id:
        raise HTTPException(404, "Approval not found")
    auth(db, request, "tasks.manage", s.placement(db, t.assignment_id).unit_id)
    t = lock_task(db, t.id)
    db.refresh(a, with_for_update=True)
    agent = db.get(Agent, t.agent_id)
    actual = TOOL_PERMISSIONS.get(a.tool_name)
    if (
        not actual
        or a.status != "Pending"
        or a.consumed_at
        or t.status != "WaitingApproval"
        or a.action_digest != decision.action_digest
        or a.action_digest != action_digest(t, agent, a.tool_name, actual)
    ):
        raise HTTPException(409, "Approval no longer matches action")
    if decision.decision == "Approved":
        effective, _ = effective_agent(db, t, agent)
        if (
            a.tool_name not in effective.allowed_tools
            or actual not in effective.permission_classes
        ):
            raise HTTPException(409, "Grant no longer active")
    a.status = decision.decision
    a.decided_by = request.state.operator_id
    a.decided_at = utcnow()
    t.status = "Queued" if a.status == "Approved" else "Failed"
    if t.status == "Failed":
        t.failure_category = "permission_denied"
        t.completed_at = utcnow()
    s.audit(
        db,
        "approval_decided",
        request.state.operator_id,
        s.placement(db, t.assignment_id).unit_id,
        {"approval_id": a.id, "decision": a.status},
    )
    save(db)
    reconcile_parent(db, t.parent_task_id)
    return {"status": a.status}


@router.get("/tasks")
def tasks(request: Request, db=Depends(get_db)):
    rows = (
        db.query(Task)
        .filter_by(company_id=s.factory(db).id)
        .filter(Task.foundry_revision_id.is_(None),Task.academy_activity_id.is_(None))
        .order_by(Task.created_at.desc())
        .limit(100)
        .all()
    )
    return [
        serialize_task(t)
        for t in rows
        if visible(db, request, "tasks.read", s.placement(db, t.assignment_id).unit_id)
    ]


@router.post("/tasks", status_code=201)
def new_task(payload: TaskInput, request: Request, db=Depends(get_db)):
    p = s.placement(db, payload.assignment_id)
    auth(db, request, "tasks.execute", p.unit_id)
    if {
        "company_id",
        "assignment_id",
        "agent_id",
        "workspace_id",
    } & payload.input_payload.keys():
        raise HTTPException(422, "Reserved context keys")
    a = db.get(CompanyAssignment, p.assignment_id)
    if payload.requested_tool and payload.requested_tool not in a.allowed_tools:
        raise HTTPException(403, "Tool not assigned")
    try:
        # The new task receives its requester before execution checkpoints can see it.
        t = enqueue_task(
            db,
            company_id=p.company_id,
            agent_id=a.agent_id,
            commit=False,
            **payload.model_dump(),
        )
        db.add(FactoryTaskAuthority(task_id=t.id, user_id=request.state.operator_id))
        s.audit(
            db, "task_queued", request.state.operator_id, p.unit_id, {"task_id": t.id}
        )
        save(db)
        return serialize_task(t)
    except ValueError as exc:
        raise HTTPException(409, "Task context not executable") from exc


@router.post("/tasks/{task_id}/{action}")
def task_action(task_id: str, action: str, request: Request, db=Depends(get_db)):
    t = db.get(Task, task_id)
    if not t or t.company_id != s.factory(db).id or t.academy_activity_id:
        raise HTTPException(404, "Task not found")
    auth(db, request, "tasks.manage", s.placement(db, t.assignment_id).unit_id)
    if action not in {"cancel", "retry"}:
        raise HTTPException(404, "Action not found")
    try:
        return serialize_task(
            cancel_task(db, task=t) if action == "cancel" else retry_task(db, task=t)
        )
    except ValueError as exc:
        raise HTTPException(409, "Task action not eligible") from exc
