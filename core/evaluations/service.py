"""Evaluation Engine: measurable, evidence-based evaluation separating automated, model, and human sources."""

from datetime import datetime, timezone
from typing import Any
from sqlalchemy.orm import Session

from core.observability.audit import record_audit_event
from infrastructure.database.models import (
    AgentExecution,
    ApprovalRequest,
    Evaluation,
    EvaluationResult,
    EvaluationRun,
    OrgAssignmentHistory,
    Task,
)

VALID_EVALUATOR_TYPES = {"self_assessment", "independent_model", "human_review", "automated_test"}


def create_evaluation(
    db: Session,
    *,
    name: str,
    target_type: str,
    target_id: str,
    criteria: dict[str, Any] | None = None,
) -> Evaluation:
    if target_type not in {"agent", "team"}:
        raise ValueError("target_type must be 'agent' or 'team'.")
    ev = Evaluation(
        name=name,
        target_type=target_type,
        target_id=target_id,
        criteria=criteria or {"metrics": ["task_success_rate", "avg_duration_ms", "retry_rate"]},
    )
    db.add(ev)
    db.commit()
    db.refresh(ev)
    return ev


def _resolve_target_agent_ids(db: Session, target_type: str, target_id: str) -> list[str]:
    if target_type == "agent":
        return [target_id]
    rows = (
        db.query(OrgAssignmentHistory)
        .filter(OrgAssignmentHistory.team_id == target_id, OrgAssignmentHistory.ended_at.is_(None))
        .all()
    )
    return [r.agent_id for r in rows]


def run_automated_evaluation(db: Session, *, evaluation: Evaluation) -> tuple[EvaluationRun, list[EvaluationResult]]:
    """Compute real deterministic metrics from PostgreSQL tasks and executions (never fabricated)."""
    agent_ids = _resolve_target_agent_ids(db, evaluation.target_type, evaluation.target_id)
    tasks = db.query(Task).filter(Task.agent_id.in_(agent_ids),Task.company_id.is_(None)).all() if agent_ids else []
    execs = db.query(AgentExecution).join(Task,Task.id==AgentExecution.task_id).filter(AgentExecution.agent_id.in_(agent_ids),Task.company_id.is_(None)).all() if agent_ids else []
    approvals = db.query(ApprovalRequest).join(Task,Task.id==ApprovalRequest.task_id).filter(ApprovalRequest.agent_id.in_(agent_ids),Task.company_id.is_(None)).all() if agent_ids else []

    total_tasks = len(tasks)
    completed_tasks = sum(1 for t in tasks if t.status == "Completed")
    retried_tasks = sum(1 for t in tasks if t.retry_count > 0)

    success_rate = round((completed_tasks / total_tasks) * 100.0, 2) if total_tasks > 0 else 0.0
    retry_rate = round((retried_tasks / total_tasks) * 100.0, 2) if total_tasks > 0 else 0.0
    avg_duration = round(sum(e.duration_ms for e in execs) / len(execs), 2) if execs else 0.0
    intervention_rate = round((len(approvals) / total_tasks) * 100.0, 2) if total_tasks > 0 else 0.0

    now = datetime.now(timezone.utc)
    run = EvaluationRun(
        evaluation_id=evaluation.id,
        evaluator_type="automated_test",
        status="Completed",
        summary_score=success_rate,
        completed_at=now,
    )
    db.add(run)
    db.flush()

    metrics = [
        ("task_success_rate", success_rate, f"{completed_tasks}/{total_tasks} completed tasks"),
        ("retry_rate", retry_rate, f"{retried_tasks}/{total_tasks} retried tasks"),
        ("avg_duration_ms", avg_duration, f"Across {len(execs)} execution(s)"),
        ("human_intervention_rate", intervention_rate, f"{len(approvals)} approval request(s)"),
    ]
    results: list[EvaluationResult] = []
    for name, score, evidence in metrics:
        row = EvaluationResult(run_id=run.id, metric_name=name, score=score, evidence=evidence)
        db.add(row)
        results.append(row)

    db.commit()
    db.refresh(run)
    for r in results:
        db.refresh(r)

    record_audit_event(
        db,
        event_type="evaluation.automated_completed",
        actor_type="system",
        actor_id="evaluation_engine",
        resource_type="evaluation_run",
        resource_id=run.id,
        outcome="success",
        details={"evaluation_id": evaluation.id, "summary_score": success_rate},
    )
    return run, results


def record_manual_evaluation(
    db: Session,
    *,
    evaluation: Evaluation,
    evaluator_type: str,
    metric_name: str,
    score: float,
    evidence: str = "",
    notes: str = "",
    actor_id: str = "operator",
) -> tuple[EvaluationRun, EvaluationResult]:
    if evaluator_type not in VALID_EVALUATOR_TYPES:
        raise ValueError(f"Invalid evaluator_type '{evaluator_type}'.")

    now = datetime.now(timezone.utc)
    run = EvaluationRun(
        evaluation_id=evaluation.id,
        evaluator_type=evaluator_type,
        status="Completed",
        summary_score=score,
        completed_at=now,
    )
    db.add(run)
    db.flush()

    res = EvaluationResult(
        run_id=run.id,
        metric_name=metric_name,
        score=score,
        evidence=evidence,
        notes=notes,
    )
    db.add(res)
    db.commit()
    db.refresh(run)
    db.refresh(res)

    record_audit_event(
        db,
        event_type=f"evaluation.{evaluator_type}",
        actor_type="user" if evaluator_type == "human_review" else "system",
        actor_id=actor_id,
        resource_type="evaluation_run",
        resource_id=run.id,
        outcome="success",
        details={"evaluation_id": evaluation.id, "score": score},
    )
    return run, res
