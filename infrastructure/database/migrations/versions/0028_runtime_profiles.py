"""Append-only runtime decisions and metering."""

from alembic import op
import sqlalchemy as sa

revision = "0028_runtime_profiles"
down_revision = "0027_owner_workforce"


def upgrade():
    op.execute("""
    CREATE TABLE runtime_profiles (
      id uuid primary key, unit_id varchar not null references factory_units(id),
      job_code varchar not null, actor varchar not null references users(id),
      spec jsonb not null, digest varchar(64) not null, reason text not null,
      created_at timestamptz not null default clock_timestamp(),
      check (jsonb_typeof(spec)='object' AND spec->>'provider'='ollama')
    );
    CREATE TABLE runtime_revocations (
      profile uuid primary key references runtime_profiles(id),
      actor varchar not null references users(id), reason text not null,
      created_at timestamptz not null default clock_timestamp()
    );
    CREATE TABLE runtime_usage (
      execution varchar primary key references agent_executions(id),
      profile uuid not null references runtime_profiles(id),
      task varchar not null references tasks(id),
      company varchar not null references virtual_companies(id),
      employee varchar not null references manufactured_employees(id),
      revision varchar not null references employee_revisions(id),
      reserved integer not null check(reserved>0), amount bigint not null check(amount>=0),
      created_at timestamptz not null default clock_timestamp()
    );
    CREATE INDEX runtime_company_usage ON runtime_usage(company,employee,task);
    CREATE TABLE runtime_receipts (
      execution varchar primary key references runtime_usage(execution),
      model varchar not null, input_tokens integer not null check(input_tokens>=0),
      output_tokens integer not null check(output_tokens>=0), duration_ms integer not null,
      amount bigint not null check(amount>=0), estimated boolean not null
    );
    CREATE FUNCTION runtime_owner_guard() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF NEW.actor IS DISTINCT FROM current_setting('factory.owner',true)
         OR NOT EXISTS (SELECT FROM users WHERE id=NEW.actor AND role='owner' AND is_active)
      THEN RAISE EXCEPTION 'Owner decision required' USING ERRCODE='23514'; END IF;
      RETURN NEW;
    END $$;
    CREATE TRIGGER runtime_approval BEFORE INSERT ON runtime_profiles FOR EACH ROW EXECUTE FUNCTION runtime_owner_guard();
    CREATE TRIGGER runtime_revocation BEFORE INSERT ON runtime_revocations FOR EACH ROW EXECUTE FUNCTION runtime_owner_guard();
    CREATE FUNCTION runtime_pin_guard() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE pin jsonb:=NEW.configuration::jsonb->'runtime';
    BEGIN
      IF pin IS NOT NULL AND NOT EXISTS (
        SELECT FROM runtime_profiles p JOIN blueprint_revisions b ON b.id=NEW.blueprint_revision_id
        JOIN job_revisions j ON j.id=b.job_revision_id JOIN professional_jobs x ON x.id=j.job_id
        WHERE p.unit_id=NEW.unit_id AND p.job_code=x.code AND p.id::text=pin->>'id'
        AND p.spec=pin->'spec' AND p.digest=pin->>'digest'
        AND p.spec->>'model'=NEW.configuration->'agent'->>'model_name'
        AND p.spec->>'provider'=NEW.configuration->'agent'->>'provider_name'
        AND NOT EXISTS(SELECT FROM runtime_revocations WHERE profile=p.id))
      THEN RAISE EXCEPTION 'Invalid employee runtime pin' USING ERRCODE='23514'; END IF;
      RETURN NEW;
    END $$;
    CREATE TRIGGER runtime_pin BEFORE INSERT ON employee_revisions FOR EACH ROW EXECUTE FUNCTION runtime_pin_guard();
    CREATE FUNCTION runtime_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN RAISE EXCEPTION 'Immutable runtime history' USING ERRCODE='23514'; END $$;
    """)
    for name in TABLES:
        op.execute(
            f"CREATE TRIGGER immutable_runtime BEFORE UPDATE OR DELETE ON {name} FOR EACH ROW EXECUTE FUNCTION runtime_immutable()"
        )


TABLES = (
    "runtime_receipts",
    "runtime_usage",
    "runtime_revocations",
    "runtime_profiles",
)


def downgrade():
    for name in TABLES:
        if op.get_bind().scalar(sa.text(f"SELECT EXISTS(SELECT FROM {name})")):
            raise RuntimeError("Refusing downgrade with runtime history")
        op.drop_table(name)
    op.execute("DROP TRIGGER runtime_pin ON employee_revisions")
    op.execute("DROP FUNCTION runtime_pin_guard()")
    op.execute("DROP FUNCTION runtime_owner_guard()")
    op.execute("DROP FUNCTION runtime_immutable()")
