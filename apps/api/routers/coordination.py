"""Internal administrative records. No executable task contract."""

from datetime import date
from typing import Literal, Annotated
from uuid import UUID
from fastapi import Query, APIRouter, Request, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from core.factory import service as f
from core.academy import service as academy
from core.workforce.models import EmployeeRevision, ManufacturedEmployee
from core.coordination import Revision, Event
from infrastructure.database.models import new_id, utcnow
from infrastructure.database.session import get_db

router = APIRouter(prefix="/api/v2/factory/coordination")
Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)
]
Note = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)
]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Step(Strict):
    title: Name
    role: Name
    responsibility: Note
    competencies: list[Name] = Field(min_length=1, max_length=20)
    candidate: UUID | None = None
    deliverable: Name
    validation: Note
    gate: Literal["Review", "Approval"] = "Review"
    due: date | None = None
    after: int = Field(ge=0, strict=True)


class Draft(Strict):
    kind: Literal["Plan", "Team", "Workflow"]
    title: Name
    objective: Note
    reason: Note
    estimate_tokens: int | None = Field(None, ge=0, le=10**12, strict=True)
    steps: list[Step] = Field(min_length=1, max_length=50)
    previous: UUID | None = None
    request_id: UUID

    @model_validator(mode="after")
    def validate_steps(self):
        for i, s in enumerate(self.steps):
            if (
                s.after > i
                or (s.candidate and self.kind != "Team")
                or len(set(s.competencies)) != len(s.competencies)
            ):
                raise ValueError(
                    "Invalid step dependencies, nomination or competencies"
                )
        return self


class Decision(Strict):
    seq: int = Field(ge=1, strict=True)
    action: Name
    note: Note
    step: int = Field(ge=1, strict=True)
    request_id: UUID


def allowed(db, user, cap, unit):
    try:
        f.authorize(db, user, cap, unit)
        return True
    except f.ScopeDenied:
        return False


def scope(db, user, unit):
    u = f.authorize(db, user, "coord.read", unit)
    if u.kind not in ("department", "team"):
        raise f.ScopeDenied("Select a department or team")
    return u


def conflict(condition):
    if condition:
        raise HTTPException(409, "Refresh the record and check its state")


def commit(db, user, r, action):
    f.audit(
        db,
        "coordination." + action,
        user,
        r.unit_id,
        dict(revision=r.id, version=r.version),
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Administrative record conflict")


def history(db, r):
    return db.scalars(
        select(Event).filter_by(revision_id=r.id).order_by(Event.seq)
    ).all()


def status(events):
    return next(
        (
            e.action
            for e in reversed(events)
            if e.action in ["Submit", "Review", "Approve", "Reject", "Cancel"]
        ),
        "Draft",
    )


def subject(db, user, unit, key):
    for cap in ["foundry.read", "academy.read"]:
        f.authorize(db, user, cap, unit)
    rev = db.get(EmployeeRevision, key)
    if not rev or rev.unit_id != unit:
        raise f.ScopeDenied("Invalid nomination")
    emp = db.get(ManufacturedEmployee, rev.employee_id)
    if (
        emp.archived
        or emp.suspended
        or academy.wf.latest_revision(db, emp).id != key
        or rev.state != "TechnicallyValidated"
    ):
        return None
    return academy.passport(db, user, rev)["professional_qualifications"]


def check_candidates(db, user, r):
    for s in r.body["steps"]:
        if s["candidate"]:
            conflict(subject(db, user, r.unit_id, s["candidate"]) is None)


@router.post("/{unit}/drafts", status_code=201)
def draft(unit: str, p: Draft, request: Request, db=Depends(get_db)):
    user = request.state.operator_id
    u = scope(db, user, unit)
    f.authorize(db, user, "coord." + p.kind.lower(), unit)
    key = str(p.request_id)
    body = p.model_dump(mode="json", exclude={"request_id", "previous"})
    previous = str(p.previous) if p.previous else None
    current = db.get(Revision, key)
    if current:
        conflict(
            current.created_by != user
            or current.unit_id != unit
            or current.body != body
            or current.previous != previous
        )
        return dict(id=key)
    series = key
    version = 1
    if previous:
        parent = db.scalar(
            select(Revision)
            .filter_by(id=previous, unit_id=unit, kind=p.kind)
            .with_for_update()
        )
        if not parent:
            raise f.ScopeDenied("Invalid predecessor")
        conflict(
            status(history(db, parent)) in ("Submit", "Review")
            or db.query(Revision).filter_by(previous=previous).first()
        )
        series = parent.series
        version = parent.version + 1
    r = Revision(
        id=key,
        unit_id=unit,
        company_id=u.company_id,
        created_by=user,
        version=version,
        series=series,
        previous=previous,
        kind=p.kind,
        body=body,
    )
    check_candidates(db, user, r)
    db.add(r)
    commit(db, user, r, "Draft")
    return dict(id=key)


def choices(db, user, r, events, i, readable=None):
    def has(cap):
        return (
            readable("coord." + cap)
            if readable
            else allowed(db, user, "coord." + cap, r.unit_id)
        )

    state = status(events)
    if (
        r.kind == "Team"
        and state in ("Draft", "Submit", "Review")
        and any(x["candidate"] for x in r.body["steps"])
        and not all(
            allowed(db, user, c, r.unit_id) for c in ("foundry.read", "academy.read")
        )
    ):
        return []
    if state == "Draft":
        return ["Submit"] if user == r.created_by and has(r.kind.lower()) else []
    if state == "Submit":
        return (
            ["Review", "Reject"]
            if user != r.created_by
            and has("design_review" if r.kind == "Workflow" else "review")
            else []
        )
    if state == "Review":
        return (
            ["Approve", "Reject"]
            if user != r.created_by
            and all(e.created_by != user for e in events if e.action == "Review")
            and has("approve")
            else []
        )
    if state != "Approve":
        return []
    local = [e for e in events if e.step == i]
    step = r.body["steps"][i - 1]
    done = {e.step for e in events if e.action == "Complete"}
    opts = []
    if has("coordinate"):
        opts = ["Decision", "Change", "Cancel"]
        if i not in done:
            opts += ["Progress", "Handoff", "Escalate"]
            for start, end in [("Block", "Resolve"), ("Risk", "CloseRisk")]:
                opts.append(end if opened(local, start, end) else start)
            if not any(e.action == "RequestReview" for e in local):
                opts.append("RequestReview")
            if (
                not opened(local, "Block", "Resolve")
                and not opened(local, "Risk", "CloseRisk")
                and step["after"] in done | {0}
                and any(e.action == "Accept" for e in local)
            ):
                opts.append("Complete")
    if (
        has("approve" if step["gate"] == "Approval" else "review")
        and user != r.created_by
        and any(e.action == "RequestReview" and e.created_by != user for e in local)
        and not any(e.action == "Accept" for e in local)
    ):
        opts.append("Accept")
    return opts


def opened(events, start, end):
    return next(
        (e.action == start for e in reversed(events) if e.action in (start, end)), False
    )


@router.post("/{unit}/{identity}/events")
def decide(unit: str, identity: str, p: Decision, request: Request, db=Depends(get_db)):
    user = request.state.operator_id
    scope(db, user, unit)
    r = db.scalar(
        select(Revision).filter_by(id=identity, unit_id=unit).with_for_update()
    )
    if not r:
        raise f.ScopeDenied("Unavailable")
    # Re-check the active ancestry after waiting for the revision lock.
    f.ancestors(db, unit)
    events = history(db, r)
    for e in events:
        if e.created_by == user and e.request_id == str(p.request_id):
            conflict(
                (e.action, e.step, e.note, e.seq) != (p.action, p.step, p.note, p.seq)
            )
            return dict(id=e.id)
    conflict(
        p.seq != len(events) + 1
        or p.step > len(r.body["steps"])
        or db.query(Revision).filter_by(previous=r.id).first()
    )
    if p.action not in choices(db, user, r, events, p.step):
        raise f.ScopeDenied("Decision denied")
    if p.action in ("Submit", "Review", "Approve"):
        check_candidates(db, user, r)
    key = new_id()
    db.add(
        Event(
            id=key,
            created_by=user,
            company_id=r.company_id,
            unit_id=unit,
            revision_id=r.id,
            **p.model_dump(mode="json"),
        )
    )
    commit(db, user, r, p.action)
    return dict(id=key)


@router.get("/{unit}")
def board(
    unit: str,
    request: Request,
    db=Depends(get_db),
    after: str = "",
    limit: int = Query(50, ge=1, le=100),
):
    user = request.state.operator_id
    u = scope(db, user, unit)

    from core.governance.service import Catalog

    caps = f.visible_capabilities(db, user, [u]).get(unit, [])

    def can(cap):
        return cap in caps

    audit = can("audit.read")
    kpi = can("coord.kpi")
    personal = can("foundry.read") and can("academy.read")
    rows = db.scalars(
        select(Revision)
        .filter_by(unit_id=unit, company_id=u.company_id)
        .order_by(Revision.version.desc(), Revision.created_at.desc(), Revision.id)
    ).all()
    # Aggregate over the entire authorized cohort, independently of the detail cursor.
    superseded = {r.previous for r in rows}
    histories = {}
    for item in db.scalars(
        select(Event)
        .filter_by(unit_id=unit, company_id=u.company_id)
        .order_by(Event.revision_id, Event.seq)
    ):
        histories.setdefault(item.revision_id, []).append(item)
    catalog = (
        Catalog(db, unit) if personal and any(r.kind == "Team" for r in rows) else None
    )
    page_start = 0
    if after:
        cursor = next((i for i, r in enumerate(rows) if r.id == after), None)
        if cursor is None:
            raise HTTPException(404, "Unknown cursor")
        page_start = cursor + 1
    page = {r.id for r in rows[page_start : page_start + limit]}
    next_cursor = (
        rows[page_start + limit - 1].id if page_start + limit < len(rows) else None
    )
    effective = set()
    notifications = []
    result = []
    total = complete = valid = nominated = required = covered = ready = slots = 0
    pending = blocked = risks = accepted = reviews = 0
    estimates = []
    for r in rows:
        latest = r.id not in superseded
        events = histories.get(r.id, [])
        state = status(events)
        live = r.series not in effective and state == "Approve"
        if state in ("Approve", "Cancel"):
            effective.add(r.series)
        if latest and state in ("Submit", "Review"):
            notifications.append(dict(title=r.body["title"], action=state, step=None))
        if latest and state in ("Submit", "Review"):
            pending += 1
        if live and r.kind == "Plan":
            estimates.append(r.body["estimate_tokens"])
        steps = []
        for i, s in enumerate(r.body["steps"], 1):
            local = [e for e in events if e.step == i]
            done = any(e.action == "Complete" for e in local)
            hold = opened(local, "Block", "Resolve")
            risk = opened(local, "Risk", "CloseRisk")
            observed = any(e.action == "Accept" for e in local)
            if live:
                if (
                    hold
                    or risk
                    or (
                        any(e.action == "RequestReview" for e in local) and not observed
                    )
                ):
                    notifications.append(
                        dict(
                            title=r.body["title"],
                            action=(
                                "Block" if hold else "Risk" if risk else "RequestReview"
                            ),
                            step=i,
                        )
                    )
                blocked += hold
                risks += risk
                accepted += observed
                reviews += (
                    any(e.action == "RequestReview" for e in local) and not observed
                )
                if r.kind == "Plan":
                    total += 1
                    complete += done
            entry = dict(s)
            candidate = entry.pop("candidate")
            if personal and r.kind == "Team":
                qualifications = subject(db, user, unit, candidate) if candidate else []
                certs = [q for q in qualifications or [] if q["status"] == "Qualified"]
                explanations = {
                    code: catalog.explain(r.id, i, code, qualifications)
                    for code in s["competencies"]
                }
                matched = {
                    code
                    for code, explanation in explanations.items()
                    if explanation["result"] in ("ExactMatch", "ApprovedEquivalence")
                }
                entry["explanations"] = explanations
                entry["boundaries"] = dict(
                    nominated=candidate is not None,
                    employment_eligibility="NotAuthorized",
                    agreement=None,
                    assignment=None,
                    execution="NotAuthorized",
                    operational_performance=None,
                )
                entry.update(
                    candidate=candidate,
                    qualified=bool(certs) if candidate else None,
                    covered=sorted(matched),
                )
                if live:
                    slots += 1
                    nominated += bool(candidate)
                    valid += bool(certs)
                    required += len(s["competencies"])
                    covered += len(matched)
                    ready += len(matched) == len(s["competencies"])
            steps.append(
                dict(
                    **entry,
                    done=done,
                    blocked=hold,
                    risk=risk,
                    accepted=observed,
                    actions=(
                        choices(db, user, r, events, i, can)
                        if r.id in page and latest and not u.archived
                        else []
                    ),
                )
            )
        if r.id not in page:
            continue
        records = [
            dict(
                seq=e.seq,
                action=e.action,
                step=e.step,
                note=e.note,
                at=e.created_at,
                actor=e.created_by if audit else None,
            )
            for e in events
        ]
        result.append(
            dict(
                id=r.id,
                kind=r.kind,
                version=r.version,
                live=live,
                latest=latest,
                state=state,
                body={**r.body, "steps": steps},
                records=records,
                can_revise=latest
                and not u.archived
                and state not in ("Submit", "Review")
                and can("coord." + r.kind.lower())
                and (personal or r.kind != "Team"),
            )
        )
    metrics = dict(
        progress=complete / total if total else None,
        completed=complete,
        milestones=total,
        readiness=ready / slots if slots else None,
        coverage=covered / required if required else None,
        validity=valid / nominated if nominated else None,
        estimate_tokens=sum(estimates) if estimates and None not in estimates else None,
        actual_tokens=None,
        pending=pending,
        reviews=reviews,
        risks=risks,
        blockers=blocked,
        reviewed=accepted,
    )
    return dict(
        as_of=utcnow(),
        records=result,
        after=next_cursor,
        metrics=metrics if kpi else None,
        notifications=notifications,
        personal=personal,
        kinds=[
            k
            for k in ["Team", "Plan", "Workflow"]
            if not u.archived and can("coord." + k.lower())
        ],
    )
