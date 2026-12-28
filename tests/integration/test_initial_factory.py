from datetime import timedelta
from concurrent.futures import ThreadPoolExecutor
from sqlalchemy import text
from test_governance_registry import isolated_clients
from test_mobility_b66 import _setup_two_companies_and_employee
from infrastructure.database.session import SessionLocal
from infrastructure.database.models import (
    User,
    CompanyMembership,
    PlacementAgreement,
    utcnow,
)
from core.placement import lifecycle

base = "/api/v1/workforce"


def context(previous=False):
    from test_recruitment import client

    c = _setup_two_companies_and_employee("initial-owner", initial_only=not previous)
    with SessionLocal() as db:
        owner = db.query(User).filter_by(role="owner").one()
        db.add(
            CompanyMembership(
                user_id=owner.id, company_id=c["comp_b_id"], role="manager"
            )
        )
        db.commit()
    policy = dict(
        company_id=c["comp_b_id"],
        unit_id=c["unit_a_id"],
        mode="SoloOwnerGovernance",
        scopes=["placement", "runtime"],
        risks="Single owner review",
        restrictions="No external tools",
        days=5,
    )
    response = client.post(base + "/mandates", json=policy)
    assert response.status_code == 200, response.text
    payload = dict(
        company=c["comp_b_id"],
        employee=c["emp_id"],
        revision=c["rev_id"],
        binding=c["binding"],
        recommendation=c["rec_id"],
        cost_center=c["cc_b_id"],
        amount="10.00",
        end=(utcnow() + timedelta(days=1)).isoformat(),
        mandate=response.json()["id"],
        reason="Reviewed candidate and opening",
    )
    return client, c, policy, payload


def test_atomic_first_hire_and_separate_authority(isolated_clients):
    client, c, policy, p = context()
    for changes in [
        dict(amount="5000"),
        dict(company=c["comp_a_id"]),
        dict(revision="missing"),
        dict(binding="missing"),
    ]:
        assert (
            client.post(base + "/initial", json=dict(p, **changes)).status_code == 409
        )
    with ThreadPoolExecutor(2) as pool:
        results = list(
            pool.map(lambda _: client.post(base + "/initial", json=p), range(2))
        )
    assert sorted(x.status_code for x in results) == [200, 409], [
        x.text for x in results
    ]
    result = next(x.json() for x in results if x.status_code == 200)
    assert not result["runtime"]
    ag = result["agreement"]
    with SessionLocal() as db:
        assert not db.get(PlacementAgreement, ag).runtime_activation_authorized
        assert db.scalar(text("select count(*) from company_accounting_holds")) == 1
    decision = dict(
        reason="Explicit runtime approval",
        action="Runtime",
        mandate=p["mandate"],
    )
    assert client.post(base + "/runtime/" + ag, json=decision).status_code == 200
    from infrastructure.database.models import Task, CompanyAssignment
    from apps.worker.runner import run_once

    with SessionLocal() as db:
        assignment = db.get(
            CompanyAssignment, db.get(PlacementAgreement, ag).assignment_id
        )
        task = Task(
            agent_id=assignment.agent_id,
            company_id=assignment.company_id,
            assignment_id=assignment.id,
            title="First assignment",
            objective="Analyze evidence",
            status="Queued",
            max_retries=0,
        )
        db.add(task)
        db.commit()
    assert run_once("first-assignment")
    with SessionLocal() as db:
        assert db.get(Task, task.id).status == "Completed"
    assert (
        client.post(
            base + "/mandates",
            json=dict(policy, scopes=[], mode="EnterpriseGovernance"),
        ).status_code
        == 200
    )
    with SessionLocal() as db:
        from core.placement.initial import runtime

        assert not runtime(db, db.get(PlacementAgreement, ag))
        assert not lifecycle.check_runtime_authorized(
            db, company_id=c["comp_b_id"], assignment_id=assignment.id
        )


def test_never_substitute_for_mobility_or_rehire(isolated_clients):
    client, c, _, p = context(previous=True)
    assert client.post(base + "/initial", json=p).status_code == 409
    with SessionLocal() as db:
        db.execute(
            text("update company_assignments set ended_at=now() where id=:a"),
            dict(a=c["assign_a_id"]),
        )
        ag = db.get(PlacementAgreement, c["ag_a_id"])
        ag.runtime_activation_authorized = False
        ag.status = "Completed"
        db.commit()
    assert client.post(base + "/initial", json=p).status_code == 409
