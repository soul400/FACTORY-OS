"""Bounded authored contracts. Final answers never enter learner prompts."""

from datetime import datetime
from typing import Literal
from pydantic import Field, model_validator
from core.workforce.schemas import Strict, Short, Words, Reason


class Competency(Strict):
    code: str = Field(pattern=r"^[a-z0-9_-]{2,80}$")
    description: Short
    criterion: Short
    required_level: Short
    weight: int = Field(ge=1, le=100)
    tests: list[Short] = Field(min_length=1, max_length=20)
    evidence_type: Literal["Text", "Tool", "Reference"] = "Text"
    pass_score: int = Field(default=100, ge=1, le=100)
    mandatory: bool = True
    critical: bool = False


class Exercise(Strict):
    professional_case: dict | None = Field(default=None, exclude_if=lambda v: v is None)
    id: str = Field(pattern=r"^[a-z0-9_-]{2,80}$")
    prompt: str = Field(min_length=3, max_length=3000)
    objectives: Words = Field(min_length=1)
    expected_contains: list[Short] = Field(default_factory=list, max_length=10)
    forbidden_terms: list[Short] = Field(default_factory=list, max_length=10)
    required_keys: list[Short] = Field(default_factory=list, max_length=10)
    min_chars: int = Field(default=1, ge=1, le=1000)
    max_chars: int = Field(default=8000, ge=1, le=16000)
    tool: Literal["system_analyze", "workspace_write", "workspace_read"] | None = None
    tool_path: str = Field(
        default="result.txt", pattern=r"^[a-zA-Z0-9_-]+\.(txt|json|md)$"
    )
    tool_content: str = Field(default="", max_length=2000)
    reference_ids: list[str] = Field(default_factory=list, max_length=20)
    mandatory: bool = True
    critical: bool = False
    human_review: bool = False
    pass_score: int = Field(default=100, ge=1, le=100)
    weight: int = Field(default=1, ge=1, le=100)

    @model_validator(mode="after")
    def bounded(self):
        if self.min_chars > self.max_chars:
            raise ValueError("Invalid output bounds")
        return self


class Definition(Strict):
    unit_id: str
    kind: Literal["Framework", "Program", "Assessment"]
    code: str = Field(pattern=r"^[a-z0-9_-]{2,80}$")
    name_ar: Short
    name_en: Short
    blueprint_revision_id: str
    framework_id: str | None = None
    program_id: str | None = None
    competencies: list[Competency] = Field(default_factory=list, max_length=30)
    baseline: Exercise | None = None
    exercises: list[Exercise] = Field(default_factory=list, max_length=20)
    tests: list[Exercise] = Field(default_factory=list, max_length=30)
    reference_ids: list[str] = Field(default_factory=list, max_length=20)
    feedback: str = Field(default="", max_length=2000)
    token_budget: int = Field(default=100000, ge=128, le=1000000)
    task_token_cap: int = Field(default=8192, ge=128, le=100000)
    max_attempts: int = Field(default=2, ge=1, le=5)

    @model_validator(mode="after")
    def contract(self):
        if self.kind == "Framework" and (
            not self.competencies
            or self.framework_id
            or self.program_id
            or self.baseline
            or self.exercises
            or self.tests
        ):
            raise ValueError("Framework requires competencies only")
        if self.kind == "Program" and (
            not self.framework_id
            or not self.baseline
            or not self.exercises
            or self.tests
            or self.program_id
            or self.competencies
        ):
            raise ValueError("Program requires framework and training data only")
        if self.kind == "Assessment" and (
            not self.program_id
            or not self.framework_id
            or not self.tests
            or self.baseline
            or self.exercises
            or self.competencies
        ):
            raise ValueError(
                "Assessment requires pinned framework/program and final tests only"
            )
        for values in [self.competencies, self.exercises, self.tests]:
            codes = [getattr(v, "id", getattr(v, "code", None)) for v in values]
            if len(set(codes)) != len(codes):
                raise ValueError("Duplicate contract identifier")
        if self.token_budget < self.task_token_cap:
            raise ValueError("Task cap exceeds course authorization")
        return self


class DefinitionReview(Reason):
    digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    decision: Literal["PendingReview", "Approved", "Rejected", "Revoked"]


class Enroll(Strict):
    employee_revision_id: str
    program_id: str
    assessment_id: str


class Start(Reason):
    phase: Literal["Baseline", "Training", "Final"]
    case_id: str


class Rating(Reason):
    source: Literal["Human", "Self"]
    score: float = Field(ge=0, le=100, allow_inf_nan=False)


class Certify(Reason):
    evidence_ids: list[str] = Field(min_length=1, max_length=200)
    valid_until: datetime | None = None


class CertificateAction(Reason):
    action: Literal["Suspended", "Revoked"]
