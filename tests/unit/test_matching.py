from datetime import timedelta
from types import SimpleNamespace as Row

import pytest

from core.governance.service import Catalog, utcnow
from core.governance import matching as m


def fixture(edges=()):
    cat = Catalog.__new__(Catalog)
    cat.lapsed = set()
    cat.rows = {}
    cat.events = {}

    def add(key, kind, src=None, dst=None, expires=None):
        cat.rows[key] = Row(
            id=key,
            kind=kind,
            source_id=src,
            target_id=dst,
            framework_id="frame",
            effective=utcnow() - timedelta(days=1),
            expires=expires,
            body=dict(level="L1", minimum="L2", scale=["L1", "L2", "L3"]),
        )
        cat.events[key] = [Row(state="Approved")]

    add("frame", "Framework")
    for key in "abc":
        add(key, "Competency")
    for i, (src, dst, expired) in enumerate(edges):
        add(
            str(i),
            "Equivalence",
            src,
            dst,
            utcnow() - timedelta(seconds=1) if expired else None,
        )
    return cat


def req(k, minimum="L1", mandatory=True, weight=1):
    return dict(
        id=k, level=minimum, kind="Competency", mandatory=mandatory, weight=weight
    )


def evidence(*keys, level="L2"):
    return [
        dict(
            certificate="c1",
            program="prog",
            status="Qualified",
            competencies=[dict(id=k, level=level, mapping="pin-" + k) for k in keys],
        )
    ]


@pytest.mark.parametrize("level,passed", [("L1", False), ("L2", True), ("L3", True)])
def test_exact_minimum(level, passed):
    result = m.evaluate(fixture(), [req("a", "L2")], evidence("a", level=level))
    assert result["eligible"] is passed
    assert result["score"] is None


@pytest.mark.parametrize(
    "edges,passed",
    [
        ([("a", "b", False)], True),
        ([("b", "a", False)], False),
        ([("a", "c", False), ("c", "b", False)], False),
        ([("a", "b", True)], False),
        ([("a", "b", False), ("a", "b", False)], False),
    ],
)
def test_only_single_current_direction(edges, passed):
    result = m.evaluate(fixture(edges), [req("b")], evidence("a"))
    assert result["eligible"] is passed
    if passed:
        assert result["items"][0]["edge"] == "0"


def test_duplicate_weight_and_gate():
    checks = [req("a"), req("b", "L1", False, 3), req("c", "L1", False)]
    for keys in [("a", "b"), ("b", "a", "b")]:
        result = m.evaluate(fixture(), checks, evidence(*keys) * 2)
        assert result["earned"] == 3 and result["score"] == "75.00"
        assert (
            result["outcome"] == "QualifiedWithOptionalGaps" and result["observed"] == 2
        )
    high = m.evaluate(fixture(), checks, evidence("b", "c"))
    assert high["earned"] == 4 and high["score"] is None and not high["eligible"]
    assert m.evaluate(fixture(), checks, evidence("a"))["score"] == "0.00"


def test_whole_scan_last_page_and_reproducible_ties():
    checks = [req("a"), req("b", "L1", False)]

    def run():
        out = []

        def fetch(after, size):
            return [
                Row(employee_id=f"{i:03}", skills=("a", "b") if i == 52 else ("a",))
                for i in range(53)
                if f"{i:03}" > after
            ][:size]

        def consume(row):
            out.append(
                (
                    row.employee_id,
                    m.evaluate(fixture(), checks, evidence(*row.skills))["earned"],
                )
            )

        m.scan(fetch, consume)
        return sorted(out, key=lambda x: (-x[1], x[0]))

    a = run()
    assert a == run() and len(a) == 53 and a[0] == ("052", 1) and a[1] == ("000", 0)
    with pytest.raises(ValueError):
        m.scan(lambda *_: [Row(employee_id="same")], lambda _: None)


@pytest.mark.parametrize(
    "reason",
    ["Expired", "Revoked", "Suspended", "ChangedMapping", "InvalidTechnicalRevision"],
)
def test_stale_never_ranked(reason):
    item = m.evaluate(fixture(), [req("a")], evidence("a"), [reason])
    assert (
        not item["eligible"]
        and item["score"] is None
        and item["outcome"] == "StaleEvidence"
    )
