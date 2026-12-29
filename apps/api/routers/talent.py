"""Read-only professional evidence and opt-in internal publication."""

import json
import re
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from apps.api.routers.governance import access
from core.academy import service as academy
from core.academy.models import AcademyCertificate, AcademyEnrollment, AcademyRevision
from core.factory import service as factory
from core.governance.service import Catalog
from core.workforce import service as workforce
from core.workforce.models import EmployeeRevision, ManufacturedEmployee
from infrastructure.database.models import new_id, utcnow
from infrastructure.database.session import get_db

router = APIRouter(prefix="/api/v2/factory/talent", tags=["talent"])


class Safe(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    @field_validator("*", mode="after")
    @classmethod
    def safe_text(cls, value):
        if isinstance(value, str) and re.search(
            r"(?i)(?:[\\/]|@|https?:|api[ _-]?key|password|bearer |secret|token=|sk-|[\x00-\x1f\u202a-\u202e])",
            value,
        ):
            raise ValueError("Use public professional text only")
        return value


class Profile(Safe):
    revision_id: UUID
    previous: UUID | None = None
    display_name: str = Field(min_length=2, max_length=120)
    headline: str = Field(min_length=2, max_length=160)
    summary: str = Field(min_length=2, max_length=500)
    certificates: list[UUID] = Field(default_factory=list, max_length=8)


class Decision(Safe):
    seq: int = Field(ge=0)
    state: Literal[
        "PendingReview", "Published", "Rejected", "Suspended", "Withdrawn", "Archived"
    ]
    reason: str = Field(min_length=4, max_length=300)


class Description(Safe):
    description_ar: str = Field(min_length=3, max_length=500)
    description_en: str = Field(min_length=3, max_length=500)


def authorize(db, request, unit, write=None):
    actor = request.state.operator_id
    scope = access(db, actor, unit, write, gate="talent.discover")
    return actor, scope.company_id


def check(ok):
    if not ok:
        raise HTTPException(409, "Invalid or stale professional revision")


def save(db, unit, actor, action, identity, sql, values):
    try:
        db.execute(text(sql), values)
        factory.audit(db, "talent." + action, actor, unit, {"revision": identity})
        if not db.info.get('workforce_atomic'):
            db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Professional record conflict")
    return {"id": identity}


def evidence(db, unit, revision, ids, catalog):
    """Only certificate-backed specialties. Never project assessment bodies."""
    result = []
    if not ids:
        return []
    pins = {
        c.id: (c, e, p)
        for c, e, p in db.query(AcademyCertificate, AcademyEnrollment, AcademyRevision)
        .join(
            AcademyEnrollment, AcademyCertificate.enrollment_id == AcademyEnrollment.id
        )
        .join(AcademyRevision, AcademyEnrollment.program_id == AcademyRevision.id)
        .filter(
            AcademyCertificate.id.in_(ids),
            AcademyCertificate.unit_id == unit,
            AcademyEnrollment.employee_revision_id == revision,
            AcademyEnrollment.unit_id == unit,
        )
    }
    pairs = []
    for cid in ids:
        check(cid in pins)
        cert, enrollment, program = pins[cid]
        check(program.unit_id == unit)
        pairs.append((cert, enrollment))
    states = academy.certificate_states_batch(db, pairs)
    qualified_enrollments = [
        pins[cid][1] for cid in ids if states[cid] == "Qualified"
    ]
    programs_map = {pins[cid][2].id: pins[cid][2] for cid in ids}
    gaps_by_enrollment = academy.gaps_batch(
        db, qualified_enrollments, programs=programs_map
    )
    for cid in ids:
        cert, enrollment, program = pins[cid]
        status = states[cid]
        skills = []
        if status == "Qualified":
            for item in gaps_by_enrollment[enrollment.id]:
                if not item["passed"] or item["score"] is None:
                    continue
                _, link = catalog.mapping(
                    "Academy", program.framework_id, 0, item["code"]
                )
                if link and link.body.get("legacy_level") == item["required_level"]:
                    skills.append(
                        dict(
                            id=link.target_id, level=link.body["level"], mapping=link.id
                        )
                    )
        result.append(
            dict(
                certificate=cid,
                program=program.id,
                status=status,
                name_ar=program.snapshot["name_ar"],
                name_en=program.snapshot["name_en"],
                competencies=skills,
            )
        )
    return result


def verify(db, unit, revision, ids, expected=None):
    r = db.query(EmployeeRevision).filter_by(id=revision, unit_id=unit).first()
    if not r:
        raise HTTPException(404)
    employee = db.get(ManufacturedEmployee, r.employee_id)
    check(
        employee.unit_id == unit
        and not employee.suspended
        and not employee.archived
        and workforce.latest_revision(db, employee).id == revision
        and r.state == "TechnicallyValidated"
    )
    workforce.current_configuration(db, r)
    items = evidence(db, unit, revision, ids, Catalog(db, unit))
    check(
        len({x["program"] for x in items}) == len(items)
        and all(x["status"] == "Qualified" for x in items)
    )
    if expected is not None:
        check(items == expected)
    return employee.id, items


@router.post("/{unit}/profiles", status_code=201)
def create(unit: str, p: Profile, request: Request, db=Depends(get_db)):
    actor, company = authorize(db, request, unit, "talent.author")
    revision = str(p.revision_id)
    employee, items = verify(db, unit, revision, list(map(str, p.certificates)))
    last = db.execute(
        text("""select id,version from talent_profiles where employee_id=:e
        order by version desc limit 1"""),
        {"e": employee},
    ).first()
    check((last.id if last else None) == (str(p.previous) if p.previous else None))
    identity = new_id()
    return save(
        db,
        unit,
        actor,
        "Draft",
        identity,
        """
        insert into talent_profiles(id,company_id,unit_id,employee_id,revision_id,created_by,
          version,display_name,headline,summary,specialties)
        values(:id,:company,:unit,:employee,:revision,:actor,:version,:display_name,:headline,:summary,
          cast(:items as jsonb))""",
        dict(
            id=identity,
            company=company,
            unit=unit,
            employee=employee,
            revision=revision,
            actor=actor,
            version=last.version + 1 if last else 1,
            display_name=p.display_name,
            headline=p.headline,
            summary=p.summary,
            items=json.dumps(items),
        ),
    )


CURRENT = """
select p.*, cast(md5(p.employee_id) as uuid) as cursor_key, coalesce(ev.state,'Draft') as state, coalesce(ev.seq,0) as seq,
 r.state as technical, m.suspended, m.archived, b.state as blueprint, job.archived or f.archived or bp.archived as inactive,
 j.snapshot->>'name_ar' title_ar,j.snapshot->>'name_en' title_en,
 f.name_ar family_ar, f.name_en family_en,
 exists(select 1 from employee_revisions newer join agent_versions av on av.id=newer.agent_version_id
 where newer.employee_id=p.employee_id and av.version>v.version) as stale
from talent_profiles p join employee_revisions r on r.id=p.revision_id
join agent_versions v on v.id=r.agent_version_id
join manufactured_employees m on m.id=p.employee_id
join blueprint_revisions b on b.id=r.blueprint_revision_id
join job_blueprints bp on bp.id=b.blueprint_id join job_revisions j on j.id=b.job_revision_id
join professional_jobs job on job.id=j.job_id join job_families f on f.id=job.family_id
left join lateral (select state,seq from talent_events where profile_id=p.id order by seq desc limit 1) ev on true
where p.unit_id=:unit and p.company_id=:company and m.unit_id=p.unit_id
and r.unit_id=p.unit_id and b.unit_id=p.unit_id and j.unit_id=p.unit_id
and job.unit_id=p.unit_id and f.unit_id=p.unit_id
and not exists(select from talent_profiles newer where newer.employee_id=p.employee_id and newer.version>p.version)
"""


def one(db, company, unit, identity):
    row = (
        db.execute(
            text(CURRENT + " and p.id=:id"),
            dict(unit=unit, company=company, id=str(identity)),
        )
        .mappings()
        .first()
    )
    if not row:
        raise HTTPException(404)
    return row


def actions(row, actor, rights):
    if row.state == "Draft" and row.created_by == actor and "author" in rights:
        return ["PendingReview"]
    if row.state == "PendingReview" and row.created_by != actor and "review" in rights:
        return ["Rejected"] + (["Published"] if "publish" in rights else [])
    if "suspend" in rights:
        if row.state == "Published":
            return ["Suspended", "Withdrawn"]
        if row.state in ("Suspended", "Withdrawn", "Rejected"):
            return ["Archived"]
    return []


@router.post("/{unit}/profiles/{identity}/decisions")
def decide(
    unit: str, identity: UUID, p: Decision, request: Request, db=Depends(get_db)
):
    cap = {"PendingReview": "author", "Published": "publish", "Rejected": "review"}.get(
        p.state, "suspend"
    )
    actor, company = authorize(db, request, unit, "talent." + cap)
    row = one(db, company, unit, identity)
    check(row.seq == p.seq)
    if p.state == "Published":
        factory.authorize(db, actor, "talent.review", unit)
    if (row.state == "PendingReview" and row.created_by == actor and
            p.state in ("Published","Rejected") and request.headers.get("X-Owner-Mandate")):
        from core.workforce.mandates import authorize as solo
        solo(db,actor,unit,"talent",identity,p.reason,request.headers["X-Owner-Mandate"])
    else:
        check(p.state in actions(row, actor, {cap, "review"}))
    if p.state in ("Published", "PendingReview"):
        verify(
            db,
            unit,
            row.revision_id,
            [x["certificate"] for x in row.specialties],
            row.specialties,
        )
    return save(
        db,
        unit,
        actor,
        p.state,
        row.id,
        """insert into talent_events(profile_id,seq,actor,state,reason)
        values(:id,:seq,:actor,:state,:reason)""",
        dict(id=row.id, seq=row.seq + 1, actor=actor, state=p.state, reason=p.reason),
    )


def rights_for(db, actor, unit):
    # Reuse B4's live grant check for all UI hints in one round trip.
    return set(
        db.scalars(
            text("""
      select cap from unnest(ARRAY['read','review','author','publish','suspend','audit','catalog']) cap
      where academy_authorized(:actor,:unit,cast('talent.' || cap as varchar))
    """),
            dict(actor=actor, unit=unit),
        )
    )


def project(db, row, actor, rights, catalog):
    internal = bool(rights & {"author", "review", "audit", "suspend"})
    if row.state != "Published" and not internal:
        return None
    stale = (
        row.stale
        or row.inactive
        or row.technical != "TechnicallyValidated"
        or row.blueprint != "Approved"
    )
    suspended = row.suspended or row.archived
    items = []
    if row.specialties:
        live = evidence(
            db,
            row.unit_id,
            row.revision_id,
            [x["certificate"] for x in row.specialties],
            catalog,
        )
        for pin, now in zip(row.specialties, live):
            if pin != now:
                stale = True
                items.append(
                    dict(
                        status=(
                            now["status"] if now["status"] != "Qualified" else "Stale"
                        )
                    )
                )
            else:
                items.append(pin)
    status = (
        "Suspended"
        if suspended
        else "Stale" if stale else "Verified" if items else "Unverified"
    )
    if (stale or suspended) and not internal:
        return None
    if stale or suspended:
        items = [
            {"status": x["status"] if x["status"] != "Qualified" else status}
            for x in items
        ]
    return dict(
        id=row.id,
        employee_id=row.employee_id,
        revision_id=row.revision_id,
        version=row.version,
        display_name=row.display_name,
        headline=row.headline,
        title_ar=row.title_ar,
        title_en=row.title_en,
        family_ar=row.family_ar,
        family_en=row.family_en,
        state=row.state,
        seq=row.seq,
        technical=row.technical,
        verification=status,
        verified_at=utcnow(),
        availability="Unknown",
        specialties=items,
        actions=actions(row, actor, rights) if "read" in rights else [],
    )


Term = Annotated[str, Query(max_length=120)]


@router.get("/{unit}/profiles")
def directory(
    unit: str,
    request: Request,
    q: Term = "",
    family: Term = "",
    title: Term = "",
    specialty: Term = "",
    competency: UUID | None = None,
    level: Term = "",
    qualification: Term = "",
    certificate: Term = "",
    technical: Term = "",
    availability: Term = "",
    publication: Term = "",
    after: UUID | None = None,
    limit: int = Query(25, ge=1, le=50),
    db=Depends(get_db),
):
    actor, company = authorize(db, request, unit)
    rights = rights_for(db, actor, unit)
    sql = CURRENT
    args = dict(unit=unit, company=company)
    if not rights & {"author", "review", "audit", "suspend"}:
        sql += """ and ev.state='Published' and not m.suspended and not m.archived
         and r.state='TechnicallyValidated' and b.state='Approved' and not job.archived
         and not f.archived and not bp.archived and not exists(
           select from employee_revisions newer join agent_versions av on av.id=newer.agent_version_id
           where newer.employee_id=p.employee_id and av.version>v.version)"""
    for key, value, expr in [
        ("q", q, "p.display_name || ' ' || p.employee_id"),
        ("family", family, "f.name_ar || ' ' || f.name_en"),
        ("title", title, "(j.snapshot->>'name_ar') || ' ' || (j.snapshot->>'name_en')"),
    ]:
        if value:
            sql += f" and strpos(lower({expr}),lower(:{key}))>0"
            args[key] = value
    if publication:
        sql += " and coalesce(ev.state,'Draft')=:publication"
        args["publication"] = publication
    if technical:
        sql += " and r.state=:technical"
        args["technical"] = technical
    args["take"] = max(25, limit)
    args["after"] = after.hex if after else ""
    results = []
    catalog = None
    last = None
    while True:
        rows = (
            db.execute(
                text(
                    sql
                    + " and md5(p.employee_id)>:after order by md5(p.employee_id) limit :take"
                ),
                args,
            )
            .mappings()
            .all()
        )
        if not rows:
            break
        if catalog is None and any(r.specialties for r in rows):
            catalog = Catalog(db, unit)
        for row in rows:
            item = project(db, row, actor, rights, catalog)
            if (
                not item
                or availability not in ("", "Unknown")
                or qualification not in ("", item["verification"])
            ):
                continue
            specs = item["specialties"] or [dict(status="Unknown")]
            if not any(
                (not certificate or s["status"] == certificate)
                and (
                    not specialty
                    or specialty.casefold()
                    in (s.get("name_ar", "") + " " + s.get("name_en", "")).casefold()
                )
                and (
                    not (level or competency)
                    or any(
                        (not level or c["level"] == level)
                        and (not competency or c["id"] == str(competency))
                        for c in s.get("competencies", [])
                    )
                )
                for s in specs
            ):
                continue
            results.append(item)
            if len(results) > limit:
                return dict(items=results[:limit], after=last, rights=sorted(rights))
            last = row.cursor_key
        if len(rows) < args["take"]:
            break
        args["after"] = rows[-1].cursor_key.hex
    return dict(
        items=results,
        after=None,
        rights=sorted(rights),
    )


@router.get("/{unit}/profiles/{identity}")
def profile(unit: str, identity: UUID, request: Request, db=Depends(get_db)):
    actor, company = authorize(db, request, unit)
    rights = rights_for(db, actor, unit)
    if "read" not in rights:
        raise HTTPException(403)
    row = one(db, company, unit, identity)
    data = project(
        db, row, actor, rights, Catalog(db, unit) if row.specialties else None
    )
    if not data:
        raise HTTPException(404)
    data["summary"] = row.summary
    if "audit" in rights:
        data["history"] = (
            db.execute(
                text(
                    """select p.version,p.revision_id,p.display_name,p.headline,p.summary,
           p.created_at, e.state,e.reason,e.created_at as decided_at,e.actor from talent_profiles p
           left join talent_events e on p.id=e.profile_id where p.employee_id=:employee and p.unit_id=:unit
           order by p.version desc,e.seq desc limit 100"""
                ),
                dict(employee=row.employee_id, unit=unit),
            )
            .mappings()
            .all()
        )
    # No raw assessments, prompts, reviewer notes or unrelated certificates.
    # Reuse the exact live Academy result projected above. A second time
    # check could disagree across the expiration boundary within one response.
    statuses = {
        pin["certificate"]: item["status"]
        for pin, item in zip(row.specialties, data["specialties"], strict=True)
    }
    metadata = (
        []
        if not statuses
        else db.execute(
            text("""
        select c.id, c.created_at, c.valid_until
        from academy_certificates c
        join academy_enrollments n on n.id=c.enrollment_id
        where c.unit_id=:unit and n.employee_revision_id=:revision
          and c.id in (select value->>'certificate' from jsonb_array_elements(cast(:pins as jsonb)))
        order by c.created_at desc,c.id
    """),
            dict(unit=unit, revision=row.revision_id, pins=json.dumps(row.specialties)),
        ).mappings()
    )
    data["certificates"] = [dict(c, status=statuses[c.id]) for c in metadata]
    data["training"] = (
        db.execute(
            text(
                """select t.created_at,t.phase
        from academy_enrollments a join academy_activities t on t.enrollment_id=a.id
        where a.employee_revision_id=:r and a.unit_id=:u order by a.created_at desc,t.created_at desc limit 50"""
            ),
            dict(r=row.revision_id, u=unit),
        )
        .mappings()
        .all()
    )
    return data


@router.get("/{unit}/jobs")
def jobs(unit: str, request: Request, after: UUID | None = None, db=Depends(get_db)):
    actor, company = authorize(db, request, unit)
    catalog = Catalog(db, unit)
    rows = (
        db.execute(
            text("""select j.id,j.version,j.snapshot,job.archived,f.name_ar,f.name_en,
        d.description_ar,d.description_en from job_revisions j join professional_jobs job on job.id=j.job_id
        join job_families f on f.id=job.family_id left join talent_descriptions d on d.job_revision_id=j.id
        where j.unit_id=:unit and job.unit_id=:unit and f.unit_id=:unit and j.company_id=:company
        and j.id>:after order by j.id limit 26"""),
            dict(unit=unit, company=company, after=str(after or "")),
        )
        .mappings()
        .all()
    )
    items = []
    for r in rows[:25]:
        requirements = []
        for code in r.snapshot.get("competencies", []):
            status, link = catalog.mapping("Job", r.id, 0, code)
            if link:
                body = catalog.rows[link.target_id].body
                requirements.append(
                    dict(
                        id=link.target_id,
                        name_ar=body["name_ar"],
                        name_en=body["name_en"],
                        level=link.body["level"],
                        mandatory=body["mandatory"],
                    )
                )
            else:
                requirements.append(dict(status=status))
        items.append(
            dict(
                id=r.id,
                version=r.version,
                archived=r.archived,
                family_ar=r.name_ar,
                family_en=r.name_en,
                description_ar=r.description_ar,
                description_en=r.description_en,
                requirements=requirements,
                **{
                    k: r.snapshot.get(k)
                    for k in (
                        "name_ar",
                        "name_en",
                        "level",
                        "responsibilities",
                        "qualifications_required",
                        "skills_required",
                    )
                },
            )
        )
    return dict(items=items, after=rows[24].id if len(rows) > 25 else None)


@router.post("/{unit}/jobs/{identity}", status_code=201)
def describe(
    unit: str, identity: UUID, p: Description, request: Request, db=Depends(get_db)
):
    actor, company = authorize(db, request, unit, "talent.catalog")
    if not db.scalar(
        text(
            "select 1 from job_revisions where unit_id=:unit and company_id=:company and id=:id"
        ),
        dict(unit=unit, company=company, id=str(identity)),
    ):
        raise HTTPException(404)
    return save(
        db,
        unit,
        actor,
        "description",
        str(identity),
        "insert into talent_descriptions values (:id,:actor,now(),:description_ar,:description_en)",
        dict(id=str(identity), actor=actor, **p.model_dump()),
    )
