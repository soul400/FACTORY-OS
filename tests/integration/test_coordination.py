from uuid import uuid4
from concurrent.futures import ThreadPoolExecutor
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from alembic import command
from alembic.config import Config
from infrastructure.database.session import engine
from fastapi.testclient import TestClient
from apps.api.main import app
import test_workforce_academy as b4

client = TestClient(app)
root = b4.F + "/coordination/"


def uid():
    return str(uuid4())


def payload(kind="Plan", candidate=None):
    return dict(
        kind=kind,
        title="Synthetic",
        objective="Coordinate",
        reason="First",
        request_id=uid(),
        steps=[
            dict(
                title="Stage",
                role="Reviewer",
                responsibility="Verify",
                competencies=["neutral-accuracy"],
                candidate=candidate,
                deliverable="Note",
                validation="Independent check",
                after=0,
            )
        ],
    )


def setup():
    b4.client = client
    b4.b3.client = client
    _, ds = b4.b3.setup()
    return ds[0]["id"], ds[1]["id"]


def actors(unit):
    return [
        b4.account("synthetic-" + role, role, unit)[1]
        for role in ("coord_reviewer", "coord_approver", "coordinator")
    ]


def event(c, url, seq, action, step=1):
    return c.post(
        url,
        json=dict(
            seq=seq,
            action=action,
            step=step,
            note="Administrative only",
            request_id=uid(),
        ),
    )


def counts():
    with engine.connect() as db:
        return [
            db.execute(text("select count(*) from " + t)).scalar()
            for t in ("tasks", "company_assignments", "factory_reservations", "agents")
        ]


def approve(unit, p):
    reviewer, approver, coordinator = actors(unit)
    url = root + unit
    r = client.post(url + "/drafts", json=p)
    assert r.status_code == 201, r.text
    path = url + "/" + r.json()["id"] + "/events"
    assert event(client, path, 1, "Submit").status_code == 200
    assert event(client, path, 2, "Review").status_code == 403
    assert event(reviewer, path, 2, "Review").status_code == 200
    assert event(reviewer, path, 3, "Approve").status_code == 403
    assert event(client, path, 3, "Approve").status_code == 403
    assert event(approver, path, 3, "Approve").status_code == 200
    return path, reviewer, coordinator


@pytest.mark.parametrize("kind", ["Team", "Plan", "Workflow"])
def test_administrative_only(kind):
    u, v = setup()
    before = counts()
    p = payload(kind)
    path, reviewer, c = approve(u, p)
    legacy = "/api/v1/companies/workflows/" + p["request_id"] + "/run"
    assert c.post(legacy).status_code == 403
    assert client.post(legacy).status_code == 404
    assert client.post(path.replace("/events", "/run")).status_code == 404
    assert event(c, path, 4, "Execute").status_code == 403
    assert event(c, path, 4, "Complete").status_code == 403
    assert event(c, path, 4, "Block").status_code == 200
    assert event(c, path, 5, "RequestReview").status_code == 200
    assert event(reviewer, path, 6, "Accept").status_code == 200
    assert event(c, path, 7, "Complete").status_code == 403
    assert event(c, path, 7, "Resolve").status_code == 200
    assert event(c, path, 8, "Complete").status_code == 200
    m = client.get(root + u).json()["metrics"]
    assert (
        m["progress"] == (1 if kind == "Plan" else None)
        and m["reviewed"] == 1
        and m["actual_tokens"] is None
    )
    assert counts() == before
    assert (
        client.post(
            root + v + "/drafts", json=dict(payload(kind), previous=p["request_id"])
        ).status_code
        == 403
    )
    assert (
        client.post(
            root + u + "/drafts", json=dict(payload(kind), previous=p["request_id"])
        ).status_code
        == 201
    )
    assert client.get(root + u).json()["metrics"] == m
    assert event(c, path, 9, "Cancel").status_code == 409
    assert len(client.get(root + u).json()["records"]) == 2
    for query in [
        "update coordination_revisions set version=4",
        "delete from coordination_events",
        "update coordination_events set note='new'",
    ]:
        with pytest.raises(IntegrityError), engine.begin() as db:
            db.execute(text(query))


def test_scope_and_invalid_contracts():
    u, v = setup()
    _, viewer = b4.account("coord-view", "coord_observer", u)
    assert viewer.get(root + v).status_code == 403
    assert viewer.get(root + uid()).status_code == 403
    assert viewer.post(root + u + "/drafts", json=payload()).status_code == 403
    assert TestClient(app).get(root + u).status_code == 401
    assert viewer.get(root + u).json()["metrics"]["progress"] is None
    p = payload("Workflow")
    for k in ("company_id", "user_id", "agent_id", "requested_tool", "assignment_id"):
        assert (
            client.post(root + u + "/drafts", json={**p, k: uid()}).status_code == 422
        )
    p["steps"][0]["after"] = 1
    assert client.post(root + u + "/drafts", json=p).status_code == 422


def test_concurrent_decision_and_replay():
    u, _ = setup()
    p = payload()
    url = root + u
    for _ in range(2):
        assert client.post(url + "/drafts", json=p).status_code == 201
    path = url + "/" + p["request_id"] + "/events"
    with ThreadPoolExecutor(2) as pool:
        assert sorted(
            pool.map(lambda _: event(client, path, 1, "Submit").status_code, range(2))
        ) == [200, 409]
    assert len(client.get(url).json()["records"][0]["records"]) == 1


def test_certificate_revocation():
    b4.client = client
    env = b4.setup()
    _, ev = b4.complete(env)
    cert = b4.certify(env, ev)
    u = env["unit"]
    with engine.connect() as db:
        candidate = db.execute(
            text("select employee_revision_id from academy_enrollments limit 1")
        ).scalar()
    p = payload("Team", candidate)
    before = counts()
    assert (
        client.post(root + env["departments"][1]["id"] + "/drafts", json=p).status_code
        == 403
    )
    approve(u, p)
    assert client.get(root + u).json()["metrics"]["validity"] == 1
    assert client.get(root + u).json()["metrics"]["coverage"] == 0
    from governance_fixture import map_legacy
    map_legacy(client,u,p["request_id"])
    assert client.get(root + u).json()["metrics"]["coverage"] == 1
    b4.post(
        b4.A + "/certificates/" + cert["id"] + "/decisions",
        dict(action="Revoked", reason="Synthetic revocation"),
        env["certifier"],
    )
    assert client.get(root + u).json()["metrics"]["validity"] == 0
    assert client.get(root + u).json()["metrics"]["coverage"] == 0
    assert counts() == before


def test_upgrade_and_rollback():
    u, _ = setup()
    cfg = Config("alembic.ini")
    command.downgrade(cfg, "0012_workforce_academy")

    def snapshot():
        with engine.connect() as db:
            names = db.execute(
                text(
                    "select tablename from pg_tables where schemaname='public' and tablename<>'alembic_version' and tablename not like 'coordination_%' and tablename not like 'governance_%' and tablename not like 'talent_%' and tablename not in ('company_cost_centers','placement_requests','placement_authorizations','placement_agreements','employee_capacity_windows','company_accounting_holds','placement_history','employee_lifecycle_activations','employee_lifecycle_events','employee_mobility_requests','employee_mobility_approvals','employee_mobility_agreements','employee_mobility_events','employee_mobility_extensions')"
                )
            ).scalars()
            return {
                t: sorted(
                    db.execute(
                        text('select row_to_json(r)::text from "' + t + '" r')
                    ).scalars()
                )
                for t in names
            }

    before = snapshot()
    command.upgrade(cfg, "head")
    assert snapshot() == (before | {"mobility_bindings": [], "owner_mandates": [], "workforce_records": [], "workforce_queue": [], "initial_factory_placements": [],
        "runtime_profiles": [], "runtime_receipts": [], "runtime_revocations": [], "runtime_usage": []})
    assert client.post(root + u + "/drafts", json=payload()).status_code == 201
    with pytest.raises(RuntimeError, match="Refusing downgrade"):
        command.downgrade(cfg, "0012_workforce_academy")
