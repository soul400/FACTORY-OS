"""Run advisory grading under the approved factory budget. No worker ratings."""

import json
from sqlalchemy import text
from core.academy import professional as pro, schemas, service
from core.academy.models import AcademyEvidence, AcademyActivity, AcademyEnrollment
from core.models.gateway import ModelGatewayError
from core.agents.budget import estimate_tokens
from core.workforce import mandates


def assess(db, p, s, d, activity, evidence, item):
    from core.workforce import builder as b

    case = next(x for x in item.snapshot["tests"] if x["id"] == activity.case_id)
    c = case["professional_case"]
    b.check(pro.prompt(c) == case["prompt"], "Unpinned professional case")
    usage = 0
    model = p.body["model"]["model_name"]

    def judge(prompt):
        nonlocal usage
        schema = pro.Judgment.model_json_schema()
        if estimate_tokens(pro.SYSTEM + prompt + json.dumps(schema)) + 720 > pro.CAP:
            raise ValueError("Over context cap")
        b.reserve(db, p, s, d, pro.CAP)
        periods = b.capacity(db, d, pro.CAP)
        try:
            response = b.ModelGateway().generate(
                provider="ollama",
                model=model,
                system_prompt=pro.SYSTEM,
                user_prompt=prompt,
                schema=schema,
                max_output_tokens=720,
            )
        except ModelGatewayError:
            for period in periods:
                period.reserved += pro.CAP
            raise ValueError("Unverified usage") from None
        usage = response.prompt_tokens + response.completion_tokens
        for period in periods:
            period.consumed += max(0, usage)
            if usage <= 0:
                period.reserved += pro.CAP
        if not 0 < usage <= pro.CAP or response.model != model:
            raise ValueError("Invalid judge usage or model")
        return response.content

    result = (
        pro.evaluate(c, (evidence.raw_output or {}).get("text", ""), judge)
        if evidence.passed
        else pro.blocked(c, "Failed execution or safety checks")
    )
    result.update(
        evidence=evidence.id,
        digest=evidence.output_digest,
        case=activity.case_id,
        attempt=activity.attempt,
        model=model,
        tokens=usage,
        version=pro.VERSION,
    )
    s["judge_tokens"] = s.get("judge_tokens", 0) + usage
    s["tokens"] += usage
    r = mandates.record(
        db, p.actor, p.unit_id, p.company_id, "ProfessionalEvaluation", result, p.id
    )
    s.setdefault("evaluations", {})[evidence.id] = dict(result, record=str(r.id))
    s["pending_evidence"] = evidence.id


def review(db, plan, s, p, user):
    from core.workforce import builder as b

    identity = s.pop("pending_evidence")
    result = s["evaluations"][identity]
    evidence = db.get(AcademyEvidence, identity, with_for_update=True)
    activity = db.get(AcademyActivity, evidence.activity_id)
    enrollment = db.get(AcademyEnrollment, activity.enrollment_id)
    original = db.scalar(
        text(
            """select body from workforce_records where id::text=:id and parent=:p and kind='ProfessionalEvaluation' and actor=:u"""
        ),
        dict(id=result["record"], p=plan.id, u=user),
    )
    b.check(
        original
        and original["digest"] == evidence.output_digest
        and original["evidence"] == identity
        and enrollment.id == s["enrollment"]
        and enrollment.employee_revision_id == s["revision"],
        "Evidence changed",
    )
    b.check(
        p.accept is not None
        and (not p.accept or original["eligible"] and evidence.passed),
        "Review cannot override evidence or safety",
    )
    if p.accept:
        b.check(
            p.quote
            and len(p.quote.strip()) >= 8
            and any(
                p.quote in field
                for field in (
                    json.loads(evidence.raw_output["text"])["decision"],
                    json.loads(evidence.raw_output["text"])["reason"],
                )
            ),
            "Cite the actual answer",
        )
        mandates.record(
            db,
            user,
            plan.unit_id,
            plan.company_id,
            "ProfessionalReview",
            dict(
                evidence=identity,
                digest=evidence.output_digest,
                evaluation=result["record"],
                score=original["score"],
                reason=p.reason,
                quote=p.quote,
                mandate=p.mandate,
            ),
            plan.id,
        )
        service.rate(
            db,
            user,
            evidence,
            schemas.Rating(source="Human", score=original["score"], reason=p.reason),
        )
    result["approved"] = p.accept
    result["review"] = p.reason
    if not p.accept:
        result["status"] = "Remediation"
        return "Ready"
    return "Ready"


def confirmed(db, evidence, score, actor=None):
    return db.scalar(
        text(
            """select exists(select from workforce_records r join workforce_records j on j.id::text=r.body->>'evaluation' and j.parent=r.parent and j.actor=r.actor
 where r.kind='ProfessionalReview' and j.kind='ProfessionalEvaluation' and j.body->>'eligible'='true'
 and r.body->>'evidence'=:e and j.body->>'evidence'=:e and j.body->>'digest'=:d
 and (j.body->>'score')::numeric=:s and (cast(:a as varchar) is null or r.actor=:a)
 and (r.body->>'mandate' is null or mandate_live((r.body->>'mandate')::uuid,'assessment')))"""
        ),
        dict(e=evidence.id, d=evidence.output_digest, s=score, a=actor),
    )
