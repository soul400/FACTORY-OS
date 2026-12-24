"""Versioned professional design and ticketed technical validation only."""

from alembic import op
import sqlalchemy as sa

revision = "0011_workforce_foundry"
down_revision = "0010_factory_operations"
branch_labels = None
depends_on = None

TABLES = (
    "foundry_decisions",
    "job_blueprints",
    "job_families",
    "manufactured_employees",
    "professional_jobs",
    "job_revisions",
    "blueprint_revisions",
    "blueprint_references",
    "employee_revisions",
    "technical_validations",
)
DDL = (
    "\nCREATE TABLE foundry_decisions (\n\tentity_kind VARCHAR(40) NOT NULL, \n\tentity_id VARCHAR(36) NOT NULL, \n\taction VARCHAR(80) NOT NULL, \n\treason TEXT NOT NULL, \n\tdigest VARCHAR(64), \n\tid VARCHAR(36) NOT NULL, \n\tcompany_id VARCHAR(36) NOT NULL, \n\tunit_id VARCHAR(36) NOT NULL, \n\tcreated_by VARCHAR(36) NOT NULL, \n\tcreated_at TIMESTAMP WITH TIME ZONE NOT NULL, \n\tPRIMARY KEY (id), \n\tFOREIGN KEY(unit_id, company_id) REFERENCES factory_units (id, company_id), \n\tUNIQUE (id, company_id), \n\tFOREIGN KEY(company_id) REFERENCES virtual_companies (id), \n\tFOREIGN KEY(created_by) REFERENCES users (id)\n)\n\n",
    "\nCREATE TABLE job_blueprints (\n\tcode VARCHAR(80) NOT NULL, \n\tarchived BOOLEAN NOT NULL, \n\tid VARCHAR(36) NOT NULL, \n\tcompany_id VARCHAR(36) NOT NULL, \n\tunit_id VARCHAR(36) NOT NULL, \n\tcreated_by VARCHAR(36) NOT NULL, \n\tcreated_at TIMESTAMP WITH TIME ZONE NOT NULL, \n\tPRIMARY KEY (id), \n\tUNIQUE (company_id, unit_id, code), \n\tFOREIGN KEY(unit_id, company_id) REFERENCES factory_units (id, company_id), \n\tUNIQUE (id, company_id), \n\tFOREIGN KEY(company_id) REFERENCES virtual_companies (id), \n\tFOREIGN KEY(created_by) REFERENCES users (id)\n)\n\n",
    "\nCREATE TABLE job_families (\n\tcode VARCHAR(80) NOT NULL, \n\tname_ar VARCHAR(180) NOT NULL, \n\tname_en VARCHAR(180) NOT NULL, \n\tarchived BOOLEAN NOT NULL, \n\tid VARCHAR(36) NOT NULL, \n\tcompany_id VARCHAR(36) NOT NULL, \n\tunit_id VARCHAR(36) NOT NULL, \n\tcreated_by VARCHAR(36) NOT NULL, \n\tcreated_at TIMESTAMP WITH TIME ZONE NOT NULL, \n\tPRIMARY KEY (id), \n\tUNIQUE (company_id, unit_id, code), \n\tFOREIGN KEY(unit_id, company_id) REFERENCES factory_units (id, company_id), \n\tUNIQUE (id, company_id), \n\tFOREIGN KEY(company_id) REFERENCES virtual_companies (id), \n\tFOREIGN KEY(created_by) REFERENCES users (id)\n)\n\n",
    "\nCREATE TABLE manufactured_employees (\n\tagent_id VARCHAR(36) NOT NULL, \n\tposition_id VARCHAR(36), \n\tsuspended BOOLEAN NOT NULL, \n\tarchived BOOLEAN NOT NULL, \n\tid VARCHAR(36) NOT NULL, \n\tcompany_id VARCHAR(36) NOT NULL, \n\tunit_id VARCHAR(36) NOT NULL, \n\tcreated_by VARCHAR(36) NOT NULL, \n\tcreated_at TIMESTAMP WITH TIME ZONE NOT NULL, \n\tPRIMARY KEY (id), \n\tUNIQUE (id, agent_id, company_id), \n\tFOREIGN KEY(position_id, company_id) REFERENCES factory_units (id, company_id), \n\tFOREIGN KEY(unit_id, company_id) REFERENCES factory_units (id, company_id), \n\tUNIQUE (id, company_id), \n\tUNIQUE (agent_id), \n\tFOREIGN KEY(agent_id) REFERENCES agents (id), \n\tFOREIGN KEY(company_id) REFERENCES virtual_companies (id), \n\tFOREIGN KEY(created_by) REFERENCES users (id)\n)\n\n",
    "\nCREATE TABLE professional_jobs (\n\tfamily_id VARCHAR(36) NOT NULL, \n\tcode VARCHAR(80) NOT NULL, \n\tarchived BOOLEAN NOT NULL, \n\tid VARCHAR(36) NOT NULL, \n\tcompany_id VARCHAR(36) NOT NULL, \n\tunit_id VARCHAR(36) NOT NULL, \n\tcreated_by VARCHAR(36) NOT NULL, \n\tcreated_at TIMESTAMP WITH TIME ZONE NOT NULL, \n\tPRIMARY KEY (id), \n\tFOREIGN KEY(family_id, company_id) REFERENCES job_families (id, company_id), \n\tUNIQUE (company_id, unit_id, code), \n\tFOREIGN KEY(unit_id, company_id) REFERENCES factory_units (id, company_id), \n\tUNIQUE (id, company_id), \n\tFOREIGN KEY(company_id) REFERENCES virtual_companies (id), \n\tFOREIGN KEY(created_by) REFERENCES users (id)\n)\n\n",
    "\nCREATE TABLE job_revisions (\n\tjob_id VARCHAR(36) NOT NULL, \n\tversion INTEGER NOT NULL, \n\tsnapshot JSON NOT NULL, \n\tdigest VARCHAR(64) NOT NULL, \n\tid VARCHAR(36) NOT NULL, \n\tcompany_id VARCHAR(36) NOT NULL, \n\tunit_id VARCHAR(36) NOT NULL, \n\tcreated_by VARCHAR(36) NOT NULL, \n\tcreated_at TIMESTAMP WITH TIME ZONE NOT NULL, \n\tPRIMARY KEY (id), \n\tFOREIGN KEY(job_id, company_id) REFERENCES professional_jobs (id, company_id), \n\tUNIQUE (job_id, version), \n\tCHECK (version>0), \n\tFOREIGN KEY(unit_id, company_id) REFERENCES factory_units (id, company_id), \n\tUNIQUE (id, company_id), \n\tFOREIGN KEY(company_id) REFERENCES virtual_companies (id), \n\tFOREIGN KEY(created_by) REFERENCES users (id)\n)\n\n",
    "\nCREATE TABLE blueprint_revisions (\n\tblueprint_id VARCHAR(36) NOT NULL, \n\tjob_revision_id VARCHAR(36) NOT NULL, \n\tversion INTEGER NOT NULL, \n\tsnapshot JSON NOT NULL, \n\tdigest VARCHAR(64) NOT NULL, \n\tstate VARCHAR(32) NOT NULL, \n\treviewed_by VARCHAR(36), \n\treviewed_at TIMESTAMP WITH TIME ZONE, \n\tid VARCHAR(36) NOT NULL, \n\tcompany_id VARCHAR(36) NOT NULL, \n\tunit_id VARCHAR(36) NOT NULL, \n\tcreated_by VARCHAR(36) NOT NULL, \n\tcreated_at TIMESTAMP WITH TIME ZONE NOT NULL, \n\tPRIMARY KEY (id), \n\tFOREIGN KEY(blueprint_id, company_id) REFERENCES job_blueprints (id, company_id), \n\tFOREIGN KEY(job_revision_id, company_id) REFERENCES job_revisions (id, company_id), \n\tUNIQUE (blueprint_id, version), \n\tCHECK (state IN ('Draft','PendingReview','Approved','Rejected','Revoked')), \n\tCHECK (version>0), \n\tFOREIGN KEY(unit_id, company_id) REFERENCES factory_units (id, company_id), \n\tUNIQUE (id, company_id), \n\tFOREIGN KEY(reviewed_by) REFERENCES users (id), \n\tFOREIGN KEY(company_id) REFERENCES virtual_companies (id), \n\tFOREIGN KEY(created_by) REFERENCES users (id)\n)\n\n",
    "\nCREATE TABLE blueprint_references (\n\tblueprint_revision_id VARCHAR(36) NOT NULL, \n\treference_id VARCHAR(36) NOT NULL, \n\tcompany_id VARCHAR(36) NOT NULL, \n\tdigest VARCHAR(64) NOT NULL, \n\tPRIMARY KEY (blueprint_revision_id, reference_id), \n\tFOREIGN KEY(blueprint_revision_id, company_id) REFERENCES blueprint_revisions (id, company_id), \n\tFOREIGN KEY(reference_id) REFERENCES factory_references (id), \n\tFOREIGN KEY(company_id) REFERENCES virtual_companies (id)\n)\n\n",
    "\nCREATE TABLE employee_revisions (\n\temployee_id VARCHAR(36) NOT NULL, \n\tagent_id VARCHAR(36) NOT NULL, \n\tagent_version_id VARCHAR(36) NOT NULL, \n\tblueprint_revision_id VARCHAR(36) NOT NULL, \n\tprevious_id VARCHAR(36), \n\trestored_from_id VARCHAR(36), \n\tconfiguration JSON NOT NULL, \n\tdigest VARCHAR(64) NOT NULL, \n\tstate VARCHAR(32) NOT NULL, \n\tid VARCHAR(36) NOT NULL, \n\tcompany_id VARCHAR(36) NOT NULL, \n\tunit_id VARCHAR(36) NOT NULL, \n\tcreated_by VARCHAR(36) NOT NULL, \n\tcreated_at TIMESTAMP WITH TIME ZONE NOT NULL, \n\tPRIMARY KEY (id), \n\tFOREIGN KEY(employee_id, agent_id, company_id) REFERENCES manufactured_employees (id, agent_id, company_id), \n\tFOREIGN KEY(agent_version_id, agent_id) REFERENCES agent_versions (id, agent_id), \n\tFOREIGN KEY(blueprint_revision_id, company_id) REFERENCES blueprint_revisions (id, company_id), \n\tUNIQUE (agent_version_id), \n\tUNIQUE (id, agent_id, company_id), \n\tCHECK (state IN ('Draft','Configured','PendingTechnicalReview','TechnicallyValidated','ValidationFailed','Suspended','Archived')), \n\tFOREIGN KEY(unit_id, company_id) REFERENCES factory_units (id, company_id), \n\tUNIQUE (id, company_id), \n\tFOREIGN KEY(agent_id) REFERENCES agents (id), \n\tFOREIGN KEY(previous_id) REFERENCES employee_revisions (id), \n\tFOREIGN KEY(restored_from_id) REFERENCES employee_revisions (id), \n\tFOREIGN KEY(company_id) REFERENCES virtual_companies (id), \n\tFOREIGN KEY(created_by) REFERENCES users (id)\n)\n\n",
    "\nCREATE TABLE technical_validations (\n\temployee_revision_id VARCHAR(36) NOT NULL, \n\tagent_id VARCHAR(36) NOT NULL, \n\ttask_id VARCHAR(36) NOT NULL, \n\tassignment_id VARCHAR(36) NOT NULL, \n\tstate VARCHAR(20) NOT NULL, \n\tresult JSON NOT NULL, \n\tfinalized_at TIMESTAMP WITH TIME ZONE, \n\tid VARCHAR(36) NOT NULL, \n\tcompany_id VARCHAR(36) NOT NULL, \n\tunit_id VARCHAR(36) NOT NULL, \n\tcreated_by VARCHAR(36) NOT NULL, \n\tcreated_at TIMESTAMP WITH TIME ZONE NOT NULL, \n\tPRIMARY KEY (id), \n\tFOREIGN KEY(employee_revision_id, agent_id, company_id) REFERENCES employee_revisions (id, agent_id, company_id), \n\tFOREIGN KEY(assignment_id, company_id) REFERENCES company_assignments (id, company_id), \n\tUNIQUE (task_id), \n\tCHECK (state IN ('Pending','Passed','Failed','Cancelled')), \n\tFOREIGN KEY(unit_id, company_id) REFERENCES factory_units (id, company_id), \n\tUNIQUE (id, company_id), \n\tFOREIGN KEY(agent_id) REFERENCES agents (id), \n\tFOREIGN KEY(task_id) REFERENCES tasks (id), \n\tFOREIGN KEY(company_id) REFERENCES virtual_companies (id), \n\tFOREIGN KEY(created_by) REFERENCES users (id)\n)\n\n",
    "CREATE UNIQUE INDEX uq_foundry_open_validation ON technical_validations (agent_id) WHERE finalized_at IS NULL",
)


def upgrade():
    op.add_column(
        "agents",
        sa.Column(
            "manufactured", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
    )
    op.create_check_constraint(
        "ck_manufactured_inactive",
        "agents",
        "NOT manufactured OR (lifecycle_status='Draft' AND status='Draft')",
    )
    op.add_column("tasks", sa.Column("foundry_revision_id", sa.String(36)))
    op.add_column(
        "company_assignments",
        sa.Column(
            "technical_validation",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    for statement in DDL:
        op.execute(statement)
    op.create_foreign_key(
        "fk_task_foundry_revision",
        "tasks",
        "employee_revisions",
        ["foundry_revision_id", "agent_id", "company_id"],
        ["id", "agent_id", "company_id"],
    )
    op.execute(
        """CREATE FUNCTION foundry_agent_guard() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
      IF NEW.manufactured IS DISTINCT FROM OLD.manufactured THEN RAISE EXCEPTION 'Agent origin is immutable' USING ERRCODE='23514'; END IF;
      RETURN NEW; END $$"""
    )
    op.execute(
        "CREATE TRIGGER trg_foundry_agent BEFORE UPDATE ON agents FOR EACH ROW EXECUTE FUNCTION foundry_agent_guard()"
    )
    op.execute(
        """CREATE FUNCTION foundry_version_guard() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
      IF EXISTS(SELECT 1 FROM agents WHERE id=OLD.agent_id AND manufactured) THEN RAISE EXCEPTION 'Manufactured agent version is immutable' USING ERRCODE='23514'; END IF;
      IF TG_OP='DELETE' THEN RETURN OLD; END IF; RETURN NEW; END $$"""
    )
    op.execute(
        "CREATE TRIGGER trg_foundry_agent_version BEFORE UPDATE OR DELETE ON agent_versions FOR EACH ROW EXECUTE FUNCTION foundry_version_guard()"
    )
    op.execute(
        """CREATE FUNCTION foundry_scope_guard() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE parent_scope varchar; parent_unit varchar; target_agent varchar; policy jsonb; candidate jsonb;
    BEGIN
      PERFORM pg_advisory_xact_lock(1020241101);
      IF TG_OP='DELETE' THEN RAISE EXCEPTION 'Foundry history cannot be deleted' USING ERRCODE='23514'; END IF;
      IF NOT EXISTS(SELECT 1 FROM factory_units u JOIN virtual_companies c ON c.id=u.company_id WHERE u.id=NEW.unit_id AND u.company_id=NEW.company_id AND c.scope_kind='INTERNAL_FACTORY' AND u.kind IN ('factory','department','team')) THEN RAISE EXCEPTION 'Foundry scope mismatch' USING ERRCODE='23514'; END IF;
      IF TG_OP='UPDATE' THEN
        IF TG_TABLE_NAME IN ('job_revisions','foundry_decisions') THEN RAISE EXCEPTION 'Foundry revision/history is immutable' USING ERRCODE='23514'; END IF;
        IF TG_TABLE_NAME='job_families' THEN
          IF (to_jsonb(NEW)-'name_ar'-'name_en'-'archived') IS DISTINCT FROM (to_jsonb(OLD)-'name_ar'-'name_en'-'archived') THEN RAISE EXCEPTION 'Family identity immutable' USING ERRCODE='23514'; END IF;
        ELSIF TG_TABLE_NAME IN ('professional_jobs','job_blueprints') THEN
          IF (to_jsonb(NEW)-'archived') IS DISTINCT FROM (to_jsonb(OLD)-'archived') THEN RAISE EXCEPTION 'Catalog identity immutable' USING ERRCODE='23514'; END IF;
        ELSIF TG_TABLE_NAME='manufactured_employees' THEN
          IF (to_jsonb(NEW)-'suspended'-'archived') IS DISTINCT FROM (to_jsonb(OLD)-'suspended'-'archived') OR (OLD.archived AND NOT NEW.archived) THEN RAISE EXCEPTION 'Employee identity immutable' USING ERRCODE='23514'; END IF;
        ELSIF TG_TABLE_NAME='blueprint_revisions' THEN
          IF (to_jsonb(NEW)-'state'-'reviewed_by'-'reviewed_at') IS DISTINCT FROM (to_jsonb(OLD)-'state'-'reviewed_by'-'reviewed_at') THEN RAISE EXCEPTION 'Blueprint content immutable' USING ERRCODE='23514'; END IF;
          IF NOT ((OLD.state='Draft' AND NEW.state='PendingReview') OR (OLD.state='PendingReview' AND NEW.state IN ('Approved','Rejected')) OR (OLD.state='Approved' AND NEW.state='Revoked') OR to_jsonb(NEW)=to_jsonb(OLD)) THEN RAISE EXCEPTION 'Blueprint transition denied' USING ERRCODE='23514'; END IF;
          IF NEW.state IN ('Approved','Rejected','Revoked') AND (NEW.reviewed_by IS NULL OR NEW.reviewed_at IS NULL OR (NEW.reviewed_by=NEW.created_by AND NOT EXISTS(SELECT 1 FROM users WHERE id=NEW.reviewed_by AND role='owner'))) THEN RAISE EXCEPTION 'Independent blueprint review required' USING ERRCODE='23514'; END IF;
        ELSIF TG_TABLE_NAME='employee_revisions' THEN
          IF (to_jsonb(NEW)-'state') IS DISTINCT FROM (to_jsonb(OLD)-'state') THEN RAISE EXCEPTION 'Employee content immutable' USING ERRCODE='23514'; END IF;
          IF NOT ((OLD.state='Draft' AND NEW.state='Configured') OR (OLD.state='Configured' AND NEW.state='PendingTechnicalReview') OR (OLD.state='PendingTechnicalReview' AND NEW.state IN ('TechnicallyValidated','ValidationFailed')) OR (OLD.state IN ('TechnicallyValidated','ValidationFailed') AND NEW.state='PendingTechnicalReview') OR (OLD.state<>'Archived' AND NEW.state IN ('Suspended','Archived')) OR (OLD.state='Suspended' AND NEW.state='Configured') OR NEW.state=OLD.state) THEN RAISE EXCEPTION 'Employee transition denied' USING ERRCODE='23514'; END IF;
          IF NEW.state='TechnicallyValidated' AND NOT EXISTS(SELECT 1 FROM technical_validations v JOIN tasks t ON t.id=v.task_id WHERE v.employee_revision_id=NEW.id AND v.state='Passed' AND v.finalized_at IS NOT NULL AND t.status='Completed') THEN RAISE EXCEPTION 'A completed technical result is required' USING ERRCODE='23514'; END IF;
        ELSIF TG_TABLE_NAME='technical_validations' THEN
          IF (to_jsonb(NEW)-'state'-'result'-'finalized_at') IS DISTINCT FROM (to_jsonb(OLD)-'state'-'result'-'finalized_at') OR (OLD.finalized_at IS NOT NULL AND to_jsonb(NEW)<>to_jsonb(OLD)) THEN RAISE EXCEPTION 'Validation history immutable' USING ERRCODE='23514'; END IF;
          IF NEW.finalized_at IS NOT NULL AND NOT EXISTS(SELECT 1 FROM tasks WHERE id=NEW.task_id AND status IN ('Completed','Failed','Cancelled')) THEN RAISE EXCEPTION 'Validation task is not terminal' USING ERRCODE='23514'; END IF;
          IF NEW.state='Passed' AND (NEW.finalized_at IS NULL OR NOT EXISTS(SELECT 1 FROM tasks t JOIN agent_executions e ON e.task_id=t.id JOIN model_usage m ON m.execution_id=e.id WHERE t.id=NEW.task_id AND t.status='Completed' AND m.prompt_tokens+m.completion_tokens>0) OR NEW.result->>'professional_qualification' IS DISTINCT FROM 'NotQualified' OR NEW.result->>'b4_required' IS DISTINCT FROM 'true' OR NOT (COALESCE(NEW.result::jsonb->'checks','{}'::jsonb) ?& ARRAY['length','required_terms','configuration']) OR EXISTS(SELECT 1 FROM jsonb_each(NEW.result::jsonb->'checks') WHERE value<>'true'::jsonb)) THEN RAISE EXCEPTION 'Technical result evidence required' USING ERRCODE='23514'; END IF;
        END IF;
        RETURN NEW;
      END IF;
      IF TG_TABLE_NAME='professional_jobs' THEN
        IF NOT EXISTS(SELECT 1 FROM job_families WHERE id=NEW.family_id AND company_id=NEW.company_id AND unit_id=NEW.unit_id AND NOT archived) THEN RAISE EXCEPTION 'Family scope mismatch' USING ERRCODE='23514'; END IF;
      ELSIF TG_TABLE_NAME='job_revisions' THEN
        IF NOT EXISTS(SELECT 1 FROM professional_jobs WHERE id=NEW.job_id AND company_id=NEW.company_id AND unit_id=NEW.unit_id) THEN RAISE EXCEPTION 'Job scope mismatch' USING ERRCODE='23514'; END IF;
      ELSIF TG_TABLE_NAME='blueprint_revisions' THEN
        IF NOT EXISTS(SELECT 1 FROM job_blueprints WHERE id=NEW.blueprint_id AND company_id=NEW.company_id AND unit_id=NEW.unit_id) THEN RAISE EXCEPTION 'Blueprint scope mismatch' USING ERRCODE='23514'; END IF;
        SELECT company_id,unit_id INTO parent_scope,parent_unit FROM job_revisions WHERE id=NEW.job_revision_id;
        IF parent_scope IS DISTINCT FROM NEW.company_id OR NOT EXISTS(WITH RECURSIVE path AS (SELECT id,parent_id FROM factory_units WHERE id=NEW.unit_id UNION ALL SELECT u.id,u.parent_id FROM factory_units u JOIN path p ON u.id=p.parent_id) SELECT 1 FROM path WHERE id=parent_unit) THEN RAISE EXCEPTION 'Blueprint job scope mismatch' USING ERRCODE='23514'; END IF;
        IF NEW.state<>'Draft' THEN RAISE EXCEPTION 'New blueprint requires review' USING ERRCODE='23514'; END IF;
      ELSIF TG_TABLE_NAME='manufactured_employees' THEN
        IF NOT EXISTS(SELECT 1 FROM agents WHERE id=NEW.agent_id AND manufactured AND lifecycle_status='Draft') OR NOT EXISTS(SELECT 1 FROM factory_units WHERE id=NEW.unit_id AND kind IN ('department','team')) THEN RAISE EXCEPTION 'Manufactured employee placement required' USING ERRCODE='23514'; END IF;
        IF NEW.position_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM factory_units WHERE id=NEW.position_id AND company_id=NEW.company_id AND kind='position' AND parent_id=NEW.unit_id AND NOT archived) THEN RAISE EXCEPTION 'Employee position mismatch' USING ERRCODE='23514'; END IF;
      ELSIF TG_TABLE_NAME='employee_revisions' THEN
        IF NEW.state<>'Draft' OR NOT EXISTS(SELECT 1 FROM manufactured_employees WHERE id=NEW.employee_id AND agent_id=NEW.agent_id AND company_id=NEW.company_id AND unit_id=NEW.unit_id) THEN RAISE EXCEPTION 'Employee revision identity mismatch' USING ERRCODE='23514'; END IF;
        SELECT company_id,unit_id,snapshot::jsonb INTO parent_scope,parent_unit,policy FROM blueprint_revisions WHERE id=NEW.blueprint_revision_id;
        candidate=NEW.configuration::jsonb;
        IF parent_scope IS DISTINCT FROM NEW.company_id OR NOT EXISTS(WITH RECURSIVE path AS (SELECT id,parent_id FROM factory_units WHERE id=NEW.unit_id UNION ALL SELECT u.id,u.parent_id FROM factory_units u JOIN path p ON u.id=p.parent_id) SELECT 1 FROM path WHERE id=parent_unit) THEN RAISE EXCEPTION 'Employee blueprint scope mismatch' USING ERRCODE='23514'; END IF;
        IF NOT EXISTS(SELECT 1 FROM agent_versions WHERE id=NEW.agent_version_id AND agent_id=NEW.agent_id AND spec_snapshot::jsonb=candidate->'agent') OR candidate->'reference_ids' IS DISTINCT FROM policy->'reference_ids' OR candidate->'model_policy' IS DISTINCT FROM policy->'model_policy' THEN RAISE EXCEPTION 'Employee pins mismatch' USING ERRCODE='23514'; END IF;
        IF EXISTS(SELECT 1 FROM jsonb_each(candidate->'limits') x WHERE x.value::text::numeric>(policy->'limits'->>x.key)::numeric) OR NOT ((policy->'allowed_tools') @> (candidate->'agent'->'allowed_tools')) OR NOT ((policy->'permission_classes') @> (candidate->'agent'->'permission_classes')) THEN RAISE EXCEPTION 'Employee exceeds blueprint ceiling' USING ERRCODE='23514'; END IF;
        IF NEW.previous_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM employee_revisions WHERE id=NEW.previous_id AND employee_id=NEW.employee_id) THEN RAISE EXCEPTION 'Previous employee version mismatch' USING ERRCODE='23514'; END IF;
        IF NEW.restored_from_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM employee_revisions WHERE id=NEW.restored_from_id AND employee_id=NEW.employee_id) THEN RAISE EXCEPTION 'Restore employee mismatch' USING ERRCODE='23514'; END IF;
      ELSIF TG_TABLE_NAME='technical_validations' THEN
        IF NEW.state<>'Pending' OR NEW.finalized_at IS NOT NULL OR NOT EXISTS(SELECT 1 FROM employee_revisions r JOIN tasks t ON t.foundry_revision_id=r.id JOIN factory_task_authorities a ON a.task_id=t.id WHERE r.id=NEW.employee_revision_id AND r.agent_id=NEW.agent_id AND r.company_id=NEW.company_id AND r.unit_id=NEW.unit_id AND t.id=NEW.task_id AND t.assignment_id=NEW.assignment_id AND a.user_id=NEW.created_by AND (r.created_by<>NEW.created_by OR EXISTS(SELECT 1 FROM users WHERE id=NEW.created_by AND role='owner'))) THEN RAISE EXCEPTION 'Validation enrollment mismatch' USING ERRCODE='23514'; END IF;
      END IF;
      IF TG_TABLE_NAME='foundry_decisions' THEN
        IF NEW.entity_kind NOT IN ('job_families','professional_jobs','job_revisions','job_blueprints','blueprint_revisions','manufactured_employees','employee_revisions','technical_validations') THEN RAISE EXCEPTION 'Unknown foundry decision target' USING ERRCODE='23514'; END IF;
        EXECUTE format('SELECT company_id,unit_id FROM %I WHERE id=$1',NEW.entity_kind) INTO parent_scope,parent_unit USING NEW.entity_id;
        IF parent_scope IS DISTINCT FROM NEW.company_id OR parent_unit IS DISTINCT FROM NEW.unit_id THEN RAISE EXCEPTION 'Foundry decision scope mismatch' USING ERRCODE='23514'; END IF;
      END IF;
      RETURN NEW;
    END $$"""
    )
    for table in TABLES:
        if table == "blueprint_references":
            continue
        op.execute(
            f"CREATE TRIGGER trg_foundry_scope BEFORE INSERT OR UPDATE OR DELETE ON {table} FOR EACH ROW EXECUTE FUNCTION foundry_scope_guard()"
        )
    op.execute(
        """CREATE FUNCTION foundry_pin_guard() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
      IF TG_OP<>'INSERT' THEN RAISE EXCEPTION 'Blueprint pins are immutable' USING ERRCODE='23514'; END IF;
      IF NOT EXISTS(WITH RECURSIVE path AS (SELECT u.id,u.parent_id FROM factory_units u JOIN blueprint_revisions b ON b.unit_id=u.id WHERE b.id=NEW.blueprint_revision_id AND b.company_id=NEW.company_id UNION ALL SELECT u.id,u.parent_id FROM factory_units u JOIN path p ON u.id=p.parent_id) SELECT 1 FROM factory_references r WHERE r.id=NEW.reference_id AND r.company_id=NEW.company_id AND r.assignment_id IS NULL AND r.unit_id IN (SELECT id FROM path) AND r.state='Approved' AND r.digest=NEW.digest) THEN RAISE EXCEPTION 'Blueprint reference scope mismatch' USING ERRCODE='23514'; END IF;
      RETURN NEW; END $$"""
    )
    op.execute(
        "CREATE TRIGGER trg_foundry_pin BEFORE INSERT OR UPDATE OR DELETE ON blueprint_references FOR EACH ROW EXECUTE FUNCTION foundry_pin_guard()"
    )
    op.execute(
        """CREATE FUNCTION foundry_assignment_guard() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
      IF EXISTS(SELECT 1 FROM agents WHERE id=NEW.agent_id AND manufactured) THEN
        IF NOT NEW.technical_validation OR NOT EXISTS(SELECT 1 FROM employee_revisions e JOIN virtual_companies c ON c.id=e.company_id WHERE e.agent_version_id=NEW.version_id AND e.agent_id=NEW.agent_id AND e.company_id=NEW.company_id AND c.scope_kind='INTERNAL_FACTORY') THEN RAISE EXCEPTION 'Manufactured employee requires internal technical assignment' USING ERRCODE='23514'; END IF;
      ELSIF NEW.technical_validation THEN RAISE EXCEPTION 'Legacy assignment cannot impersonate validation' USING ERRCODE='23514'; END IF;
      RETURN NEW; END $$"""
    )
    op.execute(
        "CREATE TRIGGER trg_foundry_assignment BEFORE INSERT OR UPDATE ON company_assignments FOR EACH ROW EXECUTE FUNCTION foundry_assignment_guard()"
    )
    op.execute(
        """CREATE FUNCTION foundry_task_guard() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
      IF TG_OP='UPDATE' AND NEW.foundry_revision_id IS DISTINCT FROM OLD.foundry_revision_id THEN RAISE EXCEPTION 'Task purpose is immutable' USING ERRCODE='23514'; END IF;
      IF EXISTS(SELECT 1 FROM agents WHERE id=NEW.agent_id AND manufactured) THEN
        IF NEW.foundry_revision_id IS NULL OR NEW.parent_task_id IS NOT NULL OR NEW.workspace_id IS NOT NULL OR NEW.requested_tool IS NOT NULL OR NEW.requested_permission IS NOT NULL OR NOT EXISTS(SELECT 1 FROM employee_revisions r JOIN company_assignments a ON a.version_id=r.agent_version_id AND a.agent_id=r.agent_id AND a.company_id=r.company_id JOIN factory_placements p ON p.assignment_id=a.id AND p.company_id=a.company_id WHERE r.id=NEW.foundry_revision_id AND r.agent_id=NEW.agent_id AND r.company_id=NEW.company_id AND a.id=NEW.assignment_id AND a.technical_validation AND p.unit_id=r.unit_id) THEN RAISE EXCEPTION 'Manufactured task requires pinned model-only validation' USING ERRCODE='23514'; END IF;
      ELSIF NEW.foundry_revision_id IS NOT NULL THEN RAISE EXCEPTION 'Legacy task cannot impersonate validation' USING ERRCODE='23514'; END IF;
      RETURN NEW; END $$"""
    )
    op.execute(
        "CREATE TRIGGER trg_foundry_task BEFORE INSERT OR UPDATE ON tasks FOR EACH ROW EXECUTE FUNCTION foundry_task_guard()"
    )
    op.execute(
        """CREATE FUNCTION foundry_enrollment_guard() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
      IF NEW.foundry_revision_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM technical_validations WHERE task_id=NEW.id AND employee_revision_id=NEW.foundry_revision_id AND assignment_id=NEW.assignment_id AND agent_id=NEW.agent_id AND company_id=NEW.company_id) THEN RAISE EXCEPTION 'Validation ticket required at commit' USING ERRCODE='23514'; END IF;
      RETURN NEW; END $$"""
    )
    op.execute(
        "CREATE CONSTRAINT TRIGGER trg_foundry_enrollment AFTER INSERT ON tasks DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION foundry_enrollment_guard()"
    )


def downgrade():
    bind = op.get_bind()
    if bind.execute(
        sa.text("SELECT EXISTS(SELECT 1 FROM agents WHERE manufactured)")
    ).scalar() or any(
        bind.execute(sa.text("SELECT EXISTS(SELECT 1 FROM " + table + ")")).scalar()
        for table in TABLES
    ):
        raise RuntimeError("Refusing downgrade with workforce foundry history")
    for trigger, table in [
        ("trg_foundry_enrollment", "tasks"),
        ("trg_foundry_task", "tasks"),
        ("trg_foundry_assignment", "company_assignments"),
        ("trg_foundry_agent_version", "agent_versions"),
        ("trg_foundry_agent", "agents"),
    ]:
        op.execute(f"DROP TRIGGER {trigger} ON {table}")
    for table in TABLES:
        op.execute(
            (
                "DROP TRIGGER trg_foundry_pin ON "
                if table == "blueprint_references"
                else "DROP TRIGGER trg_foundry_scope ON "
            )
            + table
        )
    for name in [
        "foundry_enrollment_guard",
        "foundry_task_guard",
        "foundry_assignment_guard",
        "foundry_pin_guard",
        "foundry_scope_guard",
        "foundry_version_guard",
        "foundry_agent_guard",
    ]:
        op.execute("DROP FUNCTION " + name + "()")
    op.drop_constraint("fk_task_foundry_revision", "tasks", type_="foreignkey")
    for table in reversed(TABLES):
        op.drop_table(table)
    op.drop_column("company_assignments", "technical_validation")
    op.drop_column("tasks", "foundry_revision_id")
    op.drop_constraint("ck_manufactured_inactive", "agents", type_="check")
    op.drop_column("agents", "manufactured")
