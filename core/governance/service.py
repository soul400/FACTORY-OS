"""Request-local catalog reads. Never derive authority from a display code."""

import json
from sqlalchemy import text, select
from fastapi import HTTPException
from core.governance.models import Definition, Decision
from core.factory import service as f
from core.factory.models import FactoryReference
from core.workforce.models import JobRevision, BlueprintRevision
from core.academy.models import AcademyRevision
from core.coordination import Revision
from infrastructure.database.models import utcnow


def require(ok, detail="Invalid governance record"):
    if not ok:
        raise HTTPException(422, detail)


def digest(db, body):
    return db.scalar(
        text(
            "select encode(sha256(convert_to(cast(:value as jsonb)::text,'UTF8')),'hex')"
        ),
        dict(value=json.dumps(body)),
    )


def key_of(b):
    kind = b["kind"]
    if kind == "Framework":
        parts = [b["namespace"], b["code"]]
    elif kind == "Competency":
        parts = [b["framework_id"], b["namespace"], b["code"]]
    elif kind == "Mapping":
        parts = [b["origin"], b["origin_id"], b["step"], b["legacy"]]
    elif kind == "Equivalence":
        parts = [b["source_id"], b["target_id"], b["minimum"]]
    else:
        parts = [b["reference_id"]]
    return json.dumps(parts, ensure_ascii=False)


def scoped(db, user, unit, cls, identity, cap):
    f.authorize(db, user, cap, unit)
    r = db.get(cls, identity)
    if not r or r.unit_id != unit:
        raise f.ScopeDenied("Unavailable reference")
    return r


def origin_values(db, user, unit, origin, identity, step):
    if origin == "Team":
        src = scoped(db, user, unit, Revision, identity, "coord.read")
        require(src.kind == "Team" and 1 <= step <= len(src.body["steps"]))
        return src.body["steps"][step - 1]["competencies"]
    require(step == 0)
    if origin == "Academy":
        src = scoped(db, user, unit, AcademyRevision, identity, "academy.read")
        require(src.kind == "Framework" and src.state == "Approved")
        return [c["code"] for c in src.snapshot["competencies"]]
    if origin == "Blueprint":
        bp = scoped(db, user, unit, BlueprintRevision, identity, "foundry.read")
        require(bp.state == "Approved")
        identity = bp.job_revision_id
    return scoped(db, user, unit, JobRevision, identity, "foundry.read").snapshot.get(
        "competencies", []
    )


def reference(db, user, unit, key):
    ref = scoped(db, user, unit, FactoryReference, key, "knowledge.read")
    require(
        ref.kind == "knowledge"
        and ref.state == "Approved"
        and ref.digest == f.digest_reference(db, ref)
    )
    return ref


def validate(db, user, unit, b, catalog):
    kind = b["kind"]
    if kind == "Classification":
        ref = reference(db, user, unit, b["reference_id"])
        require(
            not ref.assignment_id
            or b["classification"] in ("ASSIGNMENT_PRIVATE", "RESTRICTED")
        )
        require(
            not b["portable_request"] or b["classification"] == "GLOBAL_PROFESSIONAL"
        )
        if "reference_digest" in b:
            require(b["reference_digest"] == ref.digest)
        b["reference_digest"] = ref.digest
    if kind == "Competency":
        framework = catalog.active(b["framework_id"], "Framework")
        require(
            framework and b["level"] in framework.body["scale"],
            "Unknown framework or level",
        )
    if kind in ("Mapping", "Equivalence"):
        target = catalog.active(b["target_id"], "Competency")
        require(
            target and catalog.at_least(target, b["level"], target.body["level"]),
            "Invalid target proficiency",
        )
    if kind == "Mapping":
        require(
            b["legacy"]
            in origin_values(db, user, unit, b["origin"], b["origin_id"], b["step"]),
            "Unknown legacy reference",
        )
        # A B4 mapping binds the reviewed framework item, not a free-standing code.
        if b["origin"] == "Academy":
            item = next(
                c
                for c in db.get(AcademyRevision, b["origin_id"]).snapshot[
                    "competencies"
                ]
                if c["code"] == b["legacy"]
            )
            require(
                item["evidence_type"] == target.body["evidence_type"],
                "Different evidence type",
            )
            b["legacy_level"] = item["required_level"]
    if kind == "Equivalence":
        source = catalog.active(b["source_id"], "Competency")
        require(
            source
            and source.id != target.id
            and catalog.at_least(source, b["minimum"], source.body["level"]),
            "Invalid source proficiency",
        )


class Catalog:
    def __init__(self, db, unit):
        self.db = db
        self.unit = unit
        self.rows = {
            r.id: r for r in db.scalars(select(Definition).filter_by(unit_id=unit))
        }
        self.events = {}
        for e in db.scalars(
            select(Decision).filter_by(unit_id=unit).order_by(Decision.seq)
        ):
            self.events.setdefault(e.revision_id, []).append(e)
        self.lapsed = set(db.scalars(text("""select body->>'subject' from workforce_records
          where unit_id=:u and kind='SoloOwnerGovernance' and body->>'scope'='registry'
          and not mandate_live((body->>'mandate')::uuid,'registry')"""),dict(u=unit)))
        self.keys = {}
        for r in self.rows.values():
            self.keys.setdefault((r.kind, r.scope_key), []).append(r)

    def state(self, r):
        events = self.events.get(r.id, [])
        return events[-1].state if events else "Draft"

    def active(self, key, kind):
        r = self.rows.get(key)
        if not r or r.kind != kind or self.state(r) != "Approved" or key in self.lapsed:
            return None
        now = utcnow()
        if r.effective > now or r.expires and r.expires <= now:
            return None
        if kind == "Competency" and not self.active(r.framework_id, "Framework"):
            return None
        return r

    def at_least(self, comp, value, needed):
        framework = self.active(comp.framework_id, "Framework")
        if not framework:
            return False
        scale = framework.body["scale"]
        return (
            value in scale
            and needed in scale
            and scale.index(value) >= scale.index(needed)
        )

    def mapping(self, origin, identity, step, legacy):
        key = json.dumps([origin, identity, step, legacy], ensure_ascii=False)
        rows = self.keys.get(("Mapping", key), [])
        valid = [
            r
            for r in rows
            if self.active(r.id, "Mapping") and self.active(r.target_id, "Competency")
        ]
        if len(valid) > 1:
            return "Ambiguous", None
        if valid:
            return "Mapped", valid[0]
        if not rows:
            return "Unmapped", None
        state = self.state(max(rows, key=lambda x: x.version))
        return (
            state if state in ("Rejected", "Revoked", "PendingReview") else "Unmapped"
        ), None

    def compare(self, source, value, target, needed):
        a = self.active(source, "Competency")
        b = self.active(target, "Competency")
        if not a or not b:
            return "UnknownMapping"
        if not self.at_least(a, value, a.body["level"]) or not self.at_least(
            b, needed, b.body["level"]
        ):
            return "InsufficientLevel"
        if a.id == b.id:
            return (
                "ExactMatch" if self.at_least(a, value, needed) else "InsufficientLevel"
            )
        edges = [
            e
            for e in self.rows.values()
            if e.source_id == a.id
            and e.target_id == b.id
            and self.active(e.id, "Equivalence")
        ]
        for e in edges:
            if self.at_least(a, value, e.body["minimum"]) and self.at_least(
                b, e.body["level"], needed
            ):
                return "ApprovedEquivalence"
        if edges:
            return "InsufficientLevel"
        return (
            "IncompatibleFramework"
            if a.framework_id != b.framework_id
            else "UnknownMapping"
        )

    def explain(self, revision, step, code, qualifications):
        state, target = self.mapping("Team", revision, step, code)
        if not target:
            return dict(result="UnknownMapping", mapping=state)
        if qualifications is None:
            return dict(result="SuspendedOrStale")
        reasons = []
        for q in qualifications:
            if q["status"] != "Qualified":
                reasons.append(
                    {
                        "Expired": "ExpiredQualification",
                        "Revoked": "RevokedQualification",
                        "Suspended": "SuspendedOrStale",
                    }.get(q["status"], "MissingEvidence")
                )
                continue
            program = self.db.get(AcademyRevision, q["program_id"])
            if not program or program.unit_id != self.unit:
                continue
            for item in q["competencies"]:
                if not item["passed"] or item["score"] is None:
                    continue
                status, src = self.mapping(
                    "Academy", program.framework_id, 0, item["code"]
                )
                if not src:
                    reasons.append("UnknownMapping")
                    continue
                if item["required_level"] != src.body.get("legacy_level"):
                    reasons.append("UnknownMapping")
                    continue
                result = self.compare(
                    src.target_id,
                    src.body["level"],
                    target.target_id,
                    target.body["level"],
                )
                if result in ("ExactMatch", "ApprovedEquivalence"):
                    return dict(result=result, mapping=state)
                reasons.append(result)
        return dict(
            result=next(iter(sorted(set(reasons))), "MissingEvidence"), mapping=state
        )


def portability(sources, now):
    """The export operation does not exist. Only adjudicate a request for future review."""
    if not sources:
        return "Denied"
    if any(
        x["classification"] != "GLOBAL_PROFESSIONAL"
        or not x.get("license")
        or not x.get("portable_request")
        or not x.get("approved")
        or x.get("expires")
        and x["expires"] <= now
        for x in sources
    ):
        return "Denied"
    return "ReviewOnly"
