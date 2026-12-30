"""Disposable, restored test cluster only. Never connect to production or start professional exams."""

import os, sys, json
from pathlib import Path

from sqlalchemy import text
from infrastructure.database.session import SessionLocal
from infrastructure.database.test_guard import assert_test_connection
from core.workforce import builder as b
from core.observability.audit import operator_identity

from core.workforce.models import TechnicalValidation


def run():
    from sqlalchemy.engine import make_url
    from infrastructure.database.test_guard import validated_test_database_url

    url = make_url(validated_test_database_url())
    if (
        url.host != "127.0.0.1"
        or not url.port
        or url.port == 5432
        or os.getenv("OLLAMA_BASE_URL") != "http://127.0.0.1:11434"
    ):
        raise RuntimeError("Explicit test port and loopback model host required")
    with SessionLocal() as db:
        if os.environ.get("APP_ENV") != "test" or not __debug__:
            raise RuntimeError("Explicit isolated test environment required")
        assert_test_connection(db.connection())
        assert db.scalar(text("select inet_server_port()")) != 5432
        assert (
            db.scalar(text("select version_num from alembic_version"))
            == "0028_runtime_profiles"
        )
        assert (
            db.scalar(
                text(
                    "select count(*) from tasks where status in ('Queued','Running','CancellationRequested')"
                )
            )
            == 0
        )
        owner = db.query(b.User).filter_by(role="owner", is_active=True).one()
        rev = db.query(b.EmployeeRevision).filter_by(state="TechnicallyValidated").one()
        assert "RAKLA-CEO-01" in json.dumps(rev.configuration)
        assert (
            db.query(TechnicalValidation)
            .filter_by(employee_revision_id=rev.id, state="Passed")
            .count()
            == 1
        )
        operator_identity.set(owner.id)
        company = db.scalar(
            text(
                "select id from virtual_companies where status='Active' and scope_kind<>'INTERNAL_FACTORY' and name like '%ركلة%'"
            )
        )
        assert company
        from core.models.profiles import approve, defaults
        from core.models.scheduler import resources
        from apps.worker.runner import run_once
        from infrastructure.database.models import Task
        from core.workforce import schemas as w
        from core.workforce import service as wf

        def history():
            return db.execute(
                text(
                    "select output_digest,score,passed from academy_evidence order by id"
                )
            ).all()

        evidence = history()
        assert len(evidence) == 4
        old = rev.digest
        emp = db.get(wf.ManufacturedEmployee, rev.employee_id)
        br = wf.current_configuration(db, rev)
        job = db.get(
            wf.ProfessionalJob, db.get(wf.JobRevision, br.job_revision_id).job_id
        )
        model = "qwen3.5:9b"
        print("memory", resources(), "limits", rev.configuration["limits"], flush=True)
        if "--simulate" in sys.argv:
            from core.models.gateway import OllamaAdapter, ModelResponse

            def simulated(self, **kw):
                assert (
                    kw["model"] == model
                    and kw["runtime"]["gpu_layers"] == 15
                    and kw["runtime"]["think"] is False
                )
                assert not kw["cancelled"]()
                print("SIMULATED TRANSPORT ONLY", flush=True)
                return ModelResponse(
                    "Deterministic test response", model, "ollama", 12, 4, 1
                )

            OllamaAdapter.chat = simulated
        else:
            from core.models.scheduler import capacity

            capacity(defaults()[model])
        identity = approve(
            db,
            owner.id,
            rev.unit_id,
            job.code,
            model,
            "Isolated CEO benchmark",
            defaults()[model],
        )
        cfg = rev.configuration
        a = cfg["agent"]
        args = {
            k: a[k]
            for k in [
                "name",
                "mission",
                "personality",
                "communication_style",
                "goals",
                "allowed_tools",
                "permission_classes",
            ]
        }
        new = wf.employee_version(
            db,
            owner.id,
            emp,
            br.id,
            w.EmployeeConfiguration(
                **args,
                limits=w.Limits(**cfg["limits"]),
                professional_instructions=cfg["professional_instructions"],
                runtime_id=identity,
            ),
            "Isolated technical check",
        )
        for action in ("configure", "request_review"):
            wf.transition(
                db,
                owner.id,
                new,
                w.LifecycleInput(action=action, digest=new.digest, reason="Lab check"),
            )
            db.flush()
        val = wf.start_validation(
            db, owner.id, new, w.ValidationInput(digest=new.digest, reason="Lab check")
        )
        db.commit()
        assert db.scalar(text("select count(*) from tasks where status='Queued'")) == 1
        assert run_once("isolated-72")
        db.expire_all()
        task = db.get(Task, val.task_id)
        print(
            "technical",
            val.state,
            task.status,
            task.failure_category,
            val.result.get("checks"),
            flush=True,
        )
        print(
            "usage",
            db.execute(
                text(
                    "select model,input_tokens,output_tokens,duration_ms from runtime_receipts"
                )
            ).all(),
            "free",
            resources(),
            flush=True,
        )
        assert (
            new.previous_id == rev.id
            and new.employee_id == emp.id
            and old == rev.digest
            and history() == evidence
        )
        assert val.state == "Passed" and new.state == "TechnicallyValidated"
        assert db.scalar(text("select count(*) from academy_certificates")) == 0
        assert (
            db.scalar(
                text("select count(*) from runtime_receipts where model='qwen3.5:9b'")
            )
            == 1
        )
        assert (
            db.query(TechnicalValidation)
            .filter_by(employee_revision_id=rev.id, state="Passed")
            .count()
            == 1
        )
        rev = new
        budget = min(
            x.token_limit
            for x in db.query(b.FactoryBudget).filter(
                b.FactoryBudget.unit_id.in_(b.wf.factory.ancestors(db, rev.unit_id))
            )
        )
        print("budget", budget, flush=True)
        spec = b.Demand(
            unit_id=rev.unit_id,
            company_id=company,
            business="Sports newsroom",
            needs="Review only",
            departments=["Executive"],
            count=1,
            tokens=min(budget, 500000),
            gpu_slots=1,
            concurrency=1,
            autonomy=b.wf.current_configuration(db, rev).snapshot["autonomy"],
            resume_revision=rev.id,
        )
        plan = b.preview(db, owner.id, spec)
        assert (
            plan.body["technical"]["revision"] == rev.id
            and plan.body["runtime"]["id"] == identity
        )
        print(
            "B6.9 preview",
            len(plan.body["roles"]),
            "identity and evidence intact",
            flush=True,
        )
        db.rollback()


if __name__ == "__main__":
    try:
        run()
    except Exception as exc:
        import traceback

        print(
            type(exc).__name__,
            [
                (Path(f.filename).name, f.lineno)
                for f in traceback.extract_tb(exc.__traceback__)[-5:]
            ],
            flush=True,
        )
        sys.exit(1)
