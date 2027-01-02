"""Owner-only planning. No client-supplied actor or model credentials."""

from datetime import timedelta
from typing import Literal
from uuid import UUID
from fastapi import APIRouter, Depends, Request, HTTPException
from sqlalchemy import text
from pydantic import Field
from infrastructure.database.session import get_db
from infrastructure.database.models import utcnow
from core.workforce import builder as b, mandates as m
from core.placement import initial
from core.models.gateway import ModelGatewayError

router = APIRouter(prefix="/api/v1/workforce", tags=["workforce-builder"])


def actor(request: Request, db=Depends(get_db)):
    user = request.state.operator_id
    m.owner(db, user)
    return user


class Mandate(b.Strict):
    company_id: b.Word
    unit_id: b.Word
    risks: str = Field(min_length=5, max_length=500)
    restrictions: str = Field(min_length=5, max_length=500)
    days: int = Field(ge=1, le=90)
    mode: Literal["SoloOwnerGovernance", "EnterpriseGovernance"]
    scopes: list[
        Literal[
            "academy",
            "assessment",
            "certification",
            "registry",
            "talent",
            "recruitment",
            "placement",
            "runtime",
        ]
    ]


class Review(b.Strict):
    accept: bool | None = None
    quote: str | None = Field(default=None, max_length=400)
    action: Literal[
        "EvidenceReview",
        "Approve",
        "Review",
        "TechnicalReview",
        "FinalReview",
        "CertificationReview",
        "Retry",
        "Cancel",
        "Runtime",
        "RegistryReview",
        "RecruitmentReview",
        "SubmitProfile",
        "Publish",
        "Opening",
        "SubmitOpening",
        "ApproveOpening",
        "Match",
        "Add",
        "ShortlistReview",
        "Recommend",
        "Placement",
    ]
    reason: str = Field(min_length=5, max_length=300)
    digest: str = Field(pattern="^[a-f0-9]{64}$")
    mandate: str | None = None
    placement: initial.Initial | None = None
    expected: str | None = None


class ProfileApproval(b.Strict):
    unit_id: b.Word
    job_code: b.Code
    model: b.Word
    reason: str = Field(min_length=5, max_length=500)
    company_limit: int = Field(gt=0, le=500000)
    employee_limit: int = Field(gt=0, le=100000)
    task_limit: int = Field(gt=0, le=4096)
    rate: int = Field(default=0, ge=0, le=1000000000)
    company_cost: int = Field(default=0, ge=0, le=1000000000)
    employee_cost: int = Field(default=0, ge=0, le=1000000000)
    task_cost: int = Field(default=0, ge=0, le=1000000000)


@router.post("/model-lab/profiles")
def approve_profile(p: ProfileApproval, user=Depends(actor), db=Depends(get_db)):
    from core.models.profiles import approve

    identity = approve(
        db, user, p.unit_id, p.job_code, p.model, p.reason, p.model_dump()
    )
    db.commit()
    return {"id": identity}


@router.post("/model-lab/profiles/{identity}/revoke")
def revoke_profile(
    identity: UUID, p: b.w.Reason, user=Depends(actor), db=Depends(get_db)
):
    unit = db.scalar(
        text("select unit_id from runtime_profiles where id=:id"), dict(id=identity)
    )
    b.check(unit, "Unknown profile")
    b.wf.authorize(db, user, "resources.write", unit)
    db.execute(
        text(
            "insert into runtime_revocations values(:id,:actor,:reason,default) on conflict do nothing"
        ),
        dict(id=identity, actor=user, reason=p.reason),
    )
    db.commit()
    return {"revoked": True}


@router.get("/model-lab/resources")
def telemetry(user=Depends(actor)):
    from core.models.scheduler import resources

    try:
        return dict(free=resources())
    except ModelGatewayError:
        return dict(free=None)


@router.get("/model-lab")
def model_lab(user=Depends(actor), db=Depends(get_db)):
    from core.models.registry import registry, recommendations

    models = registry()
    try:
        active = b.wf.active_policy(db)["model_name"]
    except b.wf.ScopeDenied:
        active = None
    from core.models.providers import PROVIDERS
    from core.models.profiles import defaults
    from core.models.scheduler import resources

    try:
        free = resources()
    except ModelGatewayError:
        free = None
    profiles = (
        db.execute(
            text(
                """select p.id,p.unit_id,p.spec,p.job_code,r.profile is null as active,
        array(select distinct employee_id from employee_revisions where configuration->'runtime'->>'id'=p.id::text) as employees
        from runtime_profiles p left join runtime_revocations r on r.profile=p.id order by p.created_at desc"""
            )
        )
        .mappings()
        .all()
    )
    usage = (
        db.execute(
            text(
                """select u.profile,u.company,u.employee,u.task,u.reserved,r.model,r.input_tokens,r.output_tokens,
        r.duration_ms,coalesce(r.amount,u.amount) as cost,coalesce(r.estimated,true) as estimated
        from runtime_usage u left join runtime_receipts r using(execution) order by u.created_at desc limit 100"""
            )
        )
        .mappings()
        .all()
    )
    return dict(
        models=models,
        active=active,
        matrix=recommendations(models),
        templates=defaults(),
        providers=PROVIDERS,
        bindings=[
            dict(row)
            for row in db.execute(
                text(
                    """select e.unit_id,e.id as employee,r.id as revision,
            r.configuration->'agent'->>'model_name' as model,r.configuration->'agent'->>'name' as name,
            r.configuration->'runtime'->>'id' as profile,j.code as job
            from manufactured_employees e join employee_revisions r on e.id=r.employee_id
            join blueprint_revisions b on b.id=r.blueprint_revision_id
            join job_revisions jr on jr.id=b.job_revision_id join professional_jobs j on j.id=jr.job_id
            where not e.archived and not exists(select from employee_revisions later where later.previous_id=r.id)"""
                )
            ).mappings()
        ],
        free=free,
        profiles=[dict(r) for r in profiles],
        usage=[dict(r) for r in usage],
    )


@router.get("")
def index(user=Depends(actor), db=Depends(get_db)):
    def rows(q):
        return [dict(r) for r in db.execute(text(q), dict(a=user)).mappings()]

    return dict(
        companies=rows("select id,name from virtual_companies where status='Active'"),
        units=rows(
            "select id,name_ar,name_en from factory_units where not archived and kind in ('department','team')"
        ),
        revisions=rows(
            """select r.id,r.unit_id,r.configuration->'agent'->>'name' as name from employee_revisions r
          join manufactured_employees e on e.id=r.employee_id where not e.archived and not e.suspended and r.state='TechnicallyValidated'
          and not exists(select from employee_revisions newer where newer.previous_id=r.id)"""
        ),
        mandates=rows(
            """select *, expires>clock_timestamp() as live from (select distinct on(unit_id,company_id) * from owner_mandates order by unit_id,company_id,seq desc) latest where actor=:a"""
        ),
        bindings=rows(
            """select b.id,b.company_id,p.title as name,b.blueprint_id from mobility_bindings b join positions p on p.id=b.position_id
          where not exists(select from mobility_bindings n where n.position_id=b.position_id and n.created_at>b.created_at)"""
        ),
        centers=rows(
            "select id,company_id,name,allocated_budget-reserved_budget as available from company_cost_centers where status='Active'"
        ),
        plans=rows(
            "select id,digest,created_at,body->'demand'->>'needs' as name from workforce_records where kind='Preview' and actor=:a order by created_at desc limit 100"
        ),
    )


@router.post("/mandates")
def mandate(p: Mandate, user=Depends(actor), db=Depends(get_db)):
    b.wf.authorize(db, user, "foundry.design", p.unit_id)
    b.check(
        (p.mode == "EnterpriseGovernance") == (not p.scopes)
        and len(set(p.scopes)) == len(p.scopes),
        "Explicit scopes required",
    )
    b.check(
        db.scalar(
            text("select id from virtual_companies where id=:c and status='Active'"),
            dict(c=p.company_id),
        ),
        "Company unavailable",
    )
    row = (
        db.execute(
            text(
                """insert into owner_mandates(actor,company_id,unit_id,risks,restrictions,expires,mode,scopes)
      values(:a,:company_id,:unit_id,:risks,:restrictions,:expires,:mode,:scopes) returning *"""
            ),
            dict(p.model_dump(), a=user, expires=utcnow() + timedelta(days=p.days)),
        )
        .mappings()
        .one()
    )
    db.commit()
    return dict(row)


@router.post("/plans")
def preview(p: b.Demand, user=Depends(actor), db=Depends(get_db)):
    try:
        row = b.preview(db, user, p)
    except ModelGatewayError:
        raise HTTPException(503, "Local planner unavailable") from None
    db.commit()
    return dict(row)


@router.get("/plans/{identity}")
def details(identity: UUID, user=Depends(actor), db=Depends(get_db)):
    p = b.plan(db, user, identity)
    from core.workforce.preflight import report
    return dict(
        preflight=report(db, p),
        plan=dict(p),
        slots=[
            dict(x, expected=b.wf.digest([x.stage, x.details]))
            for x in db.execute(
                text("select * from workforce_queue where plan=:p order by slot"),
                dict(p=identity),
            ).mappings()
        ],
    )


def registry_step(db, request, plan, s, reason):
    """Propose mappings only when each legacy skill has a unique Academy counterpart."""
    from apps.api.routers import governance as api
    from core.governance import schemas as g, service
    from uuid import uuid4

    u = plan.unit_id
    pins = s["pins"]
    jr = db.get(b.JobRevision, pins["job"])
    skills = jr.snapshot.get("competencies", [])
    if not skills:
        return False
    fw = db.get(b.AcademyRevision, pins["framework"])
    catalog = service.Catalog(db, u)
    pending = s.pop("registry_review", None)
    if pending:
        for item in pending:
            row = catalog.rows[item["id"]]
            if catalog.state(row) == "Approved":
                continue
            b.check(
                catalog.state(row) == item["state"] and row.digest == item["digest"],
                "Registry version changed",
            )
            api.decide(
                u,
                row.id,
                g.Transition(
                    digest=row.digest,
                    request_id=uuid4(),
                    state="PendingReview" if item["state"] == "Draft" else "Approved",
                    reason=reason,
                ),
                request,
                db,
            )
            db.flush()
        catalog = service.Catalog(db, u)
    review = []

    def propose(payload):
        body = payload.model_dump(mode="json")
        versions = catalog.keys.get((payload.kind, service.key_of(body)), [])
        if versions:
            row = max(versions, key=lambda v: v.version)
            if catalog.active(row.id, row.kind):
                return row.id
            b.check(
                catalog.state(row) in ("Draft", "PendingReview"),
                "Registry requires manual review",
            )
            ref = dict(
                id=row.id, digest=row.digest, state=catalog.state(row), spec=row.body
            )
        else:
            ref = api.create(u, payload, request, db)
            db.flush()
            ref.update(state="Draft", spec=body)
        review.append(ref)
        return None

    pairs = []
    for skill in skills:
        found = [
            v
            for v in fw.snapshot["competencies"]
            if v["description"] == skill or v["code"] == skill
        ]
        if len(found) != 1:
            # Never map by position or approximate text. The advanced registry can resolve this explicitly.
            _, link = catalog.mapping("Job", jr.id, 0, skill)
            b.check(link, "Explicit professional mapping required in registry")
            continue
        case = found[0]
        _, job = catalog.mapping("Job", jr.id, 0, skill)
        _, exam = catalog.mapping("Academy", fw.id, 0, case["code"])
        if not job or not exam:
            pairs.append((skill, case, job, exam))
    if not pairs:
        return False
    name = dict(
        namespace="workforce",
        code="job-" + jr.id,
        name_ar=jr.snapshot["name_ar"][:120],
        name_en=jr.snapshot["name_en"][:120],
        description="Professional requirements for reviewed job " + jr.id,
        domain="Professional qualification",
    )
    framework = propose(g.Framework(request_id=uuid4(), kind="Framework", **name))
    if framework:
        for idx, (skill, case, job, exam) in enumerate(pairs):
            existing = job or exam
            level = existing.body["level"] if existing else "L2 Practitioner"
            target = (
                existing.target_id
                if existing
                else propose(
                    g.Competency(
                        request_id=uuid4(),
                        kind="Competency",
                        framework_id=framework,
                        level=level,
                        evidence_type=case["evidence_type"],
                        criteria=case["criterion"],
                        critical_failure="Missing or failed required evidence",
                        **dict(
                            name,
                            code="skill-" + b.wf.digest(skill)[:24],
                            name_ar=skill[:120],
                            name_en=skill[:120],
                        ),
                    )
                )
            )
            if not target:
                continue
            for origin, identity, legacy, link in (
                ("Job", jr.id, skill, job),
                ("Academy", fw.id, case["code"], exam),
            ):
                if not link:
                    propose(
                        g.Mapping(
                            request_id=uuid4(),
                            kind="Mapping",
                            origin=origin,
                            origin_id=identity,
                            legacy=legacy,
                            target_id=target,
                            level=level,
                            justification=reason,
                        )
                    )
    if review:
        s["registry_review"] = review
        return True
    return False


def advance(db, request, user, plan, s, stage, p):
    """Reuse the same human decision endpoints in one outer transaction."""
    from apps.api.routers import talent, recruitment
    from uuid import uuid4

    unit = plan.unit_id
    r = s["role"]
    db.info["workforce_atomic"] = True
    cert = db.get(b.AcademyCertificate, s["certificate"])
    b.check(
        cert and b.academy.certificate_state(db, cert) == "Qualified",
        "Current certificate required",
    )
    if cert.owner_mandate:
        b.check(
            cert.owner_mandate == p.mandate
            and request.headers.get("X-Owner-Mandate") == p.mandate,
            "Solo scope mismatch",
        )
        grant = m.authorize(
            db,
            user,
            unit,
            (
                "talent"
                if stage
                in ("RecruitmentReview", "SubmitProfile", "Publish", "RegistryReview")
                else "recruitment"
            ),
            cert.id,
            p.reason,
            p.mandate,
        )
        b.check(grant.company_id == plan.company_id, "Company mismatch")
    if stage in ("RecruitmentReview", "RegistryReview"):
        if registry_step(db, request, plan, s, p.reason):
            return "RegistryReview"
        if stage == "RegistryReview":
            return "RecruitmentReview"
        profile = talent.create(
            unit,
            talent.Profile(
                revision_id=s["revision"],
                display_name=r["name_en"][:120],
                headline=r["name_ar"][:160],
                summary="; ".join(r["responsibilities"])[:500],
                certificates=[cert.id],
            ),
            request,
            db,
        )
        s["profile"] = profile["id"]
        return "SubmitProfile"
    if stage in ("SubmitProfile", "Publish"):
        publish = stage == "Publish"
        talent.decide(
            unit,
            UUID(s["profile"]),
            talent.Decision(
                seq=int(publish),
                state="Published" if publish else "PendingReview",
                reason=p.reason,
            ),
            request,
            db,
        )
        return "Opening" if publish else "Publish"
    if stage == "Opening":
        opening = recruitment.create(
            unit,
            recruitment.Opening(
                key=uuid4(),
                count=1,
                reason=p.reason,
                blueprint=s["pins"]["blueprint"],
                programs=[s["pins"]["program"]],
                expires=utcnow() + timedelta(days=7),
            ),
            request,
            db,
        )
        s["recommendation"] = opening["id"]
        return "SubmitOpening"
    sequence = [
        "SubmitOpening",
        "ApproveOpening",
        "Match",
        "Add",
        "ShortlistReview",
        "Recommend",
    ]
    i = sequence.index(stage)
    action = ["Submit", "Approve", "Match", "Add", "Review", "Recommend"][i]
    recruitment.action(
        unit,
        UUID(s["recommendation"]),
        recruitment.Action(
            key=uuid4(),
            seq=i,
            kind=action,
            profile=s["profile"] if action == "Add" else None,
            reason=p.reason,
        ),
        request,
        db,
    )
    return "Placement" if i == 5 else sequence[i + 1]


@router.post("/plans/{identity}/{slot}")
def decide(
    identity: UUID,
    slot: int,
    p: Review,
    request: Request,
    user=Depends(actor),
    db=Depends(get_db),
):
    plan = b.plan(db, user, identity)
    if slot == 0 and p.action == "Approve":
        b.approve(db, user, identity, p.digest, p.reason)
        db.commit()
        return {"approved": True}
    row = db.execute(
        text("select * from workforce_queue where plan=:p and slot=:n for update"),
        dict(p=identity, n=slot),
    ).first()
    b.check(
        row and p.digest == plan.digest and row.stage not in ("Cancelled", "Active"),
        "Stale or closed slot",
    )
    if p.action in (
        "EvidenceReview",
        "Review",
        "RegistryReview",
        "FinalReview",
        "CertificationReview",
        "TechnicalReview",
        "Retry",
        "Cancel",
    ):
        b.check(
            p.expected == b.wf.digest([row.stage, row.details]),
            "Refresh this exact review before deciding",
        )
    s = row.details
    s["slot"] = slot
    stage = "Ready"
    d = b.Demand.model_validate(plan.body["demand"])
    if p.action == "Cancel":
        b.check(row.stage != "Placed", "Use governed suspension for a placement")
        if row.stage == "Running":
            from core.orchestration.lifecycle import request_cancellation

            task = db.get(b.Task, s["tasks"][-1])
            b.check(
                task
                and task.status
                not in ("WaitingApproval", "Cancelled", "Completed", "Failed"),
                "Review current task first",
            )
            request_cancellation(db, task)
        stage = "Cancelled"
    elif p.action == "Retry":
        b.check(row.stage == "Failed", "No failure")
        s.pop("error", None)
    else:
        b.check(
            (row.stage == p.action or row.stage == "Placed" and p.action == "Runtime")
            and b.bounds(db, user, d) == plan.body["model"],
            "Invalid stage or model",
        )
        if p.mandate:
            b.check(
                db.scalar(
                    text(
                        """select exists(select from owner_mandates where id::text=:m and unit_id=:u
              and company_id=:c and actor=:a and mode='SoloOwnerGovernance' and expires>clock_timestamp()
              and not exists(select from owner_mandates later where later.unit_id=:u and later.company_id=:c and later.seq>owner_mandates.seq))"""
                    ),
                    dict(m=p.mandate, u=plan.unit_id, c=plan.company_id, a=user),
                ),
                "Invalid mandate for plan",
            )
        db.info["owner_mandate"] = p.mandate
        if p.action == "Review":
            r = s["review"]
            cls = b.BlueprintRevision if r["kind"] == "Blueprint" else b.AcademyRevision
            value = db.get(cls, r["id"], with_for_update=True)
            if value.state != "Approved":
                b.check(value.state == r["state"], "Refresh review")
                args = dict(
                    decision="PendingReview" if value.state == "Draft" else "Approved",
                    reason=p.reason,
                    digest=r["digest"],
                )
                if cls == b.BlueprintRevision:
                    b.wf.review_blueprint(db, user, value, b.w.Review(**args))
                else:
                    b.academy.review(db, user, value, b.a.DefinitionReview(**args))
            del s["review"]
        elif p.action == "EvidenceReview":
            from core.workforce.qualification import review

            stage = review(db, plan, s, p, user)
        elif p.action == "TechnicalReview":
            rev = db.get(b.EmployeeRevision, s["revision"], with_for_update=True)
            b.reserve(
                db, plan, s, d, rev.configuration["limits"]["max_tokens_per_task"]
            )
            v = b.wf.start_validation(
                db, user, rev, b.w.ValidationInput(reason=p.reason, digest=rev.digest)
            )
            s["tasks"].append(v.task_id)
            stage = "Running"
        elif p.action in ("FinalReview", "CertificationReview"):
            enrollment = db.get(
                b.AcademyEnrollment, s["enrollment"], with_for_update=True
            )
            if p.action == "FinalReview":
                b.reserve(
                    db,
                    plan,
                    s,
                    d,
                    db.get(b.AcademyRevision, enrollment.program_id).snapshot[
                        "task_token_cap"
                    ],
                )
                x = b.academy.start(
                    db, user, enrollment, b.a.Start(reason=p.reason, **s["next"])
                )
                s["tasks"].append(x.task_id)
                stage = "Running"
            else:
                cert = b.academy.certify(
                    db,
                    user,
                    enrollment,
                    b.a.Certify(reason=p.reason, evidence_ids=s["manifest"]),
                )
                s.update(
                    certificate=cert.id,
                    governance=(
                        "SoloOwnerGovernance"
                        if cert.owner_mandate
                        else "EnterpriseGovernance"
                    ),
                )
                stage = "RecruitmentReview"
        elif p.action == "Placement":
            ip = p.placement
            b.check(
                ip
                and ip.employee == s["employee"]
                and ip.revision == s["revision"]
                and ip.company == plan.company_id
                and ip.recommendation == s["recommendation"]
                and ip.mandate == p.mandate,
                "Placement plan mismatch",
            )
            s["agreement"] = initial.place(db, user, ip).id
            stage = "Placed"
        elif p.action == "Runtime":
            initial.activate(db, user, s["agreement"], p.mandate, p.reason)
            stage = "Active"
        else:
            stage = advance(db, request, user, plan, s, row.stage, p)
        s["completed"].append(row.stage)
    m.record(
        db,
        user,
        d.unit_id,
        d.company_id,
        "Decision",
        dict(p.model_dump(mode="json"), slot=slot),
        identity,
    )
    b.save(db, plan, s, stage)
    db.commit()
    return dict(stage=stage)


@router.post("/initial")
def first(p: initial.Initial, user=Depends(actor), db=Depends(get_db)):
    try:
        result = initial.place(db, user, p)
        db.commit()
        return dict(
            agreement=result.id, runtime=False, authority="InitialFactoryPlacement"
        )
    except (ValueError, PermissionError):
        raise HTTPException(409, "Initial placement checks failed") from None


class RuntimeDecision(b.Strict):
    accept: bool | None = None
    quote: str | None = Field(default=None, max_length=400)
    action: Literal["EvidenceReview", "Runtime"]
    reason: str = Field(min_length=5, max_length=300)
    mandate: b.Word


@router.post("/runtime/{agreement}")
def runtime(
    agreement: str, p: RuntimeDecision, user=Depends(actor), db=Depends(get_db)
):
    b.check(p.action == "Runtime" and p.mandate, "Explicit runtime authority required")
    try:
        result = initial.activate(db, user, agreement, p.mandate, p.reason)
        db.commit()
        return dict(runtime=result.runtime_activation_authorized)
    except (ValueError, PermissionError):
        raise HTTPException(409, "Runtime checks failed") from None


class DraftEdit(b.Strict):
    digest: str
    index: int = Field(ge=0, lt=50)
    training: str = Field(min_length=10, max_length=180)
    context: str = Field(min_length=10, max_length=450)


@router.post("/drafts/{identity}")
def revise(identity: UUID, edit: DraftEdit, user=Depends(actor), db=Depends(get_db)):
    current = b.plan(db, user, identity)
    body = current.body
    b.check(
        current.digest == edit.digest
        and edit.index < len(body["roles"])
        and not db.scalar(
            text(
                "select exists(select from workforce_records where parent=:id and kind='Approved')"
            ),
            dict(id=identity),
        ),
        "Only the current unapproved preview can be edited",
    )
    entry = body["roles"][edit.index]
    b.check(
        not entry["pins"]["assessment"]
        and edit.training.casefold() != edit.context.casefold(),
        "Create a separate curriculum with distinct cases",
    )
    entry["role"]["training"] = edit.training
    entry["role"]["exam"] = edit.context[:180]
    entry["case_context"] = edit.context
    b.Role.model_validate(entry["role"])
    body["previous_preview"] = str(identity)
    new = m.record(
        db, user, current.unit_id, current.company_id, "Preview", body, identity
    )
    db.commit()
    return dict(new)
