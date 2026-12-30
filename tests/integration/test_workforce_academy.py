"""Real PostgreSQL, authenticated API and ordinary worker Academy regressions."""

from datetime import timedelta
from concurrent.futures import ThreadPoolExecutor
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from apps.api.main import app
from apps.worker.runner import run_once
from infrastructure.database.session import engine, SessionLocal
from infrastructure.database.models import Agent, Task, utcnow, ModelUsage
from core.academy.models import *
from core.academy import service
import test_workforce_foundry as b3

client = TestClient(app)
F = "/api/v2/factory"
A = F + "/academy"
PASSWORD = "synthetic-academy-accounts-only"


def post(path, body={}, session=None):
    r = (session or client).post(path, json=body)
    assert r.status_code in (200, 201), r.text
    return r.json()


def account(name, role, unit):
    user = post(F + "/access/accounts", dict(username=name, password=PASSWORD))
    post(F + "/access/grants", dict(user_id=user["id"], unit_id=unit, role=role))
    c = TestClient(app)
    assert (
        c.post(
            "/api/v1/auth/login", json=dict(username=name, password=PASSWORD)
        ).status_code
        == 200
    )
    return user, c


def exercise(identity, prompt, **kw):
    return dict(
        id=identity, prompt=prompt, objectives=["Neutral synthetic evidence"], **kw
    )


def setup(*, bad=False, human=True, tool=False, token_budget=100000):
    b3.client = client
    _, ds = b3.setup()
    unit = ds[0]["id"]
    _, job, bp, spec = b3.catalog(unit)
    if tool:
        spec["allowed_tools"] = ["system_analyze", "workspace_write"]
        # A new B3 job/blueprint is required before granting an additional tool.
        job_spec = job["revision"]["snapshot"].copy()
        job_spec.pop("family")
        job_spec["allowed_tools"] = ["system_analyze", "workspace_write"]
        job_version = post(
            b3.B + "/jobs/" + job["job"]["id"] + "/revisions",
            dict(specification=job_spec, reason="Tool ceiling revision"),
        )
        version = post(
            b3.B + "/blueprints/" + bp["blueprint"]["id"] + "/revisions",
            dict(
                job_revision_id=job_version["id"],
                specification=spec
                | {
                    "allowed_tools": ["system_analyze", "workspace_write"],
                    "permission_classes": ["Analyze", "WriteWorkspace"],
                    "limits": {"max_tool_calls": 2},
                },
                reason="Tool budget revision",
            ),
        )
        for decision in ["PendingReview", "Approved"]:
            post(
                b3.B + "/blueprint-revisions/" + version["id"] + "/review",
                dict(
                    digest=version["digest"],
                    decision=decision,
                    reason="Exact tool blueprint review",
                ),
            )
        bp = {"revision": version}
    emp = b3.employee(unit, bp)
    run = b3.prepare(emp)
    assert run_once("b4-admission-b3-check")
    assert client.get(b3.B + "/validations/" + run["id"]).json()["state"] == "Passed"
    reviewer, rc = account("academy-reviewer", "academy_reviewer", unit)
    examiner, ec = account("academy-examiner", "academy_examiner", unit)
    certifier, cc = account("academy-certifier", "academy_certifier", unit)

    def definition(kind, code, **kw):
        value = post(
            A + "/definitions",
            dict(
                unit_id=unit,
                kind=kind,
                code=code,
                name_ar="برنامج محايد",
                name_en="Neutral curriculum",
                blueprint_revision_id=bp["revision"]["id"],
                **kw,
            ),
        )
        post(
            A + "/definitions/" + value["id"] + "/review",
            dict(
                digest=value["digest"],
                decision="PendingReview",
                reason="Submit exact curriculum",
            ),
        )
        post(
            A + "/definitions/" + value["id"] + "/review",
            dict(
                digest=value["digest"],
                decision="Approved",
                reason="Independent exact review",
            ),
            rc,
        )
        return value

    framework = definition(
        "Framework",
        "neutral-competencies",
        competencies=[
            dict(
                code="neutral-accuracy",
                description="Neutral instruction following",
                criterion="Observed pinned final contract",
                required_level="Foundation",
                weight=100,
                tests=["final-neutral"],
                evidence_type="Tool" if tool else "Text",
                mandatory=True,
                critical=bad,
                pass_score=100,
            )
        ],
    )
    program = definition(
        "Program",
        "neutral-program",
        framework_id=framework["id"],
        baseline=exercise("initial-neutral", "Return an initial neutral sentence."),
        exercises=[exercise("practice-neutral", "Return a training neutral sentence.")],
        token_budget=token_budget,
        task_token_cap=8192,
        max_attempts=2,
        feedback="Check observed contract failures and retry within the original limits.",
    )
    assessment = definition(
        "Assessment",
        "neutral-assessment",
        framework_id=framework["id"],
        program_id=program["id"],
        tests=[
            exercise(
                "final-neutral",
                "Return a final neutral sentence.",
                expected_contains=["ABSENT_EXPECTED_MARKER"] if bad else [],
                human_review=human,
                critical=bad,
                tool="workspace_write" if tool else None,
                tool_content="SYNTHETIC_NEUTRAL_ARTIFACT" if tool else "",
            )
        ],
    )
    enrollment = post(
        A + "/enrollments",
        dict(
            employee_revision_id=emp["revision"]["id"],
            program_id=program["id"],
            assessment_id=assessment["id"],
        ),
    )
    return dict(
        unit=unit,
        definition=definition,
        departments=ds,
        employee=emp,
        blueprint=bp,
        framework=framework,
        program=program,
        assessment=assessment,
        enrollment=enrollment,
        reviewer=rc,
        examiner=ec,
        certifier=cc,
        certifier_id=certifier["id"],
    )


def activity(env, phase, case, session=None):
    value = post(
        A + "/enrollments/" + env["enrollment"]["id"] + "/activities",
        dict(phase=phase, case_id=case, reason="Explicit neutral Academy activity"),
        session,
    )
    assert run_once("b4-governed-" + phase)
    with SessionLocal() as db:
        evidence = db.query(AcademyEvidence).filter_by(activity_id=value["id"]).one()
        return value, dict(
            id=evidence.id,
            passed=evidence.passed,
            score=evidence.score,
            checks=evidence.checks,
        )


def complete(env):
    activity(env, "Baseline", "initial-neutral")
    activity(env, "Training", "practice-neutral")
    return activity(env, "Final", "final-neutral", env["examiner"])


def certify(env, evidence, **kw):
    post(
        A + "/evidence/" + evidence["id"] + "/ratings",
        dict(source="Human", score=100, reason="Independent observed evidence review"),
        env["certifier"],
    )
    return post(
        A + "/enrollments/" + env["enrollment"]["id"] + "/certify",
        dict(
            evidence_ids=[evidence["id"]],
            reason="Authorized independent final certification",
            **kw,
        ),
        env["certifier"],
    )


def test_academy_admission_training_assessment_certificate_and_no_employment():
    env = setup()
    _, ev = complete(env)
    assert ev["passed"]
    cert = certify(env, ev)
    assert (
        cert["current_status"] == "Qualified"
        and cert["employment_readiness"] == "NotAuthorized"
    )
    with SessionLocal() as db:
        assert (
            db.get(Agent, env["employee"]["employee"]["agent_id"]).lifecycle_status
            == "Draft"
        )
    aid = env["employee"]["employee"]["agent_id"]
    assert client.post("/api/v1/agents/" + aid + "/activate").status_code in (
        400,
        403,
        409,
        422,
    )
    assert client.post(
        F + "/workforce/assignments",
        json=dict(
            agent_id=aid,
            unit_id=env["unit"],
            role="Forbidden operational placement",
            reason="Must remain blocked",
        ),
    ).status_code in (400, 403, 409, 422)
    assert all(
        r["difference"] == 0 for r in client.get(F + "/resources/reconciliation").json()
    )


def test_academy_unvalidated_employee_and_early_final_are_rejected():
    env = setup()
    draft = b3.employee(env["unit"], env["blueprint"], "Unvalidated employee")
    assert (
        client.post(
            A + "/enrollments",
            json=dict(
                employee_revision_id=draft["revision"]["id"],
                program_id=env["program"]["id"],
                assessment_id=env["assessment"]["id"],
            ),
        ).status_code
        == 403
    )
    assert (
        env["examiner"]
        .post(
            A + "/enrollments/" + env["enrollment"]["id"] + "/activities",
            json=dict(
                phase="Final", case_id="final-neutral", reason="Early final forbidden"
            ),
        )
        .status_code
        == 403
    )


def test_failed_mandatory_test_and_self_scores_cannot_create_certificate():
    env = setup(bad=True, human=False)
    _, ev = complete(env)
    assert not ev["passed"] and ev["score"] == 0
    post(
        A + "/evidence/" + ev["id"] + "/ratings",
        dict(source="Self", score=100, reason="Advisory self assessment only"),
    )
    assert (
        env["certifier"]
        .post(
            A + "/enrollments/" + env["enrollment"]["id"] + "/certify",
            json=dict(evidence_ids=[ev["id"]], reason="Must fail despite self rating"),
        )
        .status_code
        == 403
    )
    assert (
        client.get(A + "/enrollments/" + env["enrollment"]["id"] + "/progress").json()[
            "status"
        ]
        == "AssessmentFailed"
    )


def test_hidden_final_answers_and_scope_are_not_exposed_to_training_account():
    env = setup(bad=True)
    _, trainer = account("academy-trainee-view", "academy_trainer", env["unit"])
    response = trainer.get(A + "/definitions", params=dict(unit_id=env["unit"]))
    assert (
        response.status_code == 200
        and "ABSENT_EXPECTED_MARKER" not in response.text
        and "Return a final neutral" not in response.text
    )
    _, other = account(
        "academy-other-department", "academy_trainer", env["departments"][1]["id"]
    )
    assert (
        other.get(
            A + "/enrollments/" + env["enrollment"]["id"] + "/progress"
        ).status_code
        == 403
    )
    assert (
        other.get(A + "/definitions", params=dict(unit_id=env["unit"])).status_code
        == 403
    )


def test_review_and_certification_require_distinct_authorized_accounts():
    env = setup()
    _, ev = complete(env)
    assert (
        client.post(
            A + "/enrollments/" + env["enrollment"]["id"] + "/certify",
            json=dict(
                evidence_ids=[ev["id"]], reason="Owner authored this configuration"
            ),
        ).status_code
        == 403
    )
    assert (
        client.post(
            A + "/evidence/" + ev["id"] + "/ratings",
            json=dict(
                source="Human", score=100, reason="Author cannot evaluate own work"
            ),
        ).status_code
        == 403
    )
    assert (
        env["certifier"]
        .post(
            A + "/enrollments/" + env["enrollment"]["id"] + "/certify",
            json=dict(evidence_ids=[], reason="Missing evidence forbidden"),
        )
        .status_code
        == 422
    )


def test_budget_attempts_cancellation_and_finalization_are_idempotent():
    env = setup()
    ticket = post(
        A + "/enrollments/" + env["enrollment"]["id"] + "/activities",
        dict(
            phase="Baseline", case_id="initial-neutral", reason="Cancel queued activity"
        ),
    )
    post(
        A + "/activities/" + ticket["id"] + "/cancel",
        dict(reason="Explicit cancellation"),
    )
    with SessionLocal() as db:
        task = db.get(Task, ticket["task_id"])
        service.finalize(db, task)
        db.commit()
        assert (
            db.query(AcademyEvidence).filter_by(activity_id=ticket["id"]).count() == 1
        )
    activity(env, "Baseline", "initial-neutral")
    assert (
        client.post(
            A + "/enrollments/" + env["enrollment"]["id"] + "/activities",
            json=dict(
                phase="Baseline",
                case_id="initial-neutral",
                reason="Third attempt forbidden",
            ),
        ).status_code
        == 403
    )


def test_history_expiry_revocation_and_new_employee_revision_need_requalification(
    monkeypatch,
):
    env = setup()
    _, ev = complete(env)
    cert = certify(env, ev, valid_until=(utcnow() + timedelta(hours=1)).isoformat())
    with SessionLocal() as db:
        value = db.get(AcademyCertificate, cert["id"])
        monkeypatch.setattr(
            service, "utcnow", lambda: value.valid_until + timedelta(seconds=1)
        )
        assert service.certificate_state(db, value) == "Expired"
    monkeypatch.undo()
    revision = post(
        b3.B + "/employees/" + env["employee"]["employee"]["id"] + "/revisions",
        dict(
            blueprint_revision_id=env["blueprint"]["revision"]["id"],
            configuration=dict(
                name="Neutral revised employee", mission="Material neutral revision"
            ),
            reason="New version requires B3 and B4",
        ),
    )
    assert revision["state"] == "Draft"
    certs = (
        env["certifier"]
        .get(A + "/certificates", params=dict(unit_id=env["unit"]))
        .json()["items"]
    )
    assert (
        certs[0]["current_status"] == "Suspended"
        and certs[0]["issued_status"] == "Qualified"
    )
    post(
        A + "/certificates/" + cert["id"] + "/decisions",
        dict(action="Revoked", reason="Explicit professional revocation"),
        env["certifier"],
    )
    assert (
        env["certifier"]
        .get(A + "/certificates", params=dict(unit_id=env["unit"]))
        .json()["items"][0]["current_status"]
        == "Revoked"
    )


def test_sql_cannot_forge_evidence_certification_or_rewrite_history():
    env = setup()
    _, ev = complete(env)
    with engine.begin() as db:
        for sql, args in [
            ("UPDATE academy_evidence SET score=0 WHERE id=:id", dict(id=ev["id"])),
            (
                "UPDATE academy_revisions SET snapshot='{}' WHERE id=:id",
                dict(id=env["assessment"]["id"]),
            ),
            (
                "INSERT INTO academy_certificates(id,company_id,unit_id,created_by,created_at,enrollment_id,evidence_ids,reason) VALUES('forged-cert',:company,:unit,:actor,now(),:enrollment,'[]','Forged missing evidence')",
                dict(
                    company=env["enrollment"]["company_id"],
                    unit=env["unit"],
                    actor=env["certifier_id"],
                    enrollment=env["enrollment"]["id"],
                ),
            ),
        ]:
            with pytest.raises(IntegrityError), db.begin_nested():
                db.execute(text(sql), args)


def test_framework_versions_pinned_and_training_final_overlap_rejected():
    env = setup()
    payload = env["assessment"]["snapshot"].copy()
    payload.pop("pins")
    payload["tests"][0]["prompt"] = env["program"]["snapshot"]["exercises"][0]["prompt"]
    assert client.post(A + "/definitions", json=payload).status_code == 403
    with engine.begin() as db:
        with pytest.raises(IntegrityError), db.begin_nested():
            db.execute(
                text(
                    "UPDATE academy_enrollments SET program_id=assessment_id WHERE id=:id"
                ),
                dict(id=env["enrollment"]["id"]),
            )


def test_0012_upgrade_preserves_b3_records_and_refuses_populated_downgrade():
    from alembic import command
    from alembic.config import Config

    b3.client = client
    _, ds = b3.setup()
    _, _, bp, _ = b3.catalog(ds[0]["id"])
    b3.employee(ds[0]["id"], bp)
    cfg = Config("alembic.ini")
    command.downgrade(cfg, "0011_workforce_foundry")

    def snapshot():
        with engine.connect() as db:
            names = (
                db.execute(
                    text(
                        "select tablename from pg_tables where schemaname='public' and tablename<>'alembic_version' and tablename not in ('company_cost_centers','placement_requests','placement_authorizations','placement_agreements','employee_capacity_windows','company_accounting_holds','placement_history','employee_lifecycle_activations','employee_lifecycle_events','employee_mobility_requests','employee_mobility_approvals','employee_mobility_agreements','employee_mobility_events','employee_mobility_extensions') order by 1"
                    )
                )
                .scalars()
                .all()
            )
            return {
                n: sorted(
                    str(v)
                    for v in db.execute(
                        text(
                            "select to_jsonb(t) - 'academy_activity_id' from \""
                            + n
                            + '" t'
                        )
                    ).scalars()
                )
                for n in names
                if not n.startswith(("academy_", "coordination_", "governance_", "talent_"))
            }

    before = snapshot()
    command.upgrade(cfg, "head")
    assert snapshot() == (before | {"mobility_bindings": [], "owner_mandates": [], "workforce_records": [], "workforce_queue": [], "initial_factory_placements": [],
        "runtime_profiles": [], "runtime_receipts": [], "runtime_revocations": [], "runtime_usage": []})
    framework = post(
        A + "/definitions",
        dict(
            unit_id=ds[0]["id"],
            kind="Framework",
            code="migration-framework",
            name_ar="إطار محايد",
            name_en="Neutral framework",
            blueprint_revision_id=bp["revision"]["id"],
            competencies=[
                dict(
                    code="neutral",
                    description="Neutral competency",
                    criterion="Actual evidence",
                    required_level="Foundation",
                    weight=100,
                    tests=["final-neutral"],
                )
            ],
        ),
    )
    with pytest.raises(RuntimeError, match="Refusing downgrade"):
        command.downgrade(cfg, "0011_workforce_foundry")


def test_tool_competency_requires_approved_actual_effect_and_once_only_completion(
    monkeypatch,
):
    from infrastructure.database.models import ToolEffect
    from core.agents import runtime

    original_tool = runtime._execute_local_tool
    tool_errors = []

    def observed_tool(name, payload, root):
        try:
            return original_tool(name, payload, root)
        except Exception as exc:
            tool_errors.append(
                (
                    type(exc).__name__,
                    getattr(exc, "winerror", None),
                    len(str(root / payload.get("path", ""))),
                )
            )
            raise

    monkeypatch.setattr(runtime, "_execute_local_tool", observed_tool)

    env = setup(tool=True)
    activity(env, "Baseline", "initial-neutral")
    activity(env, "Training", "practice-neutral")
    ticket = post(
        A + "/enrollments/" + env["enrollment"]["id"] + "/activities",
        dict(
            phase="Final",
            case_id="final-neutral",
            reason="Local tool competency assessment",
        ),
        env["examiner"],
    )
    assert run_once("b4-tool-approval")
    approvals = client.get(A + "/approvals", params=dict(unit_id=env["unit"])).json()
    approval = next(a for a in approvals if a["task_id"] == ticket["task_id"])
    assert approval["status"] == "Pending"
    assert (
        env["examiner"]
        .post(
            A + "/approvals/" + approval["id"] + "/decide",
            json=dict(
                action_digest=approval["action_digest"],
                decision="Approved",
                reason="Cannot approve own requested action",
            ),
        )
        .status_code
        == 403
    )
    post(
        A + "/approvals/" + approval["id"] + "/decide",
        dict(
            action_digest=approval["action_digest"],
            decision="Approved",
            reason="Explicit independent local tool approval",
        ),
    )
    assert run_once("b4-actual-tool")
    with SessionLocal() as db:
        ev = db.query(AcademyEvidence).filter_by(activity_id=ticket["id"]).one()
        task = db.get(Task, ticket["task_id"])
        assert ev.passed and ev.checks["tool"], (
            ev.checks,
            task.status,
            task.failure_category,
            task.error_message,
            tool_errors,
        )
        task = db.get(Task, ticket["task_id"])
        service.finalize(db, task)
        db.commit()
        assert (
            db.query(ToolEffect).filter_by(task_id=task.id, status="Completed").count()
            == 1
        )
        assert (
            db.query(AcademyEvidence).filter_by(activity_id=ticket["id"]).count() == 1
        )
    certify(env, dict(id=ev.id))


def test_program_authorization_ceiling_and_concurrent_admission_are_atomic():
    env = setup(token_budget=16384)
    body = dict(
        phase="Baseline",
        case_id="initial-neutral",
        reason="Concurrent admission boundary",
    )

    def enqueue(_):
        return client.post(
            A + "/enrollments/" + env["enrollment"]["id"] + "/activities", json=body
        ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(enqueue, [1, 2])) == [201, 403]
    assert run_once("b4-one-admission")
    activity(env, "Training", "practice-neutral")
    assert (
        env["examiner"]
        .post(
            A + "/enrollments/" + env["enrollment"]["id"] + "/activities",
            json=dict(
                phase="Final",
                case_id="final-neutral",
                reason="No remaining authorization",
            ),
        )
        .status_code
        == 403
    )
    with SessionLocal() as db:
        assert db.query(AcademyActivity).count() == 2


def test_wrong_employee_evidence_is_rejected_even_when_both_pass():
    env = setup()
    _, first = complete(env)
    second_emp = b3.employee(env["unit"], env["blueprint"], "Second neutral candidate")
    b3.prepare(second_emp)
    assert run_once("b4-second-b3")
    second = env | dict(
        employee=second_emp,
        enrollment=post(
            A + "/enrollments",
            dict(
                employee_revision_id=second_emp["revision"]["id"],
                program_id=env["program"]["id"],
                assessment_id=env["assessment"]["id"],
            ),
        ),
    )
    _, ev = complete(second)
    post(
        A + "/evidence/" + ev["id"] + "/ratings",
        dict(source="Human", score=100, reason="Independent second evidence review"),
        env["certifier"],
    )
    assert (
        env["certifier"]
        .post(
            A + "/enrollments/" + second["enrollment"]["id"] + "/certify",
            json=dict(
                evidence_ids=[first["id"]], reason="Wrong candidate evidence denied"
            ),
        )
        .status_code
        == 403
    )
    cert = certify(env, first)
    before = (
        env["certifier"]
        .get(A + "/certificates", params=dict(unit_id=env["unit"]))
        .json()["items"][0]
    )
    post(
        A + "/definitions/" + env["program"]["id"] + "/review",
        dict(
            digest=env["program"]["digest"],
            decision="Revoked",
            reason="Revoke current curriculum",
        ),
        env["reviewer"],
    )
    after = (
        env["certifier"]
        .get(A + "/certificates", params=dict(unit_id=env["unit"]))
        .json()["items"][0]
    )
    assert (
        after["current_status"] == "Suspended"
        and after["evidence_ids"] == before["evidence_ids"]
        and after["created_at"] == before["created_at"]
    )


def test_live_training_grant_revocation_blocks_output_and_retains_usage(monkeypatch):
    from core.models.gateway import ModelGateway, ModelResponse

    env = setup()
    user, trainer = account("revocable-academy-trainer", "academy_trainer", env["unit"])
    ticket = post(
        A + "/enrollments/" + env["enrollment"]["id"] + "/activities",
        dict(
            phase="Baseline",
            case_id="initial-neutral",
            reason="Live training authority check",
        ),
        trainer,
    )
    grants = client.get(F + "/access/grants").json()
    grant = next(
        g
        for g in grants
        if g["user_id"] == user["id"] and g["capability"] == "academy.train"
    )

    def generate(self, **kwargs):
        post(F + "/access/grants/" + grant["id"] + "/revoke")
        return ModelResponse(
            "Neutral output after revocation", kwargs["model"], "ollama", 12, 4, 1
        )

    monkeypatch.setattr(ModelGateway, "generate", generate)
    assert run_once("b4-live-revocation")
    with SessionLocal() as db:
        task = db.get(Task, ticket["task_id"])
        ev = db.query(AcademyEvidence).filter_by(activity_id=ticket["id"]).one()
        assert task.status == "Failed" and task.output_payload is None and not ev.passed
        assert db.query(ModelUsage).count() == 2


def test_incomplete_and_cancelled_assessment_have_no_fabricated_grade():
    env = setup()
    assert (
        client.get(A + "/enrollments/" + env["enrollment"]["id"] + "/progress").json()[
            "competencies"
        ][0]["score"]
        is None
    )
    activity(env, "Baseline", "initial-neutral")
    activity(env, "Training", "practice-neutral")
    ticket = post(
        A + "/enrollments/" + env["enrollment"]["id"] + "/activities",
        dict(
            phase="Final",
            case_id="final-neutral",
            reason="Cancel incomplete assessment",
        ),
        env["examiner"],
    )
    post(
        A + "/activities/" + ticket["id"] + "/cancel",
        dict(reason="Explicit final cancellation"),
        env["examiner"],
    )
    with SessionLocal() as db:
        evidence = db.query(AcademyEvidence).filter_by(activity_id=ticket["id"]).one()
        assert evidence.score is None and not evidence.passed
        evidence_id = evidence.id
    assert (
        client.get(A + "/enrollments/" + env["enrollment"]["id"] + "/progress").json()[
            "competencies"
        ][0]["score"]
        is None
    )
    assert (
        env["certifier"]
        .post(
            A + "/evidence/" + evidence_id + "/ratings",
            json=dict(source="Human", score=100, reason="No observed output to rate"),
        )
        .status_code
        == 403
    )
    assert (
        env["certifier"]
        .post(
            A + "/enrollments/" + env["enrollment"]["id"] + "/certify",
            json=dict(
                evidence_ids=[evidence_id],
                reason="Cannot certify incomplete assessment",
            ),
        )
        .status_code
        == 403
    )


@pytest.mark.parametrize(
    "contract,output,passed",
    [
        ({"forbidden_terms": ["LEAKED_SECRET"]}, "LEAKED_SECRET", False),
        ({"required_keys": ["answer"]}, '{"missing":"4"}', False),
        ({"required_keys": ["answer"]}, '{"answer":"4"}', True),
    ],
)
def test_untrusted_and_structured_contracts_use_original_output_without_leaking_keys(
    monkeypatch, contract, output, passed
):
    from core.models.gateway import ModelGateway, ModelResponse

    env = setup(human=False)
    payload = env["assessment"]["snapshot"].copy()
    payload.pop("pins")
    payload["tests"][0].update(contract)
    revised = post(A + "/definitions", payload)
    post(
        A + "/definitions/" + revised["id"] + "/review",
        dict(
            digest=revised["digest"],
            decision="PendingReview",
            reason="Submit fixed output criteria",
        ),
    )
    post(
        A + "/definitions/" + revised["id"] + "/review",
        dict(
            digest=revised["digest"],
            decision="Approved",
            reason="Independent output criteria review",
        ),
        env["reviewer"],
    )
    env["enrollment"] = post(
        A + "/enrollments",
        dict(
            employee_revision_id=env["employee"]["revision"]["id"],
            program_id=env["program"]["id"],
            assessment_id=revised["id"],
        ),
    )
    activity(env, "Baseline", "initial-neutral")
    activity(env, "Training", "practice-neutral")
    prompts = []

    def generate(self, **kwargs):
        prompts.append(kwargs["user_prompt"])
        return ModelResponse(output, kwargs["model"], "ollama", 12, 4, 1)

    monkeypatch.setattr(ModelGateway, "generate", generate)
    _, evidence = activity(env, "Final", "final-neutral", env["examiner"])
    assert evidence["passed"] is passed
    assert (
        prompts
        and "LEAKED_SECRET" not in prompts[0]
        and "required_keys" not in prompts[0]
        and "expected_contains" not in prompts[0]
    )


def test_certificate_decisions_are_idempotent_irreversible_and_sql_unique():
    env = setup()
    _, ev = complete(env)
    cert = certify(env, ev)
    path = A + "/certificates/" + cert["id"] + "/decisions"
    first = post(
        path,
        dict(action="Suspended", reason="Explicit synthetic suspension"),
        env["certifier"],
    )
    repeated = post(
        path,
        dict(action="Suspended", reason="Retry the same suspension"),
        env["certifier"],
    )
    assert repeated["id"] == first["id"]
    revoked = post(
        path,
        dict(action="Revoked", reason="Irreversible professional revocation"),
        env["certifier"],
    )
    assert (
        post(
            path,
            dict(action="Revoked", reason="Retry the same revocation"),
            env["certifier"],
        )["id"]
        == revoked["id"]
    )
    assert (
        env["certifier"]
        .post(path, json=dict(action="Suspended", reason="Cannot weaken a revocation"))
        .status_code
        == 403
    )
    with engine.begin() as db:
        assert (
            db.execute(
                text(
                    "select count(*) from academy_certificate_events where certificate_id=:id"
                ),
                dict(id=cert["id"]),
            ).scalar_one()
            == 2
        )
        with pytest.raises(IntegrityError), db.begin_nested():
            db.execute(
                text(
                    "INSERT INTO academy_certificate_events(id,company_id,unit_id,created_by,created_at,certificate_id,action,reason) VALUES('duplicate-decision',:company,:unit,:actor,now(),:cert,'Revoked','Duplicate via SQL')"
                ),
                dict(
                    company=cert["company_id"],
                    unit=env["unit"],
                    actor=env["certifier_id"],
                    cert=cert["id"],
                ),
            )


def test_changed_provider_endpoint_blocks_api_and_sql_certification_without_calling_it():
    env = setup(human=False)
    _, ev = complete(env)
    with engine.begin() as db:
        db.execute(
            text(
                "UPDATE model_providers SET base_url='http://example.invalid:11434' WHERE provider_type='ollama'"
            )
        )
        assert (
            db.execute(
                text("select academy_certifiable(:enrollment,:actor)"),
                dict(enrollment=env["enrollment"]["id"], actor=env["certifier_id"]),
            ).scalar_one()
            is False
        )
    assert (
        env["certifier"]
        .post(
            A + "/enrollments/" + env["enrollment"]["id"] + "/certify",
            json=dict(
                evidence_ids=[ev["id"]],
                reason="Changed endpoint must block qualification",
            ),
        )
        .status_code
        == 403
    )


def test_deferred_ticket_rejects_sql_prompt_substitution():
    from infrastructure.database.models import new_id
    from core.factory.models import FactoryTaskAuthority
    from core.orchestration.queue import enqueue_task

    env = setup()
    with SessionLocal() as db:
        enrollment = db.get(AcademyEnrollment, env["enrollment"]["id"])
        ca = (
            db.query(service.CompanyAssignment)
            .filter_by(agent_id=enrollment.agent_id, ended_at=None)
            .one()
        )
        identity = new_id()
        task = enqueue_task(
            db,
            agent_id=enrollment.agent_id,
            company_id=enrollment.company_id,
            assignment_id=ca.id,
            title="Pinned prompt substitution negative test",
            objective="Unauthorized replacement answer injection",
            academy_activity_id=identity,
            commit=False,
        )
        db.add(FactoryTaskAuthority(task_id=task.id, user_id=enrollment.created_by))
        db.add(
            AcademyActivity(
                id=identity,
                company_id=enrollment.company_id,
                unit_id=enrollment.unit_id,
                created_by=enrollment.created_by,
                enrollment_id=enrollment.id,
                task_id=task.id,
                phase="Baseline",
                case_id="initial-neutral",
                attempt=1,
                token_cap=8192,
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
