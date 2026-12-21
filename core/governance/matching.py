"""Deterministic professional comparison. No inference or runtime dependencies."""

from decimal import Decimal, ROUND_HALF_UP

POLICY = "internal-1"


def proof(catalog, target, sources):
    matches = []
    seen = []
    for src in sorted(sources, key=lambda s: (s["id"], s["mapping"], s["certificate"])):
        state = catalog.compare(src["id"], src["level"], target["id"], target["level"])
        item = dict(
            source=src["id"],
            achieved=src["level"],
            mapping=src["mapping"],
            certificate=src["certificate"],
        )
        source = catalog.active(src["id"], "Competency")
        if not source:
            continue
        item["source_framework"] = source.framework_id
        if state == "ExactMatch":
            return dict(item, result=state, passed=True)
        if state == "ApprovedEquivalence":
            target_comp = catalog.active(target["id"], "Competency")
            edges = [
                e.id
                for e in catalog.rows.values()
                if e.source_id == src["id"]
                and e.target_id == target["id"]
                and catalog.active(e.id, "Equivalence")
                and catalog.at_least(source, src["level"], e.body["minimum"])
                and catalog.at_least(target_comp, e.body["level"], target["level"])
            ]
            if len(edges) != 1:
                seen.append(dict(item, result="Ambiguous", passed=False))
            else:
                matches.append(dict(item, result=state, edge=edges[0], passed=True))
        elif state == "InsufficientLevel":
            seen.append(dict(item, result=state, passed=False))
    if matches or seen:
        return (matches or seen)[0]
    return dict(
        result="UnsupportedEquivalence" if sources else "MissingCompetency",
        passed=False,
    )


def score(criteria, verified, specialties, failures=()):
    """Every criterion is a unique, independently approved target."""
    items = []
    passed_programs = {
        s["program"]: s["certificate"]
        for s in specialties
        if s["status"] == "Qualified"
    }
    for req in criteria:
        if req["kind"] == "Competency":
            value = verified[req["id"]]
        else:
            cid = passed_programs.get(req["id"])
            ok = (cid is None) if req["kind"] == "ExcludedProgram" else cid is not None
            value = dict(
                certificate=cid,
                passed=ok,
                result=(
                    "Satisfied"
                    if ok
                    else "Disqualified" if cid else "Missing" + req["kind"]
                ),
            )
        items.append(dict(req, **value))
    blocked = (
        bool(failures)
        or not passed_programs
        or any(i["mandatory"] and not i["passed"] for i in items)
    )
    optional = [i for i in items if not i["mandatory"]]
    total = sum(i["weight"] for i in optional)
    earned = sum(i["weight"] for i in optional if i["passed"])
    points = (
        None
        if blocked or not total
        else str(
            (Decimal(100 * earned) / total).quantize(
                Decimal(".01"), rounding=ROUND_HALF_UP
            )
        )
    )
    return dict(
        policy=POLICY,
        eligible=not blocked,
        score=points,
        earned=earned,
        possible=total,
        outcome=(
            "StaleEvidence"
            if failures
            else (
                "InsufficientEvidence"
                if not passed_programs
                else (
                    "MandatoryRequirementFailed"
                    if blocked
                    else (
                        "QualifiedWithOptionalGaps"
                        if earned < total
                        else "ProfessionallyQualified"
                    )
                )
            )
        ),
        availability="Unknown",
        execution="NotAuthorized",
        observed=sum(bool(i.get("certificate")) for i in items),
        required=len(items),
        failures=list(failures),
        items=items,
    )


def evaluate(catalog, criteria, specialties, failures=()):
    sources = [
        dict(c, certificate=s["certificate"])
        for s in specialties
        if s["status"] == "Qualified"
        for c in s["competencies"]
    ]
    checks = {
        r["id"]: proof(catalog, r, sources)
        for r in criteria
        if r["kind"] == "Competency"
    }
    return score(criteria, checks, specialties, failures)


def scan(fetch, consume, size=25):
    """Advance by source position, never by the number of eligible results."""
    cursor = ""
    while True:
        rows = fetch(cursor, size)
        if not rows:
            return
        for row in rows:
            if row.employee_id <= cursor:
                raise ValueError("Non-advancing candidate cursor")
            cursor = row.employee_id
            consume(row)
