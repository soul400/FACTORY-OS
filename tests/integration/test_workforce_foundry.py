"""B3 uses real PostgreSQL/API/worker; model adapter follows shared test policy."""

from concurrent.futures import ThreadPoolExecutor
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
import pytest
from apps.api.main import app
from apps.worker.runner import run_once
from infrastructure.database.session import SessionLocal, engine
from infrastructure.database.models import (
    Agent,
    AgentVersion,
    Task,
    CompanyAssignment,
    ModelUsage,
    User,
)
from core.workforce.models import *
from core.workforce.service import digest

client = TestClient(app)
F = "/api/v2/factory"
B = F + "/foundry"


def post(path, body={}):
    r = client.post(path, json=body)
    assert r.status_code in (200, 201), r.text
    return r.json()


def setup():
    root = post(F + "/initialize", {"token_limit": 50000, "concurrency_limit": 3})["id"]
    units = client.get(F + "/organization/chart").json()
    departments = [x for x in units if x["kind"] == "department"]
    assert (
        client.put(
            F + "/models/policies", json={"provider": "ollama", "model": "qwen2.5:3b"}
        ).status_code
        == 200
    )
    return root, departments


def catalog(unit):
    family = post(
        B + "/families",
        {
            "unit_id": unit,
            "code": "neutral-analysis",
            "name_ar": "تحليل محايد",
            "name_en": "Neutral analysis",
        },
    )
    spec = {
        "name_ar": "محلل محايد",
        "name_en": "Neutral analyst",
        "level": "Foundation",
        "responsibilities": ["Neutral synthetic analysis"],
        "allowed_tools": ["system_analyze"],
        "human_review_requirements": ["Exact revision review"],
        "future_b4_criteria": ["Independent professional assessment"],
    }
    job = post(
        B + "/jobs",
        {"family_id": family["id"], "code": "neutral-analyst", "specification": spec},
    )
    bp_spec = {
        "name_ar": "قالب محايد",
        "name_en": "Neutral blueprint",
        "objectives": ["Neutral analysis"],
        "expected_inputs": ["Synthetic text"],
        "expected_outputs": ["Neutral sentence"],
        "model_name": "qwen2.5:3b",
        "allowed_tools": ["system_analyze"],
        "human_review_requirements": ["Technical reviewer"],
        "future_b4_criteria": ["B4 assessment required"],
    }
    bp = post(
        B + "/blueprints",
        {
            "unit_id": unit,
            "code": "neutral-blueprint",
            "job_revision_id": job["revision"]["id"],
            "specification": bp_spec,
        },
    )
    revision = bp["revision"]
    for decision in ["PendingReview", "Approved"]:
        post(
            B + "/blueprint-revisions/" + revision["id"] + "/review",
            {
                "digest": revision["digest"],
                "decision": decision,
                "reason": "Synthetic exact review",
            },
        )
    return family, job, bp, bp_spec


def employee(unit, bp, name="Neutral manufactured employee"):
    return post(
        B + "/employees",
        {
            "unit_id": unit,
            "blueprint_revision_id": bp["revision"]["id"],
            "configuration": {
                "name": name,
                "mission": "Produce a neutral synthetic response",
            },
        },
    )


def prepare(emp):
    revision = emp["revision"]
    for action in ["configure", "request_review"]:
        post(
            B + "/employee-revisions/" + revision["id"] + "/lifecycle",
            {
                "digest": revision["digest"],
                "action": action,
                "reason": "Explicit technical review",
            },
        )
    return post(
        B + "/employee-revisions/" + revision["id"] + "/validations",
        {
            "digest": revision["digest"],
            "reason": "Synthetic validation through governed worker",
        },
    )


def test_foundry_has_no_automatic_catalog_or_employee_creation():
    root, ds = setup()
    for path in ["families", "jobs", "blueprints", "employees", "validations"]:
        assert (
            client.get(B + "/" + path, params={"unit_id": root}).json()["items"] == []
        )
    with SessionLocal() as db:
        assert db.query(Agent).count() == 0


def test_manufacture_validate_passport_and_ledger_never_activate_or_qualify():
    root, ds = setup()
    family, job, bp, spec = catalog(ds[0]["id"])
    emp = employee(ds[0]["id"], bp)
    with SessionLocal() as db:
        a = db.get(Agent, emp["employee"]["agent_id"])
        assert a.manufactured and a.lifecycle_status == "Draft" and a.status == "Draft"
        assert db.query(ModelUsage).count() == 0
    run = prepare(emp)
    assert run_once("b3-governed-validation")
    result = client.get(B + "/validations/" + run["id"]).json()
    assert (
        result["state"] == "Passed"
        and result["task_status"] == "Completed"
        and result["usage"]
    )
    passport = client.get(
        B + "/employee-revisions/" + emp["revision"]["id"] + "/passport"
    ).json()
    assert (
        passport["state"] == "TechnicallyValidated"
        and passport["professional_qualification"] == "NotQualified"
        and passport["b4_required"] is True
    )
    assert passport["agent_version_id"] == emp["revision"]["agent_version_id"]
    assert all(
        x["difference"] == 0 for x in client.get(F + "/resources/reconciliation").json()
    )
    assert client.get(F + "/tasks").json() == []
    assert client.get(F + "/workforce/assignments").json() == []
    with SessionLocal() as db:
        assert db.get(Agent, emp["employee"]["agent_id"]).lifecycle_status == "Draft"


def test_legacy_paths_and_raw_sql_cannot_operationally_activate_or_certify():
    root, ds = setup()
    _, _, bp, _ = catalog(ds[0]["id"])
    emp = employee(ds[0]["id"], bp)
    aid = emp["employee"]["agent_id"]
    for path, body in [
        ("/api/v1/agents/" + aid + "/activate", {}),
        ("/api/v1/agents/" + aid + "/test", {"prompt": "Neutral test"}),
        (
            "/tasks",
            {
                "agent_id": aid,
                "title": "Forbidden operation",
                "objective": "Must not run",
            },
        ),
    ]:
        assert client.post(path, json=body).status_code in (400, 403, 409, 422)
    assert client.patch(
        "/api/v1/agents/" + aid, json={"mission": "Legacy bypass"}
    ).status_code in (400, 403, 409, 422)
    assert client.post("/api/v1/agents/" + aid + "/rollback/1").status_code in (
        400,
        403,
        404,
        409,
        422,
    )
    with engine.begin() as db:
        for sql, args in [
            (
                "update agents set lifecycle_status='Active',status='Active' where id=:id",
                {"id": aid},
            ),
            ("update agents set manufactured=false where id=:id", {"id": aid}),
            (
                "update employee_revisions set state='Qualified' where id=:id",
                {"id": emp["revision"]["id"]},
            ),
            (
                "update employee_revisions set state='TechnicallyValidated' where id=:id",
                {"id": emp["revision"]["id"]},
            ),
        ]:
            with pytest.raises(IntegrityError), db.begin_nested():
                db.execute(text(sql), args)
    with SessionLocal() as db:
        assert db.query(ModelUsage).count() == 0


def test_blueprint_and_employee_ceilings_review_digest_and_no_self_elevation():
    _, ds = setup()
    _, job, bp, spec = catalog(ds[0]["id"])
    bad = spec | {"allowed_tools": ["workspace_write"]}
    assert (
        client.post(
            B + "/blueprints/" + bp["blueprint"]["id"] + "/revisions",
            json={
                "job_revision_id": job["revision"]["id"],
                "specification": bad,
                "reason": "Rejected escalation",
            },
        ).status_code
        == 403
    )
    base = {
        "unit_id": ds[0]["id"],
        "blueprint_revision_id": bp["revision"]["id"],
        "configuration": {
            "name": "Rejected manufactured agent",
            "mission": "Neutral objective",
            "allowed_tools": ["workspace_write"],
        },
    }
    assert client.post(B + "/employees", json=base).status_code == 403
    base["configuration"] = {
        "name": "Rejected cap",
        "mission": "Neutral objective",
        "limits": {"max_tokens_per_task": 9000},
    }
    assert client.post(B + "/employees", json=base).status_code == 403
    assert (
        client.post(
            B + "/blueprint-revisions/" + bp["revision"]["id"] + "/review",
            json={"digest": "0" * 64, "decision": "Revoked", "reason": "Wrong digest"},
        ).status_code
        == 403
    )
    with SessionLocal() as db:
        assert db.query(ManufacturedEmployee).count() == 0


def test_revision_comparison_and_restore_append_history_and_require_new_validation():
    _, ds = setup()
    _, _, bp, _ = catalog(ds[0]["id"])
    emp = employee(ds[0]["id"], bp)
    run = prepare(emp)
    assert run_once("b3-version-one")
    original = client.get(
        B + "/employee-revisions/" + emp["revision"]["id"] + "/passport"
    ).json()
    new = post(
        B + "/employees/" + emp["employee"]["id"] + "/revisions",
        {
            "blueprint_revision_id": bp["revision"]["id"],
            "configuration": {
                "name": "Neutral manufactured employee",
                "mission": "A different neutral mission",
            },
            "reason": "Material mission revision",
        },
    )
    comparison = client.get(
        B + "/employees/" + emp["employee"]["id"] + "/compare",
        params={"left": emp["revision"]["id"], "right": new["id"]},
    ).json()
    assert comparison["differences"]
    restored = post(
        B + "/employees/" + emp["employee"]["id"] + "/restore",
        {
            "source_revision_id": emp["revision"]["id"],
            "reason": "Restore as a new draft",
        },
    )
    assert (
        restored["id"] != emp["revision"]["id"]
        and restored["state"] == "Draft"
        and restored["restored_from_id"] == emp["revision"]["id"]
    )
    restored_passport = client.get(
        B + "/employee-revisions/" + restored["id"] + "/passport"
    ).json()
    assert [v["agent_version"] for v in restored_passport["version_history"]] == [
        3,
        2,
        1,
    ]
    assert restored_passport["restored_from_id"] == emp["revision"]["id"]
    assert (
        client.get(
            B + "/employee-revisions/" + emp["revision"]["id"] + "/passport"
        ).json()
        == original
    )
    with engine.begin() as db:
        with pytest.raises(IntegrityError), db.begin_nested():
            db.execute(
                text("update agent_versions set spec_snapshot='{}' where id=:id"),
                {"id": emp["revision"]["agent_version_id"]},
            )


def test_suspension_and_cancellation_preserve_technical_history():
    _, ds = setup()
    _, _, bp, _ = catalog(ds[0]["id"])
    emp = employee(ds[0]["id"], bp)
    run = prepare(emp)
    post(
        B + "/validations/" + run["id"] + "/cancel", {"reason": "Neutral cancellation"}
    )
    assert client.get(B + "/validations/" + run["id"]).json()["state"] == "Cancelled"
    revision = emp["revision"]
    post(
        B + "/employee-revisions/" + revision["id"] + "/lifecycle",
        {
            "digest": revision["digest"],
            "action": "suspend",
            "reason": "Explicit suspension",
        },
    )
    passport = client.get(
        B + "/employee-revisions/" + revision["id"] + "/passport"
    ).json()
    assert (
        passport["suspended"]
        and passport["state"] == "Suspended"
        and passport["professional_qualification"] == "NotQualified"
    )


def test_cross_department_catalog_employee_passport_and_reference_denials():
    _, ds = setup()
    _, _, bp, _ = catalog(ds[0]["id"])
    emp = employee(ds[0]["id"], bp)
    account = post(
        F + "/access/accounts",
        {
            "username": "foundry-scope-reader",
            "password": "synthetic-foundry-reader-password",
        },
    )
    post(
        F + "/access/grants",
        {
            "user_id": account["id"],
            "unit_id": ds[1]["id"],
            "role": "workforce_designer",
        },
    )
    with TestClient(app) as reader:
        assert (
            reader.post(
                "/api/v1/auth/login",
                json={
                    "username": "foundry-scope-reader",
                    "password": "synthetic-foundry-reader-password",
                },
            ).status_code
            == 200
        )
        assert (
            reader.get(B + "/employees", params={"unit_id": ds[0]["id"]}).status_code
            == 403
        )
        assert (
            reader.get(
                B + "/employee-revisions/" + emp["revision"]["id"] + "/passport"
            ).status_code
            == 403
        )
        assert (
            reader.get(B + "/employees", params={"unit_id": ds[1]["id"]}).json()[
                "items"
            ]
            == []
        )
        assert reader.get("/api/v1/agents").status_code == 403


def test_technical_contract_failure_is_not_professional_qualification(monkeypatch):
    from core.models.gateway import ModelGateway, ModelResponse

    _, ds = setup()
    _, _, bp, _ = catalog(ds[0]["id"])
    emp = employee(ds[0]["id"], bp)
    prepare(emp)
    monkeypatch.setattr(
        ModelGateway,
        "generate",
        lambda self, **kw: ModelResponse("", kw["model"], "ollama", 12, 4, 1),
    )
    assert run_once("b3-invalid-output")
    passport = client.get(
        B + "/employee-revisions/" + emp["revision"]["id"] + "/passport"
    ).json()
    assert (
        passport["state"] == "ValidationFailed"
        and passport["professional_qualification"] == "NotQualified"
    )


def test_foundry_downgrade_refuses_manufactured_history():
    from alembic import command
    from alembic.config import Config

    _, ds = setup()
    _, _, bp, _ = catalog(ds[0]["id"])
    employee(ds[0]["id"], bp)
    with pytest.raises(RuntimeError, match="Refusing downgrade"):
        command.downgrade(Config("alembic.ini"), "0010_factory_operations")


def test_concurrent_blueprint_revisions_are_numbered_and_never_repin_employee():
    _, ds = setup()
    _, job, bp, spec = catalog(ds[0]["id"])
    emp = employee(ds[0]["id"], bp)

    def revise(number):
        return post(
            B + "/blueprints/" + bp["blueprint"]["id"] + "/revisions",
            {
                "job_revision_id": job["revision"]["id"],
                "specification": spec
                | {"objectives": ["Neutral revision " + str(number)]},
                "reason": "Concurrent immutable revision",
            },
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        versions = list(pool.map(revise, [1, 2]))
    assert sorted(v["version"] for v in versions) == [2, 3]
    passport = client.get(
        B + "/employee-revisions/" + emp["revision"]["id"] + "/passport"
    ).json()
    assert passport["blueprint_revision_id"] == bp["revision"]["id"]
    assert passport["blueprint_digest"] == bp["revision"]["digest"]


def test_pinned_knowledge_only_and_revocation_prevents_revalidation(monkeypatch):
    from core.models.gateway import ModelGateway, ModelResponse

    _, ds = setup()
    unit = ds[0]["id"]
    _, job, bp, spec = catalog(unit)
    refs = []
    for content in ["PINNED_NEUTRAL_REFERENCE", "UNPINNED_PRIVATE_REFERENCE"]:
        ref = post(
            F + "/knowledge",
            {
                "unit_id": unit,
                "title": "Neutral knowledge",
                "content": content,
                "source": "Synthetic fixture",
            },
        )
        post(
            F + "/references/" + ref["id"] + "/review",
            {"digest": ref["digest"], "decision": "Approved"},
        )
        refs.append(ref)
    skill = post(
        F + "/skills/import",
        {
            "unit_id": unit,
            "name": "Neutral pinned skill",
            "instructions": "PINNED_NEUTRAL_SKILL",
            "source": "Synthetic portable manifest",
        },
    )
    post(
        F + "/references/" + skill["id"] + "/review",
        {"digest": skill["digest"], "decision": "Approved"},
    )
    version = post(
        B + "/blueprints/" + bp["blueprint"]["id"] + "/revisions",
        {
            "job_revision_id": job["revision"]["id"],
            "specification": spec | {"reference_ids": [refs[0]["id"], skill["id"]]},
            "reason": "Pin exact portable knowledge",
        },
    )
    for state in ["PendingReview", "Approved"]:
        post(
            B + "/blueprint-revisions/" + version["id"] + "/review",
            {
                "digest": version["digest"],
                "decision": state,
                "reason": "Exact revision reviewed",
            },
        )
    emp = employee(unit, {"revision": version})
    captured = []

    def generate(self, **kwargs):
        captured.append(str(kwargs))
        return ModelResponse("Neutral result", kwargs["model"], "ollama", 12, 4, 1)

    monkeypatch.setattr(ModelGateway, "generate", generate)
    prepare(emp)
    assert run_once("b3-pinned-reference-check")
    assert len(captured) == 1 and "PINNED_NEUTRAL_REFERENCE" in captured[0]
    assert "UNPINNED_PRIVATE_REFERENCE" not in captured[0]
    assert "PINNED_NEUTRAL_SKILL" in captured[0]
    account = post(
        F + "/access/accounts",
        {"username": "b3-passport-auditor", "password": "synthetic-b3-auditor-only"},
    )
    post(
        F + "/access/grants",
        {"user_id": account["id"], "unit_id": unit, "role": "auditor"},
    )
    with TestClient(app) as reader:
        assert (
            reader.post(
                "/api/v1/auth/login",
                json={
                    "username": "b3-passport-auditor",
                    "password": "synthetic-b3-auditor-only",
                },
            ).status_code
            == 200
        )
        passport = reader.get(
            B + "/employee-revisions/" + emp["revision"]["id"] + "/passport"
        ).json()
        assert passport["references"] == [{"redacted": True}, {"redacted": True}]
        assert "PINNED_NEUTRAL_REFERENCE" not in str(
            passport
        ) and "PINNED_NEUTRAL_SKILL" not in str(passport)
    post(
        F + "/references/" + refs[0]["id"] + "/review",
        {"digest": refs[0]["digest"], "decision": "Revoked"},
    )
    assert (
        client.post(
            B + "/employee-revisions/" + emp["revision"]["id"] + "/lifecycle",
            json={
                "digest": emp["revision"]["digest"],
                "action": "request_review",
                "reason": "Revoked reference must fail",
            },
        ).status_code
        == 403
    )


def test_configuration_author_cannot_self_review_and_reviewer_has_no_execution_cap():
    _, ds = setup()
    _, _, bp, _ = catalog(ds[0]["id"])
    account = post(
        F + "/access/accounts",
        {"username": "b3-author", "password": "synthetic-b3-author-only"},
    )
    for role in ["workforce_designer", "technical_reviewer"]:
        post(
            F + "/access/grants",
            {"user_id": account["id"], "unit_id": ds[0]["id"], "role": role},
        )
    with TestClient(app) as author:
        assert (
            author.post(
                "/api/v1/auth/login",
                json={"username": "b3-author", "password": "synthetic-b3-author-only"},
            ).status_code
            == 200
        )
        caps = author.get(B + "/context", params={"unit_id": ds[0]["id"]}).json()[
            "capabilities"
        ]
        assert "foundry.validate" in caps and "tasks.execute" not in caps
        response = author.post(
            B + "/employees",
            json={
                "unit_id": ds[0]["id"],
                "blueprint_revision_id": bp["revision"]["id"],
                "configuration": {
                    "name": "Self review fixture",
                    "mission": "Neutral synthetic mission",
                },
            },
        )
        assert response.status_code == 201, response.text
        revision = response.json()["revision"]
        for action in ["configure", "request_review"]:
            assert (
                author.post(
                    B + "/employee-revisions/" + revision["id"] + "/lifecycle",
                    json={
                        "digest": revision["digest"],
                        "action": action,
                        "reason": "Explicit authored configuration",
                    },
                ).status_code
                == 200
            )
        assert (
            author.post(
                B + "/employee-revisions/" + revision["id"] + "/validations",
                json={"digest": revision["digest"], "reason": "Self review forbidden"},
            ).status_code
            == 403
        )
    with SessionLocal() as db:
        assert db.query(ModelUsage).count() == 0


def test_0011_upgrade_preserves_all_0010_rows_without_adoption():
    from alembic import command
    from alembic.config import Config

    setup()
    post("/agents", {"name": "Legacy neutral fixture", "role": "Analyst"})
    cfg = Config("alembic.ini")
    command.downgrade(cfg, "0010_factory_operations")
    with engine.connect() as db:
        tables = (
            db.execute(
                text(
                    "select tablename from pg_tables where schemaname='public' and tablename<>'alembic_version' order by 1"
                )
            )
            .scalars()
            .all()
        )

    def snapshot():
        with engine.connect() as db:
            return {
                table: sorted(
                    str(x)
                    for x in db.execute(
                        text(
                            "select to_jsonb(t) - 'manufactured' - 'foundry_revision_id' - 'technical_validation' - 'academy_activity_id' from \""
                            + table
                            + '" t'
                        )
                    ).scalars()
                )
                for table in tables
            }

    before = snapshot()
    command.upgrade(cfg, "head")
    assert snapshot() == before
    with SessionLocal() as db:
        assert db.query(Agent).count() == 1 and not db.query(Agent).one().manufactured
        assert db.query(ManufacturedEmployee).count() == 0
        assert db.query(JobFamily).count() == 0


def test_runtime_profile_binding_and_revocation(monkeypatch):
    # The existing transport fixture reports 12 synthetic input tokens.
    monkeypatch.setattr("core.models.accounting.count", lambda spec, messages: 12)
    _, units = setup()
    unit = units[0]["id"]
    _, _, bp, _ = catalog(unit)
    url = "/api/v1/workforce/model-lab"
    body = dict(
        unit_id=unit,
        job_code="neutral-analyst",
        model="qwen3.5:9b",
        reason="Synthetic isolated scope",
        company_limit=8000,
        employee_limit=6000,
        task_limit=4096,
        rate=2,
        company_cost=20000,
        employee_cost=10000,
        task_cost=8192,
    )
    assert client.post(
        url + "/profiles", json=dict(body, model="external")
    ).status_code in (403, 409)
    profile = post(url + "/profiles", body)["id"]

    def make(identity):
        return client.post(
            B + "/employees",
            json=dict(
                unit_id=unit,
                blueprint_revision_id=bp["revision"]["id"],
                configuration=dict(
                    name="Local analyst",
                    mission="Synthetic test only",
                    runtime_id=identity,
                ),
            ),
        )

    other = post(url + "/profiles", dict(body, unit_id=units[1]["id"]))["id"]
    assert make(other).status_code in (403, 409)
    assert make(
        post(url + "/profiles", dict(body, job_code="different"))["id"]
    ).status_code in (403, 409)
    employee = make(profile).json()
    prepare(employee)
    assert run_once("runtime-profile")
    lab = client.get(url).json()
    assert lab["active"] == "qwen2.5:3b"
    assert lab["usage"][0]["model"] == "qwen3.5:9b"
    assert lab["usage"][0]["input_tokens"] == 12
    assert lab["usage"][0]["cost"] == 32 and lab["usage"][0]["estimated"]
    with SessionLocal() as db:
        assert db.query(ModelUsage).one().estimated_cost_usd == pytest.approx(
            32 / 1_000_000
        )
    with pytest.raises(IntegrityError), engine.begin() as connection:
        connection.execute(
            text("update runtime_profiles set reason='tamper' where id=:id"),
            dict(id=profile),
        )
    with pytest.raises(IntegrityError), engine.begin() as connection:
        connection.execute(text("delete from runtime_receipts"))
    # Existing assignments and scores remain auditable after revocation.
    post(url + "/profiles/" + profile + "/revoke", {"reason": "End of isolated test"})
    assert make(profile).status_code in (403, 409)
    assert client.get(url).json()["usage"] == lab["usage"]
