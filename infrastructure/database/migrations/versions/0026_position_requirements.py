"""Immutable destination requirements and separate mobility placement authority."""
from alembic import op

revision = "0026_position_requirements"
down_revision = "0025_b6_6_extension_gov"


def upgrade():
    op.execute("""
    CREATE TABLE mobility_bindings (
        id varchar(36) PRIMARY KEY,
        company_id varchar(64) NOT NULL REFERENCES virtual_companies,
        department_id varchar(36) NOT NULL REFERENCES departments,
        position_id varchar(36) NOT NULL REFERENCES positions,
        blueprint_id varchar(36) NOT NULL REFERENCES blueprint_revisions,
        spec jsonb NOT NULL,
        authorized_by varchar(36) NOT NULL REFERENCES users,
        created_at timestamptz NOT NULL DEFAULT clock_timestamp()
    );
    CREATE FUNCTION protect_mobility_binding() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN RAISE EXCEPTION 'Immutable mobility binding'; END $$;
    CREATE TRIGGER immutable_binding BEFORE UPDATE OR DELETE ON mobility_bindings
        FOR EACH ROW EXECUTE FUNCTION protect_mobility_binding();
    ALTER TABLE employee_mobility_requests ADD binding_id varchar(36) REFERENCES mobility_bindings;
    ALTER TABLE placement_requests ALTER COLUMN recruitment_request_id DROP NOT NULL,
        ADD mobility_request_id varchar(64) UNIQUE REFERENCES employee_mobility_requests,
        ADD CONSTRAINT placement_authority CHECK (num_nonnulls(recruitment_request_id,mobility_request_id)=1);
    """)


def downgrade():
    op.execute("""
    LOCK TABLE mobility_bindings IN ACCESS EXCLUSIVE MODE;
    DO $$ BEGIN IF EXISTS (SELECT FROM mobility_bindings) THEN
        RAISE EXCEPTION 'Cannot discard audited position bindings';
    END IF; END $$;
    ALTER TABLE placement_requests ALTER COLUMN recruitment_request_id SET NOT NULL,
        DROP CONSTRAINT placement_authority, DROP COLUMN mobility_request_id;
    ALTER TABLE employee_mobility_requests DROP COLUMN binding_id;
    DROP TABLE mobility_bindings;
    DROP FUNCTION protect_mobility_binding();
    """)
