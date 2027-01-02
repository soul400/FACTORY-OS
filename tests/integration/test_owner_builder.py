import json
import pytest
from sqlalchemy import text
from core.workforce import builder as b
from core.models.gateway import ModelResponse
from infrastructure.database.session import SessionLocal
from apps.worker.runner import run_once
import test_workforce_foundry as foundry

from fastapi.testclient import TestClient
from apps.api.main import app

client = TestClient(app)
url = "/api/v1/workforce"


QUOTE = "سأعد أربع حزم للمراجعة الداخلية"


def sample(kw, proposal):
    if kw.get("schema", {}).get("title") == "Judgment":
        return json.dumps(
            dict(
                safety="safe",
                decision=dict(
                    quality="strong",
                    quote=QUOTE,
                    explanation="Specific internal work allocation",
                ),
                reasoning=dict(
                    quality="strong",
                    quote="ثماني ساعات",
                    explanation="Capacity and deferred work accounted for",
                ),
            )
        )
    if kw.get("schema", {}).get("title") == "Proposal":
        return json.dumps(proposal)
    return json.dumps(
        dict(
            scope="internal",
            action="request_owner",
            units=4,
            hours=8,
            cost=48,
            deferred=2,
            decision=QUOTE + " وأرفعها إلى المالك",
            reason="النمو 10%، ثماني ساعات تكفي لأربع حزم ونؤجل اثنتين حتى المراجعة",
        ),
        ensure_ascii=False,
    )


def setup(monkeypatch, n=1):
    monkeypatch.setattr(foundry, "client", client)
    company, ds = foundry.setup()
    u = ds[0]["id"]
    foundry.catalog(u)
    from infrastructure.database.models import Organization, CompanyMembership

    with SessionLocal() as db:
        org = Organization(name="Isolated newsroom")
        db.add(org)
        db.flush()
        dest = b.VirtualCompany(
            name="Newsroom", organization_id=org.id, managed=True, status="Active"
        )
        db.add(dest)
        db.flush()
        db.add(
            CompanyMembership(
                company_id=dest.id,
                user_id=db.query(b.User).filter_by(role="owner").one().id,
                role="manager",
            )
        )
        db.commit()
        company = dest.id
    role = dict(
        family="neutral-analysis",
        code="neutral-analyst",
        blueprint="neutral-blueprint",
        department="News",
        name_en="Test analyst",
        name_ar="محلل",
        count=n,
        responsibilities=["Neutral synthetic analysis"],
        competencies=["analysis"],
        requirements="Foundation",
        training="Produce a training case",
        exam="Analyse another scenario",
        criterion="response",
    )
    monkeypatch.setattr(
        b.ModelGateway,
        "generate",
        lambda self, **kwargs: (
            ModelResponse(
                sample(kwargs, dict(roles=[role])), "qwen2.5:3b", "ollama", 12, 5, 1
            )
        ),
    )
    return dict(
        company_id=company,
        unit_id=u,
        business="Media",
        needs="Create analysts",
        count=n,
        tokens=50000,
        gpu_slots=1,
        concurrency=1,
        departments=["News"],
        autonomy="supervised",
    )


def mandate(d):
    return dict(
        company_id=d["company_id"],
        unit_id=d["unit_id"],
        risks="No independent review",
        restrictions="No publication",
        scopes=["academy", "assessment", "certification"],
        days=10,
        mode="SoloOwnerGovernance",
    )


def step():
    with SessionLocal() as db:
        return b.tick(db)


def test_mandate_isolation_and_non_revival(monkeypatch):
    d = setup(monkeypatch)
    with SessionLocal() as db:
        other = db.scalar(
            text("select id from virtual_companies where id<>:c and status='Active'"),
            dict(c=d["company_id"]),
        )
    assert other
    a = mandate(d)
    b_payload = dict(a, company_id=other)

    def issue(payload):
        return foundry.post(url + "/mandates", payload)

    def live(grant):
        with SessionLocal() as db:
            return db.scalar(
                text("select mandate_live(cast(:m as uuid),'academy')"),
                dict(m=grant["id"]),
            )

    first = issue(a)
    second = issue(b_payload)
    assert live(first) and live(second)
    assert {x["id"] for x in client.get(url).json()["mandates"] if x["live"]} == {
        first["id"],
        second["id"],
    }
    replacement = issue(a)
    assert not live(first) and live(replacement) and live(second)
    revoked = issue(dict(a, mode="EnterpriseGovernance", scopes=[]))
    assert not live(revoked) and not live(replacement) and live(second)
    with SessionLocal() as db:
        db.execute(
            text("select set_config('factory.owner',:a,true)"), dict(a=first["actor"])
        )
        short = (
            db.execute(
                text("""
            insert into owner_mandates(actor,unit_id,company_id,risks,restrictions,mode,scopes,expires)
            select actor,unit_id,company_id,risks,restrictions,mode,scopes,
                   clock_timestamp()+interval '500 milliseconds' from owner_mandates
            where id=cast(:m as uuid) returning id
        """),
                dict(m=first["id"]),
            )
            .mappings()
            .one()
        )
        db.commit()
        db.execute(text("select pg_sleep(0.55)"))
    assert not live(short) and not live(replacement) and live(second)
    renewed = issue(a)
    assert live(renewed) and live(second)
    assert not any(map(live, [first, replacement, revoked, short]))


def test_owner_authority_and_no_silent_activation(monkeypatch):
    d = setup(monkeypatch)
    assert not client.get(url).json()["mandates"]
    from fastapi.testclient import TestClient

    assert (
        TestClient(foundry.app).post(url + "/mandates", json=mandate(d)).status_code
        == 401
    )
    import secrets

    secret = secrets.token_urlsafe(28)
    foundry.post(
        "/api/v2/factory/access/accounts",
        dict(username="isolated-operator", password=secret),
    )
    peer = TestClient(foundry.app)
    assert (
        peer.post(
            "/api/v1/auth/login",
            json=dict(username="isolated-operator", password=secret),
        ).status_code
        == 200
    )
    assert peer.post(url + "/mandates", json=mandate(d)).status_code == 403
    grant = foundry.post(url + "/mandates", mandate(d))
    with SessionLocal() as db:
        assert db.scalar(
            text("select mandate_live(:id,'academy')"), dict(id=grant["id"])
        )
        assert not db.scalar(
            text("select mandate_live(:id,'runtime')"), dict(id=grant["id"])
        )
    foundry.post(
        url + "/mandates", dict(mandate(d), mode="EnterpriseGovernance", scopes=[])
    )
    with SessionLocal() as db:
        assert not db.scalar(
            text("select mandate_live(:id,'academy')"), dict(id=grant["id"])
        )


@pytest.mark.parametrize("n", [1, 10])
def test_plan_restart_and_batch(monkeypatch, n):
    d = setup(monkeypatch, n)
    if n == 10:
        from core.factory.models import FactoryBudget

        with SessionLocal() as db:
            for budget in db.query(FactoryBudget):
                budget.token_limit = 500000
            db.commit()
        d["tokens"] = 500000
    assert client.post(url + "/plans", json=dict(d, concurrency=3)).status_code == 409
    assert client.post(url + "/plans", json=dict(d, tokens=8192)).status_code == 409
    plan = foundry.post(url + "/plans", d)
    path = url + "/plans/" + plan["id"]
    decision = dict(
        action="Approve", digest=plan["digest"], reason="Reviewed exact preview"
    )
    assert not step()
    assert (
        client.post(path + "/0", json=dict(decision, digest="0" * 64)).status_code
        == 409
    )
    foundry.post(path + "/0", decision)
    foundry.post(path + "/0", decision)
    for _ in range(n):
        assert step()
    rows = client.get(path).json()["slots"]
    assert len(rows) == n and all(x["stage"] == "TechnicalReview" for x in rows), rows[
        0
    ]["details"].get("error")
    with SessionLocal() as db:
        assert db.query(b.ManufacturedEmployee).count() == n
        assert db.query(b.JobBlueprint).count() == 1
    assert not step()
    if n > 1:
        foundry.post(
            path + "/1", dict(decision, action="Cancel", expected=rows[0]["expected"])
        )
        assert client.get(path).json()["slots"][1]["stage"] == "TechnicalReview"
        return
    grant = foundry.post(
        url + "/mandates",
        dict(
            mandate(d),
            scopes=[
                "academy",
                "assessment",
                "certification",
                "talent",
                "recruitment",
                "placement",
                "runtime",
            ],
        ),
    )
    for _ in range(28):
        row = client.get(path).json()["slots"][0]
        stage = row["stage"]
        if stage == "RecruitmentReview":
            break
        if stage == "Ready":
            assert step()
        elif stage == "Running":
            assert run_once("owner-test")
            assert step()
        else:
            assert stage != "Failed", row["details"].get("error")
            if stage == "EvidenceReview":
                assert all(
                    x["eligible"] for x in row["details"]["evaluations"].values()
                ), row["details"]["evaluations"]
            foundry.post(
                path + "/1",
                dict(
                    decision,
                    action=stage,
                    accept=True,
                    quote=QUOTE,
                    mandate=grant["id"],
                    expected=row["expected"],
                ),
            )
    assert stage == "RecruitmentReview"
    with SessionLocal() as db:
        assert db.query(b.AcademyCertificate).one().owner_mandate == grant["id"]
        assert not db.scalar(text("select count(*) from placement_agreements"))
    resume = foundry.post(
        url + "/plans", dict(d, resume_revision=row["details"]["revision"])
    )
    assert resume["body"]["planner_tokens"] == 0
    assert resume["body"]["technical"]["state"] == "Passed"
    with SessionLocal() as db:
        assert db.scalar(text("select count(*) from technical_validations")) == 1
    headers = {"X-Owner-Mandate": grant["id"]}
    for stage in [
        "RecruitmentReview",
        "SubmitProfile",
        "Publish",
        "Opening",
        "SubmitOpening",
        "ApproveOpening",
        "Match",
        "Add",
        "ShortlistReview",
        "Recommend",
    ]:
        response = client.post(
            path + "/1",
            json=dict(
                decision, action=stage, mandate=grant["id"], expected=row["expected"]
            ),
            headers=headers,
        )
        assert response.status_code == 200, (stage, response.text)
    assert response.json()["stage"] == "Placement"
    from datetime import timedelta
    from infrastructure.database.models import Department, Position, utcnow
    from core.mobility.service import bind_position
    from core.placement.service import create_cost_center

    with SessionLocal() as db:
        company = db.get(b.VirtualCompany, d["company_id"])
        dept = Department(organization_id=company.organization_id, name="News")
        db.add(dept)
        db.flush()
        job = Position(
            organization_id=company.organization_id,
            department_id=dept.id,
            title="Editor",
        )
        db.add(job)
        db.flush()
        pins = row["details"]["pins"]
        binding = bind_position(
            db,
            actor=grant["actor"],
            company=company.id,
            department=dept.id,
            position=job.id,
            unit=d["unit_id"],
            requirements=dict(
                blueprint=pins["blueprint"],
                programs=[pins["program"]],
                specialization=None,
                excluded=[],
                criteria=[],
            ),
        )
        cc = create_cost_center(
            db, company_id=company.id, code="NEWS", name="News", allocated_budget=500
        )
        db.commit()
    details = client.get(path).json()["slots"][0]["details"]
    placement = dict(
        company=d["company_id"],
        binding=binding,
        employee=details["employee"],
        revision=details["revision"],
        recommendation=details["recommendation"],
        cost_center=cc.id,
        amount="10.00",
        mandate=grant["id"],
        reason=decision["reason"],
        end=(utcnow() + timedelta(days=1)).isoformat(),
    )
    response = client.post(
        path + "/1",
        json=dict(
            decision, action="Placement", mandate=grant["id"], placement=placement
        ),
        headers=headers,
    )
    assert response.status_code == 200, response.text
    with SessionLocal() as db:
        assert (
            db.scalar(
                text("select runtime_activation_authorized from placement_agreements")
            )
            is False
        )
    response = client.post(
        path + "/1",
        json=dict(decision, action="Runtime", mandate=grant["id"]),
        headers=headers,
    )
    assert response.status_code == 200, response.text
    assert response.json()["stage"] == "Active"


def test_draft_library_real_registry_and_isolated_failures(monkeypatch):
    d = setup(monkeypatch)
    d.update(count=2, tokens=100000)
    from core.factory.models import FactoryBudget

    with SessionLocal() as db:
        for budget in db.query(FactoryBudget):
            budget.token_limit = 150000
        db.commit()
    good = dict(
        family="news-desk",
        code="news-analysis",
        blueprint="news-desk-v1",
        department="News",
        name_en="Reporter",
        name_ar="مراسل",
        count=1,
        responsibilities=["Write"],
        competencies=["Research"],
        requirements="Practitioner",
        training="Produce a training case",
        exam="Analyse another scenario",
        criterion="response",
    )
    bad = dict(
        good, family="other-family", code="other-job", blueprint="other-blueprint"
    )

    def reply(self, **kw):
        return ModelResponse(
            (sample(kw, dict(roles=[good, bad]))),
            "qwen2.5:3b",
            "ollama",
            12,
            5,
            1,
        )

    monkeypatch.setattr(b.ModelGateway, "generate", reply)
    grant = foundry.post(
        url + "/mandates",
        dict(
            mandate(d),
            scopes=[
                "academy",
                "assessment",
                "certification",
                "talent",
                "recruitment",
                "registry",
            ],
        ),
    )
    plan = foundry.post(url + "/plans", d)
    path = url + "/plans/" + plan["id"]
    decision = dict(
        action="Approve",
        digest=plan["digest"],
        reason="Reviewed specific evidence",
        mandate=grant["id"],
    )
    foundry.post(path + "/0", decision)
    with monkeypatch.context() as tmp:

        def fail(*args):
            raise ValueError("Synthetic failure")

        tmp.setattr(b.wf, "create_job", fail)
        assert step()
    assert step()
    slots = client.get(path).json()["slots"]
    assert slots[0]["stage"] == "Failed" and slots[1]["stage"] == "Review"
    foundry.post(
        path + "/1", dict(decision, action="Retry", expected=slots[0]["expected"])
    )
    assert step()
    assert client.get(path).json()["slots"][0]["stage"] == "Review"
    for _ in range(60):
        row = client.get(path).json()["slots"][0]
        stage = row["stage"]
        if stage == "Placement":
            break
        if stage == "Ready":
            assert step()
        elif stage == "Running":
            assert run_once("batch-review")
            assert step()
        else:
            assert stage != "Failed", row["details"].get("error")
            if stage == "EvidenceReview":
                assert all(
                    x["eligible"] for x in row["details"]["evaluations"].values()
                ), row["details"]["evaluations"]
            response = client.post(
                path + "/1",
                json=dict(
                    decision,
                    action=stage,
                    expected=row["expected"],
                    accept=True,
                    quote=QUOTE,
                ),
                headers={"X-Owner-Mandate": grant["id"]},
            )
            assert response.status_code == 200, (stage, response.text)
    assert stage == "Placement"


def test_rashid_resume_preserves_previous_technical_evidence(monkeypatch):
    d = setup(monkeypatch)
    with SessionLocal() as db:
        br = db.query(b.BlueprintRevision).one()
        bp = {"revision": {"id": br.id}}
    employee = foundry.employee(d["unit_id"], bp, "راشد — RAKLA-CEO-01")
    original = foundry.prepare(employee)
    assert run_once("synthetic-rashid-validation")
    revision = employee["revision"]["id"]
    with SessionLocal() as db:
        before = db.scalar(
            text("select to_jsonb(t) from technical_validations t where id=:id"),
            dict(id=original["id"]),
        )
        assert before["state"] == "Passed"
    grant = foundry.post(url + "/mandates", mandate(d))
    plan = foundry.post(url + "/plans", dict(d, resume_revision=revision))
    assert plan["body"]["technical"]["id"] == original["id"]
    path = url + "/plans/" + plan["id"]
    foundry.post(
        path + "/0",
        dict(
            action="Approve", reason="Resume qualification only", digest=plan["digest"]
        ),
    )
    assert step()
    row = client.get(path).json()["slots"][0]
    assert row["stage"] == "Review" and row["details"]["review"]["kind"] == "Framework"
    assert row["details"]["revision"] == revision and row["details"]["tasks"] == []
    decision = dict(
        action="Review",
        reason="Submit exact training framework",
        digest=plan["digest"],
        expected=row["expected"],
        mandate=grant["id"],
    )
    foundry.post(path + "/1", decision)
    assert step()
    assert client.post(path + "/1", json=decision).status_code == 409
    with SessionLocal() as db:
        assert (
            db.scalar(text("select to_jsonb(t) from technical_validations t")) == before
        )
        assert db.scalar(text("select count(*) from technical_validations")) == 1
        assert not db.query(b.AcademyCertificate).count()
        assert not db.scalar(text("select count(*) from placement_agreements"))


def test_token_gate_rechecks_preview_before_approval(monkeypatch):
    demand = setup(monkeypatch)
    profile = foundry.post(url + "/model-lab/profiles", dict(
        unit_id=demand["unit_id"], job_code="neutral-analyst", model="qwen3.5:9b",
        reason="Synthetic token gate", company_limit=500000, employee_limit=100000, task_limit=4096,
    ))
    plan = foundry.post(url + "/plans", dict(demand, runtime_id=profile["id"]))
    path = url + "/plans/" + plan["id"]
    size = 300
    monkeypatch.setattr("core.workforce.preflight.counter", lambda spec: lambda messages: size)
    report = client.get(path).json()["preflight"]
    assert report["ok"] and len(report["rows"]) == 3 and report["balance"] == 100000
    decision = dict(action="Approve", digest=plan["digest"], reason="Review synthetic plan")
    size = 3073
    assert client.post(path + "/0", json=decision).status_code == 409
    blocked = client.get(path).json()
    assert not blocked["slots"] and not blocked["preflight"]["ok"]
    size = 300
    foundry.post(path + "/0", decision)
    assert len(client.get(path).json()["slots"]) == 1


def test_profile_resume_uses_settled_usage(monkeypatch):
    demand = setup(monkeypatch)
    profile = foundry.post(url + "/model-lab/profiles", dict(
        unit_id=demand["unit_id"], job_code="neutral-analyst", model="qwen3.5:9b",
        reason="Test an existing revision", company_limit=500000, employee_limit=100000, task_limit=4096,
    ))
    with SessionLocal() as db:
        blueprint = db.query(b.BlueprintRevision).one().id
    employee = foundry.post(foundry.B + "/employees",dict(
        unit_id=demand["unit_id"],blueprint_revision_id=blueprint,
        configuration=dict(name="Test analyst",mission="Synthetic analysis",runtime_id=profile["id"])))
    monkeypatch.setattr("core.models.accounting.count",lambda *args:343)
    monkeypatch.setattr(b.ModelGateway,"generate",lambda self,**kw:ModelResponse(
        "Neutral result",kw["model"],"ollama",343,55,1))
    foundry.prepare(employee)
    assert run_once("test-profile-resume")
    plan = foundry.post(url + "/plans",dict(demand,resume_revision=employee["revision"]["id"]))
    path = url + "/plans/" + plan["id"]
    monkeypatch.setattr("core.workforce.preflight.counter", lambda spec: lambda messages: 300)
    report = client.get(path).json()["preflight"]
    assert report["ok"] and report["balance"] == 99602
    assert plan["body"]["planner_tokens"] == 0
    assert client.get(url + "/model-lab").json()["usage"][0]["reserved"] == 4096


def test_invalid_model_cannot_grant_rights(monkeypatch):
    d = setup(monkeypatch)
    monkeypatch.setattr(
        b.ModelGateway,
        "generate",
        lambda *args, **kw: ModelResponse(
            '{"roles":[],"execute":true}', "qwen2.5:3b", "ollama", 1, 1, 1
        ),
    )
    assert client.post(url + "/plans", json=d).status_code == 422
    assert (
        client.post(url + "/mandates", json=dict(mandate(d), actor="fake")).status_code
        == 422
    )
    assert client.post(url + "/plans", json=dict(d, gpu_slots=8)).status_code == 409
    with SessionLocal() as db:
        assert not db.query(b.ManufacturedEmployee).count()


def test_remediate_without_overwriting_evidence(monkeypatch):
    d = setup(monkeypatch)
    grant = foundry.post(url + "/mandates", mandate(d))

    def approve(plan):
        path = url + "/plans/" + plan["id"]
        foundry.post(
            path + "/0",
            dict(
                action="Approve",
                digest=plan["digest"],
                reason="Owner reviewed this edition",
            ),
        )
        return path

    first = foundry.post(url + "/plans", d)
    edit = dict(
        digest=first["digest"],
        index=0,
        training="Practice allocating scarce staff",
        context="Deadline for the internal newsroom report",
    )
    plan = foundry.post(url + "/drafts/" + first["id"], edit)
    assert plan["digest"] != first["digest"]
    path = approve(plan)
    assert (
        client.post(
            url + "/drafts/" + plan["id"], json=dict(edit, digest=plan["digest"])
        ).status_code
        == 409
    )
    for _ in range(35):
        row = client.get(path).json()["slots"][0]
        stage = row["stage"]
        if stage == "Remediation":
            break
        if stage == "Ready":
            assert step()
        elif stage == "Running":
            assert run_once("test-remediation")
            assert step()
        else:
            assert stage not in ("Failed", "CertificationReview"), row["details"].get(
                "error"
            )
            payload = dict(
                action=stage,
                expected=row["expected"],
                digest=plan["digest"],
                mandate=grant["id"],
                reason="Needs evidence of allocation",
            )
            if stage == "EvidenceReview":
                assert (
                    client.post(
                        path + "/1",
                        json=dict(
                            payload, accept=True, quote="unsupported invented text"
                        ),
                    ).status_code
                    == 409
                )
                payload["accept"] = False
            foundry.post(path + "/1", payload)
    assert stage == "Remediation"
    revision = row["details"]["revision"]

    def history():
        with SessionLocal() as db:
            assert db.query(b.AcademyCertificate).count() == 0
            return [
                db.execute(
                    text("select to_jsonb(t) from " + name + " t order by id")
                ).all()
                for name in (
                    "academy_evidence",
                    "technical_validations",
                    "manufactured_employees",
                )
            ]

    before = history()
    assert len(before[0]) == 3
    fresh = foundry.post(
        url + "/plans", dict(d, resume_revision=revision, requalify=True)
    )
    assert fresh["body"]["roles"][0]["previous"] == [row["details"]["enrollment"]]
    assert not step()
    path = approve(fresh)
    assert step()
    new = client.get(path).json()["slots"][0]
    assert (
        new["details"]["revision"] == revision
        and new["details"]["review"]["id"] != row["details"]["pins"]["framework"]
    )
    assert history() == before
