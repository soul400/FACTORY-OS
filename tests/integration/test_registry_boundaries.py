"""Registry contract checks across two sessions and frozen Foundry snapshots."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event
import pytest
from sqlalchemy import event, text
from sqlalchemy.exc import IntegrityError
from infrastructure.database.session import engine
from test_governance_registry import client, setup, isolated_clients
from governance_fixture import academy, framework, competency, F, key


def test_review_grant_removed_during_request():
    reg, u, _ = setup()
    r = reg.draft(framework())
    assert reg.decision(r, "PendingReview").status_code == 200
    grant = next(
        x
        for x in client.get(academy.F + "/access/grants").json()
        if x["user_id"] == reg.uid["id"] and x["capability"] == "registry.review"
    )
    arrived, release = Event(), Event()

    def barrier(conn, cursor, statement, params, context, many):
        if (
            "FROM factory_units" in statement
            and "FOR UPDATE" in statement
            and not arrived.is_set()
        ):
            arrived.set()
            assert release.wait(30)

    event.listen(engine, "before_cursor_execute", barrier)
    try:
        with ThreadPoolExecutor(1) as pool:
            pending = pool.submit(reg.decision, r, "Approved")
            try:
                assert arrived.wait(20)
                academy.post(academy.F + "/access/grants/" + grant["id"] + "/revoke")
            finally:
                release.set()
            assert pending.result().status_code == 403
    finally:
        event.remove(engine, "before_cursor_execute", barrier)
    assert client.get(reg.url).json()["items"][0]["state"] == "PendingReview"


def test_exact_job_and_blueprint_mapping_no_scope_adoption():
    reg, u, v = setup()
    academy.post(
        academy.F + "/access/grants",
        dict(user_id=reg.uid["id"], unit_id=u, role="workforce_designer"),
    )
    family, job, bp, bp_spec = academy.b3.catalog(u)
    spec = job["revision"]["snapshot"].copy()
    spec.pop("family")
    spec["competencies"] = ["local-criterion"]
    j = academy.post(
        academy.b3.B + "/jobs/" + job["job"]["id"] + "/revisions",
        dict(specification=spec, reason="New synthetic requirement"),
    )
    new = academy.post(
        academy.b3.B + "/blueprints",
        dict(
            unit_id=u,
            code="registry-blueprint",
            job_revision_id=j["id"],
            specification=bp_spec,
        ),
    )["revision"]
    for state in ["PendingReview", "Approved"]:
        academy.post(
            academy.b3.B + "/blueprint-revisions/" + new["id"] + "/review",
            dict(digest=new["digest"], decision=state, reason="Exact synthetic scope"),
        )
    target = reg.approve(competency(reg.approve(framework())["id"]))
    for origin, identity in [("Job", j["id"]), ("Blueprint", new["id"])]:
        params = dict(origin=origin, identity=identity)
        assert (
            client.get(reg.url + "/mapping", params=params).json()[0]["status"]
            == "Unmapped"
        )
        reg.approve(
            dict(
                kind="Mapping",
                origin=origin,
                origin_id=identity,
                legacy="local-criterion",
                target_id=target["id"],
                level="L1 Foundation",
                justification="Reviewed exact requirement",
            )
        )
        assert (
            client.get(reg.url + "/mapping", params=params).json()[0]["status"]
            == "Mapped"
        )
        assert client.get(F + v + "/mapping", params=params).status_code == 403
    assert (
        client.get(
            reg.url + "/mapping",
            params=dict(origin="Job", identity=job["revision"]["id"]),
        ).json()
        == []
    )
    with pytest.raises(IntegrityError), engine.begin() as db:
        db.execute(
            text(
                """insert into governance_decisions(id,company_id,unit_id,created_by,created_at,request_id,revision_id,seq,state,reason)
        select :id,company_id,:unit,created_by,now(),:id,id,3,'Revoked','Invalid scope' from governance_revisions where id=:target"""
            ),
            dict(id=key(), unit=v, target=target["id"]),
        )
