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
)
from infrastructure.database.session import SessionLocal, engine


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
                        f"SELECT to_jsonb(t) - 'company_id' - 'assignment_id' - 'managed' FROM {table} t ORDER BY id"
                    )
                )
                .scalars()
                .all()
                for table in tables
            }

    old = snapshot()
    command.upgrade(cfg, "0009_company_scope")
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
            == "0009_company_scope"
        )
