"""Add explicit managed-company context without adopting historical records."""

from alembic import op
import sqlalchemy as sa

revision = "0009_company_scope"
down_revision = "0008_runtime_hardening"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "virtual_companies",
        sa.Column("managed", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_table(
        "company_memberships",
        sa.Column(
            "company_id",
            sa.String(36),
            sa.ForeignKey("virtual_companies.id"),
            primary_key=True,
        ),
        sa.Column(
            "user_id", sa.String(36), sa.ForeignKey("users.id"), primary_key=True
        ),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.CheckConstraint(
            "role IN ('manager','operator')", name="ck_company_member_role"
        ),
    )
    op.create_unique_constraint(
        "uq_agent_version_identity", "agent_versions", ["id", "agent_id"]
    )
    op.create_table(
        "company_assignments",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "company_id",
            sa.String(36),
            sa.ForeignKey("virtual_companies.id"),
            nullable=False,
        ),
        sa.Column(
            "agent_id", sa.String(36), sa.ForeignKey("agents.id"), nullable=False
        ),
        sa.Column("version_id", sa.String(36), nullable=False),
        sa.Column("role", sa.String(150), nullable=False),
        sa.Column("instructions", sa.Text(), nullable=False),
        sa.Column("allowed_tools", sa.JSON(), nullable=False),
        sa.Column("permission_classes", sa.JSON(), nullable=False),
        sa.Column("max_tokens_per_task", sa.Integer(), nullable=False),
        sa.Column("max_tool_calls", sa.Integer(), nullable=False),
        sa.Column("max_duration_seconds", sa.Integer(), nullable=False),
        sa.Column("manager_assignment_id", sa.String(36)),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("id", "company_id", name="uq_company_assignment_scope"),
        sa.UniqueConstraint(
            "id", "company_id", "agent_id", name="uq_company_assignment_identity"
        ),
        sa.ForeignKeyConstraint(
            ["version_id", "agent_id"],
            ["agent_versions.id", "agent_versions.agent_id"],
            name="fk_company_assignment_version",
        ),
        sa.ForeignKeyConstraint(
            ["manager_assignment_id", "company_id"],
            ["company_assignments.id", "company_assignments.company_id"],
            name="fk_company_assignment_manager",
        ),
        sa.CheckConstraint(
            "max_tokens_per_task > 0 AND max_tool_calls >= 0 AND max_duration_seconds > 0",
            name="ck_company_assignment_budget",
        ),
        sa.CheckConstraint(
            "ended_at IS NULL OR ended_at >= started_at",
            name="ck_company_assignment_dates",
        ),
        sa.CheckConstraint(
            "manager_assignment_id IS NULL OR manager_assignment_id <> id",
            name="ck_company_assignment_manager",
        ),
    )
    op.create_index(
        "uq_company_active_agent",
        "company_assignments",
        ["company_id", "agent_id"],
        unique=True,
        postgresql_where=sa.text("ended_at IS NULL"),
    )
    op.create_table(
        "company_memories",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "company_id",
            sa.String(36),
            sa.ForeignKey("virtual_companies.id"),
            nullable=False,
            index=True,
        ),
        sa.Column("assignment_id", sa.String(36)),
        sa.Column("title", sa.String(250), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column(
            "created_by_user_id",
            sa.String(36),
            sa.ForeignKey("users.id"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["assignment_id", "company_id"],
            ["company_assignments.id", "company_assignments.company_id"],
            name="fk_company_memory_assignment",
        ),
    )
    op.add_column(
        "tasks",
        sa.Column("company_id", sa.String(36), sa.ForeignKey("virtual_companies.id")),
    )
    op.add_column("tasks", sa.Column("assignment_id", sa.String(36)))
    op.create_check_constraint(
        "ck_task_company_context",
        "tasks",
        "(company_id IS NULL AND assignment_id IS NULL) OR (company_id IS NOT NULL AND assignment_id IS NOT NULL AND workspace_id IS NULL)",
    )
    op.create_foreign_key(
        "fk_task_company_assignment",
        "tasks",
        "company_assignments",
        ["assignment_id", "company_id", "agent_id"],
        ["id", "company_id", "agent_id"],
    )
    op.create_index("ix_tasks_company_id", "tasks", ["company_id"])
    op.add_column(
        "audit_events",
        sa.Column("company_id", sa.String(36), sa.ForeignKey("virtual_companies.id")),
    )
    op.create_index("ix_audit_events_company_id", "audit_events", ["company_id"])
    op.execute(
        """CREATE FUNCTION company_assignment_boundary() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF NOT EXISTS(SELECT 1 FROM virtual_companies WHERE id=NEW.company_id AND managed) THEN
        RAISE EXCEPTION 'Company is not managed' USING ERRCODE='23514';
      END IF;
      IF TG_OP='UPDATE' THEN
        IF (to_jsonb(NEW) - 'ended_at') IS DISTINCT FROM (to_jsonb(OLD) - 'ended_at') OR
           (OLD.ended_at IS NOT NULL AND NEW.ended_at IS DISTINCT FROM OLD.ended_at) THEN
          RAISE EXCEPTION 'Assignment version and identity are immutable' USING ERRCODE='23514';
        END IF;
      END IF;
      RETURN NEW;
    END $$"""
    )
    op.execute(
        "CREATE TRIGGER trg_company_assignment_boundary BEFORE INSERT OR UPDATE ON company_assignments FOR EACH ROW EXECUTE FUNCTION company_assignment_boundary()"
    )
    # Cross-scope relationships are invalid even if code bypasses the service.
    op.execute(
        """CREATE FUNCTION company_task_boundary() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE parent_scope varchar(36);
    BEGIN
      IF TG_OP = 'UPDATE' THEN
        IF NEW.company_id IS DISTINCT FROM OLD.company_id OR NEW.assignment_id IS DISTINCT FROM OLD.assignment_id THEN
          RAISE EXCEPTION 'Task company context is immutable' USING ERRCODE='23514';
        END IF;
      END IF;
      IF NEW.company_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM virtual_companies WHERE id=NEW.company_id AND managed) THEN
        RAISE EXCEPTION 'Company is not managed' USING ERRCODE='23514';
      END IF;
      IF NEW.parent_task_id IS NOT NULL THEN
        SELECT company_id INTO parent_scope FROM tasks WHERE id=NEW.parent_task_id;
        IF NOT FOUND OR NEW.company_id IS DISTINCT FROM parent_scope THEN
          RAISE EXCEPTION 'Cross-company task parent' USING ERRCODE='23514';
        END IF;
      END IF;
      RETURN NEW;
    END $$"""
    )
    op.execute(
        "CREATE TRIGGER trg_company_task_boundary BEFORE INSERT OR UPDATE OF company_id, assignment_id, parent_task_id ON tasks FOR EACH ROW EXECUTE FUNCTION company_task_boundary()"
    )
    op.execute(
        """CREATE FUNCTION company_dependency_boundary() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF NOT EXISTS(SELECT 1 FROM tasks a JOIN tasks b ON a.company_id IS NOT DISTINCT FROM b.company_id WHERE a.id=NEW.task_id AND b.id=NEW.depends_on_task_id) THEN
        RAISE EXCEPTION 'Cross-company dependency' USING ERRCODE='23514';
      END IF;
      RETURN NEW;
    END $$"""
    )
    op.execute(
        "CREATE TRIGGER trg_company_dependency_boundary BEFORE INSERT OR UPDATE ON task_dependencies FOR EACH ROW EXECUTE FUNCTION company_dependency_boundary()"
    )


def downgrade():
    # Never discard the attribution or associated rows of an actual managed company.
    if (
        op.get_bind()
        .execute(
            sa.text("SELECT EXISTS(SELECT 1 FROM virtual_companies WHERE managed)")
        )
        .scalar()
    ):
        raise RuntimeError(
            "Refusing downgrade with managed company data; use a verified pre-upgrade backup"
        )
    op.execute("DROP TRIGGER trg_company_dependency_boundary ON task_dependencies")
    op.execute("DROP FUNCTION company_dependency_boundary()")
    op.execute("DROP TRIGGER trg_company_task_boundary ON tasks")
    op.execute("DROP FUNCTION company_task_boundary()")
    op.drop_index("ix_audit_events_company_id", table_name="audit_events")
    op.drop_column("audit_events", "company_id")
    op.drop_index("ix_tasks_company_id", table_name="tasks")
    op.drop_constraint("fk_task_company_assignment", "tasks", type_="foreignkey")
    op.drop_constraint("ck_task_company_context", "tasks", type_="check")
    op.drop_column("tasks", "assignment_id")
    op.drop_column("tasks", "company_id")
    op.drop_table("company_memories")
    op.drop_index("uq_company_active_agent", table_name="company_assignments")
    op.execute("DROP TRIGGER trg_company_assignment_boundary ON company_assignments")
    op.execute("DROP FUNCTION company_assignment_boundary()")
    op.drop_table("company_assignments")
    op.drop_constraint("uq_agent_version_identity", "agent_versions", type_="unique")
    op.drop_table("company_memberships")
    op.drop_column("virtual_companies", "managed")
