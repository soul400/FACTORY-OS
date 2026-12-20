from datetime import datetime, timezone
from types import SimpleNamespace
import pytest
from pydantic import ValidationError
from core.governance.schemas import Framework
from uuid import uuid4


def test_framework_defaults_and_custom_proficiency():
    data = dict(
        request_id=uuid4(),
        kind="Framework",
        namespace="quality",
        code="test",
        name_ar="جودة",
        name_en="Quality",
        description="Testing",
        domain="QA",
    )
    assert Framework(**data).scale == [
        "L1 Foundation",
        "L2 Practitioner",
        "L3 Specialist",
        "L4 Expert",
        "L5 Principal",
    ]
    assert Framework(**data, scale=["junior", "senior"]).scale == ["junior", "senior"]
    with pytest.raises(ValidationError):
        Framework(**data, scale=["Unknown", "unknown"])
    with pytest.raises(ValidationError):
        Framework(**data, scale=[])
    with pytest.raises(ValidationError):
        Framework(**data, owner="caller")


@pytest.mark.parametrize(
    "state,expected",
    [
        ("Expired", "ExpiredQualification"),
        ("Revoked", "RevokedQualification"),
        ("Suspended", "SuspendedOrStale"),
        ("InTraining", "MissingEvidence"),
    ],
)
def test_unavailable_evidence_never_covers(state, expected):
    from core.governance.service import Catalog

    cat = object.__new__(Catalog)
    cat.mapping = lambda *args: ("Mapped", SimpleNamespace())
    assert (
        cat.explain("revision", 1, "code", [dict(status=state)])["result"] == expected
    )
    assert cat.explain("revision", 1, "code", [])["result"] == "MissingEvidence"


def test_most_restrictive_source_wins():
    from core.governance.service import portability

    now = datetime.now(timezone.utc)
    ok = dict(
        classification="GLOBAL_PROFESSIONAL",
        license="Reviewed",
        approved=True,
        portable_request=True,
    )
    assert portability([], now) == "Denied"
    assert portability([ok], now) == "ReviewOnly"
    for kind in [
        "FACTORY_INTERNAL",
        "DEPARTMENT",
        "COMPANY",
        "TEAM",
        "ASSIGNMENT_PRIVATE",
        "RESTRICTED",
    ]:
        assert portability([ok, dict(ok, classification=kind)], now) == "Denied"
    for patch in [dict(license=""), dict(approved=False), dict(expires=now)]:
        assert portability([dict(ok, **patch)], now) == "Denied"
