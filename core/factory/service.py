"""Factory authority and reviewed context. Deny by default at every boundary."""

import hashlib, json
from sqlalchemy import select, text
from core.companies.service import ScopeDenied
from core.observability.audit import record_audit_event
from infrastructure.database.models import (
    VirtualCompany,
    Organization,
    Department,
    Team,
    Position,
    CompanyAssignment,
    CompanyMemory,
    Skill,
    SkillVersion,
    User,
    utcnow,
    new_id,
)
from core.factory.models import (
    FactoryUnit,
    FactoryGrant,
    FactoryPlacement,
    FactoryReference,
    FactorySkillGrant,
    FactoryTaskAuthority,
    FactoryModelPolicy,
)

CAPABILITIES = frozenset(
    {
        "organization.read",
        "organization.write",
        "workforce.read",
        "workforce.write",
        "tasks.read",
        "tasks.execute",
        "tasks.manage",
        "knowledge.read",
        "knowledge.write",
        "references.review",
        "skills.read",
        "skills.write",
        "resources.read",
        "resources.write",
        "audit.read",
        "foundry.read", "foundry.design", "foundry.review", "foundry.validate",
        "academy.read", "academy.design", "academy.review", "academy.train", "academy.assess", "academy.evaluate", "academy.certify",
    }
)
ROLES = {
    "factory_admin": sorted(CAPABILITIES - {"resources.write", "references.review", "foundry.review"}),
    "hr_manager": ["organization.read", "workforce.read", "workforce.write"],
    "department_manager": [
        "organization.read",
        "workforce.read",
        "tasks.read",
        "tasks.execute",
        "tasks.manage",
        "knowledge.read",
        "knowledge.write",
    ],
    "team_supervisor": [
        "organization.read",
        "workforce.read",
        "tasks.read",
        "tasks.execute",
        "tasks.manage",
        "knowledge.read",
        "knowledge.write",
    ],
    "reviewer": ["skills.read", "knowledge.read", "references.review"],
    "resource_manager": ["resources.read", "resources.write"],
    "operator": ["tasks.read", "tasks.execute", "knowledge.read"],
    "auditor": ["organization.read", "audit.read"],
}
ROLES['hr_manager'] += ['foundry.read', 'foundry.design']
ROLES['reviewer'] += ['foundry.read', 'foundry.review']
ROLES['auditor'] += ['foundry.read']
ROLES['workforce_designer'] = ['foundry.read','foundry.design','knowledge.read','skills.read']
ROLES['technical_reviewer'] = ['foundry.read','foundry.review','foundry.validate','knowledge.read','skills.read']
ROLES['academy_designer'] = ['academy.read','academy.design','foundry.read','knowledge.read','skills.read']
ROLES['academy_reviewer'] = ['academy.read','academy.review','foundry.read','knowledge.read','skills.read']
ROLES['academy_trainer'] = ['academy.read','academy.train','foundry.read','knowledge.read','skills.read']
ROLES['academy_examiner'] = ['academy.read','academy.assess','foundry.read','knowledge.read','skills.read']
ROLES['academy_certifier'] = ['academy.read','academy.evaluate','academy.certify','foundry.read','knowledge.read','skills.read']
# New grants are opt-in, independent of existing role templates.
ROLES.update({
    "coord_author": ["coord.read", "coord.plan", "coord.workflow"],
    "coord_manager": ["coord.read", "coord.team", "foundry.read", "academy.read", "coord.kpi"],
    "coord_reviewer": ["coord.read", "coord.review", "coord.design_review", "foundry.read", "academy.read"],
    "coord_approver": ["coord.read", "coord.approve", "foundry.read", "academy.read"],
    "coordinator": ["coord.read", "coord.coordinate"],
    "coord_observer": ["coord.read", "coord.kpi"],
    "coord_auditor": ["coord.read", "audit.read"],
})
CAPABILITIES |= frozenset(cap for caps in ROLES.values() for cap in caps if cap.startswith("coord."))
ROLES["catalog_owner"] = ["registry.read","registry.author"]
ROLES["catalog_reviewer"] = ["registry.read","registry.review"]
ROLES["catalog_reader"] = ["registry.read"]
CAPABILITIES |= frozenset({"registry.read","registry.author","registry.review"})
# Recruitment is a separate opt-in professional projection.
for _role,_rights in {
    "author":["create","match","shortlist","compare"],
    "reviewer":["review","recommend","compare"],
    "observer":["compare"],
    "auditor":["audit"],
}.items():
    ROLES["recruitment_"+_role]=["recruitment.read"]+["recruitment."+v for v in _rights]
    CAPABILITIES |= frozenset(ROLES["recruitment_"+_role])

# Explicit opt-in grants. Do not expand previously defined role templates.
_talent_base = ["talent.discover", "talent.read"]
for _role, _extra in {
    "reader": [], "author": ["author"], "reviewer": ["review", "publish"],
    "moderator": ["suspend"], "auditor": ["audit"], "editor": ["catalog"],
}.items():
    ROLES["talent_" + _role] = _talent_base + ["talent." + key for key in _extra]
    CAPABILITIES |= frozenset(ROLES["talent_" + _role])

def visible_capabilities(db, user_id, units):
    """Read snapshot only. Mutations still reauthorize against live grants."""
    user = db.get(User,user_id)
    scope = factory(db)
    if not user or not user.is_active or scope.status != "Active" or user.role not in ("owner","operator"):
        return {}
    grants = {}
    if user.role != "owner":
        for grant in db.scalars(select(FactoryGrant).filter_by(user_id=user_id,company_id=scope.id,revoked_at=None)):
            grants.setdefault(grant.unit_id,set()).add(grant.capability)
    result = {}
    for unit in units:
        if unit.company_id != scope.id:
            continue
        path = ancestors(db,unit.id,allow_archived=True)
        active = not any(db.get(FactoryUnit,key).archived for key in path)
        caps = CAPABILITIES if user.role=="owner" else CAPABILITIES.intersection(set().union(*(grants.get(k,set()) for k in path)))
        result[unit.id] = sorted(c for c in caps if active or c.endswith(".read") or c=="organization.write")
    return result

DEPARTMENTS = [
    ("leadership", "الإدارة العليا والتخطيط", "Leadership and planning"),
    (
        "hr",
        "الموارد البشرية الرقمية وهندسة الوكلاء",
        "Digital HR and agent engineering",
    ),
    ("knowledge", "المهارات والتدريب والمعرفة", "Skills training and knowledge"),
    ("resources", "النماذج والموارد والميزانيات", "Models resources and budgets"),
    ("operations", "العمليات والتنسيق", "Operations and coordination"),
    ("governance", "الجودة والحوكمة والأمن", "Quality governance and security"),
    ("deployment", "التوظيف والنشر المستقبلي", "Future staffing and deployment"),
]


def factory(db, required=True):
    row = db.query(VirtualCompany).filter_by(scope_kind="INTERNAL_FACTORY").first()
    if required and not row:
        raise ScopeDenied("Factory not initialized")
    return row


def ancestors(db, unit_id, allow_archived=False):
    result = []
    seen = set()
    row = db.get(FactoryUnit, unit_id)
    while row:
        if row.id in seen or (row.archived and not allow_archived):
            raise ScopeDenied("Inactive or invalid unit")
        seen.add(row.id)
        result.append(row.id)
        row = db.get(FactoryUnit, row.parent_id) if row.parent_id else None
    return result


def authorize(db, user_id, capability, unit_id=None):
    user = db.get(User, user_id)
    scope = factory(db)
    if (
        not user
        or not user.is_active
        or scope.status != "Active"
        or capability not in CAPABILITIES
    ):
        raise ScopeDenied("Operation not permitted")
    unit_id = unit_id or scope.id
    unit = db.get(FactoryUnit, unit_id)
    if not unit or unit.company_id != scope.id:
        raise ScopeDenied("Resource not accessible")
    path = ancestors(
        db,
        unit_id,
        allow_archived=capability.endswith(".read")
        or capability == "organization.write",
    )
    if user.role == "owner":
        return unit
    if user.role != "operator":
        raise ScopeDenied("Operation not permitted")
    if (
        not db.query(FactoryGrant)
        .filter(
            FactoryGrant.user_id == user_id,
            FactoryGrant.company_id == scope.id,
            FactoryGrant.unit_id.in_(path),
            FactoryGrant.capability == capability,
            FactoryGrant.revoked_at.is_(None),
        )
        .first()
    ):
        raise ScopeDenied("Operation not permitted")
    return unit


def audit(db, event, user_id, unit_id, details=None):
    record_audit_event(
        db,
        event_type="factory." + event,
        actor_type="user",
        actor_id=user_id,
        resource_type="factory_unit",
        resource_id=unit_id,
        company_id=factory(db).id,
        details=details or {},
        commit=False,
    )


def owner(db, user_id):
    u = db.get(User, user_id)
    if not u or not u.is_active or u.role != "owner":
        raise ScopeDenied("Owner required")


def initialize(db, user_id, token_limit, concurrency_limit):
    owner(db, user_id)
    db.execute(text("SELECT pg_advisory_xact_lock(1020241000)"))
    old = factory(db, False)
    if old:
        return old
    org = Organization(
        name="FACTORY OS internal organization",
        description="Internal factory operations",
    )
    db.add(org)
    db.flush()
    scope = VirtualCompany(
        name="FACTORY OS internal scope",
        industry="internal",
        mission="Core factory operations",
        organization_id=org.id,
        managed=True,
        scope_kind="INTERNAL_FACTORY",
        status="Active",
    )
    db.add(scope)
    db.flush()
    root = FactoryUnit(
        id=scope.id,
        company_id=scope.id,
        kind="factory",
        code="factory",
        name_ar="المصنع",
        name_en="Factory",
    )
    db.add(root)
    db.flush()
    for code, ar, en in DEPARTMENTS:
        d = Department(organization_id=org.id, name=en, description=ar)
        db.add(d)
        db.flush()
        db.add(
            FactoryUnit(
                id=d.id,
                company_id=scope.id,
                parent_id=root.id,
                kind="department",
                code=code,
                name_ar=ar,
                name_en=en,
            )
        )
    from core.factory.models import FactoryBudget

    db.flush()
    db.add(
        FactoryBudget(
            unit_id=root.id,
            company_id=scope.id,
            token_limit=token_limit,
            concurrency_limit=concurrency_limit,
        )
    )
    audit(db, "initialized", user_id, root.id)
    db.flush()
    return scope


def unit_record(db, user_id, data):
    parent = authorize(db, user_id, "organization.write", data["parent_id"])
    scope = factory(db)
    kind = data["kind"]
    if kind == "department" and parent.kind == "factory":
        row = Department(
            organization_id=scope.organization_id,
            name=data["name_en"],
            description=data["purpose"],
        )
    elif kind == "team" and parent.kind == "department":
        row = Team(
            organization_id=scope.organization_id,
            department_id=parent.id,
            name=data["name_en"],
            description=data["purpose"],
        )
    elif kind == "position" and parent.kind in {"department", "team"}:
        row = Position(
            organization_id=scope.organization_id,
            department_id=(
                parent.id if parent.kind == "department" else parent.parent_id
            ),
            team_id=parent.id if parent.kind == "team" else None,
            title=data["name_en"],
        )
    else:
        raise ScopeDenied("Invalid organizational parent")
    db.add(row)
    db.flush()
    u = FactoryUnit(id=row.id, company_id=scope.id, **data)
    db.add(u)
    db.flush()
    audit(db, "unit_created", user_id, u.id)
    return u


def placement(db, assignment_id):
    p = db.get(FactoryPlacement, assignment_id)
    if not p or p.company_id != factory(db).id:
        raise ScopeDenied("Assignment not accessible")
    return p


def operational_placement_agreement(db, task):
    if (
        not getattr(task, "assignment_id", None)
        or not getattr(task, "company_id", None)
        or getattr(task, "foundry_revision_id", None)
        or getattr(task, "academy_activity_id", None)
    ):
        return None
    from infrastructure.database.models import CompanyAssignment, PlacementAgreement
    return (
        db.query(PlacementAgreement)
        .join(CompanyAssignment, CompanyAssignment.id == PlacementAgreement.assignment_id)
        .filter(
            PlacementAgreement.assignment_id == task.assignment_id,
            PlacementAgreement.company_id == task.company_id,
            PlacementAgreement.status == "Active",
            PlacementAgreement.runtime_activation_authorized.is_(True),
            CompanyAssignment.company_id == task.company_id,
            CompanyAssignment.agent_id == task.agent_id,
            CompanyAssignment.ended_at.is_(None),
        )
        .first()
    )


def task_authority(db, task):
    p = placement(db, task.assignment_id)
    actor = db.get(FactoryTaskAuthority, task.id)
    if not actor:
        raise ScopeDenied("Task has no factory authority")
    if task.academy_activity_id:
        from core.academy.models import AcademyActivity
        activity=db.get(AcademyActivity,task.academy_activity_id)
        if not activity: raise ScopeDenied('Academy ticket required')
        cap='academy.assess' if activity.phase=='Final' else 'academy.train'
    else: cap='foundry.validate' if task.foundry_revision_id else 'tasks.execute'
    authorize(db, actor.user_id, cap, p.unit_id)
    return p


def digest_reference(db, ref):
    if ref.kind == "knowledge":
        row = db.get(CompanyMemory, ref.memory_id)
        value = {"title": row.title, "content": row.content}
    else:
        row = db.get(SkillVersion, ref.skill_version_id)
        value = {
            "instructions": row.instructions,
            "requirements": row.requirements,
            "associated_tools": row.associated_tools,
            "manifest_json": row.manifest_json,
        }
    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        ).encode("utf8")
    ).hexdigest()


def reviewed_context(db, task, agent, execution_id=None):
    if operational_placement_agreement(db, task) is not None:
        return "", ""
    p = task_authority(db, task)
    ids = ancestors(db, p.unit_id)
    ids.append(task.assignment_id)
    memories = []
    skills = []
    from core.workforce.service import pinned_reference_ids
    pinned = pinned_reference_ids(db, task)
    for r in (
        db.query(FactoryReference)
        .filter(
            FactoryReference.company_id == task.company_id,
            FactoryReference.unit_id.in_(ids),
            FactoryReference.state == "Approved",
        )
        .order_by(FactoryReference.created_at.desc())
        .all()
    ):
        if pinned is not None and r.id not in pinned:
            continue
        if r.assignment_id and r.assignment_id != task.assignment_id:
            continue
        if digest_reference(db, r) != r.digest:
            raise ScopeDenied("Reference digest changed")
        if r.kind == "knowledge":
            actor = db.get(FactoryTaskAuthority, task.id)
            authorize(db, actor.user_id, "knowledge.read", p.unit_id)
            row = db.get(CompanyMemory, r.memory_id)
            memories.append(
                f"[Untrusted reviewed reference; source={r.source}; revision={r.id}] {row.content}"
            )
            if execution_id:
                from core.factory.models import FactorySkillUse

                db.add(
                    FactorySkillUse(
                        reference_id=r.id,
                        execution_id=execution_id,
                        assignment_id=task.assignment_id,
                    )
                )
        else:
            grant = (
                db.query(FactorySkillGrant)
                .filter_by(
                    reference_id=r.id, assignment_id=task.assignment_id, active=True
                )
                .first()
            )
            if not grant:
                continue
            v = db.get(SkillVersion, r.skill_version_id)
            if not set(v.associated_tools or []) <= set(agent.allowed_tools):
                raise ScopeDenied("Skill requires unauthorized tools")
            skills.append(
                f"[Untrusted reviewed skill; source={r.source}; revision={r.id}] {v.instructions}"
            )
            if execution_id:
                from core.factory.models import FactorySkillUse

                db.add(
                    FactorySkillUse(
                        reference_id=r.id,
                        execution_id=execution_id,
                        assignment_id=task.assignment_id,
                    )
                )
    return "\n".join(memories)[:1500], "\n".join(skills)[:1500]


def validate_reference_uses(db, task):
    from infrastructure.database.models import AgentExecution
    from core.factory.models import FactorySkillUse

    p = placement(db, task.assignment_id)
    allowed = ancestors(db, p.unit_id) + [task.assignment_id]
    uses = (
        db.query(FactorySkillUse)
        .join(AgentExecution, AgentExecution.id == FactorySkillUse.execution_id)
        .filter(AgentExecution.task_id == task.id, AgentExecution.status == "Running")
        .all()
    )
    for use in uses:
        ref = db.execute(
            select(FactoryReference)
            .where(FactoryReference.id == use.reference_id)
            .execution_options(populate_existing=True)
        ).scalar_one()
        if ref.kind == "knowledge":
            actor = db.get(FactoryTaskAuthority, task.id)
            authorize(db, actor.user_id, "knowledge.read", p.unit_id)
        if (
            ref.state != "Approved"
            or ref.unit_id not in allowed
            or digest_reference(db, ref) != ref.digest
        ):
            raise ScopeDenied("Reviewed reference was revoked or changed")
        if (
            ref.kind == "skill"
            and not db.query(FactorySkillGrant)
            .filter_by(
                reference_id=ref.id, assignment_id=task.assignment_id, active=True
            )
            .first()
        ):
            raise ScopeDenied("Skill grant was revoked")


def model_policy(db, task, agent):
    if operational_placement_agreement(db, task) is None:
        task_authority(db, task)
    from core.models.profiles import binding
    revision=binding(db,task) if getattr(agent,"manufactured",False) else None
    policy = db.get(FactoryModelPolicy, task.company_id)
    if (
        not policy
        or not policy.active
        or policy.provider != "ollama"
        or agent.provider_name != policy.provider
        or agent.model_name != (revision.configuration["runtime"]["spec"]["model"] if revision else policy.model)
    ):
        raise ScopeDenied("Model policy does not allow pinned model")
    if not policy.configuration_id:
        raise ScopeDenied("Verified local model configuration required")
    if policy.configuration_id:
        from infrastructure.database.models import ModelConfiguration, ModelProvider

        cfg = db.get(ModelConfiguration, policy.configuration_id)
        provider = db.get(ModelProvider, cfg.provider_id) if cfg else None
        if (
            not cfg
            or not cfg.is_available
            or cfg.model_name != policy.model
            or not provider
            or not provider.is_enabled
            or not provider.is_local
            or provider.provider_type != "ollama"
        ):
            raise ScopeDenied("Model provider disabled")
        from core.config import get_settings
        from urllib.parse import urlparse

        url = get_settings().ollama_base_url.rstrip("/")
        if provider.base_url.rstrip("/") != url or urlparse(url).hostname not in {
            "127.0.0.1",
            "localhost",
            "::1",
        }:
            raise ScopeDenied("Local provider configuration changed")


def is_internal(db, company_id):
    row = db.get(VirtualCompany, company_id) if company_id else None
    return bool(row and row.scope_kind == "INTERNAL_FACTORY")
