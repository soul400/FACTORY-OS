"""API v1 router for Evaluation Engine."""

from typing import Any
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from core.evaluations.service import (
    create_evaluation,
    record_manual_evaluation,
    run_automated_evaluation,
)
from infrastructure.database.models import Evaluation, EvaluationResult, EvaluationRun
from infrastructure.database.session import get_db

router = APIRouter(prefix="/api/v1/evaluations", tags=["evaluations-v1"])


class EvaluationCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    target_type: str = Field(default="agent", pattern="^(agent|team)$")
    target_id: str
    criteria: dict[str, Any] = Field(default_factory=dict)


class ManualEvalRequest(BaseModel):
    evaluator_type: str = Field(..., pattern="^(self_assessment|independent_model|human_review|automated_test)$")
    metric_name: str = Field(..., min_length=2, max_length=120)
    score: float
    evidence: str = ""
    notes: str = ""


@router.get("")
def list_evaluations(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = db.query(Evaluation).order_by(Evaluation.created_at.desc()).all()
    return [
        {
            "id": e.id,
            "name": e.name,
            "target_type": e.target_type,
            "target_id": e.target_id,
            "criteria": e.criteria,
            "created_at": e.created_at.isoformat(),
        }
        for e in rows
    ]


@router.post("", status_code=201)
def create_evaluation_endpoint(payload: EvaluationCreate, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        ev = create_evaluation(db, **payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"id": ev.id, "name": ev.name, "target_type": ev.target_type, "target_id": ev.target_id}


@router.post("/{evaluation_id}/run")
def run_automated_endpoint(evaluation_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    ev = db.query(Evaluation).filter(Evaluation.id == evaluation_id).first()
    if not ev:
        raise HTTPException(status_code=404, detail="Evaluation not found.")
    run, results = run_automated_evaluation(db, evaluation=ev)
    return {
        "run_id": run.id,
        "evaluator_type": run.evaluator_type,
        "summary_score": run.summary_score,
        "results": [{"metric_name": r.metric_name, "score": r.score, "evidence": r.evidence} for r in results],
    }


@router.post("/{evaluation_id}/record", status_code=201)
def record_manual_endpoint(evaluation_id: str, payload: ManualEvalRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    ev = db.query(Evaluation).filter(Evaluation.id == evaluation_id).first()
    if not ev:
        raise HTTPException(status_code=404, detail="Evaluation not found.")
    run, res = record_manual_evaluation(db, evaluation=ev, **payload.model_dump())
    return {
        "run_id": run.id,
        "evaluator_type": run.evaluator_type,
        "summary_score": run.summary_score,
        "result_id": res.id,
    }


@router.get("/results")
def list_results_endpoint(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    runs = db.query(EvaluationRun).order_by(EvaluationRun.created_at.desc()).limit(30).all()
    out: list[dict[str, Any]] = []
    for run in runs:
        ev = db.query(Evaluation).filter(Evaluation.id == run.evaluation_id).first()
        metrics = db.query(EvaluationResult).filter(EvaluationResult.run_id == run.id).all()
        out.append(
            {
                "run_id": run.id,
                "evaluation_name": ev.name if ev else run.evaluation_id,
                "target_type": ev.target_type if ev else "",
                "target_id": ev.target_id if ev else "",
                "evaluator_type": run.evaluator_type,
                "summary_score": run.summary_score,
                "created_at": run.created_at.isoformat(),
                "metrics": [
                    {"metric_name": m.metric_name, "score": m.score, "evidence": m.evidence, "notes": m.notes}
                    for m in metrics
                ],
            }
        )
    return out
