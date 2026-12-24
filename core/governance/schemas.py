from typing import Annotated, Literal
from uuid import UUID
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    AwareDatetime,
    model_validator,
)

Label = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
]
Note = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)
]
Code = Annotated[str, StringConstraints(pattern=r"^[a-z0-9_-]{2,64}$")]


class RequestBase(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    request_id: UUID


class Common(RequestBase):
    previous: UUID | None = None
    effective: AwareDatetime | None = None
    expires: AwareDatetime | None = None


class Named(Common):
    namespace: Code
    code: Code
    name_ar: Label
    name_en: Label
    description: Note
    domain: Label


class Framework(Named):
    kind: Literal["Framework"]
    scale: list[Label] = Field(
        default_factory=lambda: [
            "L1 Foundation",
            "L2 Practitioner",
            "L3 Specialist",
            "L4 Expert",
            "L5 Principal",
        ],
        min_length=1,
        max_length=12,
    )

    @model_validator(mode="after")
    def unique(self):
        if len({x.casefold() for x in self.scale}) != len(self.scale):
            raise ValueError("Duplicate proficiency")
        return self


class Competency(Named):
    kind: Literal["Competency"]
    framework_id: UUID
    level: Label
    evidence_type: Label
    criteria: Note
    mandatory: bool = True
    critical_failure: Note


class Equivalence(Common):
    kind: Literal["Equivalence"]
    source_id: UUID
    target_id: UUID
    minimum: Label
    level: Label
    justification: Note
    evidence: Note
    expires: AwareDatetime


class Mapping(Common):
    kind: Literal["Mapping"]
    origin: Literal["Academy", "Team", "Job", "Blueprint"]
    origin_id: UUID
    step: int = Field(0, ge=0, le=50)
    legacy: Label
    target_id: UUID
    level: Label
    justification: Note


class Classification(Common):
    kind: Literal["Classification"]
    reference_id: UUID
    classification: Literal[
        "GLOBAL_PROFESSIONAL",
        "FACTORY_INTERNAL",
        "DEPARTMENT",
        "COMPANY",
        "TEAM",
        "ASSIGNMENT_PRIVATE",
        "RESTRICTED",
    ]
    license: Note
    portable_request: bool = False


Payload = Annotated[
    Framework | Competency | Equivalence | Mapping | Classification,
    Field(discriminator="kind"),
]


class Transition(RequestBase):
    digest: Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
    state: Literal[
        "PendingReview", "Approved", "Rejected", "Revoked", "Deprecated", "Archived"
    ]
    reason: Note
