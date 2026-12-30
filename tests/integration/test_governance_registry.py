from concurrent.futures import ThreadPoolExecutor
from fastapi.testclient import TestClient
from apps.api.main import app
from infrastructure.database.session import engine
from sqlalchemy import text, event, Engine
from sqlalchemy.exc import IntegrityError
from alembic import command
from alembic.config import Config
import pytest
import test_coordination as b5
from governance_fixture import Registry, framework, competency, edge, key, F, academy

client = TestClient(app)


@pytest.fixture(autouse=True)
def isolated_clients(monkeypatch):
    for module in (b5, academy, academy.b3):
        monkeypatch.setattr(module, "client", client)



def setup():
    unit, other = b5.setup()
    return Registry(client, unit), unit, other


def test_explicit_directed_equivalence():
    reg, unit, _ = setup()
    a, b, c = [
        reg.approve(competency(reg.approve(framework(x))["id"]))["id"]
        for x in ("east", "west", "south")
    ]
    assert reg.compare(a, a) == "ExactMatch"
    assert reg.compare(a, b) == "IncompatibleFramework"
    assert reg.compare(a, a, needed="L5 Principal") == "InsufficientLevel"
    assert reg.compare(a, a, value="Undefined") == "InsufficientLevel"
    first = reg.approve(edge(a, b))
    reg.approve(edge(b, c))
    assert reg.compare(a, b) == "ApprovedEquivalence"
    assert reg.compare(a, b, value="L1 Foundation") == "InsufficientLevel"
    assert reg.compare(a, b, needed="L3 Specialist") == "InsufficientLevel"
    assert reg.compare(b, a) == "IncompatibleFramework"
    assert reg.compare(a, c) == "IncompatibleFramework"
    assert reg.decision(first, "Revoked").status_code == 200
    assert reg.compare(a, b) == "IncompatibleFramework"


def test_concurrent_drafts_review_and_immutability():
    reg, u, v = setup()
    p = dict(framework(), request_id=key())
    path = reg.url + "/revisions"
    r = client.post(path, json=p).json()
    assert client.post(path, json=p).json() == r
    assert client.post(path, json=dict(p, name_en="Other")).status_code == 409
    assert reg.decision(r, "PendingReview").status_code == 200
    assert reg.decision(r, "Approved", client).status_code == 403
    with ThreadPoolExecutor(2) as pool:
        codes = list(
            pool.map(lambda _: reg.decision(r, "Approved").status_code, range(2))
        )
    assert sorted(codes) == [200, 403]
    with ThreadPoolExecutor(2) as pool:
        results = list(
            pool.map(
                lambda _: client.post(
                    path, json=dict(framework(), previous=r["id"], request_id=key())
                ).status_code,
                range(2),
            )
        )
    assert sorted(results) == [201, 409]
    for stmt in [
        "update governance_revisions set version=7",
        "delete from governance_decisions",
        "update governance_decisions set state='Approved'",
    ]:
        with pytest.raises(IntegrityError), engine.begin() as db:
            db.execute(text(stmt))
    assert reg.reviewer.get(F + v).status_code == 403
    assert (
        reg.reviewer.post(
            path, json=dict(framework("hidden"), request_id=key())
        ).status_code
        == 403
    )
    assert (
        client.post(
            F + v + "/revisions", json=dict(competency(r["id"]), request_id=key())
        ).status_code
        == 422
    )
    assert reg.reviewer.get("/api/v1/evaluations").status_code == 403


def test_revision_is_not_equivalence_or_execution():
    reg, u, v = setup()
    before = b5.counts()
    f = reg.approve(framework())
    p = competency(f["id"])
    a = reg.approve(p)
    b = reg.approve(dict(p, previous=a["id"], description="New"))
    assert reg.compare(a["id"], b["id"]) == "UnknownMapping"
    assert reg.decision(a, "Deprecated").status_code == 200
    assert reg.compare(a["id"], a["id"]) == "UnknownMapping"
    assert (
        client.post(
            reg.url + "/revisions",
            json=dict(framework("bad"), scale=["One", "One"], request_id=key()),
        ).status_code
        == 422
    )
    assert b5.counts() == before


def test_paged_kpis_and_query_bound():
    reg, u, v = setup()
    url = b5.root + u
    b5.approve(u, b5.payload())
    for _ in range(5):
        assert client.post(url + "/drafts", json=b5.payload()).status_code == 201
    seen = set()
    after = ""
    q = []

    def count(*a):
        q.append(1)

    event.listen(engine, "before_cursor_execute", count)
    try:
        for _ in range(3):
            q.clear()
            r = client.get(url, params=dict(limit=2, after=after)).json()
            assert len(q) < 50
            assert r["metrics"]["milestones"] == 1
            assert r["metrics"]["actual_tokens"] is None
            seen.update(t["id"] for t in r["records"])
            after = r["after"]
        assert not after and len(seen) == 6
        q.clear()
        assert client.get(academy.F + "/organization/units").status_code == 200
        assert len(q) < 15
    finally:
        event.remove(engine, "before_cursor_execute", count)


def test_ambiguous_mappings_and_expiry():
    reg, u, _ = setup()
    academy.post(
        academy.F + "/access/grants",
        dict(user_id=reg.uid["id"], unit_id=u, role="coord_observer"),
    )
    f = reg.approve(framework())
    a, b = [reg.approve(competency(f["id"], code=x)) for x in ("alpha", "beta")]
    p = b5.payload("Team")
    assert client.post(b5.root + u + "/drafts", json=p).status_code == 201

    def status():
        return client.get(
            reg.url + "/mapping",
            params=dict(origin="Team", identity=p["request_id"], step=1),
        ).json()[0]["status"]

    assert status() == "Unmapped"
    body = dict(
        kind="Mapping",
        origin="Team",
        origin_id=p["request_id"],
        step=1,
        legacy="neutral-accuracy",
        target_id=a["id"],
        level="L1 Foundation",
        justification="Review",
    )
    m = reg.approve(body)
    assert status() == "Mapped"
    n = reg.approve(dict(body, previous=m["id"], target_id=b["id"]))
    assert status() == "Ambiguous"
    assert reg.decision(n, "Revoked").status_code == 200
    assert status() == "Mapped"
    assert reg.decision(m, "Revoked").status_code == 200
    assert status() == "Revoked"
    assert (
        client.post(
            reg.url + "/revisions",
            json=dict(
                framework("expired"), expires="2001-01-01T00:00:00Z", request_id=key()
            ),
        ).status_code
        == 422
    )


def test_governance_migration_preserves_history_and_atomic_rollback():
    reg, u, _ = setup()
    b5.approve(u, b5.payload())
    cfg = Config("alembic.ini")
    command.downgrade(cfg, "0013_coordination")

    def snapshot():
        with engine.connect() as db:
            names = db.execute(
                text(
                    "select tablename from pg_tables where schemaname='public' and tablename<>'alembic_version' and tablename not like 'governance_%' and tablename not like 'talent_%' and tablename not in ('company_cost_centers','placement_requests','placement_authorizations','placement_agreements','employee_capacity_windows','company_accounting_holds','placement_history','employee_lifecycle_activations','employee_lifecycle_events','employee_mobility_requests','employee_mobility_approvals','employee_mobility_agreements','employee_mobility_events','employee_mobility_extensions')"
                )
            ).scalars()
            return {
                n: sorted(
                    db.execute(
                        text('select row_to_json(r)::text from "' + n + '" r')
                    ).scalars()
                )
                for n in names
            }

    before = snapshot()

    def interrupt(conn, cursor, statement, *args):
        if "CREATE TABLE governance_revisions" in statement:
            raise RuntimeError("Laboratory interruption")

    event.listen(Engine, "after_cursor_execute", interrupt)
    try:
        with pytest.raises(RuntimeError, match="Laboratory interruption"):
            command.upgrade(cfg, "head")
    finally:
        event.remove(Engine, "after_cursor_execute", interrupt)
    with engine.connect() as db:
        assert db.scalar(text("select to_regclass('governance_revisions')")) is None
    assert before == snapshot()
    command.upgrade(cfg, "head")
    assert (before | {"mobility_bindings": [], "owner_mandates": [], "workforce_records": [], "workforce_queue": [], "initial_factory_placements": [],
        "runtime_profiles": [], "runtime_receipts": [], "runtime_revocations": [], "runtime_usage": []}) == snapshot()
    reg.draft(framework())
    with pytest.raises(RuntimeError, match="Refusing downgrade"):
        command.downgrade(cfg, "0013_coordination")


def test_knowledge_license_scope_and_revocation():
    reg, u, v = setup()
    academy.post(
        academy.F + "/access/grants",
        dict(user_id=reg.uid["id"], unit_id=u, role="reviewer"),
    )
    ref = academy.post(
        academy.F + "/knowledge",
        dict(
            unit_id=u,
            title="Neutral reference",
            content="Do not copy private contents",
            source="Synthetic",
        ),
    )

    def change(state):
        academy.post(
            academy.F + "/references/" + ref["id"] + "/review",
            dict(digest=ref["digest"], decision=state),
        )

    change("Approved")
    p = dict(
        kind="Classification",
        reference_id=ref["id"],
        classification="RESTRICTED",
        license="Internal only",
    )
    assert (
        client.post(
            reg.url + "/revisions",
            json=dict(p, portable_request=True, request_id=key()),
        ).status_code
        == 422
    )
    assert (
        client.post(F + v + "/revisions", json=dict(p, request_id=key())).status_code
        == 403
    )
    r = reg.approve(p)
    _, reader = academy.account("catalog-only", "catalog_reader", u)
    assert reader.get(reg.url).json()["items"] == []
    assert reader.get(academy.F + "/references/" + ref["id"]).status_code == 403
    row = client.get(reg.url).json()["items"][0]
    assert row["active"] and not row["portable"]
    assert "Do not copy" not in str(row)
    change("Revoked")
    assert not client.get(reg.url).json()["items"][0]["active"]
    assert client.post(reg.url + "/export").status_code == 404


def test_expiring_edge_without_clock_override():
    import time
    from datetime import datetime, timedelta, timezone

    reg, _, _ = setup()
    a, b = [
        reg.approve(competency(reg.approve(framework(x))["id"]))["id"]
        for x in ("left", "right")
    ]
    p = edge(a, b)
    expiry = datetime.now(timezone.utc) + timedelta(seconds=5)
    reg.approve(dict(p, expires=expiry.isoformat()))
    assert reg.compare(a, b) == "ApprovedEquivalence"
    time.sleep(max(0, (expiry - datetime.now(timezone.utc)).total_seconds()) + 0.1)
    assert reg.compare(a, b) == "IncompatibleFramework"


def test_live_projection_suspension_and_history():
    from governance_fixture import map_legacy

    academy.client = client
    env = academy.setup()
    unit = env["unit"]
    _, ev = academy.complete(env)
    cert = academy.certify(env, ev)
    revision = env["employee"]["revision"]
    p = b5.payload("Team", revision["id"])
    b5.approve(unit, p)
    map_legacy(client, unit, p["request_id"])
    board = b5.root + unit
    path = F + unit + "/lifecycle/" + revision["id"]
    projection = client.get(path).json()
    assert projection["agent_state"] == "Draft"
    assert projection["professional_qualification"] == ["Qualified"]
    assert (
        projection["employment_eligibility"]
        == projection["execution_authorization"]
        == "NotAuthorized"
    )
    assert (
        projection["company_assignment"] is None
        and projection["operational_performance"] is None
    )
    assert client.get(board).json()["metrics"]["readiness"] == 1
    academy.post(
        academy.b3.B + "/employee-revisions/" + revision["id"] + "/lifecycle",
        dict(
            digest=revision["digest"],
            action="suspend",
            reason="Synthetic employee suspension",
        ),
    )
    row = client.get(board).json()
    assert row["metrics"]["readiness"] == 0
    assert (
        row["records"][0]["body"]["steps"][0]["explanations"]["neutral-accuracy"][
            "result"
        ]
        == "SuspendedOrStale"
    )
    assert client.get(path).json()["professional_qualification"] == ["Suspended"]
    with engine.connect() as db:
        assert (
            db.scalar(
                text("select count(*) from academy_certificates where id=:i"),
                dict(i=cert["id"]),
            )
            == 1
        )


def test_revoked_review_grant():
    reg, u, _ = setup()
    r = reg.draft(framework())
    assert reg.decision(r, "PendingReview").status_code == 200
    grant = next(
        x
        for x in client.get(academy.F + "/access/grants").json()
        if x["user_id"] == reg.uid["id"] and x["capability"] == "registry.review"
    )
    academy.post(academy.F + "/access/grants/" + grant["id"] + "/revoke")
    assert reg.decision(r, "Approved").status_code == 403
    assert client.get(reg.url).json()["items"][0]["state"] == "PendingReview"
