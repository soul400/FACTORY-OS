"""Administrative catalog. No execution, agreement, export or employment endpoints."""

from fastapi import APIRouter, Depends, Request, HTTPException, Query
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from core.governance.schemas import Payload, Transition
from core.governance.models import Definition, Decision
from core.governance import service as g
from core.factory import service as f
from core.factory.models import FactoryGrant, FactoryUnit
from infrastructure.database.models import new_id, utcnow, User
from infrastructure.database.session import get_db

router = APIRouter(prefix="/api/v2/factory/governance", tags=["governance"])


def can(db, user, unit, cap):
    try:
        f.authorize(db, user, cap, unit)
        return True
    except f.ScopeDenied:
        return False


def access(db, user, unit, write=None, gate="registry.read"):
    u = f.authorize(db, user, gate, unit)
    if write:
        # Serialize registry writes per unit, then recheck authority after lock acquisition.
        db.execute(select(FactoryUnit).filter_by(id=unit).with_for_update())
        db.expire_all()
        db.execute(select(User).filter_by(id=user).with_for_update(read=True))
        path = f.ancestors(db, unit)
        db.execute(
            select(FactoryGrant)
            .where(
                FactoryGrant.user_id == user,
                FactoryGrant.unit_id.in_(path),
                FactoryGrant.revoked_at.is_(None),
            )
            .order_by(FactoryGrant.id)
            .with_for_update(read=True)
        )
        f.authorize(db, user, gate, unit)
        f.authorize(db, user, write, unit)
    return u


def boundary(b):
    if b["kind"] == "Classification":
        return "knowledge.read"
    if b["kind"] == "Mapping":
        return {
            "Job": "foundry.read",
            "Blueprint": "foundry.read",
            "Academy": "academy.read",
            "Team": "coord.read",
        }[b["origin"]]
    return "registry.read"


def conflict(check):
    if check:
        raise HTTPException(409, "Stale or conflicting revision")


def save(db, user, r, state):
    f.audit(
        db,
        "registry." + state,
        user,
        r.unit_id,
        {"revision": r.id, "kind": r.kind, "digest": r.digest},
    )
    try:
        if not db.info.get("workforce_atomic"):
            db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Governance conflict")


def choices(catalog, r, user, author, reviewer):
    state = catalog.state(r)
    if state == "Draft" and author and r.created_by == user:
        return ["PendingReview"]
    if not reviewer:
        return []
    if state == "PendingReview" and user != r.created_by:
        return ["Approved", "Rejected"]
    return {
        "Approved": ["Deprecated", "Revoked"],
        "Deprecated": ["Revoked", "Archived"],
        "Revoked": ["Archived"],
        "Rejected": ["Archived"],
    }.get(state, [])


@router.post("/{unit}/revisions", status_code=201)
def create(unit: str, p: Payload, request: Request, db=Depends(get_db)):
    user = request.state.operator_id
    u = access(db, user, unit, "registry.author")
    b = p.model_dump(mode="json", exclude={"request_id", "previous"})
    f.authorize(db, user, boundary(b), unit)
    key = str(p.request_id)
    previous = str(p.previous) if p.previous else None
    catalog = g.Catalog(db, unit)
    old = db.query(Definition).filter_by(created_by=user, request_id=key).first()
    if old:
        conflict(
            old.unit_id != unit
            or old.previous != previous
            or {
                k: v
                for k, v in old.body.items()
                if k not in ("reference_digest", "legacy_level")
            }
            != b
        )
        return dict(id=old.id, digest=old.digest)
    g.validate(db, user, unit, b, catalog)
    scope_key = g.key_of(b)
    rows = catalog.keys.get((p.kind, scope_key), [])
    last = max(rows, key=lambda x: x.version, default=None)
    conflict(
        (last.id if last else None) != previous
        or last
        and catalog.state(last) == "PendingReview"
    )
    effective = p.effective or utcnow()
    g.require(not p.expires or p.expires > effective, "Invalid validity period")
    identity = new_id()
    r = Definition(
        id=identity,
        company_id=u.company_id,
        unit_id=unit,
        created_by=user,
        request_id=key,
        kind=p.kind,
        series=last.series if last else identity,
        version=last.version + 1 if last else 1,
        previous=previous,
        scope_key=scope_key,
        framework_id=b.get("framework_id"),
        source_id=b.get("source_id"),
        target_id=b.get("target_id"),
        body=b,
        digest=g.digest(db, b),
        effective=effective,
        expires=p.expires,
    )
    result = dict(id=r.id, digest=r.digest)
    db.add(r)
    save(db, user, r, "Draft")
    return result


@router.post("/{unit}/revisions/{identity}/decisions")
def decide(
    unit: str, identity: str, p: Transition, request: Request, db=Depends(get_db)
):
    user = request.state.operator_id
    submit = p.state == "PendingReview"
    u = access(db, user, unit, "registry.author" if submit else "registry.review")
    catalog = g.Catalog(db, unit)
    r = catalog.rows.get(identity)
    if not r:
        raise f.ScopeDenied("Unavailable")
    f.authorize(db, user, boundary(r.body), unit)
    conflict(p.digest != r.digest)
    key = str(p.request_id)
    old = db.query(Decision).filter_by(created_by=user, request_id=key).first()
    if old:
        conflict(
            old.revision_id != identity
            or old.state != p.state
            or old.reason != p.reason
        )
        return dict(id=old.id, state=old.state)
    if p.state not in choices(catalog, r, user, submit, not submit):
        if not (r.created_by == user and catalog.state(r) == "PendingReview"
                and p.state in ("Approved","Rejected") and request.headers.get("X-Owner-Mandate")):
            raise f.ScopeDenied("Independent decision required")
        from core.workforce.mandates import authorize
        authorize(db,user,unit,"registry",identity,p.reason,request.headers["X-Owner-Mandate"])
    if submit or p.state == "Approved":
        conflict(any(x.previous == identity for x in catalog.rows.values()))
        g.validate(db, user, unit, r.body, catalog)
        g.require(not r.expires or r.expires > utcnow(), "Expired")
    event = Decision(
        id=new_id(),
        company_id=u.company_id,
        unit_id=unit,
        created_by=user,
        request_id=key,
        revision_id=r.id,
        seq=len(catalog.events.get(identity, [])) + 1,
        reason=p.reason,
        state=p.state,
    )
    result = dict(id=event.id, state=p.state)
    db.add(event)
    save(db, user, r, p.state)
    return result


@router.get("/{unit}/mapping")
def mapping(
    unit: str,
    origin: str,
    identity: str,
    request: Request,
    step: int = 0,
    db=Depends(get_db),
):
    user = request.state.operator_id
    access(db, user, unit)
    g.require(origin in ("Team", "Academy", "Job", "Blueprint"))
    values = g.origin_values(db, user, unit, origin, identity, step)
    catalog = g.Catalog(db, unit)
    return [
        dict(code=v, status=catalog.mapping(origin, identity, step, v)[0])
        for v in values
    ]


@router.get("/{unit}/compare")
def compare(
    unit: str,
    source: str,
    value: str,
    target: str,
    needed: str,
    request: Request,
    db=Depends(get_db),
):
    access(db, request.state.operator_id, unit)
    return dict(
        result=g.Catalog(db, unit).compare(source, value, target, needed),
        employment="NotAuthorized",
        execution="NotAuthorized",
    )


@router.get("/{unit}")
def overview(
    unit: str,
    request: Request,
    after: str = "",
    limit: int = Query(40, ge=1, le=100),
    db=Depends(get_db),
):
    user = request.state.operator_id
    u = access(db, user, unit)
    catalog = g.Catalog(db, unit)
    caps = {
        cap: can(db, user, unit, cap)
        for cap in [
            "registry.read",
            "registry.author",
            "registry.review",
            "audit.read",
            "knowledge.read",
            "foundry.read",
            "academy.read",
            "coord.read",
            "resources.read",
        ]
    }
    records = []
    for r in sorted(catalog.rows.values(), key=lambda x: x.id):
        if r.id <= after or not caps[boundary(r.body)]:
            continue
        trail = catalog.events.get(r.id, [])
        current = catalog.active(r.id, r.kind) is not None
        if r.kind == "Classification":
            try:
                g.reference(db, user, unit, r.body["reference_id"])
            except (HTTPException, f.ScopeDenied):
                current = False
        if r.target_id:
            current = current and bool(catalog.active(r.target_id, "Competency"))
        if r.source_id:
            current = current and bool(catalog.active(r.source_id, "Competency"))
        actions = choices(
            catalog, r, user, caps["registry.author"], caps["registry.review"]
        )
        latest = not any(x.previous == r.id for x in catalog.rows.values())
        if not latest:
            actions = [a for a in actions if a not in ("PendingReview", "Approved")]
        records.append(
            dict(
                id=r.id,
                series=r.series,
                version=r.version,
                digest=r.digest,
                body=r.body,
                state=catalog.state(r),
                active=current,
                expired=bool(r.expires and r.expires <= utcnow()),
                effective=r.effective,
                expires=r.expires,
                actions=actions,
                can_edit=latest
                and caps["registry.author"]
                and catalog.state(r) != "PendingReview",
                portable=False,
                portability=(
                    g.portability(
                        [dict(r.body, approved=current, expires=r.expires)], utcnow()
                    )
                    if r.kind == "Classification"
                    else None
                ),
                owner=r.created_by if caps["audit.read"] else None,
                history=(
                    [
                        dict(
                            state=e.state,
                            actor=e.created_by,
                            at=e.created_at,
                            reason=e.reason,
                        )
                        for e in trail
                    ]
                    if caps["audit.read"]
                    else None
                ),
            )
        )
        if len(records) > limit:
            break
    diagnostics = None
    if caps["resources.read"]:
        from core.factory.models import FactoryPeriod
        from sqlalchemy import func

        n, reserved = db.execute(
            select(func.count(), func.sum(FactoryPeriod.reserved)).where(
                FactoryPeriod.unit_id == unit
            )
        ).one()
        diagnostics = dict(periods=n, reserved=reserved)
    return dict(
        diagnostics=diagnostics,
        items=records[:limit],
        after=records[limit - 1]["id"] if len(records) > limit else None,
        capabilities=[k for k, v in caps.items() if v],
        employment="NotAuthorized",
        execution="NotAuthorized",
        model_judge=False,
        resource_usage=None,
    )


@router.get("/{unit}/lifecycle/{identity}")
def lifecycle(unit: str, identity: str, request: Request, db=Depends(get_db)):
    from core.workforce.models import EmployeeRevision, ManufacturedEmployee
    from core.academy import service as academy
    from core.coordination import Revision, Event
    from infrastructure.database.models import Agent

    user = request.state.operator_id
    access(db, user, unit)
    r = g.scoped(db, user, unit, EmployeeRevision, identity, "foundry.read")
    f.authorize(db, user, "academy.read", unit)
    f.authorize(db, user, "coord.read", unit)
    emp = db.get(ManufacturedEmployee, r.employee_id)
    passport = academy.passport(db, user, r)
    nominations = []
    for item in db.scalars(select(Revision).filter_by(unit_id=unit, kind="Team")):
        if any(s.get("candidate") == r.id for s in item.body["steps"]):
            nominations.append(item.id)
    return dict(
        agent_identity=emp.agent_id,
        agent_state=db.get(Agent, emp.agent_id).lifecycle_status,
        configuration_revision=r.id,
        configuration_version=r.agent_version_id,
        technical_validation=r.state,
        professional_qualification=[
            q["status"] for q in passport["professional_qualifications"]
        ],
        administrative_nomination_history=nominations,
        employment_eligibility="NotAuthorized",
        employment_agreement=None,
        company_assignment=None,
        execution_authorization="NotAuthorized",
        operational_execution=None,
        operational_performance=None,
    )
