"""Additional B5 isolation and multi-step invariants with real PostgreSQL."""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from infrastructure.database.session import engine
from test_coordination import (
    client,
    setup,
    b4,
    root,
    payload,
    approve,
    counts,
    event,
    uid,
)


def test_team_and_managed_company_boundaries():
    department, _ = setup()
    teams = [
        b4.post(
            b4.F + "/organization/units",
            dict(
                parent_id=department, kind="team", code=code, name_ar=code, name_en=code
            ),
        )["id"]
        for code in ("alpha", "bravo")
    ]
    company = b4.post(
        "/api/v2/companies", dict(name="Synthetic lab", industry="testing")
    )["id"]
    _, writer = b4.account("isolated-writer", "coord_author", teams[0])
    for foreign in (teams[1], department, company):
        assert writer.get(root + foreign).status_code == 403
        assert (
            writer.post(root + foreign + "/drafts", json=payload()).status_code == 403
        )
    assert client.get(root + company).status_code == 403
    p = payload()
    url = root + teams[0]
    assert writer.post(url + "/drafts", json=p).status_code == 201
    assert writer.get(url).json()["metrics"] is None
    assert not client.get(root + teams[1]).json()["records"]
    with pytest.raises(IntegrityError), engine.begin() as conn:
        conn.execute(
            text("""
            insert into coordination_events
            (id,company_id,unit_id,created_by,created_at,revision_id,seq,action,note,step,request_id)
            select :key,company_id,:other,created_by,now(),id,1,'Submit','wrong team',1,:key
            from coordination_revisions where id=:id
        """),
            dict(key=uid(), other=teams[1], id=p["request_id"]),
        )
    assert client.get(url).json()["records"][0]["state"] == "Draft"


def test_ordering_risks_estimates_and_idempotent_handoffs():
    unit, _ = setup()
    p = payload()
    p["estimate_tokens"] = 1000000
    p["steps"].append(dict(p["steps"][0], after=1, title="Second"))
    before = counts()
    path, reviewer, coordinator = approve(unit, p)

    def metrics():
        return client.get(root + unit).json()["metrics"]

    assert metrics()["estimate_tokens"] == 1000000
    assert metrics()["actual_tokens"] is None
    message = dict(
        action="Handoff",
        note="Hand off to the assigned role",
        seq=4,
        step=2,
        request_id=uid(),
    )
    first = coordinator.post(path, json=message)
    assert first.status_code == 200
    assert coordinator.post(path, json=message).json() == first.json()
    assert coordinator.post(path, json=dict(message, note="altered")).status_code == 409
    assert event(coordinator, path, 5, "RequestReview", 2).status_code == 200
    assert event(reviewer, path, 6, "Accept", 2).status_code == 200
    assert event(coordinator, path, 7, "Complete", 2).status_code == 403
    assert event(coordinator, path, 7, "Risk").status_code == 200
    assert metrics()["risks"] == 1
    assert event(coordinator, path, 8, "CloseRisk").status_code == 200
    assert event(coordinator, path, 9, "RequestReview").status_code == 200
    assert event(reviewer, path, 10, "Accept").status_code == 200
    assert event(coordinator, path, 11, "Complete").status_code == 200
    assert metrics()["progress"] == 0.5
    assert event(coordinator, path, 12, "Complete", 2).status_code == 200
    assert metrics()["progress"] == 1
    assert counts() == before
