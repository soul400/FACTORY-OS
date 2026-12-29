"""Scoped Academy; no public answer bank or arbitrary score/certificate input."""

from fastapi import APIRouter, Request, Depends, Query
from sqlalchemy import select
from core.academy import service as s
from core.academy.models import *
from core.academy.schemas import *
from core.workforce.models import EmployeeRevision
from core.factory import service as factory
from infrastructure.database.models import Task, ApprovalRequest, Agent, utcnow
from infrastructure.database.session import get_db

router = APIRouter(prefix="/api/v2/factory/academy", tags=["digital-workforce-academy"])


def actor(request):
    return request.state.operator_id


def data(value):
    result = {c.name: getattr(value, c.name) for c in value.__table__.columns}
    if isinstance(value, AcademyCertificate):
        result["governance_mode"] = "SoloOwnerGovernance" if value.owner_mandate else "EnterpriseGovernance"
    return result


def allowed(db, user, cap, unit):
    try:
        s.authorize(db, user, cap, unit)
        return True
    except s.wf.ScopeDenied:
        return False


def private(db, user, unit):
    return any(
        allowed(db, user, cap, unit)
        for cap in [
            "academy.design",
            "academy.review",
            "academy.assess",
            "academy.evaluate",
        ]
    )


def listing(db, user, cls, unit, after, limit):
    s.authorize(db, user, "academy.read", unit)
    units = [
        u.id
        for u in db.query(s.FactoryUnit).filter_by(company_id=factory.factory(db).id)
        if unit in factory.ancestors(db, u.id, allow_archived=True)
        and allowed(db, user, "academy.read", u.id)
    ]
    values = (
        db.query(cls)
        .filter(cls.unit_id.in_(units), cls.id > after)
        .order_by(cls.id)
        .limit(limit + 1)
        .all()
    )
    return values[:limit], values[limit - 1].id if len(values) > limit else None


def definition_view(db, user, value):
    result = data(value)
    full = private(db, user, value.unit_id) or (
        value.kind != "Assessment" and allowed(db, user, "academy.train", value.unit_id)
    )
    if not full:
        result["snapshot"] = {
            k: v
            for k, v in value.snapshot.items()
            if k in ["name_ar", "name_en", "pins", "competencies"]
        }
        result["content_redacted"] = True
    return result


@router.get("/context")
def context(request: Request, unit_id: str, db=Depends(get_db)):
    unit = s.authorize(db, actor(request), "academy.read", unit_id)
    return dict(
        unit_id=unit.id,
        actor_id=actor(request),
        capabilities=[
            c
            for c in factory.CAPABILITIES
            if c.startswith("academy.") and allowed(db, actor(request), c, unit.id)
        ],
        evaluation_sources={
            "Automated": "Evidence-bound deterministic checks",
            "Human": "Authorized independent application account",
            "Self": "Advisory only",
            "IndependentModel": "Not enabled: existing local model policy pins one model; no ungoverned judge fallback",
        },
        employment_readiness="NotAuthorized",
    )


@router.get("/definitions")
def definitions(
    request: Request,
    unit_id: str,
    after: str = "",
    limit: int = Query(50, ge=1, le=100),
    db=Depends(get_db),
):
    values, next_id = listing(
        db, actor(request), AcademyRevision, unit_id, after, limit
    )
    return dict(
        items=[definition_view(db, actor(request), v) for v in values], next=next_id
    )


@router.get("/definition-choices")
def definition_choices(request: Request, unit_id: str, db=Depends(get_db)):
    s.authorize(db, actor(request), "academy.read", unit_id)
    ancestors = factory.ancestors(db, unit_id)
    return [
        definition_view(db, actor(request), v)
        for v in db.query(AcademyRevision)
        .filter(
            AcademyRevision.unit_id.in_(ancestors), AcademyRevision.state == "Approved"
        )
        .order_by(AcademyRevision.created_at.desc())
        if allowed(db, actor(request), "academy.read", v.unit_id)
    ]


@router.post("/definitions", status_code=201)
def create_definition(payload: Definition, request: Request, db=Depends(get_db)):
    value = s.create_definition(db, actor(request), payload)
    db.commit()
    return definition_view(db, actor(request), value)


@router.post("/definitions/{identity}/review")
def review(
    identity: str, payload: DefinitionReview, request: Request, db=Depends(get_db)
):
    value = s.get(db, actor(request), AcademyRevision, identity, lock=True)
    db.info["owner_mandate"] = request.headers.get("X-Owner-Mandate")
    s.review(db, actor(request), value, payload)
    db.commit()
    return definition_view(db, actor(request), value)


@router.get("/enrollments")
def enrollments(
    request: Request,
    unit_id: str,
    after: str = "",
    limit: int = Query(50, ge=1, le=100),
    db=Depends(get_db),
):
    values, next_id = listing(
        db, actor(request), AcademyEnrollment, unit_id, after, limit
    )
    return dict(items=[data(v) | s.summary(db, v) for v in values], next=next_id)


@router.post("/enrollments", status_code=201)
def enroll(payload: Enroll, request: Request, db=Depends(get_db)):
    value = s.enroll(db, actor(request), payload)
    db.commit()
    return data(value) | s.summary(db, value)


@router.get("/enrollments/{identity}/progress")
def progress(identity: str, request: Request, db=Depends(get_db)):
    value = s.get(db, actor(request), AcademyEnrollment, identity)
    return s.summary(db, value)


@router.post("/enrollments/{identity}/activities", status_code=201)
def start(identity: str, payload: Start, request: Request, db=Depends(get_db)):
    value = s.get(db, actor(request), AcademyEnrollment, identity, lock=True)
    db.info["owner_mandate"] = request.headers.get("X-Owner-Mandate")
    activity = s.start(db, actor(request), value, payload)
    db.commit()
    return data(activity)


@router.get("/activities")
def activities(
    request: Request,
    unit_id: str,
    after: str = "",
    limit: int = Query(50, ge=1, le=100),
    db=Depends(get_db),
):
    values, next_id = listing(
        db, actor(request), AcademyActivity, unit_id, after, limit
    )
    items = []
    for v in values:
        t = db.get(Task, v.task_id)
        e = db.query(AcademyEvidence).filter_by(activity_id=v.id).first()
        item = data(v) | dict(
            task_status=t.status,
            lease_generation=t.lease_generation,
            evidence_id=e.id if e else None,
        )
        if v.phase == "Final" and not private(db, actor(request), v.unit_id):
            item.pop("task_id")
            item["result_redacted"] = True
        items.append(item)
    return dict(items=items, next=next_id)


@router.get("/evidence/{identity}")
def evidence(identity: str, request: Request, db=Depends(get_db)):
    value = s.get(db, actor(request), AcademyEvidence, identity)
    activity = db.get(AcademyActivity, value.activity_id)
    s.require(
        activity.phase != "Final" or private(db, actor(request), value.unit_id),
        "Final assessment evidence is private",
    )
    # Raw output may quote pinned private knowledge: require all relevant read rights.
    n = db.get(AcademyEnrollment, activity.enrollment_id)
    for ref_id in s.exercise(db, n, activity.phase, activity.case_id)["reference_ids"]:
        ref = db.get(s.wf.FactoryReference, ref_id)
        s.authorize(
            db,
            actor(request),
            "skills.read" if ref.kind == "skill" else "knowledge.read",
            ref.unit_id,
        )
    return data(value) | dict(
        ratings=[
            data(r) for r in db.query(AcademyRating).filter_by(evidence_id=value.id)
        ]
    )


@router.post("/evidence/{identity}/ratings", status_code=201)
def rating(identity: str, payload: Rating, request: Request, db=Depends(get_db)):
    value = s.get(db, actor(request), AcademyEvidence, identity)
    db.info["owner_mandate"] = request.headers.get("X-Owner-Mandate")
    rating = s.rate(db, actor(request), value, payload)
    db.commit()
    return data(rating)


@router.post("/activities/{identity}/cancel")
def cancel(identity: str, payload: Reason, request: Request, db=Depends(get_db)):
    from core.orchestration.service import cancel_task

    value = s.get(db, actor(request), AcademyActivity, identity)
    s.authorize(
        db,
        actor(request),
        "academy.assess" if value.phase == "Final" else "academy.train",
        value.unit_id,
    )
    task = cancel_task(db, task=db.get(Task, value.task_id), actor_id=actor(request))
    db.commit()
    return {"status": task.status}


@router.get("/certificates")
def certificates(
    request: Request,
    unit_id: str,
    after: str = "",
    limit: int = Query(50, ge=1, le=100),
    db=Depends(get_db),
):
    values, next_id = listing(
        db, actor(request), AcademyCertificate, unit_id, after, limit
    )
    return dict(
        items=[
            data(v)
            | dict(
                issued_status="Qualified",
                current_status=s.certificate_state(db, v),
                employment_readiness="NotAuthorized",
                events=[
                    data(e)
                    for e in db.query(AcademyCertificateEvent).filter_by(
                        certificate_id=v.id
                    )
                ],
            )
            for v in values
        ],
        next=next_id,
    )


@router.post("/enrollments/{identity}/certify", status_code=201)
def certify(identity: str, payload: Certify, request: Request, db=Depends(get_db)):
    enrollment = s.get(db, actor(request), AcademyEnrollment, identity, lock=True)
    db.info["owner_mandate"] = request.headers.get("X-Owner-Mandate")
    certificate = s.certify(db, actor(request), enrollment, payload)
    db.commit()
    return data(certificate) | dict(
        current_status=s.certificate_state(db, certificate),
        employment_readiness="NotAuthorized",
    )


@router.post("/certificates/{identity}/decisions", status_code=201)
def certificate_decision(
    identity: str, payload: CertificateAction, request: Request, db=Depends(get_db)
):
    certificate = s.get(
        db, actor(request), AcademyCertificate, identity, "academy.certify", lock=True
    )
    prior = (
        db.query(AcademyCertificateEvent).filter_by(certificate_id=certificate.id).all()
    )
    revoked = next((e for e in prior if e.action == "Revoked"), None)
    s.require(not revoked or payload.action == "Revoked", "Revocation is final")
    previous = next((e for e in prior if e.action == payload.action), None)
    if previous:
        return data(previous)
    value = AcademyCertificateEvent(
        company_id=certificate.company_id,
        unit_id=certificate.unit_id,
        created_by=actor(request),
        certificate_id=certificate.id,
        action=payload.action,
        reason=payload.reason,
    )
    db.add(value)
    db.flush()
    s.audit(db, actor(request), value, "certificate_" + value.action)
    db.commit()
    return data(value)


@router.get("/employee-revisions/{identity}/passport")
def passport(identity: str, request: Request, db=Depends(get_db)):
    revision = s.wf.row(db, EmployeeRevision, identity, actor(request))
    return {
        "b3": s.wf.passport(db, actor(request), revision),
        "academy": s.passport(db, actor(request), revision),
    }


@router.get("/approvals")
def approvals(request: Request, unit_id: str, db=Depends(get_db)):
    s.authorize(db, actor(request), "academy.read", unit_id)
    pairs = (
        db.query(ApprovalRequest, Task, AcademyActivity)
        .join(Task, Task.id == ApprovalRequest.task_id)
        .join(AcademyActivity, AcademyActivity.id == Task.academy_activity_id)
        .filter(AcademyActivity.unit_id == unit_id)
        .all()
    )
    return [
        data(a) | dict(phase=x.phase)
        for a, t, x in pairs
        if allowed(
            db,
            actor(request),
            "academy.assess" if x.phase == "Final" else "academy.train",
            x.unit_id,
        )
    ]


class ApprovalDecision(Reason):
    action_digest: str
    decision: Literal["Approved", "Rejected"]


@router.post("/approvals/{identity}/decide")
def approval_decision(
    identity: str, payload: ApprovalDecision, request: Request, db=Depends(get_db)
):
    from core.orchestration.lifecycle import lock_task
    from core.permissions.engine import action_digest, TOOL_PERMISSIONS

    a = db.get(ApprovalRequest, identity)
    t = db.get(Task, a.task_id) if a else None
    s.require(t and t.academy_activity_id, "Academy approval unavailable")
    x = s.get(
        db,
        actor(request),
        AcademyActivity,
        t.academy_activity_id,
        (
            "academy.assess"
            if db.get(AcademyActivity, t.academy_activity_id).phase == "Final"
            else "academy.train"
        ),
    )
    s.require(
        actor(request) != x.created_by,
        "Separate application account must decide tool approval",
    )
    t = lock_task(db, t.id)
    db.refresh(a, with_for_update=True)
    agent = s.runtime_agent(db, t, db.get(Agent, t.agent_id))
    actual = TOOL_PERMISSIONS.get(a.tool_name)
    s.require(
        actual
        and a.status == "Pending"
        and not a.consumed_at
        and t.status == "WaitingApproval"
        and a.action_digest
        == payload.action_digest
        == action_digest(t, agent, a.tool_name, actual),
        "Approval action changed",
    )
    a.status = payload.decision
    a.decided_by = actor(request)
    a.decided_at = utcnow()
    t.status = "Queued" if a.status == "Approved" else "Failed"
    if t.status == "Failed":
        t.failure_category = "permission_denied"
        t.completed_at = utcnow()
        s.finalize(db, t)
    s.audit(db, actor(request), x, "tool_approval_decided", {"decision": a.status})
    db.commit()
    return {"status": a.status}
