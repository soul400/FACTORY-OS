"""Synthetic Windows/PostgreSQL acceptance for professional records."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Event

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, event, text
from sqlalchemy.exc import IntegrityError

from governance_fixture import Registry, academy, competency, framework
from test_governance_registry import client, isolated_clients
from infrastructure.database.session import engine
from infrastructure.database.models import utcnow


def setup():
    env = academy.setup()
    u = env["unit"]
    user, peer = academy.account("professional-peer", "talent_reviewer", u)
    env.update(user=user, peer=peer)
    body = dict(
        revision_id=env["employee"]["revision"]["id"],
        display_name="محرر Neutral",
        headline="Professional heading",
        summary="Public description",
    )
    return env, "/api/v2/factory/talent/" + u + "/profiles", body


def create(url, body):
    result = client.post(url, json=body)
    assert result.status_code == 201, result.text
    return url + "/" + result.json()["id"]


def decide(path, state, seq=0, who=client):
    return who.post(
        path + "/decisions",
        json=dict(state=state, seq=seq, reason="Independent synthetic review"),
    )


def publish(env, url, body):
    path = create(url, body)
    assert decide(path, "PendingReview").status_code == 200
    assert decide(path, "Published", 1, env["peer"]).status_code == 200
    return path


def counts():
    with engine.connect() as db:
        return [
            db.scalar(text("select count(*) from " + t))
            for t in [
                "agents",
                "company_assignments",
                "tasks",
                "factory_grants",
                "model_usage",
                "factory_reservations",
            ]
        ]


def test_publication_has_no_operational_effect():
    env, url, body = setup()
    assert not client.get(url).json()["items"]
    _, reader = academy.account("professional-reader", "talent_reader", env["unit"])
    before = counts()
    path = create(url, body)
    assert reader.get(path).status_code == 404
    assert not reader.get(url).json()["items"]
    assert decide(path, "PendingReview").status_code == 200
    assert decide(path, "Published", 1).status_code == 409
    assert decide(path, "Published", 1, env["peer"]).status_code == 200
    item = reader.get(path).json()
    assert item["availability"] == "Unknown" and item["verification"] == "Unverified"
    assert not item["actions"] and "history" not in item
    assert counts() == before
    with engine.connect() as db:
        assert db.scalar(
            text(
                "select bool_and(lifecycle_status='Draft' and status='Draft') from agents where manufactured"
            )
        )
    assert decide(path, "Suspended", 2).status_code == 200
    assert reader.get(path).status_code == 404


def test_rejection_replacement_and_immutable_history():
    env, url, body = setup()
    path = create(url, body)
    assert decide(path, "PendingReview").status_code == 200
    assert decide(path, "Rejected", 1, env["peer"]).status_code == 200
    assert client.post(url, json=body).status_code == 409
    updated = publish(
        env, url, dict(body, previous=path.split("/")[-1], summary="Revised")
    )
    assert decide(path, "Published", 1, env["peer"]).status_code in (404, 409)
    detail = client.get(updated).json()
    assert {h["version"] for h in detail["history"]} == {1, 2}
    assert any(h["summary"] == body["summary"] for h in detail["history"])
    for stmt in ["delete from talent_events", "update talent_profiles set version=99"]:
        with pytest.raises(IntegrityError), engine.begin() as db:
            db.execute(text(stmt))


def test_search_authorized_job_and_private_boundaries():
    env, url, body = setup()
    path = publish(env, url, body)
    for q in ["محرر", "neutral", env["employee"]["employee"]["id"]]:
        result = client.get(url, params=dict(q=q, limit=1)).json()
        assert len(result["items"]) == 1 and set(result) == {"items", "after", "rights"}
    assert client.get(url, params={"limit": 51}).status_code == 422
    _, other = academy.account(
        "other-unit-reader", "talent_reader", env["departments"][1]["id"]
    )
    for route in (url, path, url + "?q=neutral"):
        response = other.get(route)
        assert response.status_code == 403 and "Neutral" not in response.text
    own = url.replace(env["unit"], env["departments"][1]["id"])
    assert other.get(own).json()["items"] == []
    assert other.get(path.replace(url, own)).status_code == 404
    for key in (
        "system_prompt",
        "configuration",
        "workspace",
        "evidence_ids",
        "api_key",
    ):
        assert key not in client.get(path).text
    assert (
        client.post(url, json=dict(body, summary="API key private")).status_code == 422
    )
    assert client.post(url, json=dict(body, score=99)).status_code == 422
    jobs = url.removesuffix("profiles") + "jobs"
    job = client.get(jobs).json()["items"][0]
    data = dict(description_ar="وصف مهني", description_en="Professional description")
    assert client.post(jobs + "/" + job["id"], json=data).status_code == 201
    assert client.post(jobs + "/" + job["id"], json=data).status_code == 409
    assert (
        client.get(jobs).json()["items"][0]["description_ar"] == data["description_ar"]
    )


def test_concurrent_review():
    env, url, body = setup()
    path = create(url, body)
    decide(path, "PendingReview")
    with ThreadPoolExecutor(2) as pool:
        codes = list(
            pool.map(
                lambda state: decide(path, state, 1, env["peer"]).status_code,
                ["Published", "Rejected"],
            )
        )
    assert sorted(codes) == [200, 409]


def test_permission_removed_while_waiting():
    env, url, body = setup()
    path = create(url, body)
    decide(path, "PendingReview")
    grant = next(
        g
        for g in client.get(academy.F + "/access/grants").json()
        if g["user_id"] == env["user"]["id"] and g["capability"] == "talent.publish"
    )
    arrived, release = Event(), Event()

    def barrier(conn, cursor, stmt, *args):
        if (
            "FROM factory_units" in stmt
            and "FOR UPDATE" in stmt
            and not arrived.is_set()
        ):
            arrived.set()
            assert release.wait(30)

    event.listen(engine, "before_cursor_execute", barrier)
    try:
        with ThreadPoolExecutor(1) as pool:
            pending = pool.submit(decide, path, "Published", 1, env["peer"])
            try:
                assert arrived.wait(15)
                academy.post(academy.F + "/access/grants/" + grant["id"] + "/revoke")
            finally:
                release.set()
            assert pending.result().status_code == 403
    finally:
        event.remove(engine, "before_cursor_execute", barrier)
    assert client.get(path).json()["state"] == "PendingReview"


def test_current_evidence_and_direct_mapping_only(monkeypatch):
    env, url, body = setup()
    _, ev = academy.complete(env)
    end = utcnow() + timedelta(hours=1)
    cert = academy.certify(env, ev, valid_until=end.isoformat())
    body["certificates"] = [cert["id"]]
    assert (
        client.post(
            url, json=dict(body, certificates=body["certificates"] * 2)
        ).status_code
        == 409
    )
    reg = Registry(client, env["unit"])
    academy.post(
        academy.F + "/access/grants",
        dict(user_id=reg.uid["id"], unit_id=env["unit"], role="academy_trainer"),
    )
    frame = reg.approve(framework())
    comp = reg.approve(competency(frame["id"]))
    with engine.connect() as db:
        source = db.scalar(
            text("select id from academy_revisions where kind='Framework'")
        )
    link = reg.approve(
        dict(
            kind="Mapping",
            origin="Academy",
            origin_id=source,
            step=0,
            legacy="neutral-accuracy",
            target_id=comp["id"],
            level="L1 Foundation",
            justification="Verified neutral rubric",
        )
    )
    path = publish(env, url, body)
    assert client.get(
        url, params=dict(competency=comp["id"], level="L1 Foundation")
    ).json()["items"]
    assert not client.get(url, params=dict(level="L5 Principal")).json()["items"]
    assert client.get(path).json()["certificates"][0]["status"] == "Qualified"
    with monkeypatch.context() as ctx:
        ctx.setattr(academy.service, "utcnow", lambda: end + timedelta(seconds=1))
        assert client.get(path).json()["specialties"] == [{"status": "Expired"}]
        assert client.get(path).json()["certificates"][0]["status"] == "Expired"
    assert reg.decision(link, "Revoked").status_code == 200
    assert not client.get(url, params=dict(competency=comp["id"])).json()["items"]
    academy.post(
        academy.A + "/certificates/" + cert["id"] + "/decisions",
        dict(action="Revoked", reason="Explicit professional revocation"),
        env["certifier"],
    )
    assert client.get(path).json()["specialties"] == [{"status": "Revoked"}]


def test_new_employee_revision_invalidates_pending_decision():
    env, url, body = setup()
    path = create(url, body)
    decide(path, "PendingReview")
    academy.post(
        academy.b3.B + "/employees/" + env["employee"]["employee"]["id"] + "/revisions",
        dict(
            blueprint_revision_id=env["blueprint"]["revision"]["id"],
            configuration=dict(
                name="Neutral revised employee", mission="Material neutral revision"
            ),
            reason="New version requires B3 and B4",
        ),
    )
    assert decide(path, "Published", 1, env["peer"]).status_code == 409
    assert client.get(path).json()["verification"] == "Stale"


def test_talent_migration_and_interrupted_upgrade():
    env, url, body = setup()
    cfg = Config("alembic.ini")
    command.downgrade(cfg, "0014_competency_governance")

    def snapshot():
        with engine.connect() as db:
            names = db.scalars(
                text(
                    "select tablename from pg_tables where schemaname='public' and tablename<>'alembic_version' and tablename not like 'talent_%' and tablename not in ('company_cost_centers','placement_requests','placement_authorizations','placement_agreements','employee_capacity_windows','company_accounting_holds','placement_history','employee_lifecycle_activations','employee_lifecycle_events','employee_mobility_requests','employee_mobility_approvals','employee_mobility_agreements','employee_mobility_events','employee_mobility_extensions')"
                )
            )
            return {
                n: sorted(
                    db.scalars(
                        text(
                            "select (to_jsonb(r) - 'placement_agreement_id')::text from \"company_assignments\" r"
                            if n == "company_assignments"
                            else 'select row_to_json(r)::text from "' + n + '" r'
                        )
                    )
                )
                for n in names
            }

    old = snapshot()

    def interrupt(conn, cursor, stmt, *args):
        if "CREATE TABLE talent_profiles" in stmt:
            raise RuntimeError("Interrupted")

    event.listen(Engine, "after_cursor_execute", interrupt)
    try:
        with pytest.raises(RuntimeError, match="Interrupted"):
            command.upgrade(cfg, "head")
    finally:
        event.remove(Engine, "after_cursor_execute", interrupt)
    assert snapshot() == old
    command.upgrade(cfg, "head")
    assert snapshot() == (old | {"mobility_bindings": [], "owner_mandates": [], "workforce_records": [], "workforce_queue": [], "initial_factory_placements": [],
        "runtime_profiles": [], "runtime_receipts": [], "runtime_revocations": [], "runtime_usage": []}) and not client.get(url).json()["items"]
    create(url, body)
    with pytest.raises(RuntimeError, match="Refusing downgrade"):
        command.downgrade(cfg, "0014_competency_governance")


def test_two_specialties_require_independent_programs_and_live_evidence():
    env, url, body = setup()
    _, ev = academy.complete(env)
    first = academy.certify(env, ev)

    def definition(kind, **data):
        value = academy.post(
            academy.A + "/definitions",
            dict(
                unit_id=env["unit"],
                kind=kind,
                code="second-" + kind.lower(),
                name_en="Second specialty",
                name_ar="تخصص مستقل",
                blueprint_revision_id=env["blueprint"]["revision"]["id"],
                framework_id=env["framework"]["id"],
                **data,
            ),
        )
        for state, actor in [("PendingReview", client), ("Approved", env["reviewer"])]:
            academy.post(
                academy.A + "/definitions/" + value["id"] + "/review",
                dict(
                    digest=value["digest"],
                    decision=state,
                    reason="Independent synthetic curriculum",
                ),
                actor,
            )
        return value["id"]

    program = definition(
        "Program",
        baseline=academy.exercise(
            "initial-neutral", "Respond with an initial sentence."
        ),
        exercises=[
            academy.exercise("practice-neutral", "Respond with a practice sentence.")
        ],
        token_budget=100000,
        task_token_cap=8192,
        max_attempts=2,
        feedback="Check the evidence before final review.",
    )
    assessment = definition(
        "Assessment",
        program_id=program,
        tests=[
            academy.exercise(
                "final-neutral", "Return a second final sentence.", human_review=True
            )
        ],
    )
    env["enrollment"] = academy.post(
        academy.A + "/enrollments",
        dict(
            employee_revision_id=body["revision_id"],
            program_id=program,
            assessment_id=assessment,
        ),
    )
    _, ev = academy.complete(env)
    second = academy.certify(env, ev)
    path = publish(env, url, dict(body, certificates=[first["id"], second["id"]]))
    assert len(client.get(path).json()["specialties"]) == 2
    assert client.get(url, params=dict(specialty="Second specialty")).json()["items"]
    revision = env["employee"]["revision"]
    academy.post(
        academy.b3.B + "/employee-revisions/" + revision["id"] + "/lifecycle",
        dict(digest=revision["digest"], action="suspend", reason="Explicit suspension"),
    )
    assert all(
        s["status"] == "Suspended" for s in client.get(path).json()["specialties"]
    )
    assert not client.get(url, params=dict(specialty="Second specialty")).json()[
        "items"
    ]


def test_discovery_grant_does_not_open_source_or_other_drafts():
    env, url, body = setup()
    _, reader = academy.account("limited-reader", "talent_reader", env["unit"])
    path = create(url, body)
    assert reader.get(path).status_code == 404
    assert reader.get(url).json()["after"] is None
    assert reader.post(url, json=body).status_code == 403
    assert (
        reader.get(
            academy.A + "/certificates", params={"unit_id": env["unit"]}
        ).status_code
        == 403
    )
    assert reader.get("/api/v2/factory/governance/" + env["unit"]).status_code == 403
