"""Run migration round-trip on disposable PostgreSQL without adopting legacy rows."""

from alembic import command
from alembic.config import Config
from sqlalchemy import text
import pytest
from infrastructure.database.models import (
    Agent,
    AgentVersion,
    Task,
    Organization,
    VirtualCompany,
    Memory,
    CompanyMemory,
    User,
)
from infrastructure.database.session import SessionLocal, engine
from fastapi.testclient import TestClient
from apps.api.main import app

client = TestClient(app)


def test_0009_upgrade_preserves_managed_assignment_task_and_memory():
    def post(path, body):
        response = client.post(path, json=body)
        assert response.status_code in (200, 201), response.text
        return response.json()

    company = post("/api/v2/companies", {"name": "Neutral migration fixture"})["id"]
    agent = post("/agents", {"name": "Neutral migration analyst", "role": "Analyst"})[
        "id"
    ]
    assignment = post(
        f"/api/v2/companies/{company}/assignments",
        {"agent_id": agent, "role": "Analyst"},
    )["id"]
    post(
        f"/api/v2/companies/{company}/tasks",
        {
            "assignment_id": assignment,
            "title": "Preserved B1 task",
            "objective": "Neutral fixture",
        },
    )
    with SessionLocal() as db:
        db.add(
            CompanyMemory(
                company_id=company,
                assignment_id=assignment,
                title="Preserved B1 memory",
                content="NEUTRAL_B1_FIXTURE",
                created_by_user_id=db.query(User).filter_by(role="owner").one().id,
            )
        )
        db.commit()
    cfg = Config("alembic.ini")
    command.downgrade(cfg, "0009_company_scope")

    def snapshot():
        with engine.connect() as db:
            return {
                table: db.execute(
                    text(
                        f"SELECT to_jsonb(t) - 'scope_kind' - 'manufactured' - 'foundry_revision_id' - 'technical_validation' - 'academy_activity_id' - 'placement_agreement_id' FROM {table} t ORDER BY id"
                    )
                )
                .scalars()
                .all()
                for table in (
                    "virtual_companies",
                    "organizations",
                    "agents",
                    "agent_versions",
                    "company_assignments",
                    "tasks",
                    "company_memories",
                )
            }

    previous = snapshot()
    assert (
        previous["company_assignments"]
        and previous["tasks"]
        and previous["company_memories"]
    )
    command.upgrade(cfg, "head")
    assert snapshot() == previous
    with engine.connect() as db:
        assert (
            db.execute(
                text("SELECT scope_kind FROM virtual_companies WHERE id=:id"),
                {"id": company},
            ).scalar_one()
            == "CLIENT_COMPANY"
        )
        assert db.execute(text("SELECT count(*) FROM factory_units")).scalar_one() == 0


def test_0008_upgrade_preserves_legacy_rows_and_refuses_destructive_downgrade():
    # Autouse fixture has already validated and emptied this test database only.
    with SessionLocal() as db:
        agent = Agent(name="Legacy employee", role="Analyst")
        org = Organization(name="Legacy Org")
        db.add_all([agent, org])
        db.flush()
        company = VirtualCompany(name="Legacy company", organization_id=org.id)
        version = AgentVersion(
            agent_id=agent.id, version=1, spec_snapshot={"name": agent.name}
        )
        t = Task(
            agent_id=agent.id,
            title="Legacy job",
            objective="Must survive",
            status="Completed",
            input_payload={"company_id": "untrusted-historical-label"},
        )
        memory = Memory(
            scope="Agent", owner_id=agent.id, title="Old memory", content="Preserve"
        )
        db.add_all([company, version, t, memory])
        db.commit()
    cfg = Config("alembic.ini")
    command.downgrade(cfg, "0008_runtime_hardening")
    tables = (
        "agents",
        "agent_versions",
        "organizations",
        "virtual_companies",
        "tasks",
        "memories",
    )

    def snapshot():
        with engine.connect() as c:
            return {
                table: c.execute(
                    text(
                        f"SELECT to_jsonb(t) - 'company_id' - 'assignment_id' - 'managed' - 'scope_kind' - 'manufactured' - 'foundry_revision_id' - 'technical_validation' - 'academy_activity_id' FROM {table} t ORDER BY id"
                    )
                )
                .scalars()
                .all()
                for table in tables
            }

    old = snapshot()
    command.upgrade(cfg, "head")
    assert snapshot() == old
    with engine.connect() as c:
        assert (
            c.execute(
                text(
                    "SELECT count(*) FROM tasks WHERE company_id IS NOT NULL OR assignment_id IS NOT NULL"
                )
            ).scalar_one()
            == 0
        )
        assert (
            c.execute(
                text("SELECT count(*) FROM virtual_companies WHERE managed")
            ).scalar_one()
            == 0
        )
        assert (
            c.execute(text("SELECT count(*) FROM company_assignments")).scalar_one()
            == 0
        )
    with SessionLocal() as db:
        db.get(VirtualCompany, company.id).managed = True
        db.commit()
    with pytest.raises(RuntimeError, match="Refusing downgrade"):
        command.downgrade(cfg, "0008_runtime_hardening")
    with engine.connect() as c:
        assert (
            c.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
            == "0022_b6_5_1_manufactured_runtime"
        )
