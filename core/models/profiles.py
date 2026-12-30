"""Owner decisions are scoped to the factory unit and exact professional job."""

import json
from uuid import uuid4, UUID
from sqlalchemy import text
from core.companies.service import ScopeDenied
from core.models.registry import registry
from core.workforce.service import digest


def defaults():
    return {
        m["name"]: dict(
            model=m["name"],
            provider=m["provider"],
            version=m["version"],
            gpu_layers=15 if m["name"] == "qwen3.5:9b" else -1,
            threads=4,
            ram=4900 if m["name"] == "qwen3.5:9b" else 1600,
            vram=2900 if m["name"] == "qwen3.5:9b" else 2100,
            context=4096,
            input_limit=3072,
            output_limit=1024,
            timeout=120,
            think=False,
            concurrency=1,
            rate=0,
            company_cost=0,
            employee_cost=0,
            task_cost=0,
            currency="USD",
            company_limit=500000,
            employee_limit=100000,
            task_limit=4096,
        )
        for m in registry()
        if m.get("version")
    }


def require(ok):
    if not ok:
        raise ScopeDenied("Invalid or unavailable runtime profile")


def approve(db, actor, unit, job, model, reason, budgets):
    from core.workforce import mandates, service as wf

    mandates.owner(db, actor)
    wf.authorize(db, actor, "foundry.design", unit)
    wf.authorize(db, actor, "resources.write", unit)
    wf.active_policy(db)
    require(model in defaults() and len(reason.strip()) >= 5)
    spec = defaults()[model]
    for k in ("company_limit", "employee_limit", "task_limit"):
        require(type(budgets[k]) is int and 0 < budgets[k] <= spec[k])
        spec[k] = budgets[k]
    require(spec["company_limit"] >= spec["employee_limit"] >= spec["task_limit"])
    for key in ("rate", "company_cost", "employee_cost", "task_cost"):
        value = budgets.get(key, 0)
        require(type(value) is int and 0 <= value <= 1000000000)
        spec[key] = value
    require(
        spec["company_cost"]
        >= spec["employee_cost"]
        >= spec["task_cost"]
        >= spec["rate"]
    )
    identity = str(uuid4())
    db.execute(
        text(
            """insert into runtime_profiles(id,unit_id,job_code,actor,spec,digest,reason)
        values (:id,:unit,:job,:actor,cast(:spec as jsonb),:digest,:reason)"""
        ),
        dict(
            id=identity,
            unit=unit,
            job=job,
            actor=actor,
            spec=json.dumps(spec),
            digest=digest(spec),
            reason=reason,
        ),
    )
    return identity


def resolve(db, identity, unit, job):
    try:
        identity = str(UUID(str(identity)))
    except ValueError:
        raise ScopeDenied("Malformed runtime identity") from None
    row = db.execute(
        text("""select spec,digest from runtime_profiles p where p.id=:id
        and unit_id=:unit and job_code=:job and not exists
        (select from runtime_revocations where profile=p.id)"""),
        dict(id=str(UUID(str(identity))), unit=unit, job=job),
    ).first()
    require(row and digest(row.spec) == row.digest)
    template = defaults().get(row.spec.get("model"))
    require(
        template
        and all(
            (
                0 <= row.spec[k] <= 1000000000
                if k in ("rate", "company_cost", "employee_cost", "task_cost")
                else (
                    0 < row.spec[k] <= v
                    if k in ("company_limit", "employee_limit", "task_limit")
                    else row.spec.get(k) == v
                )
            )
            for k, v in template.items()
        )
    )
    return dict(id=str(identity), digest=row.digest, spec=row.spec)


def binding(db, task):
    from infrastructure.database.models import CompanyAssignment
    from core.workforce import service as wf

    if not task.assignment_id:
        return None
    assignment = db.get(CompanyAssignment, task.assignment_id)
    require(
        assignment
        and assignment.company_id == task.company_id
        and assignment.agent_id == task.agent_id
    )
    revision = (
        db.query(wf.EmployeeRevision)
        .filter_by(agent_version_id=assignment.version_id, agent_id=task.agent_id)
        .one_or_none()
    )
    if not revision or not revision.configuration.get("runtime"):
        return None
    wf.current_configuration(db, revision)
    return revision


def reserve(db, task, execution, revision):
    pin = revision.configuration["runtime"]
    spec = pin["spec"]
    db.execute(
        text("select pg_advisory_xact_lock(hashtext(:key))"),
        dict(key="runtime:" + task.company_id),
    )
    cap = spec["input_limit"] + spec["output_limit"]
    for key, value in (
        ("company", task.company_id),
        ("employee", revision.employee_id),
        ("task", task.id),
    ):
        total, amount = db.execute(
            text(
                f"""select coalesce(sum(coalesce(r.input_tokens+r.output_tokens,u.reserved)),0),coalesce(sum(coalesce(r.amount,u.amount)),0)
            from runtime_usage u left join runtime_receipts r using(execution)
            where u.company=:company and u.{key}=:value"""
            ),
            dict(company=task.company_id, value=value),
        ).one()
        cap = min(cap, spec[key + "_limit"] - int(total))
        if spec["rate"]:
            cap = min(cap, (spec[key + "_cost"] - int(amount)) // spec["rate"])
    require(cap > 0)
    db.execute(
        text(
            """insert into runtime_usage(execution,profile,task,company,employee,revision,reserved,amount)
        values(:x,:p,:t,:c,:e,:r,:n,:amount)"""
        ),
        dict(
            x=execution,
            p=pin["id"],
            t=task.id,
            c=task.company_id,
            e=revision.employee_id,
            r=revision.id,
            n=cap,
            amount=cap * spec["rate"],
        ),
    )
    return dict(spec, available=cap)


def receipt(db, execution, reply):
    row = db.execute(
        text(
            """select u.reserved,p.spec from runtime_usage u join runtime_profiles p on u.profile=p.id
        where u.execution=:x"""
        ),
        dict(x=execution),
    ).one()
    tokens = reply.prompt_tokens + reply.completion_tokens
    require(
        0 < tokens <= row.reserved
        and reply.model == row.spec["model"]
        and reply.provider == row.spec["provider"]
    )
    rate = row.spec["rate"]
    db.execute(
        text(
            """insert into runtime_receipts values(:x,:model,:i,:o,:ms,:cost,:estimated)"""
        ),
        dict(
            x=execution,
            model=reply.model,
            i=reply.prompt_tokens,
            o=reply.completion_tokens,
            ms=reply.duration_ms,
            cost=rate * tokens,
            estimated=bool(rate),
        ),
    )
    return rate * tokens


def cancelled(task_id, token, generation):
    from infrastructure.database.session import SessionLocal
    from infrastructure.database.models import Task, ResourceBudget

    with SessionLocal() as db:
        task = db.get(Task, task_id)
        if (
            not task
            or task.status != "Running"
            or task.lease_token != token
            or task.lease_generation != generation
        ):
            return True
        if (
            db.query(ResourceBudget)
            .filter_by(agent_id=task.agent_id, emergency_stop=True)
            .first()
        ):
            return True
        return binding(db, task) is None
