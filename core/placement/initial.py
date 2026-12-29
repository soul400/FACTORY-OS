"""First operation only. Technical assignments never confer employment rights."""

from decimal import Decimal
from uuid import uuid4
from fastapi import HTTPException
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
from sqlalchemy import text
from core.placement import service, lifecycle
from core.mobility.service import _lock_employee, evaluate_qualification_gaps, BINDINGS
from core.workforce.mandates import authorize, record
from infrastructure.database.models import PlacementAgreement, utcnow


class Initial(BaseModel):
    model_config = ConfigDict(extra="forbid")
    company: str
    employee: str
    revision: str
    recommendation: str
    binding: str
    cost_center: str
    amount: Decimal = Field(gt=0, decimal_places=2, max_digits=14)
    end: AwareDatetime
    mandate: str
    reason: str = Field(min_length=5, max_length=300)


def require(condition):
    if not condition:
        raise ValueError(
            "First placement authority or current professional evidence unavailable"
        )


def verify(db, company, employee, revision, binding, recommendation):
    b = db.execute(
        text(BINDINGS + " AND b.id=:bid AND b.company_id=:c FOR UPDATE OF p"),
        dict(bid=binding, c=company),
    ).first()
    require(b and b.factory != company)
    require(
        db.scalar(
            text(
                """select exists(select from talent_requests tr join mobility_bindings mb on mb.id=:b
        where tr.id=:r and tr.blueprint=mb.blueprint_id)"""
            ),
            dict(b=binding, r=recommendation),
        )
    )
    service.verify_recruitment(
        db, recommendation, b.unit_id, b.factory, employee, revision
    )
    result = evaluate_qualification_gaps(
        db,
        employee_id=employee,
        revision_id=revision,
        destination_company_id=company,
        destination_role=b.title,
        destination_unit_id=b.department_id,
        binding_id=binding,
    )
    require(result["eligible"])
    return b


def place(db, actor, p):
    _lock_employee(db, p.employee)
    require(
        db.scalar(
            text("select id from manufactured_employees where id=:e for update"),
            dict(e=p.employee),
        )
    )
    require(
        not db.scalar(
            text(
                """select exists(select from placement_agreements where candidate_employee_id=:e)
       or exists(select from employee_revisions r join company_assignments a on a.agent_id=r.agent_id
       where r.employee_id=:e and not a.technical_validation)"""
            ),
            dict(e=p.employee),
        )
    )
    b = verify(db, p.company, p.employee, p.revision, p.binding, p.recommendation)
    grant = authorize(
        db, actor, b.unit_id, "placement", p.employee, p.reason, p.mandate
    )
    require(grant.company_id == p.company and utcnow() < p.end <= grant.expires)
    require(
        db.scalar(
            text(
                """select exists(select from company_memberships where company_id=:c and user_id=:a and role in ('owner','manager'))"""
            ),
            dict(c=p.company, a=actor),
        )
    )
    require(
        not db.scalar(
            text(
                """select exists(select from initial_factory_placements i join mobility_bindings old on old.id=i.binding
        join mobility_bindings b on b.position_id=old.position_id where b.id=:b)"""
            ),
            dict(b=p.binding),
        )
    )
    i = str(uuid4())
    db.execute(
        text(
            """insert into initial_factory_placements(id,employee,revision,recommendation,binding,mandate,actor,reason)
      values(:id,:employee,:revision,:recommendation,:binding,:mandate,:actor,:reason)"""
        ),
        dict(p.model_dump(), id=i, actor=actor),
    )
    req = service.request_placement(
        db,
        company_id=p.company,
        unit_id=b.department_id,
        recruitment_request_id=None,
        initial_factory_id=i,
        candidate_employee_id=p.employee,
        candidate_revision_id=p.revision,
        cost_center_id=p.cost_center,
        requested_by=actor,
        start_at=utcnow(),
        end_at=p.end,
        reserved_amount=p.amount,
    )
    _, agreement = service.authorize_placement(
        db,
        placement_request_id=req.id,
        company_id=p.company,
        reviewer_id=actor,
        decision="Approved",
        reason=p.reason,
    )
    record(
        db,
        actor,
        b.unit_id,
        p.company,
        "InitialFactoryPlacement",
        dict(p.model_dump(mode="json"), agreement=agreement.id, independent=False),
    )
    return agreement


def link(db, agreement):
    return db.execute(
        text(
            """select i.*,m.unit_id from initial_factory_placements i join placement_requests r on r.initial_factory_id=i.id
       join owner_mandates m on m.id=i.mandate where r.id=:rid"""
        ),
        dict(rid=agreement.placement_request_id),
    ).first()


def activate(db, actor, agreement_id, mandate, reason):
    agreement = db.get(PlacementAgreement, agreement_id, with_for_update=True)
    require(agreement and not agreement.runtime_activation_authorized)
    i = link(db, agreement)
    require(i and str(i.mandate) == mandate and actor == i.actor)
    authorize(db, actor, i.unit_id, "runtime", agreement.id, reason, mandate)
    verify(
        db, agreement.company_id, i.employee, i.revision, i.binding, i.recommendation
    )
    record(
        db,
        actor,
        i.unit_id,
        agreement.company_id,
        "Runtime",
        dict(agreement=agreement.id, mandate=mandate, reason=reason, independent=False),
    )
    require(runtime(db, agreement))
    db.info["initial_activation"] = agreement.id
    return lifecycle.activate_placement(
        db,
        placement_agreement_id=agreement.id,
        company_id=agreement.company_id,
        requested_by=i.actor,
        approved_by=actor,
        reason=reason,
    )


def runtime(db, agreement):
    i = link(db, agreement)
    if not i:
        return True
    if not db.scalar(
        text("select initial_runtime(:id,:who)"), dict(id=agreement.id, who=i.actor)
    ):
        return False
    try:
        verify(
            db,
            agreement.company_id,
            i.employee,
            i.revision,
            i.binding,
            i.recommendation,
        )
    except (ValueError, HTTPException, PermissionError):
        return False
    return True
