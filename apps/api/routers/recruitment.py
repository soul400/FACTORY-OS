"""Internal recruitment. No operational mutation is reachable from a recommendation."""

from uuid import UUID
from typing import Literal
import json
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import AwareDatetime, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from apps.api.routers import talent
from apps.api.routers.governance import access, can
from core.academy import service as academy
from core.academy.models import AcademyRevision
from core.factory import service as factory
from core.governance.service import Catalog
from core.governance import matching
from core.workforce import service as wf
from core.workforce.models import BlueprintRevision, JobRevision
from infrastructure.database.models import utcnow, new_id
from infrastructure.database.session import get_db

router = APIRouter(prefix="/api/v2/factory/recruitment", tags=["recruitment"])


class Criterion(talent.Safe):
    id: UUID
    level: str = Field(min_length=1, max_length=80)
    mandatory: bool = True
    weight: int = Field(default=1, ge=1, le=100)


class Opening(talent.Safe):
    key: UUID
    previous: UUID | None = None
    blueprint: UUID
    criteria: list[Criterion] = Field(default_factory=list, max_length=32)
    programs: list[UUID] = Field(default_factory=list, max_length=12)
    specialization: UUID | None = None
    excluded: list[UUID] = Field(default_factory=list, max_length=12)
    count: int = Field(ge=1, le=20)
    reason: str = Field(min_length=4, max_length=300)
    expires: AwareDatetime


class Action(talent.Safe):
    key: UUID
    seq: int = Field(ge=0)
    kind: Literal[
        "Submit",
        "Approve",
        "Match",
        "Add",
        "Remove",
        "Review",
        "Recommend",
        "Reject",
        "Return",
        "Close",
        "Cancel",
    ]
    reason: str = Field(min_length=4, max_length=300)
    profile: UUID | None = None


def require(ok):
    if not ok:
        raise HTTPException(409, "Conflict or stale evidence")


def get(db, sql, **args):
    return db.execute(text(sql), args).mappings().first()


def scoped(db, request, unit, write=None):
    actor = request.state.operator_id
    scope = access(
        db,
        actor,
        unit,
        "recruitment." + write if write else None,
        gate="recruitment.read",
    )
    return actor, scope.company_id


def freeze(db, unit, p, catalog):
    bp = db.query(BlueprintRevision).filter_by(id=p["blueprint"], unit_id=unit).first()
    require(bp)
    job = wf.check_blueprint(db, bp)
    require(job.unit_id == unit)
    # Free-text prerequisites cannot be verified by this engine.
    require(
        not job.snapshot.get("qualifications_required")
        and not job.snapshot.get("skills_required")
    )
    targets = {}
    for legacy in job.snapshot.get("competencies", []):
        _, link = catalog.mapping("Job", job.id, 0, legacy)
        require(link and link.target_id not in targets)
        c = catalog.active(link.target_id, "Competency")
        targets[c.id] = dict(
            id=c.id,
            level=link.body["level"],
            mandatory=c.body["mandatory"],
            weight=1,
            mapping=link.id,
        )
    seen = set()
    for item in p["criteria"]:
        k = item["id"]
        c = catalog.active(k, "Competency")
        require(
            c and k not in seen and catalog.at_least(c, item["level"], c.body["level"])
        )
        seen.add(k)
        old = targets.get(k)
        if old:
            require(
                (not old["mandatory"] or item["mandatory"])
                and catalog.at_least(c, item["level"], old["level"])
            )
        targets[k] = dict(old or {}, **item)
    criteria = []
    for target in targets.values():
        c = catalog.active(target["id"], "Competency")
        criteria.append(
            dict(
                target,
                kind="Competency",
                framework=c.framework_id,
                name_ar=c.body["name_ar"],
                name_en=c.body["name_en"],
            )
        )
    seen = set()
    for kind, ids in [
        ("Certificate", p["programs"]),
        ("Specialization", [p["specialization"]] if p["specialization"] else []),
        ("ExcludedProgram", p["excluded"]),
    ]:
        for k in ids:
            program = (
                db.query(AcademyRevision)
                .filter_by(id=k, unit_id=unit, kind="Program")
                .first()
            )
            require(program and k not in seen)
            academy.definition_live(db, program)
            seen.add(k)
            criteria.append(
                dict(
                    id=k,
                    kind=kind,
                    mandatory=True,
                    weight=1,
                    name_ar=program.snapshot["name_ar"],
                    name_en=program.snapshot["name_en"],
                    framework=program.framework_id,
                )
            )
    require(any(c["mandatory"] and c["kind"] != "ExcludedProgram" for c in criteria))
    return dict(
        input=p,
        job=job.id,
        job_digest=job.digest,
        blueprint_digest=bp.digest,
        title_ar=job.snapshot["name_ar"],
        title_en=job.snapshot["name_en"],
        requirements=criteria,
        policy=matching.POLICY,
    )


HEAD = """select r.*,a.seq,a.state,a.run,a.shortlist from talent_requests r
 join lateral (select * from talent_actions where request_id=r.id order by seq desc limit 1) a on true
 where r.unit_id=:unit and r.company_id=:company """


def head(db, unit, company, identity):
    r = get(db, HEAD + " and r.id=:id", unit=unit, company=company, id=str(identity))
    if not r:
        raise HTTPException(404)
    require(db.scalar(text("select solo_current(:id,'recruitment')"),dict(id=r.id)))
    return r


def replay(db, actor, unit, body, identity=None):
    old = get(
        db,
        "select * from talent_actions where unit_id=:unit and id=:key and actor=:actor",
        unit=unit,
        key=body["key"],
        actor=actor,
    )
    if old:
        require(
            old.fingerprint == wf.digest(body)
            and (not identity or old.request_id == str(identity))
        )
        return dict(id=old.request_id, seq=old.seq, state=old.state)


def record(db, actor, unit, identity, body, seq, state, shortlist, run=None):
    kind = body.get("kind", "Create")
    db.execute(
        text(
            """insert into talent_actions(id,request_id,unit_id,actor,seq,kind,state,reason,fingerprint,run,shortlist)
          values(:id,:rid,:unit,:actor,:seq,:kind,:state,:reason,:fingerprint,:run,cast(:shortlist as jsonb))"""
        ),
        dict(
            id=body["key"],
            rid=identity,
            unit=unit,
            actor=actor,
            seq=seq,
            kind=kind,
            state=state,
            reason=body["reason"],
            fingerprint=wf.digest(body),
            run=run,
            shortlist=json.dumps(shortlist),
        ),
    )
    factory.audit(
        db, "recruitment." + kind, actor, unit, dict(revision=identity, seq=seq)
    )
    if not db.info.get('workforce_atomic'):
        db.commit()
    return dict(id=identity, seq=seq, state=state)


@router.post("/{unit}", status_code=201)
def create(unit: str, p: Opening, request: Request, db=Depends(get_db)):
    actor, company = scoped(db, request, unit, "create")
    body = p.model_dump(mode="json")
    prior = replay(db, actor, unit, body)
    if prior:
        return prior
    require(p.expires > utcnow())
    spec = freeze(db, unit, body, Catalog(db, unit))
    identity = new_id()
    old = head(db, unit, company, p.previous) if p.previous else None
    if old:
        require(
            old.author == actor
            and (old.state == "Cancelled" or old.expires <= utcnow())
        )
    try:
        db.execute(
            text(
                """insert into talent_requests(id,series,version,previous,unit_id,company_id,author,blueprint,job,spec,expires)
            values(:id,:series,:v,:previous,:unit,:company,:actor,:bp,:job,cast(:spec as jsonb),:expires)"""
            ),
            dict(
                id=identity,
                series=old.series if old else identity,
                v=old.version + 1 if old else 1,
                previous=body["previous"],
                unit=unit,
                company=company,
                actor=actor,
                bp=body["blueprint"],
                job=spec["job"],
                spec=json.dumps(spec),
                expires=p.expires,
            ),
        )
        return record(db, actor, unit, identity, body, 0, "Draft", [])
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Conflicting request")


def assess(db, r, row, catalog):
    require(row.state == "Published" and db.scalar(text("select solo_current(:id,'talent')"),dict(id=row.id)))
    items = talent.evidence(
        db,
        r.unit_id,
        row.revision_id,
        [x["certificate"] for x in row.specialties],
        catalog,
    )
    failures = []
    if (
        row.stale
        or row.inactive
        or row.suspended
        or row.archived
        or row.technical != "TechnicallyValidated"
        or row.blueprint != "Approved"
    ):
        failures.append("InvalidTechnicalRevision")
    for old, current in zip(row.specialties, items, strict=True):
        if current["status"] != "Qualified":
            failures.append(current["status"])
        elif old != current:
            failures.append("ChangedMapping")
    result = matching.evaluate(catalog, r.spec["requirements"], items, failures)
    result.update(
        revision=row.revision_id,
        profile=row.id,
        technical=row.technical,
        profile_version=row.version,
        certificate_statuses=[s["status"] for s in items],
        evidence=[
            {k: s[k] for k in ("certificate", "program", "status", "competencies")}
            for s in items
        ],
    )
    return result


def run_scan(db, r, run, catalog):
    def fetch(cursor, size):
        return (
            db.execute(
                text(
                    talent.CURRENT
                    + """ and ev.state='Published' and p.employee_id>:cursor
            order by p.employee_id limit :size"""
                ),
                dict(unit=r.unit_id, company=r.company_id, cursor=cursor, size=size),
            )
            .mappings()
            .all()
        )

    def consume(row):
        evidence = assess(db, r, row, catalog)
        db.execute(
            text("""insert into talent_matches(run,request_id,profile,employee,result)
           values(:run,:request,:profile,:employee,cast(:result as jsonb))"""),
            dict(
                run=run,
                request=r.id,
                profile=row.id,
                employee=row.employee_id,
                result=json.dumps(evidence),
            ),
        )

    matching.scan(fetch, consume)


TRANSITIONS = {
    "Submit": ("create", ["Draft"], "PendingReview"),
    "Approve": ("review", ["PendingReview"], "ApprovedForMatching"),
    "Match": ("match", ["ApprovedForMatching", "CandidatesReady"], "CandidatesReady"),
    "Add": ("shortlist", ["CandidatesReady"], "CandidatesReady"),
    "Remove": ("shortlist", ["CandidatesReady"], "CandidatesReady"),
    "Review": ("shortlist", ["CandidatesReady"], "UnderReview"),
    "Recommend": ("recommend", ["UnderReview"], "Recommend"),
    "Reject": ("recommend", ["UnderReview"], "Reject"),
    "Return": ("recommend", ["UnderReview"], "ApprovedForMatching"),
    "Close": ("create", ["Recommend", "Reject"], "Closed"),
    "Cancel": (
        "create",
        [
            "Draft",
            "PendingReview",
            "ApprovedForMatching",
            "CandidatesReady",
            "UnderReview",
        ],
        "Cancelled",
    ),
}


def recheck(db, r, profile, catalog):
    old = get(
        db,
        "select result from talent_matches where run=:run and profile=:profile",
        run=r.run,
        profile=profile,
    )
    if not old:
        raise HTTPException(404)
    row = talent.one(db, r.company_id, r.unit_id, profile)
    require(old.result["eligible"] and old.result == assess(db, r, row, catalog))


@router.post("/{unit}/{identity}/actions")
def action(unit: str, identity: UUID, p: Action, request: Request, db=Depends(get_db)):
    cap, states, target = TRANSITIONS[p.kind]
    actor, company = scoped(db, request, unit, cap)
    body = p.model_dump(mode="json")
    prior = replay(db, actor, unit, body, identity)
    if prior:
        return prior
    r = head(db, unit, company, identity)
    require(r.state in states and p.seq == r.seq and r.expires > utcnow())
    if (r.author == actor) != (cap not in ("review", "recommend")):
        if r.author != actor or not request.headers.get("X-Owner-Mandate"):
            raise HTTPException(403)
        from core.workforce.mandates import authorize as solo
        solo(db,actor,unit,"recruitment",identity,p.reason,request.headers["X-Owner-Mandate"])
    require((p.kind in ("Add", "Remove")) == (p.profile is not None))
    catalog = Catalog(db, unit)
    selected = list(r.shortlist)
    run = r.run
    if p.kind not in ("Cancel", "Return", "Reject", "Remove", "Close"):
        require(freeze(db, unit, r.spec["input"], catalog) == r.spec)
    if p.kind in ("Match", "Add", "Review", "Recommend"):
        reviewer = get(
            db,
            "select actor from talent_actions where request_id=:id and kind='Approve'",
            id=r.id,
        )
        require(reviewer)
        # Neither an expired sponsor nor a revoked approval can carry a decision.
        for person, right in ((r.author, "create"), (reviewer.actor, "review")):
            access(db, person, unit, "recruitment." + right, gate="recruitment.read")
    if p.kind == "Match":
        run = body["key"]
        run_scan(db, r, run, catalog)
        selected = []
    if p.kind == "Add":
        require(
            body["profile"] not in selected and len(selected) < r.spec["input"]["count"]
        )
        selected.append(body["profile"])
    if p.kind == "Remove":
        require(body["profile"] in selected)
        selected.remove(body["profile"])
    if p.kind == "Return":
        selected = []
        run = None
    if p.kind in ("Add", "Review", "Recommend"):
        require(selected)
        for profile in selected:
            recheck(db, r, profile, catalog)
    require(utcnow() < r.expires)
    factory.authorize(db, actor, "recruitment." + cap, unit)
    try:
        return record(db, actor, unit, r.id, body, r.seq + 1, target, selected, run)
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Conflicting decision")


def suggest(db, unit, item, catalog):
    if item["kind"] == "ExcludedProgram":
        return {"action": "HumanReview"}
    if item["kind"] != "Competency":
        return {"action": "Requalification", "program": item["id"]}
    for link in catalog.rows.values():
        if (
            link.kind != "Mapping"
            or link.target_id != item["id"]
            or link.body["origin"] != "Academy"
        ):
            continue
        if not catalog.active(link.id, "Mapping"):
            continue
        _, active = catalog.mapping(
            "Academy", link.body["origin_id"], 0, link.body["legacy"]
        )
        if not active or not catalog.at_least(
            catalog.rows[item["id"]], active.body["level"], item["level"]
        ):
            continue
        programs = (
            db.query(AcademyRevision)
            .filter_by(
                unit_id=unit,
                framework_id=link.body["origin_id"],
                kind="Program",
                state="Approved",
            )
            .order_by(AcademyRevision.id)
            .limit(10)
        )
        for program in programs:
            try:
                academy.definition_live(db, program)
            except factory.ScopeDenied:
                continue
            return {"action": "ExistingProgram", "program": program.id}
    return {"action": "AdditionalAssessment"}


@router.get("/{unit}")
def requests(
    unit: str,
    request: Request,
    after: UUID | None = None,
    q: str = Query("", max_length=100),
    db=Depends(get_db),
):
    actor, company = scoped(db, request, unit)
    rights = {
        cap
        for cap in (
            "create",
            "review",
            "match",
            "compare",
            "shortlist",
            "recommend",
            "audit",
        )
        if can(db, actor, unit, "recruitment." + cap)
    }
    rows = (
        db.execute(
            text(
                HEAD
                + """ and r.id>:after and strpos(lower((r.spec->>'title_ar')||' '||(r.spec->>'title_en')||' '||r.id),lower(:q))>0
      order by r.id limit 26"""
            ),
            dict(unit=unit, company=company, after=str(after or ""), q=q),
        )
        .mappings()
        .all()
    )
    items = []
    for row in rows[:25]:
        controls = [
            key
            for key, (cap, states, _) in TRANSITIONS.items()
            if row.state in states
            and cap in rights
            and (actor == row.author) == (cap not in ("review", "recommend"))
        ]
        expired = row.expires <= utcnow() and row.state not in ("Cancelled", "Closed")
        items.append(
            dict(
                id=row.id,
                version=row.version,
                seq=row.seq,
                state="Expired" if expired else row.state,
                spec=row.spec,
                expires=row.expires,
                run=row.run,
                shortlist=row.shortlist,
                actions=[] if expired else controls,
                own=row.author == actor,
            )
        )
    return dict(
        items=items,
        rights=sorted(rights),
        after=rows[24].id if len(rows) > 25 else None,
    )


@router.get("/{unit}/{identity}/results")
def results(
    unit: str,
    identity: UUID,
    request: Request,
    offset: int = Query(0, ge=0),
    profiles: list[UUID] = Query(default=[], max_length=20),
    run: UUID | None = None,
    db=Depends(get_db),
):
    actor, company = scoped(db, request, unit)
    r = head(db, unit, company, identity)
    if profiles:
        factory.authorize(db, actor, "recruitment.compare", unit)
    if run:
        factory.authorize(db, actor, "recruitment.audit", unit)
    selected = str(run) if run else r.run
    if not selected or not get(
        db,
        "select id from talent_actions where id=:id and request_id=:r and kind='Match'",
        id=selected,
        r=r.id,
    ):
        raise HTTPException(404)
    catalog = Catalog(db, unit)
    current = (
        selected == r.run
        and r.expires > utcnow()
        and r.state not in ("Cancelled", "Closed", "Reject")
    )
    try:
        current = current and freeze(db, unit, r.spec["input"], catalog) == r.spec
    except (HTTPException, factory.ScopeDenied):
        current = False
    sql = """with ranked as (select m.*,dense_rank() over(order by (result->>'eligible')::boolean desc,
             (result->>'earned')::integer desc) as position from talent_matches m where run=:run and request_id=:rid)
             select * from ranked """
    args = dict(run=selected, rid=r.id, offset=offset)
    if profiles:
        sql += " where profile=any(cast(:profiles as varchar[]))"
        args["profiles"] = list(map(str, profiles))
    rows = (
        db.execute(
            text(sql + " order by position,employee offset :offset limit 21"), args
        )
        .mappings()
        .all()
    )
    if profiles and len(rows) != len(set(profiles)):
        raise HTTPException(404)
    items = []
    for row in rows[:20]:
        result = row.result
        try:
            profile = talent.one(db, company, unit, row.profile)
            if profile.state != "Published":
                raise HTTPException(404)
            valid = current and assess(db, r, profile, catalog) == result
            name = profile.display_name
        except (HTTPException, factory.ScopeDenied):
            valid = False
            name = None
        gaps = (
            [
                dict(id=i["id"], **suggest(db, unit, i, catalog))
                for i in result["items"]
                if not i["passed"]
            ]
            if valid
            else []
        )
        advice = []
        if "Expired" in result["failures"]:
            advice.append("CertificateRenewal")
        if any(x in result["failures"] for x in ("Suspended", "Revoked")):
            advice.append("Requalification")
        if not result["evidence"]:
            advice.append("AdditionalAssessment")
        if any(i["result"] == "MissingSpecialization" for i in result["items"]):
            advice.append("NewSpecialization")
        if not valid:
            advice = ["HumanReview"]
        items.append(
            dict(
                **result,
                advice=advice,
                name=name,
                current=valid,
                checked_at=row.verified_at,
                rank=row.position if result["eligible"] else None,
                recommendations=gaps,
            )
        )
    return dict(
        items=items,
        next=offset + 20 if len(rows) > 20 else None,
        run=selected,
        complete=True,
    )


@router.get("/{unit}/{identity}/history")
def history(
    unit: str,
    identity: UUID,
    request: Request,
    after: int = Query(-1, ge=-1),
    db=Depends(get_db),
):
    actor, company = scoped(db, request, unit)
    factory.authorize(db, actor, "recruitment.audit", unit)
    r = head(db, unit, company, identity)
    return (
        db.execute(
            text(
                """select seq,kind,actor,reason,state,created_at,run,shortlist from talent_actions
       where request_id=:r and seq>:after order by seq limit 100"""
            ),
            dict(r=r.id, after=after),
        )
        .mappings()
        .all()
    )
