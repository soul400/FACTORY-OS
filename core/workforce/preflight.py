"""Read-only preflight for pinned workforce previews."""

from sqlalchemy import text
from core.models.accounting import counter
from core.models.gateway import ModelGatewayError
from core.models.profiles import resolve
from core.companies.service import ScopeDenied
from core.academy.service import exercise_prompt


def check_cases(spec, system, cases, remaining):
    rows = []
    measure = counter(spec)
    for case in cases:
        prompt = exercise_prompt(dict(prompt=case.prompt))
        size = measure(
            [dict(role="system", content=system), dict(role="user", content=prompt)]
        )
        output = spec["output_limit"]
        error = None
        if size > spec["input_limit"]:
            error = "Input limit / تجاوز الإدخال"
        elif size + output > min(spec["context"], spec["task_limit"]):
            error = "Context or task limit / تجاوز السياق أو المهمة"
        remaining -= size + output
        if remaining < 0 and not error:
            error = "Insufficient balance / الرصيد غير كاف"
        rows.append(
            dict(
                case=case.id,
                input=size,
                output=output,
                context=size + output,
                error=error,
            )
        )
    return rows


def report(db, p):
    from core.workforce import builder as b

    pin = p.body.get("runtime")
    if not pin:
        return None
    d = b.Demand.model_validate(p.body["demand"])
    rows = []
    try:
        spec = pin["spec"]
        company = (
            db.get(b.EmployeeRevision, d.resume_revision).company_id
            if d.resume_revision
            else b.wf.factory.factory(db).id
        )
        employee = None
        if d.resume_revision:
            rev = db.get(b.EmployeeRevision, d.resume_revision)
            if (
                rev.configuration.get("runtime") != pin
                or rev.state != "TechnicallyValidated"
            ):
                raise ModelGatewayError()
            employee = rev.employee_id
        used, personal = db.execute(
            text("""
            select coalesce(sum(n),0),coalesce(sum(n) filter(where employee=:employee),0)
            from (select u.employee,coalesce(r.input_tokens+r.output_tokens,u.reserved) n
                  from runtime_usage u left join runtime_receipts r using(execution)
                  where u.company=:company) totals
        """),
            dict(company=company, employee=employee),
        ).one()
        available = spec["company_limit"] - int(used)
        balance = min(available, spec["employee_limit"] - int(personal))
        for entry in p.body["roles"]:
            role = b.Role.model_validate(entry["role"])
            if resolve(db, pin["id"], p.unit_id, role.code) != pin:
                raise ModelGatewayError()

            system = (
                rev.configuration["agent"]["system_instructions"]
                if employee
                else "; ".join(role.responsibilities) + "\n\nprofessional\n"
            )
            if entry["pins"]["assessment"]:
                program = db.get(b.AcademyRevision, entry["pins"]["program"]).snapshot
                exam = db.get(b.AcademyRevision, entry["pins"]["assessment"]).snapshot
                cases = [
                    b.a.Exercise.model_validate(x)
                    for x in [
                        program["baseline"],
                        *program["exercises"],
                        *exam["tests"],
                    ]
                ]
                if any(x.tool or x.reference_ids for x in cases):
                    return dict(
                        ok=False,
                        rows=[],
                        error="Dynamic context requires verification / يلزم التحقق من السياق المتغير",
                    )
            else:
                course = b.planned_course(db, d, role, entry)
                cases = [course["baseline"], *course["exercises"], *course["tests"]]
            batch = check_cases(spec, system, cases, balance)
            rows.extend(batch)
            available -= role.count * sum(x["context"] for x in batch)
        ok = available >= 0 and not any(x["error"] for x in rows)
        return dict(
            ok=ok,
            rows=rows,
            balance=balance,
            error=None if ok else "Token limits exceeded / تجاوز حدود الرموز",
        )
    except (ModelGatewayError, ScopeDenied):
        return dict(
            ok=False,
            rows=[],
            error="Unverified model or tokenizer / تعذر التحقق من النموذج أو محلل الرموز",
        )
