"""Strict bounded professional configuration. No certification input exists."""

from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

Short = Annotated[str, Field(min_length=1, max_length=300)]
Ids = Annotated[
    list[Annotated[str, Field(min_length=36, max_length=36)]], Field(max_length=20)
]
Words = Annotated[list[Short], Field(max_length=30)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FamilyInput(Strict):
    unit_id: str
    code: str = Field(pattern=r"^[a-z0-9_-]{2,80}$")
    name_ar: str = Field(min_length=2, max_length=180)
    name_en: str = Field(min_length=2, max_length=180)


class Metadata(Strict):
    name_ar: str = Field(min_length=2, max_length=180)
    name_en: str = Field(min_length=2, max_length=180)
    reason: str = Field(min_length=3, max_length=1000)


class Reason(Strict):
    reason: str = Field(min_length=3, max_length=1000)


class JobSpecification(Strict):
    name_ar: str = Field(min_length=2, max_length=180)
    name_en: str = Field(min_length=2, max_length=180)
    level: str = Field(min_length=2, max_length=80)
    responsibilities: Words = Field(min_length=1)
    competencies: Words = Field(default_factory=list)
    qualifications_required: Words = Field(default_factory=list)
    skills_required: Words = Field(default_factory=list)
    knowledge_requirements: Words = Field(default_factory=list)
    allowed_tools: list[
        Literal["system_analyze", "workspace_read", "workspace_write"]
    ] = Field(default_factory=list, max_length=3)
    operating_constraints: Words = Field(default_factory=list)
    human_review_requirements: Words = Field(min_length=1)
    future_b4_criteria: Words = Field(min_length=1)


class JobInput(Strict):
    family_id: str
    code: str = Field(pattern=r"^[a-z0-9_-]{2,80}$")
    specification: JobSpecification


class JobVersionInput(Strict):
    specification: JobSpecification
    reason: str = Field(min_length=3, max_length=1000)


class Limits(Strict):
    max_prompt_tokens: int = Field(default=6144, ge=64, le=32000)
    max_completion_tokens: int = Field(default=1024, ge=16, le=8000)
    max_tokens_per_task: int = Field(default=8192, ge=128, le=100000)
    max_iterations: int = Field(default=3, ge=1, le=10)
    max_tool_calls: int = Field(default=0, ge=0, le=20)
    max_duration_seconds: int = Field(default=120, ge=5, le=3600)

    @model_validator(mode="after")
    def coherent(self):
        if self.max_completion_tokens >= self.max_tokens_per_task:
            raise ValueError("Output ceiling must leave input capacity")
        return self


class OutputContract(Strict):
    format: Literal["text", "json"] = "text"
    min_chars: int = Field(default=1, ge=1, le=4000)
    max_chars: int = Field(default=8000, ge=1, le=16000)
    required_terms: list[Annotated[str, Field(min_length=1, max_length=80)]] = Field(
        default_factory=list, max_length=10
    )
    required_keys: list[Annotated[str, Field(min_length=1, max_length=80)]] = Field(
        default_factory=list, max_length=10
    )

    @model_validator(mode="after")
    def coherent(self):
        if self.min_chars > self.max_chars:
            raise ValueError("Invalid output length range")
        if self.format == "text" and self.required_keys:
            raise ValueError("Keys require JSON output")
        return self


class BlueprintSpecification(Strict):
    name_ar: str = Field(min_length=2, max_length=180)
    name_en: str = Field(min_length=2, max_length=180)
    objectives: Words = Field(min_length=1)
    expected_inputs: Words = Field(min_length=1)
    expected_outputs: Words = Field(min_length=1)
    model_name: str = Field(min_length=1, max_length=150)
    provider: Literal["ollama"] = "ollama"
    reference_ids: Ids = Field(default_factory=list)
    allowed_tools: list[
        Literal["system_analyze", "workspace_read", "workspace_write"]
    ] = Field(default_factory=list, max_length=3)
    permission_classes: list[Literal["Analyze", "Read", "WriteWorkspace"]] = Field(
        default_factory=lambda: ["Analyze"], min_length=1, max_length=3
    )
    limits: Limits = Field(default_factory=Limits)
    autonomy: Literal["restricted", "supervised"] = "supervised"
    human_review_requirements: Words = Field(min_length=1)
    future_b4_criteria: Words = Field(min_length=1)
    output_contract: OutputContract = Field(default_factory=OutputContract)


class BlueprintInput(Strict):
    unit_id: str
    code: str = Field(pattern=r"^[a-z0-9_-]{2,80}$")
    job_revision_id: str
    specification: BlueprintSpecification


class BlueprintVersionInput(Strict):
    job_revision_id: str
    specification: BlueprintSpecification
    reason: str = Field(min_length=3, max_length=1000)


class Review(Reason):
    digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    decision: Literal["PendingReview", "Approved", "Rejected", "Revoked"]


class EmployeeConfiguration(Strict):
    runtime_id: str | None = Field(default=None,pattern=r"^[a-f0-9-]{36}$")
    name: str = Field(min_length=2, max_length=150)
    mission: str = Field(min_length=2, max_length=2000)
    personality: str = Field(default="", max_length=1000)
    communication_style: str = Field(
        default="professional", min_length=2, max_length=100
    )
    professional_instructions: str = Field(default="", max_length=3000)
    goals: Words = Field(default_factory=list)
    model_name: str | None = Field(default=None, max_length=150)
    allowed_tools: (
        list[Literal["system_analyze", "workspace_read", "workspace_write"]] | None
    ) = None
    permission_classes: list[Literal["Analyze", "Read", "WriteWorkspace"]] | None = None
    limits: Limits | None = None


class EmployeeInput(Strict):
    unit_id: str
    position_id: str | None = None
    blueprint_revision_id: str
    configuration: EmployeeConfiguration


class EmployeeVersionInput(Strict):
    blueprint_revision_id: str
    configuration: EmployeeConfiguration
    reason: str = Field(min_length=3, max_length=1000)


class LifecycleInput(Reason):
    digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    action: Literal["configure", "request_review", "suspend", "resume", "archive"]


class ValidationInput(Reason):
    digest: str = Field(pattern=r"^[a-f0-9]{64}$")
