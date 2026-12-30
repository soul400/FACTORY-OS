"""Professional design and ticketed technical validation over A/B1/B2."""

import hashlib
import json
from dataclasses import replace
from types import SimpleNamespace
from sqlalchemy import select, func
from infrastructure.database.models import (
    Agent,
    AgentVersion,
    Task,
    CompanyAssignment,
    ResourceBudget,
    User,
    utcnow,
)
from core.factory import service as factory
from core.factory.models import (
    FactoryUnit,
    FactoryBudget,
    FactoryReference,
    FactorySkillGrant,
    FactoryPlacement,
    FactoryTaskAuthority,
    FactoryModelPolicy,
)
from core.companies.service import ScopeDenied
from core.agents.service import snapshot_agent, create_agent_with_version
from core.agents.budget import BudgetLimits, estimate_tokens
from core.workforce.models import (
    JobFamily,
    ProfessionalJob,
    JobRevision,
    JobBlueprint,
    BlueprintRevision,
    BlueprintReference,
    ManufacturedEmployee,
    EmployeeRevision,
    TechnicalValidation,
    FoundryDecision,
)
from core.workforce.schemas import Limits, OutputContract

TERMINAL = {"Completed", "Failed", "Cancelled"}


def digest(value):
    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        ).encode("utf8")
    ).hexdigest()


def require(condition, message="Foundry operation conflicts with policy"):
    if not condition:
        raise ScopeDenied(message)


def authorize(db, actor, cap, unit):
    result = factory.authorize(db, actor, cap, unit)
    require(
        result.kind in {"factory", "department", "team"},
        "Foundry design requires factory, department or team scope",
    )
    return result


def visible(db, actor, unit):
    try:
        authorize(db, actor, "foundry.read", unit)
        return True
    except ScopeDenied:
        return False


def row(db, cls, identity, actor, cap="foundry.read", lock=False):
    q = select(cls).where(cls.id == identity)
    if lock:
        q = q.with_for_update().execution_options(populate_existing=True)
    value = db.execute(q).scalar_one_or_none()
    require(
        value is not None and value.company_id == factory.factory(db).id,
        "Foundry object is not accessible",
    )
    authorize(db, actor, cap, value.unit_id)
    return value


def event(db, obj, actor, action, reason):
    record = FoundryDecision(
        company_id=obj.company_id,
        unit_id=obj.unit_id,
        created_by=actor,
        entity_kind=obj.__tablename__,
        entity_id=obj.id,
        action=action,
        reason=reason,
        digest=getattr(obj, "digest", None),
    )
    db.add(record)
    db.flush()
    factory.audit(
        db,
        "foundry." + action,
        actor,
        obj.unit_id,
        {"decision_id": record.id, "object_id": obj.id},
    )


def next_number(db, cls, parent_key, parent_id):
    return (
        int(
            db.query(func.max(cls.version))
            .filter(getattr(cls, parent_key) == parent_id)
            .scalar()
            or 0
        )
        + 1
    )


def create_family(db, actor, payload):
    authorize(db, actor, "foundry.design", payload.unit_id)
    value = JobFamily(
        company_id=factory.factory(db).id, created_by=actor, **payload.model_dump()
    )
    db.add(value)
    db.flush()
    event(db, value, actor, "family_created", "Explicit catalog creation")
    return value


def job_version(db, actor, job, specification, reason):
    require(
        not job.archived and not db.get(JobFamily, job.family_id).archived,
        "Catalog is archived",
    )
    spec = specification.model_dump()
    family = db.get(JobFamily, job.family_id)
    spec["family"] = {
        "id": family.id,
        "code": family.code,
        "name_ar": family.name_ar,
        "name_en": family.name_en,
    }
    value = JobRevision(
        company_id=job.company_id,
        unit_id=job.unit_id,
        created_by=actor,
        job_id=job.id,
        version=next_number(db, JobRevision, "job_id", job.id),
        snapshot=spec,
        digest=digest(spec),
    )
    db.add(value)
    db.flush()
    event(db, value, actor, "job_version_created", reason)
    return value


def create_job(db, actor, payload):
    family = row(db, JobFamily, payload.family_id, actor, "foundry.design", lock=True)
    require(not family.archived, "Family is archived")
    value = ProfessionalJob(
        company_id=family.company_id,
        unit_id=family.unit_id,
        created_by=actor,
        family_id=family.id,
        code=payload.code,
    )
    db.add(value)
    db.flush()
    return value, job_version(
        db, actor, value, payload.specification, "Initial professional job revision"
    )


def active_policy(db):
    value = db.get(FactoryModelPolicy, factory.factory(db).id)
    require(
        value is not None and value.active and value.provider == "ollama",
        "An active local model policy is required",
    )
    from infrastructure.database.models import ModelConfiguration, ModelProvider

    cfg = (
        db.get(ModelConfiguration, value.configuration_id)
        if value.configuration_id
        else None
    )
    provider = db.get(ModelProvider, cfg.provider_id) if cfg else None
    require(
        cfg
        and cfg.is_available
        and cfg.model_name == value.model
        and provider
        and provider.is_enabled
        and provider.is_local
        and provider.provider_type == "ollama",
        "Local model configuration is not available",
    )
    from urllib.parse import urlsplit
    from core.config import get_settings

    require(
        provider.base_url.rstrip("/") == get_settings().ollama_base_url.rstrip("/")
        and urlsplit(provider.base_url).hostname in {"127.0.0.1", "localhost", "::1"},
        "Local model policy changed",
    )
    return {
        "provider": value.provider,
        "model_name": value.model,
        "configuration_id": cfg.id,
    }


def reference_pins(db, bp, check_live=True):
    require(digest(bp.snapshot) == bp.digest, "Blueprint digest changed")
    result = []
    for pin in (
        db.query(BlueprintReference)
        .filter_by(blueprint_revision_id=bp.id)
        .order_by(BlueprintReference.reference_id)
        .all()
    ):
        ref = db.execute(
            select(FactoryReference)
            .where(FactoryReference.id == pin.reference_id)
            .execution_options(populate_existing=True)
        ).scalar_one()
        require(
            ref.company_id == bp.company_id
            and ref.assignment_id is None
            and ref.unit_id in factory.ancestors(db, bp.unit_id),
            "Reference is outside portable blueprint scope",
        )
        require(
            ref.digest == pin.digest
            and factory.digest_reference(db, ref) == pin.digest,
            "Reference content changed",
        )
        if check_live:
            require(
                ref.state == "Approved", "Pinned reference is not currently approved"
            )
        result.append(ref)
    require(
        sorted(x.id for x in result) == sorted(bp.snapshot.get("reference_ids", [])),
        "Blueprint reference pins changed",
    )
    return result


def check_blueprint(db, bp):
    require(bp.state == "Approved", "Exact approved blueprint revision required")
    require(not db.get(JobBlueprint, bp.blueprint_id).archived, "Blueprint is archived")
    job = db.get(JobRevision, bp.job_revision_id)
    require(
        job
        and digest(job.snapshot) == job.digest
        and bp.snapshot["job_digest"] == job.digest,
        "Professional job revision changed",
    )
    profile = db.get(ProfessionalJob, job.job_id)
    require(
        not profile.archived and not db.get(JobFamily, profile.family_id).archived,
        "Professional catalog is archived",
    )
    require(
        bp.snapshot["model_policy"] == active_policy(db), "Pinned model policy changed"
    )
    reference_pins(db, bp)
    return job


def blueprint_version(db, actor, blueprint, job_id, specification, reason):
    require(not blueprint.archived, "Blueprint is archived")
    job = row(db, JobRevision, job_id, actor)
    require(
        job.unit_id in factory.ancestors(db, blueprint.unit_id),
        "Job is outside blueprint scope",
    )
    profile = db.get(ProfessionalJob, job.job_id)
    require(
        not profile.archived and not db.get(JobFamily, profile.family_id).archived,
        "Professional catalog is archived",
    )
    spec = specification.model_dump()
    policy = active_policy(db)
    require(
        spec["provider"] == policy["provider"]
        and spec["model_name"] == policy["model_name"],
        "Model must match current local policy",
    )
    require(
        set(spec["allowed_tools"]) <= set(job.snapshot["allowed_tools"]),
        "Blueprint tools exceed professional job ceiling",
    )
    from core.permissions.engine import TOOL_PERMISSIONS

    require(
        all(
            TOOL_PERMISSIONS[x] in spec["permission_classes"]
            for x in spec["allowed_tools"]
        ),
        "Tool permission is missing",
    )
    references = []
    require(
        len(set(spec["reference_ids"])) == len(spec["reference_ids"]),
        "Duplicate reference pins",
    )
    for identity in spec["reference_ids"]:
        ref = db.get(FactoryReference, identity)
        require(
            ref
            and ref.company_id == blueprint.company_id
            and ref.assignment_id is None
            and ref.unit_id in factory.ancestors(db, blueprint.unit_id)
            and ref.state == "Approved",
            "Only approved portable references are allowed",
        )
        factory.authorize(
            db,
            actor,
            "skills.read" if ref.kind == "skill" else "knowledge.read",
            ref.unit_id,
        )
        require(
            factory.digest_reference(db, ref) == ref.digest, "Reference digest changed"
        )
        references.append(ref)
    spec.update(model_policy=policy, job_digest=job.digest)
    value = BlueprintRevision(
        company_id=blueprint.company_id,
        unit_id=blueprint.unit_id,
        created_by=actor,
        blueprint_id=blueprint.id,
        job_revision_id=job.id,
        version=next_number(db, BlueprintRevision, "blueprint_id", blueprint.id),
        snapshot=spec,
        digest=digest(spec),
    )
    db.add(value)
    db.flush()
    for ref in references:
        db.add(
            BlueprintReference(
                blueprint_revision_id=value.id,
                company_id=value.company_id,
                reference_id=ref.id,
                digest=ref.digest,
            )
        )
    db.flush()
    event(db, value, actor, "blueprint_version_created", reason)
    return value


def create_blueprint(db, actor, payload):
    authorize(db, actor, "foundry.design", payload.unit_id)
    value = JobBlueprint(
        company_id=factory.factory(db).id,
        unit_id=payload.unit_id,
        created_by=actor,
        code=payload.code,
    )
    db.add(value)
    db.flush()
    return value, blueprint_version(
        db,
        actor,
        value,
        payload.job_revision_id,
        payload.specification,
        "Initial reusable blueprint",
    )


def review_blueprint(db, actor, bp, payload):
    require(payload.digest == bp.digest, "Review digest mismatch")
    if payload.decision == "PendingReview":
        authorize(db, actor, "foundry.design", bp.unit_id)
        require(bp.state == "Draft", "Draft revision required")
    else:
        authorize(db, actor, "foundry.review", bp.unit_id)
        require(
            bp.created_by != actor or db.get(User, actor).role == "owner",
            "Authors cannot review their own blueprint",
        )
        require(
            (
                bp.state == "PendingReview"
                and payload.decision in {"Approved", "Rejected"}
            )
            or (bp.state == "Approved" and payload.decision == "Revoked"),
            "Invalid blueprint transition",
        )
        if payload.decision == "Approved":
            require(
                bp.snapshot["model_policy"] == active_policy(db), "Model policy changed"
            )
            reference_pins(db, bp)
        bp.reviewed_by = actor
        bp.reviewed_at = utcnow()
    bp.state = payload.decision
    db.flush()
    event(db, bp, actor, "blueprint_" + payload.decision, payload.reason)
    return bp


def preview(db, actor, unit_id, bp_id, configuration):
    unit = authorize(db, actor, "foundry.design", unit_id)
    require(
        unit.kind in {"department", "team"},
        "An employee requires a department/team placement",
    )
    bp = db.get(BlueprintRevision, bp_id)
    require(
        bp
        and bp.company_id == unit.company_id
        and bp.unit_id in factory.ancestors(db, unit.id),
        "Blueprint is outside employee scope",
    )
    authorize(db, actor, "foundry.read", bp.unit_id)
    job = check_blueprint(db, bp)
    data = configuration.model_dump(exclude_none=True)
    tools = data.get("allowed_tools", bp.snapshot["allowed_tools"])
    permissions = data.get("permission_classes", bp.snapshot["permission_classes"])
    require(
        set(tools) <= set(bp.snapshot["allowed_tools"])
        and set(permissions) <= set(bp.snapshot["permission_classes"]),
        "Employee grants exceed blueprint",
    )
    from core.permissions.engine import TOOL_PERMISSIONS

    require(
        all(TOOL_PERMISSIONS[t] in permissions for t in tools), "Tool class is missing"
    )
    limits = data.get("limits", bp.snapshot["limits"])
    require(
        all(limits[k] <= bp.snapshot["limits"][k] for k in limits),
        "Employee budget exceeds blueprint",
    )
    policies = (
        db.query(FactoryBudget)
        .filter(FactoryBudget.unit_id.in_(factory.ancestors(db, unit.id)))
        .all()
    )
    require(
        any(p.unit_id == unit.company_id for p in policies),
        "Internal root budget is required",
    )
    require(
        all(limits["max_tokens_per_task"] <= p.token_limit for p in policies),
        "Task token cap exceeds inherited factory policy",
    )
    runtime = None
    if data.get("runtime_id"):
        from core.models.profiles import resolve

        runtime = resolve(
            db, data["runtime_id"], unit.id, db.get(ProfessionalJob, job.job_id).code
        )
    expected = runtime["spec"]["model"] if runtime else bp.snapshot["model_name"]
    model = data.get("model_name", expected)
    require(model == expected, "Employee model exceeds blueprint policy")
    instructions = "\n".join(
        [
            data["mission"],
            data.get("personality", ""),
            data.get("communication_style", "professional"),
            *data.get("goals", []),
            data.get("professional_instructions", ""),
        ]
    )
    require(
        estimate_tokens(instructions) < limits["max_prompt_tokens"],
        "Professional instructions exceed prompt budget",
    )
    agent = {
        "name": data["name"],
        "role": job.snapshot["name_en"],
        "mission": data["mission"],
        "personality": data.get("personality", ""),
        "communication_style": data.get("communication_style", "professional"),
        "goals": data.get("goals", []),
        "system_instructions": instructions,
        "provider_name": bp.snapshot["provider"],
        "model_name": model,
        "allowed_tools": tools,
        "permission_classes": permissions,
        "lifecycle_status": "Draft",
    }
    result = {
        "agent": agent,
        **({"runtime": runtime} if runtime else {}),
        "blueprint_digest": bp.digest,
        "job_digest": job.digest,
        "limits": limits,
        "autonomy": bp.snapshot["autonomy"],
        "model_policy": bp.snapshot["model_policy"],
        "reference_ids": list(bp.snapshot["reference_ids"]),
        "output_contract": bp.snapshot["output_contract"],
        "human_review_requirements": bp.snapshot["human_review_requirements"],
        "future_b4_criteria": bp.snapshot["future_b4_criteria"],
        "professional_instructions": data.get("professional_instructions", ""),
    }
    return result


def position(db, unit_id, position_id):
    if position_id:
        value = db.get(FactoryUnit, position_id)
        require(
            value
            and value.kind == "position"
            and value.parent_id == unit_id
            and not value.archived,
            "Position is outside the selected placement",
        )


def create_employee(db, actor, payload):
    config = preview(
        db, actor, payload.unit_id, payload.blueprint_revision_id, payload.configuration
    )
    position(db, payload.unit_id, payload.position_id)
    agent = create_agent_with_version(
        db, **config["agent"], actor_id=actor, manufactured=True, commit=False
    )
    employee = ManufacturedEmployee(
        company_id=factory.factory(db).id,
        unit_id=payload.unit_id,
        created_by=actor,
        agent_id=agent.id,
        position_id=payload.position_id,
    )
    db.add(employee)
    db.flush()
    version = db.query(AgentVersion).filter_by(agent_id=agent.id).one()
    revision = EmployeeRevision(
        company_id=employee.company_id,
        unit_id=employee.unit_id,
        created_by=actor,
        employee_id=employee.id,
        agent_id=agent.id,
        agent_version_id=version.id,
        blueprint_revision_id=payload.blueprint_revision_id,
        configuration=config,
        digest=digest(config),
    )
    db.add(revision)
    db.flush()
    db.add(ResourceBudget(agent_id=agent.id, **config["limits"]))
    event(
        db,
        revision,
        actor,
        "employee_created",
        "Manufactured draft; B4 qualification is required",
    )
    return employee, revision


def latest_revision(db, employee):
    return (
        db.query(EmployeeRevision)
        .join(AgentVersion, AgentVersion.id == EmployeeRevision.agent_version_id)
        .filter(EmployeeRevision.employee_id == employee.id)
        .order_by(AgentVersion.version.desc())
        .first()
    )


def ensure_idle(db, employee):
    from core.academy.service import ensure_idle as academy_idle

    academy_idle(db, employee.agent_id)
    require(
        not db.query(TechnicalValidation)
        .filter_by(agent_id=employee.agent_id, finalized_at=None)
        .first(),
        "An existing technical validation is still open",
    )


def employee_version(
    db, actor, employee, bp_id, configuration, reason, restored_from=None
):
    require(not employee.archived, "Employee is archived")
    ensure_idle(db, employee)
    config = preview(db, actor, employee.unit_id, bp_id, configuration)
    old = latest_revision(db, employee)
    if old.configuration.get("runtime") and not config.get("runtime"):
        require(
            restored_from is not None or configuration.model_name is not None,
            "Explicit choice required to return to blueprint model",
        )
    agent = db.execute(
        select(Agent).where(Agent.id == employee.agent_id).with_for_update()
    ).scalar_one()
    for field, value in config["agent"].items():
        setattr(agent, field, value)
    agent.status = "Draft"
    from core.agents.service import _next_version_number

    av = AgentVersion(
        agent_id=agent.id,
        version=_next_version_number(db, agent.id),
        spec_snapshot=snapshot_agent(agent),
    )
    db.add(av)
    db.flush()
    for a in (
        db.query(CompanyAssignment)
        .filter_by(agent_id=agent.id, company_id=employee.company_id, ended_at=None)
        .all()
    ):
        a.ended_at = utcnow()
    revision = EmployeeRevision(
        company_id=employee.company_id,
        unit_id=employee.unit_id,
        created_by=actor,
        employee_id=employee.id,
        agent_id=agent.id,
        agent_version_id=av.id,
        blueprint_revision_id=bp_id,
        previous_id=old.id,
        restored_from_id=restored_from,
        configuration=config,
        digest=digest(config),
    )
    db.add(revision)
    employee.suspended = False
    budget = db.query(ResourceBudget).filter_by(agent_id=agent.id).one()
    for key, value in config["limits"].items():
        setattr(budget, key, value)
    db.flush()
    event(db, revision, actor, "employee_revision_created", reason)
    return revision


def current_configuration(db, revision):
    require(
        digest(revision.configuration) == revision.digest,
        "Employee configuration digest changed",
    )
    bp = db.execute(
        select(BlueprintRevision)
        .where(BlueprintRevision.id == revision.blueprint_revision_id)
        .execution_options(populate_existing=True)
    ).scalar_one()
    job = check_blueprint(db, bp)
    if pin := revision.configuration.get("runtime"):
        from core.models.profiles import resolve

        require(
            pin
            == resolve(
                db,
                pin["id"],
                revision.unit_id,
                db.get(ProfessionalJob, job.job_id).code,
            )
            and pin["spec"]["model"] == revision.configuration["agent"]["model_name"],
            "Runtime profile changed",
        )
    require(
        revision.configuration["blueprint_digest"] == bp.digest, "Blueprint pin changed"
    )
    av = db.get(AgentVersion, revision.agent_version_id)
    require(
        av.spec_snapshot == revision.configuration["agent"],
        "Agent version snapshot changed",
    )
    return bp


def transition(db, actor, revision, payload):
    employee = row(
        db,
        ManufacturedEmployee,
        revision.employee_id,
        actor,
        "foundry.design",
        lock=True,
    )
    require(
        latest_revision(db, employee).id == revision.id
        and payload.digest == revision.digest,
        "Current exact revision required",
    )
    require(not employee.archived, "Employee is archived")
    if payload.action == "suspend":
        employee.suspended = True
        revision.state = "Suspended"
    elif payload.action == "archive":
        employee.archived = True
        revision.state = "Archived"
    elif payload.action == "resume":
        ensure_idle(db, employee)
        require(employee.suspended, "Employee is not suspended")
        current_configuration(db, revision)
        employee.suspended = False
        revision.state = "Configured"
    elif payload.action == "configure":
        require(
            revision.state == "Draft" and not employee.suspended,
            "Draft revision required",
        )
        current_configuration(db, revision)
        revision.state = "Configured"
    else:
        require(
            revision.state in {"Configured", "ValidationFailed", "TechnicallyValidated"}
            and not employee.suspended,
            "Configured revision required",
        )
        ensure_idle(db, employee)
        current_configuration(db, revision)
        revision.state = "PendingTechnicalReview"
    db.flush()
    event(db, revision, actor, "employee_" + payload.action, payload.reason)
    return revision


def start_validation(db, actor, revision, payload):
    employee = row(
        db,
        ManufacturedEmployee,
        revision.employee_id,
        actor,
        "foundry.validate",
        lock=True,
    )
    require(
        payload.digest == revision.digest
        and latest_revision(db, employee).id == revision.id,
        "Current exact revision required",
    )
    require(
        revision.state == "PendingTechnicalReview"
        and not employee.archived
        and not employee.suspended,
        "Pending technical review required",
    )
    require(
        revision.created_by != actor or db.get(User, actor).role == "owner",
        "Configuration authors cannot technically review their own work",
    )
    existing = (
        db.query(TechnicalValidation)
        .filter_by(agent_id=employee.agent_id, finalized_at=None)
        .first()
    )
    if existing:
        return existing
    bp = current_configuration(db, revision)
    position(db, employee.unit_id, employee.position_id)
    config = revision.configuration
    assignment = (
        db.query(CompanyAssignment)
        .filter_by(
            agent_id=employee.agent_id,
            company_id=employee.company_id,
            version_id=revision.agent_version_id,
            ended_at=None,
            technical_validation=True,
        )
        .first()
    )
    if not assignment:
        require(
            not db.query(CompanyAssignment)
            .filter_by(
                agent_id=employee.agent_id,
                company_id=employee.company_id,
                ended_at=None,
            )
            .first(),
            "Another assignment is active",
        )
        limits = config["limits"]
        assignment = CompanyAssignment(
            agent_id=employee.agent_id,
            version_id=revision.agent_version_id,
            company_id=employee.company_id,
            technical_validation=True,
            role=config["agent"]["role"],
            instructions="",
            allowed_tools=config["agent"]["allowed_tools"],
            permission_classes=config["agent"]["permission_classes"],
            max_tokens_per_task=limits["max_tokens_per_task"],
            max_tool_calls=limits["max_tool_calls"],
            max_duration_seconds=limits["max_duration_seconds"],
        )
        db.add(assignment)
        db.flush()
        db.add(
            FactoryPlacement(
                assignment_id=assignment.id,
                company_id=employee.company_id,
                unit_id=employee.unit_id,
                position_id=employee.position_id,
                actor_id=actor,
                reason="Technical validation only",
            )
        )
        db.flush()
        db.add(
            FactoryUnit(
                id=assignment.id,
                company_id=employee.company_id,
                parent_id=employee.unit_id,
                kind="assignment",
                code="technical-" + assignment.id,
                name_ar="تعيين فحص فني",
                name_en="Technical validation assignment",
            )
        )
        db.flush()
    for ref in reference_pins(db, bp):
        if ref.kind == "skill":
            grant = (
                db.query(FactorySkillGrant)
                .filter_by(reference_id=ref.id, assignment_id=assignment.id)
                .first()
            )
            if grant:
                grant.active = True
            else:
                db.add(
                    FactorySkillGrant(
                        company_id=employee.company_id,
                        reference_id=ref.id,
                        assignment_id=assignment.id,
                    )
                )
    db.flush()
    contract = config["output_contract"]
    objective = (
        "Synthetic neutral technical check only. Do not perform business work. Return a short neutral response. Output contract: "
        + json.dumps(contract, ensure_ascii=False)
    )
    from core.orchestration.queue import enqueue_task

    task = enqueue_task(
        db,
        title="B3 technical validation",
        objective=objective,
        agent_id=employee.agent_id,
        company_id=employee.company_id,
        assignment_id=assignment.id,
        foundry_revision_id=revision.id,
        commit=False,
    )
    db.add(FactoryTaskAuthority(task_id=task.id, user_id=actor))
    validation = TechnicalValidation(
        company_id=employee.company_id,
        unit_id=employee.unit_id,
        created_by=actor,
        employee_revision_id=revision.id,
        agent_id=employee.agent_id,
        task_id=task.id,
        assignment_id=assignment.id,
    )
    db.add(validation)
    db.flush()
    event(db, revision, actor, "technical_validation_requested", payload.reason)
    return validation


def validation_agent(db, task, live_agent):
    if (
        not task.foundry_revision_id
        and getattr(task, "assignment_id", None)
        and getattr(task, "company_id", None)
    ):
        from infrastructure.database.models import PlacementAgreement

        ag = (
            db.query(PlacementAgreement)
            .filter(
                PlacementAgreement.assignment_id == task.assignment_id,
                PlacementAgreement.company_id == task.company_id,
                PlacementAgreement.status == "Active",
                PlacementAgreement.runtime_activation_authorized.is_(True),
            )
            .first()
        )
        if ag:
            return live_agent
    revision = (
        db.get(EmployeeRevision, task.foundry_revision_id)
        if task.foundry_revision_id
        else None
    )
    run = (
        db.query(TechnicalValidation)
        .filter_by(task_id=task.id, finalized_at=None)
        .first()
    )
    require(
        revision
        and run
        and run.employee_revision_id == revision.id
        and run.assignment_id == task.assignment_id
        and run.company_id == task.company_id
        and revision.agent_id == live_agent.id,
        "Manufactured employees require a validation ticket",
    )
    employee = db.execute(
        select(ManufacturedEmployee)
        .where(ManufacturedEmployee.id == revision.employee_id)
        .execution_options(populate_existing=True)
    ).scalar_one()
    require(
        not employee.suspended
        and not employee.archived
        and revision.state == "PendingTechnicalReview",
        "Employee validation is suspended or unavailable",
    )
    require(
        latest_revision(db, employee).id == revision.id,
        "Historical revisions cannot run",
    )
    authorize(db, run.created_by, "foundry.validate", employee.unit_id)
    require(
        task.requested_tool is None
        and task.requested_permission is None
        and task.parent_task_id is None,
        "Technical validation is model-only",
    )
    current_configuration(db, revision)
    value = SimpleNamespace(
        **{
            column.name: getattr(live_agent, column.name)
            for column in Agent.__table__.columns
        }
    )
    value.lifecycle_status = "Active"  # Ephemeral runtime view, never persisted.
    return value


def validation_limits(db, task, limits):
    if task.academy_activity_id:
        from core.academy.service import limits as academy_limits

        return academy_limits(db, task, limits)
    if task.foundry_revision_id:
        cfg = db.get(EmployeeRevision, task.foundry_revision_id).configuration["limits"]
        return replace(
            limits,
            **{key: min(getattr(limits, key), value) for key, value in cfg.items()},
        )
    return limits


def pinned_reference_ids(db, task):
    if task.academy_activity_id:
        from core.academy.service import reference_ids

        return reference_ids(db, task)
    if not task.foundry_revision_id:
        return None
    revision = db.get(EmployeeRevision, task.foundry_revision_id)
    require(
        revision is not None and digest(revision.configuration) == revision.digest,
        "Validation revision is unavailable",
    )
    return revision.configuration["reference_ids"]


def contract_result(text, contract):
    checks = {
        "length": contract["min_chars"] <= len(text) <= contract["max_chars"],
        "required_terms": all(term in text for term in contract["required_terms"]),
    }
    if contract["format"] == "json":
        try:
            parsed = json.loads(text)
            checks["json_keys"] = isinstance(parsed, dict) and all(
                k in parsed for k in contract["required_keys"]
            )
        except (ValueError, TypeError):
            checks["json_keys"] = False
    return checks


def finalize_validation(db, task):
    if not task.foundry_revision_id or task.status not in TERMINAL:
        return
    db.flush()
    run = db.execute(
        select(TechnicalValidation)
        .where(TechnicalValidation.task_id == task.id)
        .with_for_update()
    ).scalar_one_or_none()
    if not run or run.finalized_at:
        return
    revision = db.execute(
        select(EmployeeRevision)
        .where(EmployeeRevision.id == run.employee_revision_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).scalar_one()
    employee = db.execute(
        select(ManufacturedEmployee)
        .where(ManufacturedEmployee.id == revision.employee_id)
        .execution_options(populate_existing=True)
    ).scalar_one()
    checks = {}
    if task.status == "Completed":
        checks = contract_result(
            str((task.output_payload or {}).get("text", "")),
            revision.configuration["output_contract"],
        )
        try:
            current_configuration(db, revision)
            checks["configuration"] = not employee.suspended and not employee.archived
        except ScopeDenied:
            checks["configuration"] = False
    passed = task.status == "Completed" and bool(checks) and all(checks.values())
    run.state = (
        "Passed" if passed else "Cancelled" if task.status == "Cancelled" else "Failed"
    )
    run.result = {
        "checks": checks,
        "task_status": task.status,
        "failure_category": task.failure_category,
        "professional_qualification": "NotQualified",
        "b4_required": True,
    }
    run.finalized_at = utcnow()
    db.flush()
    if not employee.archived and not employee.suspended:
        revision.state = "TechnicallyValidated" if passed else "ValidationFailed"
    db.flush()
    event(
        db,
        revision,
        run.created_by,
        "technical_validation_" + run.state,
        "Technical contract result only; not professional certification",
    )


def passport(db, actor, revision):
    employee = row(db, ManufacturedEmployee, revision.employee_id, actor)
    av = db.get(AgentVersion, revision.agent_version_id)
    bp = db.get(BlueprintRevision, revision.blueprint_revision_id)
    job = db.get(JobRevision, bp.job_revision_id)
    # Ancestry is fixed at revision creation: later revisions must not rewrite
    # an old passport. Do not include other employees or mutable future states.
    history = []
    ancestor = revision
    seen = set()
    while ancestor is not None and ancestor.id not in seen:
        require(ancestor.employee_id == employee.id, "Employee history mismatch")
        seen.add(ancestor.id)
        history.append(
            {
                "employee_revision_id": ancestor.id,
                "agent_version_id": ancestor.agent_version_id,
                "agent_version": db.get(
                    AgentVersion, ancestor.agent_version_id
                ).version,
                "configuration_digest": ancestor.digest,
                "restored_from_id": ancestor.restored_from_id,
                "created_at": ancestor.created_at,
            }
        )
        ancestor = (
            db.get(EmployeeRevision, ancestor.previous_id)
            if ancestor.previous_id
            else None
        )
    references = []
    for pin in (
        db.query(BlueprintReference).filter_by(blueprint_revision_id=bp.id).all()
    ):
        ref = db.get(FactoryReference, pin.reference_id)
        try:
            factory.authorize(
                db,
                actor,
                "skills.read" if ref.kind == "skill" else "knowledge.read",
                ref.unit_id,
            )
            allowed = True
        except ScopeDenied:
            allowed = False
        references.append(
            {"id": ref.id, "kind": ref.kind, "digest": pin.digest, "state": ref.state}
            if allowed
            else {"redacted": True}
        )
    runs = (
        db.query(TechnicalValidation)
        .filter_by(employee_revision_id=revision.id)
        .order_by(TechnicalValidation.created_at)
        .all()
    )
    decisions = (
        db.query(FoundryDecision)
        .filter_by(
            entity_kind="employee_revisions",
            entity_id=revision.id,
            company_id=employee.company_id,
        )
        .order_by(FoundryDecision.created_at)
        .all()
    )
    result = {
        "employee_id": employee.id,
        "agent_id": employee.agent_id,
        "employee_revision_id": revision.id,
        "agent_version_id": av.id,
        "agent_version": av.version,
        "previous_revision_id": revision.previous_id,
        "restored_from_id": revision.restored_from_id,
        "version_history": history,
        "unit_id": employee.unit_id,
        "state": revision.state,
        "suspended": employee.suspended,
        "archived": employee.archived,
        "name": revision.configuration["agent"]["name"],
        "professional_identity": {
            "name_ar": job.snapshot["name_ar"],
            "name_en": job.snapshot["name_en"],
            "level": job.snapshot["level"],
        },
        "job_revision_id": job.id,
        "job_digest": job.digest,
        "blueprint_revision_id": bp.id,
        "blueprint_version": bp.version,
        "blueprint_digest": bp.digest,
        "configuration_digest": revision.digest,
        "model_policy": revision.configuration["model_policy"],
        "references": references,
        "allowed_tools": revision.configuration["agent"]["allowed_tools"],
        "permission_classes": revision.configuration["agent"]["permission_classes"],
        "limits": revision.configuration["limits"],
        "autonomy": revision.configuration["autonomy"],
        "professional_qualification": "NotQualified",
        "b4_required": True,
        "technical_validations": [
            {
                "id": r.id,
                "task_id": r.task_id,
                "state": r.state,
                "result": r.result,
                "created_at": r.created_at,
                "finalized_at": r.finalized_at,
            }
            for r in runs
        ],
        "decisions": [
            {
                "id": r.id,
                "action": r.action,
                "reason": r.reason,
                "actor_id": r.created_by,
                "created_at": r.created_at,
            }
            for r in decisions
        ],
    }

    try:
        from core.academy.service import passport as academy_passport

        result["academy"] = academy_passport(db, actor, revision)
    except ScopeDenied:
        pass
    return result
