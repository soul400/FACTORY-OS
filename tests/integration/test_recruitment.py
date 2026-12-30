"""Internal recruitment with genuine synthetic Foundry/Academy fixtures."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Event
from uuid import uuid4
import pytest
from sqlalchemy import text, event, Engine
from sqlalchemy.exc import IntegrityError
from alembic import command
from alembic.config import Config
from governance_fixture import academy, Registry, framework, competency
from test_governance_registry import isolated_clients, client
import test_talent as bank
from infrastructure.database.session import engine
from infrastructure.database.models import utcnow
from core.governance import matching


def key():
    return str(uuid4())


def act(url, kind, seq, who=client, profile=None, token=None):
    return who.post(
        url + "/actions",
        json=dict(
            kind=kind,
            seq=seq,
            profile=profile,
            key=token or key(),
            reason="Synthetic professional review",
        ),
    )


def prepared(qualified=True, *, before_publish=None, valid_until=None):
    env, path, body = bank.setup()
    unit = env["unit"]
    uid, peer = academy.account("recruitment-peer", "recruitment_reviewer", unit)
    env.update(reviewer_id=uid["id"], reviewer=peer)
    if qualified:
        _, ev = academy.complete(env)
        cert = academy.certify(env, ev, valid_until=valid_until)
        if before_publish:
            before_publish(env)
        env["cert"] = cert["id"]
        body["certificates"] = [cert["id"]]
        env["profile"] = bank.publish(env, path, body).split("/")[-1]
    else:
        bank.create(path, body)
    base = "/api/v2/factory/recruitment/" + unit
    data = dict(
        key=key(),
        blueprint=env["blueprint"]["revision"]["id"],
        programs=[env["program"]["id"]],
        reason="Independent professional need",
        count=2,
        expires=(utcnow() + timedelta(days=1)).isoformat(),
    )
    env.update(base=base, data=data)
    res = client.post(base, json=data)
    assert res.status_code == 201, res.text
    url = base + "/" + res.json()["id"]
    assert act(url, "Submit", 0).status_code == 200
    assert act(url, "Approve", 1).status_code == 403
    assert act(url, "Approve", 1, peer).status_code == 200
    return env, url


def complete(env, url):
    assert act(url, "Match", 2).status_code == 200
    assert act(url, "Add", 3, profile=env["profile"]).status_code == 200
    assert act(url, "Review", 4).status_code == 200


def test_recommendation_history_isolated_no_effects_and_replay():
    env, url = prepared()
    before = bank.counts()
    with engine.connect() as db:
        enrollments = db.scalar(text("select count(*) from academy_enrollments"))
    complete(env, url)
    item = client.get(url + "/results", params={"profiles": env["profile"]}).json()[
        "items"
    ][0]
    assert item["eligible"] and item["score"] is None and item["rank"] == 1
    assert item["availability"] == "Unknown" and item["execution"] == "NotAuthorized"
    assert act(url, "Recommend", 5).status_code == 403
    k = key()
    a = act(url, "Recommend", 5, env["reviewer"], token=k)
    assert a.status_code == 200
    assert act(url, "Recommend", 5, env["reviewer"], token=k).json() == a.json()
    assert act(url, "Reject", 5, env["reviewer"], token=k).status_code == 409
    assert act(url, "Close", 6).status_code == 200
    assert len(client.get(url + "/history").json()) == 8
    assert bank.counts() == before
    with engine.connect() as db:
        assert db.scalar(
            text(
                "select bool_and(lifecycle_status='Draft') from agents where manufactured"
            )
        )
        assert (
            db.scalar(text("select count(*) from academy_enrollments")) == enrollments
        )
    with pytest.raises(IntegrityError), engine.begin() as db:
        db.execute(text("delete from talent_matches"))


def test_withdrawn_certificate_blocks_recommendation_and_preserves_result():
    env, url = prepared()
    complete(env, url)
    old = client.get(url + "/results").json()
    academy.post(
        academy.A + "/certificates/" + env["cert"] + "/decisions",
        dict(action="Revoked", reason="Professional revocation"),
        env["certifier"],
    )
    assert act(url, "Recommend", 5, env["reviewer"]).status_code == 409
    assert not client.get(url + "/results").json()["items"][0]["current"]
    assert act(url, "Return", 5, env["reviewer"]).status_code == 200
    assert act(url, "Match", 6).status_code == 200
    now = client.get(url + "/results").json()
    assert now["run"] != old["run"] and now["items"][0]["failures"] == ["Revoked"]
    assert client.get(url + "/results", params={"run": old["run"]}).json()["items"][0][
        "eligible"
    ]


def test_unpublished_scope_and_cancelled_revision():
    env, url = prepared(False)
    assert act(url, "Match", 2).status_code == 200
    assert client.get(url + "/results").json()["items"] == []
    other = env["departments"][1]["id"]
    _, reader = academy.account("other-scope", "recruitment_observer", other)
    for suffix in ("", "/results", "/history"):
        assert reader.get((url if suffix else env["base"]) + suffix).status_code == 403
    assert reader.get(url.replace(env["unit"], other) + "/results").status_code == 404
    assert reader.get(env["base"].replace(env["unit"], other)).json()["items"] == []
    assert (
        reader.get(academy.A + "/certificates", params=dict(unit_id=other)).status_code
        == 403
    )
    revised = dict(env["data"], key=key(), previous=url.split("/")[-1], count=3)
    assert client.post(env["base"], json=revised).status_code == 409
    assert act(url, "Cancel", 3).status_code == 200
    assert client.post(env["base"], json=revised).json()["state"] == "Draft"


def test_matching_interruption_and_reviewer_withdrawal(monkeypatch):
    env, url = prepared()
    original = matching.scan

    def fail(fetch, consume):
        original(fetch, consume)
        raise RuntimeError("Interrupted scan")

    with monkeypatch.context() as ctx:
        ctx.setattr(matching, "scan", fail)
        with pytest.raises(RuntimeError, match="Interrupted scan"):
            act(url, "Match", 2)
    assert client.get(url + "/results").status_code == 404
    with engine.connect() as db:
        assert not db.scalar(text("select count(*) from talent_matches"))
    complete(env, url)
    grant = next(
        g
        for g in client.get(academy.F + "/access/grants").json()
        if g["user_id"] == env["reviewer_id"]
        and g["capability"] == "recruitment.recommend"
    )
    arrived, release = Event(), Event()

    def barrier(conn, cursor, stmt, *args):
        if (
            "FROM factory_units" in stmt
            and "FOR UPDATE" in stmt
            and not arrived.is_set()
        ):
            arrived.set()
            assert release.wait(60)

    event.listen(engine, "before_cursor_execute", barrier)
    try:
        with ThreadPoolExecutor(1) as pool:
            task = pool.submit(act, url, "Recommend", 5, env["reviewer"])
            try:
                assert arrived.wait(30)
                academy.post(academy.F + "/access/grants/" + grant["id"] + "/revoke")
            finally:
                release.set()
            assert task.result().status_code == 403
    finally:
        event.remove(engine, "before_cursor_execute", barrier)


def test_policy_change_and_concurrent_decisions(monkeypatch):
    env, url = prepared()
    complete(env, url)
    with monkeypatch.context() as ctx:
        ctx.setattr(matching, "POLICY", "next-review")
        assert act(url, "Recommend", 5, env["reviewer"]).status_code == 409
    with ThreadPoolExecutor(2) as pool:
        codes = list(
            pool.map(
                lambda k: act(url, k, 5, env["reviewer"]).status_code,
                ["Recommend", "Reject"],
            )
        )
    assert sorted(codes) == [200, 409]


def test_0016_rollback_and_history():
    env, _, body = bank.setup()
    bank.publish(env, "/api/v2/factory/talent/" + env["unit"] + "/profiles", body)
    cfg = Config("alembic.ini")
    command.downgrade(cfg, "0015_digital_talent_bank")

    def snapshot():
        with engine.connect() as db:
            names = db.scalars(
                text(
                    "select tablename from pg_tables where schemaname='public' and tablename not in ('alembic_version','talent_actions','talent_matches','talent_requests','company_cost_centers','placement_requests','placement_authorizations','placement_agreements','employee_capacity_windows','company_accounting_holds','placement_history','employee_lifecycle_activations','employee_lifecycle_events','employee_mobility_requests','employee_mobility_approvals','employee_mobility_agreements','employee_mobility_events','employee_mobility_extensions')"
                )
            )
            return {
                n: sorted(
                    db.scalars(
                        text(
                            "select (to_jsonb(r) - 'placement_agreement_id')::text from \"company_assignments\" r"
                            if n == "company_assignments"
                            else 'select row_to_json(r)::text from "' + n + '" r'
                        )
                    )
                )
                for n in names
            }

    before = snapshot()

    def interrupt(conn, cursor, stmt, *args):
        if "CREATE TABLE talent_requests" in stmt:
            raise RuntimeError("Interrupted migration")

    event.listen(Engine, "after_cursor_execute", interrupt)
    try:
        with pytest.raises(RuntimeError, match="Interrupted migration"):
            command.upgrade(cfg, "head")
    finally:
        event.remove(Engine, "after_cursor_execute", interrupt)
    assert before == snapshot()
    with engine.connect() as db:
        assert db.scalar(text("select to_regclass('talent_requests')")) is None
    command.upgrade(cfg, "head")
    assert (before | {"mobility_bindings": [], "owner_mandates": [], "workforce_records": [], "workforce_queue": [], "initial_factory_placements": [],
        "runtime_profiles": [], "runtime_receipts": [], "runtime_revocations": [], "runtime_usage": []}) == snapshot()


def test_sparse_directory_last_valid_window():
    env, url, body = bank.setup()
    # Synthetic drafts without validation must not obscure the sole matching draft.
    with engine.begin() as db:
        people = [(body["revision_id"], env["employee"]["employee"]["id"])]
        for i in range(26):
            emp = academy.b3.employee(
                env["unit"], env["blueprint"], "Sparse fixture " + str(i)
            )
            people.append((emp["revision"]["id"], emp["employee"]["id"]))
        for rev, emp in people:
            db.execute(
                text(
                    """insert into talent_profiles(id,company_id,unit_id,employee_id,revision_id,created_by,version,
            display_name,headline,summary,specialties)
            select gen_random_uuid()::text,company_id,unit_id,employee_id,id,created_by,1,'Synthetic','Synthetic','Synthetic','[]'
            from employee_revisions where id=:rev"""
                ),
                dict(rev=rev),
            )
        # One unique filter match in the final scan window.
        last = db.execute(
            text(
                "select id,employee_id,revision_id from talent_profiles order by md5(employee_id) desc limit 1"
            )
        ).one()
        db.execute(
            text(
                """insert into talent_profiles(id,company_id,unit_id,employee_id,revision_id,created_by,version,
             display_name,headline,summary,specialties)
             select gen_random_uuid()::text,company_id,unit_id,employee_id,revision_id,created_by,2,display_name,headline,summary,
             specialties from talent_profiles where id=:id"""
            ),
            dict(id=last.id),
        )
    from apps.api.routers import talent

    old = talent.project

    # Simulate a late live evidence match after SQL, retaining real keyset ordering and authorization.
    def project(db, row, *args):
        item = old(db, row, *args)
        if item:
            item["verification"] = (
                "LateOnly" if row.employee_id == last.employee_id else "No"
            )
        return item

    with pytest.MonkeyPatch.context() as ctx:
        ctx.setattr(talent, "project", project)
        data = client.get(url, params=dict(limit=1, qualification="LateOnly")).json()
        assert [x["employee_id"] for x in data["items"]] == [last.employee_id]
        assert data["after"] is None


def test_requirements_mapping_training_recommendation_and_expiry(monkeypatch):
    env, url = prepared()
    u = env["unit"]
    reg = Registry(client, u)
    academy.post(
        academy.F + "/access/grants",
        dict(user_id=reg.uid["id"], unit_id=u, role="academy_trainer"),
    )
    frame = reg.approve(framework())
    target = reg.approve(competency(frame["id"]))
    extra = reg.approve(competency(frame["id"], "unavailable"))
    params = dict(id=target["id"], level="L1 Foundation", mandatory=False, weight=3)
    bad = dict(env["data"], key=key(), criteria=[params, params])
    assert client.post(env["base"], json=bad).status_code == 409
    assert (
        client.post(
            env["base"], json=dict(bad, criteria=[dict(params, level="Nonexistent")])
        ).status_code
        == 409
    )
    assert (
        client.post(
            env["base"], json=dict(bad, criteria=[], excluded=bad["programs"])
        ).status_code
        == 409
    )
    reg.approve(
        dict(
            kind="Mapping",
            origin="Academy",
            origin_id=env["framework"]["id"],
            step=0,
            legacy="neutral-accuracy",
            target_id=target["id"],
            level="L1 Foundation",
            justification="Reviewed neutral source",
        )
    )
    resp = client.post(
        env["base"],
        json=dict(
            env["data"], key=key(), criteria=[params, dict(params, id=extra["id"])]
        ),
    )
    path = env["base"] + "/" + resp.json()["id"]
    assert act(path, "Submit", 0).status_code == 200
    assert act(path, "Approve", 1, env["reviewer"]).status_code == 200
    before = bank.counts()
    assert act(path, "Match", 2).status_code == 200
    item = client.get(path + "/results").json()["items"][0]
    assert not item["eligible"] and "ChangedMapping" in item["failures"]
    # Changing a link cannot silently replace the published evidence.
    from apps.api.routers.recruitment import suggest
    from core.governance.service import Catalog

    with academy.SessionLocal() as db:
        catalog = Catalog(db, u)
        assert (
            suggest(
                db,
                u,
                dict(kind="Competency", id=target["id"], level="L1 Foundation"),
                catalog,
            )["program"]
            == env["program"]["id"]
        )
        assert suggest(
            db,
            u,
            dict(kind="Competency", id=extra["id"], level="L1 Foundation"),
            catalog,
        ) == {"action": "AdditionalAssessment"}
    assert before == bank.counts()
    import apps.api.routers.recruitment as api

    monkeypatch.setattr(api, "utcnow", lambda: utcnow() + timedelta(days=2))
    assert act(path, "Match", 3).status_code == 409
    with pytest.raises(RuntimeError, match="Refusing downgrade"):
        command.downgrade(Config("alembic.ini"), "0015_digital_talent_bank")
