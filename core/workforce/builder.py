"""Reviewable, bounded plans. Only the domain services create real employees."""

import json
from typing import Annotated, Literal
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import text
from core.factory.models import FactoryBudget
from core.models.gateway import ModelGateway
from core.workforce import service as wf, schemas as w
from core.workforce.models import (
    JobFamily,
    ProfessionalJob,
    JobRevision,
    JobBlueprint,
    BlueprintRevision,
    EmployeeRevision,
    ManufacturedEmployee,
)
from core.academy import professional as pro
from core.academy import service as academy, schemas as a
from core.academy.models import AcademyRevision, AcademyEnrollment, AcademyCertificate
from core.workforce.mandates import owner, record
from infrastructure.database.models import Task, User, VirtualCompany

Word = Annotated[str, Field(min_length=2, max_length=180)]
Code = Annotated[str, Field(pattern=r"^[a-z0-9_-]{2,80}$")]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class Demand(Strict):
    runtime_id: str | None = Field(default=None, pattern=r"^[a-f0-9-]{36}$")
    selected_model: Word | None = None
    unit_id: Word
    company_id: Word
    business: Word
    needs: str = Field(min_length=5, max_length=2000)
    departments: list[Word] = Field(min_length=1, max_length=30)
    count: int = Field(ge=1, le=500)
    tokens: int = Field(ge=8192, le=100000000)
    concurrency: int = Field(ge=1, le=16)
    gpu_slots: int = Field(ge=1, le=16)
    autonomy: Literal["restricted", "supervised"]
    resume_revision: Word | None = None
    requalify: bool = False
    context: str = Field(default="", max_length=450)


class Role(Strict):
    department: Word
    family: Code
    code: Code
    blueprint: Code
    name_ar: Word
    name_en: Word
    count: int = Field(ge=1, le=500)
    responsibilities: list[Word] = Field(min_length=1, max_length=10)
    competencies: list[Word] = Field(min_length=1, max_length=10)
    requirements: Word
    training: Word
    exam: Word
    criterion: Word


class Proposal(Strict):
    roles: list[Role] = Field(min_length=1, max_length=50)


def check(ok, message):
    if not ok:
        raise HTTPException(409, message)


def bounds(db, actor, demand):
    unit = wf.authorize(db, actor, "foundry.design", demand.unit_id)
    company = db.get(VirtualCompany, demand.company_id)
    check(
        company and company.status == "Active" and unit.kind in ("team", "department"),
        "Inactive scope",
    )
    budgets = (
        db.query(FactoryBudget)
        .filter(FactoryBudget.unit_id.in_(wf.factory.ancestors(db, unit.id)))
        .all()
    )
    check(
        budgets
        and demand.concurrency <= demand.gpu_slots
        and all(
            demand.concurrency <= b.concurrency_limit
            and demand.gpu_slots <= b.concurrency_limit
            and demand.tokens <= b.token_limit
            for b in budgets
        ),
        "Resource ceiling exceeded",
    )
    check(
        not getattr(demand, "runtime_id", None)
        or (not demand.resume_revision and not demand.selected_model),
        "Profile applies only to new employees",
    )
    policy = wf.active_policy(db)
    check(
        demand.selected_model is None
        or (
            not demand.resume_revision and demand.selected_model == policy["model_name"]
        ),
        "Selection requires the active policy and a new employee",
    )
    return policy


def pin(db, actor, demand, role, policy):
    if demand.runtime_id:
        from core.models.profiles import resolve

        resolve(db, demand.runtime_id, demand.unit_id, role.code)
    u = demand.unit_id
    family = db.query(JobFamily).filter_by(unit_id=u, code=role.family).first()
    job = db.query(ProfessionalJob).filter_by(unit_id=u, code=role.code).first()
    bp = db.query(JobBlueprint).filter_by(unit_id=u, code=role.blueprint).first()
    check(not family or not family.archived, "Archived family")
    check(
        not job or family and not job.archived and job.family_id == family.id,
        "Job family conflict",
    )
    jr = (
        db.query(JobRevision)
        .filter_by(job_id=job.id)
        .order_by(JobRevision.version.desc())
        .first()
        if job
        else None
    )
    br = (
        db.query(BlueprintRevision)
        .filter_by(blueprint_id=bp.id, state="Approved")
        .order_by(BlueprintRevision.version.desc())
        .first()
        if bp
        else None
    )
    if bp:
        check(
            br
            and jr
            and br.job_revision_id == jr.id
            and br.snapshot["model_name"] == policy["model_name"],
            "Unapproved or incompatible blueprint",
        )
        wf.check_blueprint(db, br)
        check(
            br.snapshot["autonomy"] == demand.autonomy
            or br.snapshot["autonomy"] == "restricted",
            "Autonomy mismatch",
        )
    assessment = (
        db.query(AcademyRevision)
        .filter_by(
            blueprint_revision_id=br.id, unit_id=u, kind="Assessment", state="Approved"
        )
        .order_by(AcademyRevision.created_at.desc())
        .first()
        if br
        else None
    )
    if demand.resume_revision:
        existing = (
            db.query(AcademyEnrollment)
            .filter_by(employee_revision_id=demand.resume_revision)
            .order_by(AcademyEnrollment.created_at.desc())
            .first()
        )
        if existing:
            assessment = db.get(AcademyRevision, existing.assessment_id)
    if demand.requalify or (assessment and not assessment.code.startswith("pro-")):
        assessment = None
    if assessment:
        academy.definition_live(db, assessment)
    return dict(
        family=family.id if family else None,
        job=jr.id if jr else None,
        blueprint=br.id if br else None,
        blueprint_digest=br.digest if br else None,
        references=br.snapshot["reference_ids"] if br else [],
        framework=assessment.framework_id if assessment else None,
        program=assessment.program_id if assessment else None,
        assessment=assessment.id if assessment else None,
    )


def capacity(db, d, ceiling):
    from core.factory.models import FactoryPeriod
    from core.factory.resources import active_executions
    from infrastructure.database.models import utcnow
    from sqlalchemy.dialects.postgresql import insert

    month = utcnow().strftime("%Y-%m")
    periods = []
    for budget in (
        db.query(FactoryBudget)
        .filter(FactoryBudget.unit_id.in_(wf.factory.ancestors(db, d.unit_id)))
        .order_by(FactoryBudget.unit_id)
        .with_for_update()
    ):
        identity = budget.unit_id + ":" + month
        db.execute(
            insert(FactoryPeriod)
            .values(
                id=identity,
                unit_id=budget.unit_id,
                period=month,
                consumed=0,
                reserved=0,
                tools=0,
                active=0,
            )
            .on_conflict_do_nothing()
        )
        period = db.get(FactoryPeriod, identity, with_for_update=True)
        check(
            active_executions(db, budget.unit_id)
            < min(budget.concurrency_limit, d.gpu_slots)
            and period.consumed + period.reserved + ceiling <= budget.token_limit,
            "Planner capacity exhausted",
        )
        periods.append(period)
    return periods


def preview(db, actor, d):
    owner(db, actor)
    policy = bounds(db, actor, d)
    used = 0
    technical = None
    check(
        not d.requalify or d.resume_revision,
        "Choose a validated employee for requalification",
    )
    previous = []
    if d.resume_revision:
        rev = wf.row(db, EmployeeRevision, d.resume_revision, actor)
        emp = db.get(ManufacturedEmployee, rev.employee_id)
        check(
            d.count == 1
            and rev.unit_id == d.unit_id
            and rev.state == "TechnicallyValidated"
            and wf.latest_revision(db, emp).id == rev.id
            and not emp.suspended
            and not emp.archived,
            "Current validated revision required",
        )
        from core.workforce.models import TechnicalValidation

        validation = (
            db.query(TechnicalValidation)
            .filter_by(employee_revision_id=rev.id)
            .order_by(TechnicalValidation.created_at.desc())
            .first()
        )
        check(
            validation
            and validation.state == "Passed"
            and validation.finalized_at
            and validation.result.get("checks")
            and all(validation.result["checks"].values()),
            "Verified technical evidence required",
        )
        technical = dict(
            id=validation.id,
            revision=rev.id,
            checks=validation.result["checks"],
            state="Passed",
        )
        br = wf.current_configuration(db, rev)
        jr = db.get(JobRevision, br.job_revision_id)
        job = db.get(ProfessionalJob, jr.job_id)
        previous = [
            x.id
            for x in db.query(AcademyEnrollment)
            .filter_by(employee_revision_id=rev.id)
            .order_by(AcademyEnrollment.created_at)
        ]
        check(not d.requalify or previous, "No prior enrollment")
        role = Role(
            department=d.departments[0],
            family=db.get(JobFamily, job.family_id).code,
            code=job.code,
            blueprint=db.get(JobBlueprint, br.blueprint_id).code,
            name_ar=jr.snapshot["name_ar"],
            name_en=jr.snapshot["name_en"],
            count=1,
            responsibilities=jr.snapshot["responsibilities"],
            competencies=jr.snapshot["competencies"]
            or jr.snapshot["future_b4_criteria"],
            requirements=jr.snapshot["level"],
            training="Explain the evidence, cost and escalation procedure for "
            + jr.snapshot["name_en"],
            exam="Resolve a capacity shortfall and defend the decision for "
            + jr.snapshot["name_en"],
            criterion="Justify feasible action, quantify constraints and escalate to the owner",
        )
        proposal = Proposal(roles=[role])
    else:
        catalog = db.execute(
            text(
                """select f.code,j.code,b.code from job_blueprints b join blueprint_revisions r on r.blueprint_id=b.id
          join job_revisions v on v.id=r.job_revision_id join professional_jobs j on j.id=v.job_id
          join job_families f on f.id=j.family_id where r.state='Approved' and b.unit_id=:u limit 60"""
            ),
            dict(u=d.unit_id),
        ).all()
        from core.agents.budget import estimate_tokens

        check(
            db.scalar(text("select pg_try_advisory_xact_lock(67268001)")),
            "Planner busy",
        )
        system = (
            "Propose a team matching the requested total count exactly. "
            "Use the supplied department names verbatim. Write real bilingual job titles, "
            "distinct training and exam scenarios, and a concrete evidence criterion. "
            "Use only lowercase ASCII slugs for family, code and blueprint. "
            "Reuse compatible catalog codes. Return only JSON matching the schema. "
            "Do not grant permissions or call tools."
        )
        prompt = json.dumps(
            dict(
                demand=d.model_dump(
                    exclude={"company_id", "unit_id", "resume_revision"}
                ),
                catalog=[list(row) for row in catalog],
            ),
            ensure_ascii=False,
        )
        schema = Proposal.model_json_schema()
        properties = schema["$defs"]["Role"]["properties"]
        properties["department"] = {"type": "string", "enum": d.departments}
        if d.runtime_id:
            code = db.scalar(
                text(
                    """select job_code from runtime_profiles p where id=:id and unit_id=:unit
                and not exists(select from runtime_revocations where profile=p.id)"""
                ),
                dict(id=d.runtime_id, unit=d.unit_id),
            )
            check(code, "Unapproved runtime profile")
            properties["code"] = {"type": "string", "enum": [code]}
        properties["count"]["maximum"] = d.count
        schema["properties"]["roles"]["maxItems"] = min(d.count, 50)
        limit = min(4096, d.tokens // 2)
        ceiling = estimate_tokens(system + prompt + json.dumps(schema)) + limit
        check(ceiling <= d.tokens, "Planner request over budget")
        periods = capacity(db, d, ceiling)
        reply = ModelGateway().generate(
            provider="ollama",
            model=policy["model_name"],
            system_prompt=system,
            user_prompt=prompt,
            max_output_tokens=limit,
            schema=schema,
        )
        used = reply.prompt_tokens + reply.completion_tokens
        check(used > 0, "Missing usage")
        for period in periods:
            period.consumed += used
        record(
            db,
            actor,
            d.unit_id,
            d.company_id,
            "PlannerUsage",
            dict(tokens=used, model=policy["model_name"]),
        )
        db.commit()
        check(used <= ceiling, "Planner overrun")
        try:
            proposal = Proposal.model_validate_json(reply.content)
        except ValidationError:
            raise HTTPException(
                422, "Invalid model proposal. No manufacturing authorized."
            ) from None
    check(
        sum(r.count for r in proposal.roles) == d.count
        and len({r.blueprint for r in proposal.roles}) == len(proposal.roles),
        "Headcount or duplicate role",
    )
    rows = []
    estimate = used
    for role in proposal.roles:
        check(
            role.department in d.departments
            and role.exam.casefold() != role.training.casefold(),
            "Unknown department or repeated exam",
        )
        pins = pin(db, actor, d, role, policy)
        if d.resume_revision:
            check(
                pins["blueprint"] == rev.blueprint_revision_id,
                "Historical validation cannot be repinned",
            )
        technical_cap = (
            0
            if d.resume_revision
            else (
                db.get(BlueprintRevision, pins["blueprint"]).snapshot["limits"][
                    "max_tokens_per_task"
                ]
                if pins["blueprint"]
                else 8192
            )
        )
        check(
            len(set(x.casefold() for x in role.competencies)) == len(role.competencies),
            "Repeated competency",
        )
        n = len(role.competencies)
        course_cap = (1 + 2 * n) * 8192 + n * pro.CAP
        if pins["program"]:
            course = db.get(AcademyRevision, pins["program"]).snapshot
            exam = db.get(AcademyRevision, pins["assessment"]).snapshot
            course_cap = (1 + len(course["exercises"]) + len(exam["tests"])) * course[
                "task_token_cap"
            ]
            if db.get(AcademyRevision, pins["assessment"]).code.startswith("pro-"):
                course_cap += len(exam["tests"]) * pro.CAP
        estimate += role.count * (course_cap + technical_cap)
        rows.append(
            dict(
                role=role.model_dump(),
                previous=previous,
                format=pro.VERSION,
                pins=pins,
                tools=[],
                permissions=["Analyze"],
                new=[
                    k
                    for k in (
                        "family",
                        "job",
                        "blueprint",
                        "framework",
                        "program",
                        "assessment",
                    )
                    if not pins[k]
                ],
            )
        )
    check(estimate <= d.tokens, "Plan exceeds token allowance")
    from core.factory.models import FactoryPrice
    from infrastructure.database.models import utcnow

    runtime = rev.configuration.get("runtime") if d.resume_revision else None
    if d.runtime_id:
        from core.models.profiles import resolve

        runtime = resolve(db, d.runtime_id, d.unit_id, proposal.roles[0].code)
    price = (
        db.query(FactoryPrice)
        .filter(
            FactoryPrice.provider == "ollama",
            FactoryPrice.model
            == (runtime["spec"]["model"] if runtime else policy["model_name"]),
            FactoryPrice.valid_from <= utcnow(),
        )
        .order_by(FactoryPrice.valid_from.desc(), FactoryPrice.id)
        .first()
    )
    cost = (
        dict(
            currency=price.currency,
            upper_bound=str(
                estimate * max(price.input_price, price.output_price) / price.per_tokens
            ),
            source_id=price.id,
        )
        if price
        else None
    )
    return record(
        db,
        actor,
        d.unit_id,
        d.company_id,
        "Preview",
        dict(
            demand=d.model_dump(),
            roles=rows,
            model=policy,
            **({"runtime": runtime} if runtime else {}),
            cost=cost,
            technical=technical,
            estimated_tokens=estimate,
            planner_tokens=used,
        ),
    )


def plan(db, actor, identity):
    row = (
        db.execute(
            text(
                "select * from workforce_records where id=:i and actor=:a and kind='Preview' for update"
            ),
            dict(i=identity, a=actor),
        )
        .mappings()
        .first()
    )
    check(row, "Missing owner plan")
    return row


def planned_course(db, d, role, s):
    remedy = ""
    if d.requalify:
        old = db.get(AcademyEnrollment, s["previous"][-1])
        old_framework = db.get(
            AcademyRevision,
            db.get(AcademyRevision, old.program_id).framework_id,
        )
        missing = {x["code"] for x in academy.gaps(db, old) if not x["passed"]}
        missed = [
            x["description"]
            for x in old_framework.snapshot["competencies"]
            if x["code"] in missing
        ]
        remedy = (
            "Corrective rehearsal: "
            + ", ".join(missed)
            + "; demonstrate the calculation and justify each decision."
        )
    return pro.curriculum(
        role,
        len(s.get("previous", [])),
        s.get("case_context") or d.context or (d.business + " · " + role.exam),
        remedy,
    )


def approve(db, actor, identity, digest, reason):
    owner(db, actor)
    p = plan(db, actor, identity)
    check(p.digest == digest, "Plan changed")
    if db.scalar(
        text("select 1 from workforce_records where parent=:p and kind='Approved'"),
        dict(p=p.id),
    ):
        return
    d = Demand.model_validate(p.body["demand"])
    policy = bounds(db, actor, d)
    check(policy == p.body["model"], "Model changed")
    from core.workforce.preflight import report
    result = report(db, p)
    if result:
        check(result["ok"], result["error"] or "Preflight failed")
    record(
        db,
        actor,
        p.unit_id,
        p.company_id,
        "Approved",
        dict(digest=digest, reason=reason),
        p.id,
    )
    slot = 0
    for entry in p.body["roles"]:
        role = Role.model_validate(entry["role"])
        check(
            pin(db, actor, d, role, policy) == entry["pins"],
            "Library changed, preview again",
        )
        if d.resume_revision and entry.get("format") == pro.VERSION:
            db.get(EmployeeRevision, d.resume_revision, with_for_update=True)
            check(
                entry["previous"]
                == [
                    r.id
                    for r in db.query(AcademyEnrollment)
                    .filter_by(employee_revision_id=d.resume_revision)
                    .order_by(AcademyEnrollment.created_at)
                ],
                "Enrollment changed; review a fresh preview",
            )
        for _ in range(role.count):
            slot += 1
            state = dict(
                **entry, revision=d.resume_revision, tasks=[], tokens=0, completed=[]
            )
            db.execute(
                text(
                    "insert into workforce_queue values(:p,:s,'Ready',cast(:b as jsonb))"
                ),
                dict(p=p.id, s=slot, b=json.dumps(state)),
            )


def library(db, p, s, d):
    role = Role.model_validate(s["role"])
    pins = s["pins"]
    if not pins["blueprint"]:
        unit = p.unit_id
        found = db.execute(
            text(
                """select details->'pins' from workforce_queue where plan=:p
          and details->'role'->>'blueprint'=:code and details->'pins'->>'blueprint' is not null limit 1"""
            ),
            dict(p=p.id, code=role.blueprint),
        ).scalar()
        if found:
            pins.update(found)
        else:
            family = (
                db.query(JobFamily).filter_by(unit_id=unit, code=role.family).first()
            )
            if not family:
                family = wf.create_family(
                    db,
                    p.actor,
                    w.FamilyInput(
                        unit_id=unit,
                        code=role.family,
                        name_ar=role.name_ar,
                        name_en=role.name_en,
                    ),
                )
            pins["family"] = family.id
            common = dict(
                name_ar=role.name_ar,
                name_en=role.name_en,
                human_review_requirements=["Explicit owner review"],
                future_b4_criteria=[role.criterion],
            )
            if not pins["job"]:
                job, jr = wf.create_job(
                    db,
                    p.actor,
                    w.JobInput(
                        family_id=family.id,
                        code=role.code,
                        specification=w.JobSpecification(
                            **common,
                            level="Professional",
                            responsibilities=role.responsibilities,
                            competencies=role.competencies,
                            knowledge_requirements=[role.requirements],
                            operating_constraints=[
                                "No autonomous publication or finance"
                            ],
                        ),
                    ),
                )
                pins["job"] = jr.id
            _, br = wf.create_blueprint(
                db,
                p.actor,
                w.BlueprintInput(
                    unit_id=unit,
                    code=role.blueprint,
                    job_revision_id=pins["job"],
                    specification=w.BlueprintSpecification(
                        **common,
                        objectives=role.responsibilities,
                        expected_inputs=[d.business],
                        expected_outputs=[role.criterion],
                        autonomy=d.autonomy,
                        model_name=p.body["model"]["model_name"],
                    ),
                ),
            )
            pins.update(blueprint=br.id, blueprint_digest=br.digest)
    br = db.get(BlueprintRevision, pins["blueprint"])
    check(
        br.digest == pins["blueprint_digest"]
        and br.state not in ("Rejected", "Revoked"),
        "Blueprint unavailable",
    )
    if br.state != "Approved":
        s["review"] = dict(
            kind="Blueprint",
            id=br.id,
            state=br.state,
            digest=br.digest,
            spec=br.snapshot,
        )
        return "Review"
    wf.check_blueprint(db, br)
    if not s["revision"]:
        employee, rev = wf.create_employee(
            db,
            p.actor,
            w.EmployeeInput(
                unit_id=p.unit_id,
                blueprint_revision_id=br.id,
                configuration=w.EmployeeConfiguration(
                    runtime_id=d.runtime_id,
                    name=role.name_en[:110]
                    + " "
                    + str(p.id)[:8]
                    + "-"
                    + str(s["slot"]),
                    mission="; ".join(role.responsibilities),
                    allowed_tools=[],
                    permission_classes=["Analyze"],
                ),
            ),
        )
        s.update(revision=rev.id, employee=employee.id)
        for action in ("configure", "request_review"):
            wf.transition(
                db,
                p.actor,
                rev,
                w.LifecycleInput(
                    action=action,
                    digest=rev.digest,
                    reason="Approved plan " + str(p.id),
                ),
            )
            db.flush()
        return "TechnicalReview"
    rev = db.get(EmployeeRevision, s["revision"])
    if rev.state == "ValidationFailed":
        wf.transition(
            db,
            p.actor,
            rev,
            w.LifecycleInput(
                action="request_review",
                digest=rev.digest,
                reason="Retry requested for " + str(p.id),
            ),
        )
        return "TechnicalReview"
    check(
        rev.state == "TechnicallyValidated" and rev.blueprint_revision_id == br.id,
        "Successful pinned technical validation required",
    )
    s["employee"] = rev.employee_id
    code = "pro-" + str(p.id)[:10] + "-" + wf.digest(role.blueprint)[:16]
    for kind in ("Framework", "Program", "Assessment"):
        key = kind.lower()
        item = (
            db.get(AcademyRevision, pins[key])
            if pins[key]
            else db.query(AcademyRevision)
            .filter_by(unit_id=p.unit_id, kind=kind, code=code)
            .first()
        )
        if not item:

            course = planned_course(db, d, role, s)
            if key == "framework":
                spec = dict(competencies=course["competencies"])
            elif key == "program":
                spec = dict(
                    framework_id=pins["framework"],
                    baseline=course["baseline"],
                    exercises=course["exercises"],
                )
            else:
                spec = dict(
                    framework_id=pins["framework"],
                    program_id=pins["program"],
                    tests=course["tests"],
                )
            item = academy.create_definition(
                db,
                p.actor,
                a.Definition(
                    unit_id=p.unit_id,
                    kind=kind,
                    code=code,
                    name_ar=role.name_ar,
                    name_en=role.name_en,
                    blueprint_revision_id=br.id,
                    task_token_cap=min(
                        8192, br.snapshot["limits"]["max_tokens_per_task"]
                    ),
                    token_budget=max(100000, 8192 * (2 + 4 * len(role.competencies))),
                    **spec,
                ),
            )
        pins[key] = item.id
        if item.state != "Approved":
            s["review"] = dict(
                kind=kind,
                id=item.id,
                state=item.state,
                digest=item.digest,
                spec=item.snapshot,
            )
            return "Review"
        academy.definition_live(db, item)
    enrollment = (
        db.query(AcademyEnrollment)
        .filter_by(employee_revision_id=rev.id, assessment_id=pins["assessment"])
        .first()
    )
    if not enrollment:
        enrollment = academy.enroll(
            db,
            p.actor,
            a.Enroll(
                employee_revision_id=rev.id,
                program_id=pins["program"],
                assessment_id=pins["assessment"],
            ),
        )
    s["enrollment"] = enrollment.id
    rows = academy.results(db, enrollment)
    s["evidence"] = [
        dict(
            phase=x.phase,
            case=x.case_id,
            id=e.id,
            score=e.score,
            passed=e.passed,
            digest=e.output_digest,
            answer=(e.raw_output or {}).get("text", ""),
            checks=e.checks,
            attempt=x.attempt,
        )
        for x, e in rows
    ]
    s["gaps"] = academy.gaps(db, enrollment)
    if item.code.startswith("pro-"):
        s["course"] = dict(
            training=db.get(AcademyRevision, pins["program"]).snapshot["exercises"],
            tests=item.snapshot["tests"],
        )
        from core.workforce.qualification import assess

        for activity, evidence in rows:
            if (
                activity.phase == "Final"
                and not db.query(AcademyCertificate)
                .filter_by(enrollment_id=enrollment.id)
                .first()
                and evidence.id not in s.get("evaluations", {})
            ):
                assess(db, p, s, d, activity, evidence, item)
                return "EvidenceReview"

    program = db.get(AcademyRevision, pins["program"]).snapshot
    for phase, cases in (
        ("Baseline", [program["baseline"]]),
        ("Training", program["exercises"]),
        ("Final", item.snapshot["tests"]),
    ):
        for case in cases:
            previous = next(
                (e for x, e in rows if x.phase == phase and x.case_id == case["id"]),
                None,
            )
            if previous and (
                previous.id in s.get("evaluations", {})
                or previous.passed
                or phase == "Baseline"
                and previous.checks.get("usage")
            ):
                continue
            check(not case["tool"], "Tool exercise requires advanced review")
            s["next"] = dict(phase=phase, case_id=case["id"])
            if phase == "Final":
                return "FinalReview"
            reserve(db, p, s, d, program["task_token_cap"])
            activity = academy.start(
                db,
                p.actor,
                enrollment,
                a.Start(**s["next"], reason="Approved plan " + str(p.id)),
            )
            s["tasks"].append(activity.task_id)
            return "Running"
    if any(not result.get("approved") for result in s.get("evaluations", {}).values()):
        return "Remediation"
    s["manifest"] = academy.eligible(db, enrollment)
    certificate = (
        db.query(AcademyCertificate).filter_by(enrollment_id=enrollment.id).first()
    )
    if certificate:
        check(
            academy.certificate_state(db, certificate) == "Qualified",
            "Certificate inactive",
        )
        s["certificate"] = certificate.id
        return "RecruitmentReview"
    return "CertificationReview"


def reserve(db, p, s, d, cap):
    others = db.execute(
        text("select details,stage from workforce_queue where plan=:p and slot<>:s"),
        dict(p=p.id, s=s["slot"]),
    ).all()
    check(
        sum(x.stage == "Running" for x in others) < min(d.concurrency, d.gpu_slots),
        "All execution slots occupied",
    )
    check(
        p.body["planner_tokens"]
        + sum(x.details.get("reserved", 0) for x in others)
        + s.get("reserved", 0)
        + cap
        <= d.tokens,
        "Token ceiling reached",
    )
    s["reserved"] = s.get("reserved", 0) + cap


def save(db, p, s, stage):
    db.execute(
        text(
            "update workforce_queue set stage=:v,details=cast(:d as jsonb) where plan=:p and slot=:n"
        ),
        dict(v=stage, d=json.dumps(s), p=p.id, n=s["slot"]),
    )
    record(
        db,
        p.actor,
        p.unit_id,
        p.company_id,
        "Progress",
        dict(
            slot=s["slot"],
            stage=stage,
            revision=s.get("revision"),
            tasks=s["tasks"],
            tokens=s["tokens"],
            error=s.get("error"),
        ),
        p.id,
    )


def tick(db):
    row = db.execute(
        text(
            """select q.* from workforce_queue q join workforce_records p on p.id=q.plan
        where stage='Ready' or (stage='Running' and exists(select from tasks t where t.id=q.details->'tasks'->>-1
          and t.status in ('Completed','Cancelled','Failed','Canceled')))
        order by p.created_at,q.slot limit 1 for update of p,q skip locked"""
        )
    ).first()
    if not row:
        return False
    original = row.details
    original["slot"] = row.slot
    p = (
        db.execute(
            text("select * from workforce_records where id=:p"), dict(p=row.plan)
        )
        .mappings()
        .one()
    )
    s = json.loads(json.dumps(original))
    try:
        with db.begin_nested():
            user = db.get(User, p.actor)
            check(user and user.role == "owner" and user.is_active, "Owner unavailable")
            d = Demand.model_validate(p.body["demand"])
            check(bounds(db, p.actor, d) == p.body["model"], "Model policy changed")
            index = row.slot
            for approved_role in p.body["roles"]:
                index -= approved_role["role"]["count"]
                if index <= 0:
                    break
            check(
                s["role"] == approved_role["role"]
                and all(
                    not v or s["pins"].get(k) == v
                    for k, v in approved_role["pins"].items()
                ),
                "Plan pins changed",
            )
            if row.stage == "Running":
                task = db.get(Task, s["tasks"][-1])
                original["tokens"] = s["tokens"] = s.get("judge_tokens", 0) + sum(
                    (t.cumulative_prompt_tokens or 0)
                    + (t.cumulative_completion_tokens or 0)
                    for t in db.query(Task).filter(Task.id.in_(s["tasks"]))
                )
                check(task.status == "Completed", "Task " + task.status)
                if task.foundry_revision_id:
                    check(
                        db.get(EmployeeRevision, s["revision"]).state
                        == "TechnicallyValidated",
                        "Technical contract failed",
                    )
            stage = library(db, p, s, d)
            s["completed"].append(row.stage)
            save(db, p, s, stage)
    except Exception as exc:
        original["error"] = (
            exc.detail if isinstance(exc, HTTPException) else type(exc).__name__
        )
        save(db, p, original, "Failed")
    db.commit()
    return True
