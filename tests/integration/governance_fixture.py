"""Reviewed synthetic mappings for immutable B4 + B5 records."""

from uuid import uuid4
from datetime import datetime, timezone, timedelta
from sqlalchemy import text
from infrastructure.database.session import engine
import test_workforce_academy as academy

F = "/api/v2/factory/governance/"


def key():
    return str(uuid4())


def future():
    return (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()


def framework(code="neutral"):
    return dict(
        kind="Framework",
        code=code,
        namespace="lab",
        name_ar="إطار",
        name_en="Neutral",
        domain="Quality",
        description="Synthetic framework",
    )


def competency(frame, code="accuracy", level="L1 Foundation"):
    return dict(
        framework(code),
        kind="Competency",
        framework_id=frame,
        level=level,
        evidence_type="Text",
        criteria="Independent evidence",
        critical_failure="Missing evidence",
    )


def edge(a, b):
    return dict(
        kind="Equivalence",
        source_id=a,
        target_id=b,
        minimum="L2 Practitioner",
        level="L1 Foundation",
        justification="Synthetic policy",
        evidence="Reviewed synthetic rubric",
        expires=future(),
    )


class Registry:
    def __init__(self, client, unit):
        self.owner = client
        self.url = F + unit
        academy.client = client
        self.uid, self.reviewer = academy.account(
            "registry-test-review", "catalog_reviewer", unit
        )

    def draft(self, body):
        r = self.owner.post(self.url + "/revisions", json=dict(body, request_id=key()))
        assert r.status_code == 201, r.text
        return r.json()

    def decision(self, r, state, who=None):
        return (
            who or (self.owner if state == "PendingReview" else self.reviewer)
        ).post(
            self.url + "/revisions/" + r["id"] + "/decisions",
            json=dict(
                digest=r["digest"],
                state=state,
                reason="Synthetic independent decision",
                request_id=key(),
            ),
        )

    def approve(self, body):
        r = self.draft(body)
        for s in ["PendingReview", "Approved"]:
            x = self.decision(r, s)
            assert x.status_code == 200, x.text
        return r

    def compare(self, a, b, value="L2 Practitioner", needed="L1 Foundation"):
        return self.owner.get(
            self.url + "/compare",
            params=dict(source=a, target=b, value=value, needed=needed),
        ).json()["result"]


def map_legacy(client, unit, team):
    reg = Registry(client, unit)
    for role in ["coord_observer", "academy_trainer"]:
        academy.post(
            academy.F + "/access/grants",
            dict(user_id=reg.uid["id"], unit_id=unit, role=role),
        )
    frame = reg.approve(framework())
    comp = reg.approve(competency(frame["id"]))
    with engine.connect() as db:
        src = db.execute(
            text("select id from academy_revisions where kind='Framework'")
        ).scalar_one()
    for origin, identity, step in [("Team", team, 1), ("Academy", src, 0)]:
        reg.approve(
            dict(
                kind="Mapping",
                origin=origin,
                origin_id=identity,
                step=step,
                legacy="neutral-accuracy",
                target_id=comp["id"],
                level="L1 Foundation",
                justification="Verified neutral rubric",
            )
        )
