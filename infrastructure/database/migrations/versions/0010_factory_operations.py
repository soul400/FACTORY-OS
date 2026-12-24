"""Internal factory scope, reviewed references and atomic resource ledger."""

from alembic import op
import sqlalchemy as sa

revision = "0010_factory_operations"
down_revision = "0009_company_scope"
branch_labels = None
depends_on = None

FACTORY_TABLE_NAMES = (
    "factory_prices",
    "factory_model_policies",
    "factory_units",
    "factory_budgets",
    "factory_grants",
    "factory_placements",
    "factory_periods",
    "factory_references",
    "factory_task_authorities",
    "factory_reservations",
    "factory_skill_grants",
    "factory_skill_uses",
    "factory_ledger",
)
FACTORY_TABLE_SQL = (
    "\nCREATE TABLE factory_prices (\n\tid VARCHAR(36) NOT NULL, \n\tprovider VARCHAR(50) NOT NULL, \n\tmodel VARCHAR(150) NOT NULL, \n\tcurrency VARCHAR(3) NOT NULL, \n\tper_tokens BIGINT NOT NULL, \n\tinput_price NUMERIC(24, 10) NOT NULL, \n\toutput_price NUMERIC(24, 10) NOT NULL, \n\tsource VARCHAR(500) NOT NULL, \n\tvalid_from TIMESTAMP WITH TIME ZONE NOT NULL, \n\tPRIMARY KEY (id), \n\tCONSTRAINT ck_factory_price_amount CHECK (per_tokens>0 AND input_price>=0 AND output_price>=0)\n)\n\n",
    "\nCREATE TABLE factory_model_policies (\n\tcompany_id VARCHAR(36) NOT NULL, \n\tprovider VARCHAR(50) NOT NULL, \n\tmodel VARCHAR(150) NOT NULL, \n\tactive BOOLEAN NOT NULL, \n\tconfiguration_id VARCHAR(36), \n\tPRIMARY KEY (company_id), \n\tFOREIGN KEY(company_id) REFERENCES virtual_companies (id), \n\tFOREIGN KEY(configuration_id) REFERENCES model_configurations (id)\n)\n\n",
    "\nCREATE TABLE factory_units (\n\tid VARCHAR(36) NOT NULL, \n\tcompany_id VARCHAR(36) NOT NULL, \n\tparent_id VARCHAR(36), \n\tkind VARCHAR(20) NOT NULL, \n\tcode VARCHAR(80) NOT NULL, \n\tname_ar VARCHAR(150) NOT NULL, \n\tname_en VARCHAR(150) NOT NULL, \n\tpurpose TEXT NOT NULL, \n\tarchived BOOLEAN NOT NULL, \n\tPRIMARY KEY (id), \n\tCONSTRAINT uq_factory_unit_scope UNIQUE (id, company_id), \n\tCONSTRAINT uq_factory_unit_code UNIQUE (company_id, code), \n\tFOREIGN KEY(parent_id, company_id) REFERENCES factory_units (id, company_id), \n\tCONSTRAINT ck_factory_unit_kind CHECK (kind IN ('factory','department','team','position','assignment')), \n\tCONSTRAINT ck_factory_unit_parent CHECK (parent_id IS NULL OR parent_id <> id), \n\tFOREIGN KEY(company_id) REFERENCES virtual_companies (id)\n)\n\n",
    "\nCREATE TABLE factory_budgets (\n\tunit_id VARCHAR(36) NOT NULL, \n\tcompany_id VARCHAR(36) NOT NULL, \n\ttoken_limit BIGINT NOT NULL, \n\ttool_limit BIGINT, \n\tconcurrency_limit INTEGER NOT NULL, \n\tPRIMARY KEY (unit_id), \n\tFOREIGN KEY(unit_id, company_id) REFERENCES factory_units (id, company_id), \n\tCONSTRAINT ck_factory_budget_limits CHECK (token_limit>0 AND concurrency_limit>0 AND (tool_limit IS NULL OR tool_limit>=0)), \n\tFOREIGN KEY(company_id) REFERENCES virtual_companies (id)\n)\n\n",
    "\nCREATE TABLE factory_grants (\n\tid VARCHAR(36) NOT NULL, \n\tcompany_id VARCHAR(36) NOT NULL, \n\tunit_id VARCHAR(36) NOT NULL, \n\tuser_id VARCHAR(36) NOT NULL, \n\tcapability VARCHAR(50) NOT NULL, \n\tgranted_by VARCHAR(36) NOT NULL, \n\tcreated_at TIMESTAMP WITH TIME ZONE NOT NULL, \n\trevoked_at TIMESTAMP WITH TIME ZONE, \n\tPRIMARY KEY (id), \n\tFOREIGN KEY(unit_id, company_id) REFERENCES factory_units (id, company_id), \n\tFOREIGN KEY(company_id) REFERENCES virtual_companies (id), \n\tFOREIGN KEY(user_id) REFERENCES users (id), \n\tFOREIGN KEY(granted_by) REFERENCES users (id)\n)\n\n",
    "\nCREATE TABLE factory_placements (\n\tassignment_id VARCHAR(36) NOT NULL, \n\tcompany_id VARCHAR(36) NOT NULL, \n\tunit_id VARCHAR(36) NOT NULL, \n\tposition_id VARCHAR(36), \n\tactor_id VARCHAR(36) NOT NULL, \n\treason TEXT NOT NULL, \n\tcreated_at TIMESTAMP WITH TIME ZONE NOT NULL, \n\tPRIMARY KEY (assignment_id), \n\tFOREIGN KEY(assignment_id, company_id) REFERENCES company_assignments (id, company_id), \n\tFOREIGN KEY(unit_id, company_id) REFERENCES factory_units (id, company_id), \n\tFOREIGN KEY(position_id, company_id) REFERENCES factory_units (id, company_id), \n\tFOREIGN KEY(company_id) REFERENCES virtual_companies (id), \n\tFOREIGN KEY(actor_id) REFERENCES users (id)\n)\n\n",
    "\nCREATE TABLE factory_periods (\n\tid VARCHAR(80) NOT NULL, \n\tunit_id VARCHAR(36) NOT NULL, \n\tperiod VARCHAR(7) NOT NULL, \n\tconsumed BIGINT NOT NULL, \n\treserved BIGINT NOT NULL, \n\ttools BIGINT NOT NULL, \n\tactive INTEGER NOT NULL, \n\tPRIMARY KEY (id), \n\tUNIQUE (unit_id, period), \n\tCONSTRAINT ck_factory_period_nonnegative CHECK (consumed>=0 AND reserved>=0 AND tools>=0 AND active>=0), \n\tFOREIGN KEY(unit_id) REFERENCES factory_budgets (unit_id)\n)\n\n",
    "\nCREATE TABLE factory_references (\n\tid VARCHAR(36) NOT NULL, \n\tcompany_id VARCHAR(36) NOT NULL, \n\tunit_id VARCHAR(36) NOT NULL, \n\tassignment_id VARCHAR(36), \n\tmemory_id VARCHAR(36), \n\tskill_version_id VARCHAR(36), \n\tprevious_id VARCHAR(36), \n\tkind VARCHAR(20) NOT NULL, \n\tdigest VARCHAR(64) NOT NULL, \n\tsource VARCHAR(500) NOT NULL, \n\tstate VARCHAR(20) NOT NULL, \n\tcreated_by VARCHAR(36) NOT NULL, \n\treviewed_by VARCHAR(36), \n\tcreated_at TIMESTAMP WITH TIME ZONE NOT NULL, \n\treviewed_at TIMESTAMP WITH TIME ZONE, \n\tPRIMARY KEY (id), \n\tFOREIGN KEY(unit_id, company_id) REFERENCES factory_units (id, company_id), \n\tFOREIGN KEY(assignment_id, company_id) REFERENCES company_assignments (id, company_id), \n\tCONSTRAINT ck_factory_reference_state CHECK (state IN ('Pending','Approved','Rejected','Revoked')), \n\tCONSTRAINT ck_factory_reference_kind CHECK (kind IN ('knowledge','skill')), \n\tUNIQUE (memory_id), \n\tUNIQUE (skill_version_id), \n\tFOREIGN KEY(company_id) REFERENCES virtual_companies (id), \n\tFOREIGN KEY(memory_id) REFERENCES company_memories (id), \n\tFOREIGN KEY(skill_version_id) REFERENCES skill_versions (id), \n\tFOREIGN KEY(previous_id) REFERENCES factory_references (id), \n\tFOREIGN KEY(created_by) REFERENCES users (id), \n\tFOREIGN KEY(reviewed_by) REFERENCES users (id)\n)\n\n",
    "\nCREATE TABLE factory_task_authorities (\n\ttask_id VARCHAR(36) NOT NULL, \n\tuser_id VARCHAR(36) NOT NULL, \n\tPRIMARY KEY (task_id), \n\tFOREIGN KEY(task_id) REFERENCES tasks (id), \n\tFOREIGN KEY(user_id) REFERENCES users (id)\n)\n\n",
    "\nCREATE TABLE factory_reservations (\n\tid VARCHAR(36) NOT NULL, \n\ttask_id VARCHAR(36) NOT NULL, \n\texecution_id VARCHAR(36) NOT NULL, \n\tgeneration INTEGER NOT NULL, \n\tkind VARCHAR(15) NOT NULL, \n\tperiod_ids JSON NOT NULL, \n\tproposed BIGINT NOT NULL, \n\tactual BIGINT, \n\tstate VARCHAR(15) NOT NULL, \n\tusage_source VARCHAR(20), \n\tprice_id VARCHAR(36), \n\testimated_cost NUMERIC(24, 10), \n\tcreated_at TIMESTAMP WITH TIME ZONE NOT NULL, \n\tPRIMARY KEY (id), \n\tUNIQUE (task_id, execution_id, generation, kind), \n\tCONSTRAINT ck_factory_reservation_state CHECK (state IN ('RESERVED','SETTLED','UNCERTAIN','RELEASED')), \n\tCONSTRAINT ck_factory_reservation_amount CHECK (generation>0 AND proposed>=0 AND (actual IS NULL OR actual>=0) AND kind IN ('tool','model')), \n\tFOREIGN KEY(task_id) REFERENCES tasks (id), \n\tFOREIGN KEY(execution_id) REFERENCES agent_executions (id), \n\tFOREIGN KEY(price_id) REFERENCES factory_prices (id)\n)\n\n",
    "\nCREATE TABLE factory_skill_grants (\n\tid VARCHAR(36) NOT NULL, \n\tcompany_id VARCHAR(36) NOT NULL, \n\treference_id VARCHAR(36) NOT NULL, \n\tassignment_id VARCHAR(36) NOT NULL, \n\tactive BOOLEAN NOT NULL, \n\tPRIMARY KEY (id), \n\tFOREIGN KEY(assignment_id, company_id) REFERENCES company_assignments (id, company_id), \n\tUNIQUE (reference_id, assignment_id), \n\tFOREIGN KEY(company_id) REFERENCES virtual_companies (id), \n\tFOREIGN KEY(reference_id) REFERENCES factory_references (id)\n)\n\n",
    "\nCREATE TABLE factory_skill_uses (\n\tid VARCHAR(36) NOT NULL, \n\treference_id VARCHAR(36) NOT NULL, \n\texecution_id VARCHAR(36) NOT NULL, \n\tassignment_id VARCHAR(36) NOT NULL, \n\tPRIMARY KEY (id), \n\tUNIQUE (execution_id, reference_id), \n\tFOREIGN KEY(reference_id) REFERENCES factory_references (id), \n\tFOREIGN KEY(execution_id) REFERENCES agent_executions (id), \n\tFOREIGN KEY(assignment_id) REFERENCES company_assignments (id)\n)\n\n",
    "\nCREATE TABLE factory_ledger (\n\tid VARCHAR(36) NOT NULL, \n\treservation_id VARCHAR(36) NOT NULL, \n\tevent VARCHAR(15) NOT NULL, \n\ttokens BIGINT NOT NULL, \n\tcreated_at TIMESTAMP WITH TIME ZONE NOT NULL, \n\tPRIMARY KEY (id), \n\tUNIQUE (reservation_id, event), \n\tFOREIGN KEY(reservation_id) REFERENCES factory_reservations (id)\n)\n\n",
)


def upgrade():
    op.add_column(
        "virtual_companies",
        sa.Column(
            "scope_kind", sa.String(30), nullable=False, server_default="CLIENT_COMPANY"
        ),
    )
    op.create_check_constraint(
        "ck_company_scope_kind",
        "virtual_companies",
        "scope_kind IN ('CLIENT_COMPANY','INTERNAL_FACTORY') AND (scope_kind <> 'INTERNAL_FACTORY' OR managed)",
    )
    op.create_index(
        "uq_internal_factory",
        "virtual_companies",
        ["scope_kind"],
        unique=True,
        postgresql_where=sa.text("scope_kind='INTERNAL_FACTORY'"),
    )
    for statement in FACTORY_TABLE_SQL:
        op.execute(statement)
    op.execute(
        """CREATE FUNCTION factory_scope_immutable() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
      IF NEW.scope_kind IS DISTINCT FROM OLD.scope_kind THEN RAISE EXCEPTION 'Scope type is immutable' USING ERRCODE='23514'; END IF;
      IF OLD.scope_kind='INTERNAL_FACTORY' AND NEW.organization_id IS DISTINCT FROM OLD.organization_id THEN RAISE EXCEPTION 'Factory organization is immutable' USING ERRCODE='23514'; END IF;
      RETURN NEW; END $$"""
    )
    op.execute(
        "CREATE TRIGGER trg_factory_scope BEFORE UPDATE ON virtual_companies FOR EACH ROW EXECUTE FUNCTION factory_scope_immutable()"
    )
    op.execute(
        """CREATE FUNCTION factory_unit_guard() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE org varchar; parent_kind varchar; origin_org varchar;
    BEGIN
      PERFORM pg_advisory_xact_lock(1020241001);
      SELECT organization_id INTO org FROM virtual_companies WHERE id=NEW.company_id AND scope_kind='INTERNAL_FACTORY';
      IF NOT FOUND THEN RAISE EXCEPTION 'Internal scope required' USING ERRCODE='23514'; END IF;
      IF TG_OP='UPDATE' AND (NEW.id,NEW.company_id,NEW.kind,NEW.code,NEW.parent_id) IS DISTINCT FROM (OLD.id,OLD.company_id,OLD.kind,OLD.code,OLD.parent_id) THEN RAISE EXCEPTION 'Unit identity is immutable' USING ERRCODE='23514'; END IF;
      IF NEW.kind<>'assignment' AND EXISTS(SELECT 1 FROM factory_placements WHERE assignment_id=NEW.id) THEN RAISE EXCEPTION 'Unit identity collides with assignment' USING ERRCODE='23514'; END IF;
      IF NEW.kind='factory' THEN
        IF NEW.id<>NEW.company_id OR NEW.parent_id IS NOT NULL THEN RAISE EXCEPTION 'Invalid factory root' USING ERRCODE='23514'; END IF;
      ELSE
        SELECT kind INTO parent_kind FROM factory_units WHERE id=NEW.parent_id AND company_id=NEW.company_id AND NOT archived;
        IF NOT FOUND OR NEW.parent_id=NEW.id THEN RAISE EXCEPTION 'Invalid parent' USING ERRCODE='23514'; END IF;
        IF NEW.kind='department' THEN SELECT organization_id INTO origin_org FROM departments WHERE id=NEW.id; IF parent_kind<>'factory' THEN RAISE EXCEPTION 'Department parent'; END IF;
        ELSIF NEW.kind='team' THEN SELECT organization_id INTO origin_org FROM teams WHERE id=NEW.id AND department_id=NEW.parent_id; IF parent_kind<>'department' THEN RAISE EXCEPTION 'Team parent'; END IF;
        ELSIF NEW.kind='assignment' THEN SELECT v.organization_id INTO origin_org FROM company_assignments a JOIN virtual_companies v ON v.id=a.company_id JOIN factory_placements p ON p.assignment_id=a.id AND p.company_id=a.company_id AND p.unit_id=NEW.parent_id WHERE a.id=NEW.id AND a.company_id=NEW.company_id; IF parent_kind NOT IN ('department','team') THEN RAISE EXCEPTION 'Assignment parent'; END IF;
        ELSE SELECT organization_id INTO origin_org FROM positions WHERE id=NEW.id AND (team_id=NEW.parent_id OR (team_id IS NULL AND department_id=NEW.parent_id)); IF parent_kind NOT IN ('department','team') THEN RAISE EXCEPTION 'Position parent'; END IF;
        END IF;
        IF origin_org IS DISTINCT FROM org THEN RAISE EXCEPTION 'Organizational scope mismatch' USING ERRCODE='23514'; END IF;
        IF EXISTS(WITH RECURSIVE p AS (SELECT id,parent_id FROM factory_units WHERE id=NEW.parent_id UNION ALL SELECT u.id,u.parent_id FROM factory_units u JOIN p ON u.id=p.parent_id) SELECT 1 FROM p WHERE id=NEW.id) THEN RAISE EXCEPTION 'Hierarchy cycle' USING ERRCODE='23514'; END IF;
      END IF; RETURN NEW; END $$"""
    )
    op.execute(
        "CREATE TRIGGER trg_factory_unit BEFORE INSERT OR UPDATE ON factory_units FOR EACH ROW EXECUTE FUNCTION factory_unit_guard()"
    )
    op.execute(
        """CREATE FUNCTION factory_record_guard() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
      IF TG_TABLE_NAME IN ('factory_ledger','factory_placements','factory_prices') AND TG_OP IN ('UPDATE','DELETE') THEN RAISE EXCEPTION 'Historical record is append only' USING ERRCODE='23514'; END IF;
      IF TG_TABLE_NAME='factory_references' AND TG_OP='UPDATE' AND (to_jsonb(NEW)-'state'-'reviewed_by'-'reviewed_at') IS DISTINCT FROM (to_jsonb(OLD)-'state'-'reviewed_by'-'reviewed_at') THEN RAISE EXCEPTION 'Reference revision is immutable' USING ERRCODE='23514'; END IF;
      IF TG_OP='DELETE' THEN RETURN OLD; END IF; RETURN NEW; END $$"""
    )
    for table in (
        "factory_ledger",
        "factory_placements",
        "factory_prices",
        "factory_references",
    ):
        op.execute(
            f"CREATE TRIGGER trg_history_{table} BEFORE UPDATE OR DELETE ON {table} FOR EACH ROW EXECUTE FUNCTION factory_record_guard()"
        )
    op.execute(
        """CREATE FUNCTION factory_placement_guard() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
      PERFORM pg_advisory_xact_lock(1020241001);
      IF EXISTS(SELECT 1 FROM factory_units WHERE id=NEW.assignment_id AND (kind<>'assignment' OR company_id<>NEW.company_id OR parent_id IS DISTINCT FROM NEW.unit_id)) THEN RAISE EXCEPTION 'Assignment unit identity mismatch' USING ERRCODE='23514'; END IF;
      IF NOT EXISTS(SELECT 1 FROM factory_units WHERE id=NEW.unit_id AND company_id=NEW.company_id AND kind IN ('department','team') AND NOT archived) THEN RAISE EXCEPTION 'Invalid placement' USING ERRCODE='23514'; END IF;
      IF NEW.position_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM factory_units WHERE id=NEW.position_id AND company_id=NEW.company_id AND kind='position' AND parent_id=NEW.unit_id AND NOT archived) THEN RAISE EXCEPTION 'Invalid position' USING ERRCODE='23514'; END IF;
      RETURN NEW; END $$"""
    )
    op.execute(
        "CREATE TRIGGER trg_factory_placement BEFORE INSERT ON factory_placements FOR EACH ROW EXECUTE FUNCTION factory_placement_guard()"
    )
    op.execute(
        """CREATE FUNCTION factory_skill_scope_guard() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
      IF NOT EXISTS(WITH RECURSIVE path AS (SELECT u.id,u.parent_id FROM factory_units u JOIN factory_placements p ON p.unit_id=u.id WHERE p.assignment_id=NEW.assignment_id UNION ALL SELECT u.id,u.parent_id FROM factory_units u JOIN path p ON u.id=p.parent_id) SELECT 1 FROM factory_references r JOIN factory_placements p ON p.assignment_id=NEW.assignment_id WHERE r.id=NEW.reference_id AND r.company_id=NEW.company_id AND p.company_id=NEW.company_id AND r.kind='skill' AND (r.assignment_id IS NULL OR r.assignment_id=NEW.assignment_id) AND (r.unit_id IN (SELECT id FROM path) OR r.unit_id=NEW.assignment_id)) THEN RAISE EXCEPTION 'Skill grant scope mismatch' USING ERRCODE='23514'; END IF; RETURN NEW; END $$"""
    )
    op.execute(
        "CREATE TRIGGER trg_factory_skill_scope BEFORE INSERT OR UPDATE ON factory_skill_grants FOR EACH ROW EXECUTE FUNCTION factory_skill_scope_guard()"
    )
    op.execute(
        """CREATE FUNCTION factory_reference_scope_guard() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
      IF NEW.kind='knowledge' THEN
        IF NEW.skill_version_id IS NOT NULL OR NOT EXISTS(SELECT 1 FROM company_memories m WHERE m.id=NEW.memory_id AND m.company_id=NEW.company_id AND m.assignment_id IS NOT DISTINCT FROM NEW.assignment_id) THEN RAISE EXCEPTION 'Knowledge scope mismatch' USING ERRCODE='23514'; END IF;
      ELSE IF NEW.memory_id IS NOT NULL OR NEW.skill_version_id IS NULL THEN RAISE EXCEPTION 'Skill version required' USING ERRCODE='23514'; END IF; END IF;
      IF NEW.previous_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM factory_references r WHERE r.id=NEW.previous_id AND r.company_id=NEW.company_id AND r.unit_id=NEW.unit_id AND r.kind=NEW.kind) THEN RAISE EXCEPTION 'Prior revision scope mismatch' USING ERRCODE='23514'; END IF;
      IF NEW.assignment_id IS NOT NULL AND NOT EXISTS(WITH RECURSIVE path AS (SELECT u.id,u.parent_id FROM factory_units u JOIN factory_placements p ON p.unit_id=u.id WHERE p.assignment_id=NEW.assignment_id AND p.company_id=NEW.company_id UNION ALL SELECT u.id,u.parent_id FROM factory_units u JOIN path p ON u.id=p.parent_id) SELECT 1 FROM path WHERE id=NEW.unit_id OR NEW.unit_id=NEW.assignment_id) THEN RAISE EXCEPTION 'Reference assignment mismatch' USING ERRCODE='23514'; END IF;
      RETURN NEW; END $$"""
    )
    op.execute(
        "CREATE TRIGGER trg_factory_reference_scope BEFORE INSERT ON factory_references FOR EACH ROW EXECUTE FUNCTION factory_reference_scope_guard()"
    )
    op.execute(
        """CREATE FUNCTION factory_backing_guard() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
      IF EXISTS(SELECT 1 FROM factory_units WHERE id=OLD.id) AND (to_jsonb(NEW)-'name'-'title'-'description') IS DISTINCT FROM (to_jsonb(OLD)-'name'-'title'-'description') THEN RAISE EXCEPTION 'Managed organizational identity is immutable' USING ERRCODE='23514'; END IF; RETURN NEW; END $$"""
    )
    for table in ("departments", "teams", "positions"):
        op.execute(
            f"CREATE TRIGGER trg_factory_backing BEFORE UPDATE ON {table} FOR EACH ROW EXECUTE FUNCTION factory_backing_guard()"
        )
    op.execute(
        """CREATE FUNCTION factory_use_scope_guard() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
      IF NOT EXISTS(WITH RECURSIVE path AS (
        SELECT u.id,u.parent_id FROM factory_units u JOIN factory_placements p ON p.unit_id=u.id WHERE p.assignment_id=NEW.assignment_id
        UNION ALL SELECT u.id,u.parent_id FROM factory_units u JOIN path p ON u.id=p.parent_id)
        SELECT 1 FROM agent_executions e JOIN tasks t ON t.id=e.task_id
        JOIN factory_references r ON r.id=NEW.reference_id
        WHERE e.id=NEW.execution_id AND t.assignment_id=NEW.assignment_id AND t.company_id=r.company_id
        AND (r.assignment_id IS NULL OR r.assignment_id=NEW.assignment_id)
        AND (r.unit_id IN (SELECT id FROM path) OR r.unit_id=NEW.assignment_id))
      THEN RAISE EXCEPTION 'Reference use scope mismatch' USING ERRCODE='23514'; END IF;
      RETURN NEW; END $$"""
    )
    op.execute(
        "CREATE TRIGGER trg_factory_use_scope BEFORE INSERT OR UPDATE ON factory_skill_uses FOR EACH ROW EXECUTE FUNCTION factory_use_scope_guard()"
    )
    op.execute(
        """CREATE FUNCTION factory_reservation_guard() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
      IF TG_OP='UPDATE' THEN
        IF (to_jsonb(NEW)-'actual'-'state'-'usage_source'-'estimated_cost') IS DISTINCT FROM (to_jsonb(OLD)-'actual'-'state'-'usage_source'-'estimated_cost')
        THEN RAISE EXCEPTION 'Reservation context is immutable' USING ERRCODE='23514'; END IF;
        RETURN NEW;
      END IF;
      IF NOT EXISTS(SELECT 1 FROM agent_executions e JOIN tasks t ON t.id=e.task_id
        JOIN factory_placements p ON p.assignment_id=t.assignment_id AND p.company_id=t.company_id
        WHERE e.id=NEW.execution_id AND t.id=NEW.task_id AND t.lease_generation=NEW.generation)
      THEN RAISE EXCEPTION 'Reservation execution mismatch' USING ERRCODE='23514'; END IF;
      IF json_typeof(NEW.period_ids)<>'array' OR json_array_length(NEW.period_ids)=0
      THEN RAISE EXCEPTION 'Reservation periods required' USING ERRCODE='23514'; END IF;
      IF EXISTS(WITH RECURSIVE path AS (
        SELECT u.id,u.parent_id FROM factory_units u JOIN factory_placements p ON p.unit_id=u.id JOIN tasks t ON t.assignment_id=p.assignment_id WHERE t.id=NEW.task_id
        UNION ALL SELECT u.id,u.parent_id FROM factory_units u JOIN path p ON u.id=p.parent_id)
        SELECT 1 FROM json_array_elements_text(NEW.period_ids) x
        LEFT JOIN factory_periods p ON p.id=x.value
        WHERE p.id IS NULL OR (p.unit_id NOT IN (SELECT id FROM path) AND p.unit_id<>(SELECT assignment_id FROM tasks WHERE id=NEW.task_id)))
      THEN RAISE EXCEPTION 'Reservation period scope mismatch' USING ERRCODE='23514'; END IF;
      RETURN NEW; END $$"""
    )
    op.execute(
        "CREATE TRIGGER trg_factory_reservation BEFORE INSERT OR UPDATE ON factory_reservations FOR EACH ROW EXECUTE FUNCTION factory_reservation_guard()"
    )


def downgrade():
    if op.get_bind().execute(
        sa.text(
            "SELECT EXISTS(SELECT 1 FROM virtual_companies WHERE scope_kind='INTERNAL_FACTORY')"
        )
    ).scalar() or any(
        op.get_bind()
        .execute(sa.text("SELECT EXISTS(SELECT 1 FROM " + t + ")"))
        .scalar()
        for t in FACTORY_TABLE_NAMES
    ):
        raise RuntimeError("Refusing downgrade with internal factory history")
    for table in ("departments", "teams", "positions"):
        op.execute(f"DROP TRIGGER trg_factory_backing ON {table}")
    op.execute("DROP TRIGGER trg_factory_use_scope ON factory_skill_uses")
    op.execute("DROP FUNCTION factory_use_scope_guard()")
    op.execute("DROP TRIGGER trg_factory_reservation ON factory_reservations")
    op.execute("DROP FUNCTION factory_reservation_guard()")
    op.execute("DROP TRIGGER trg_factory_reference_scope ON factory_references")
    op.execute("DROP FUNCTION factory_reference_scope_guard()")
    op.execute("DROP FUNCTION factory_backing_guard()")
    for table, name in [
        ("factory_skill_grants", "trg_factory_skill_scope"),
        ("factory_placements", "trg_factory_placement"),
        ("factory_units", "trg_factory_unit"),
        ("virtual_companies", "trg_factory_scope"),
    ]:
        op.execute(f"DROP TRIGGER {name} ON {table}")
    for table in (
        "factory_ledger",
        "factory_placements",
        "factory_prices",
        "factory_references",
    ):
        op.execute(f"DROP TRIGGER trg_history_{table} ON {table}")
    for name in (
        "factory_skill_scope_guard",
        "factory_placement_guard",
        "factory_record_guard",
        "factory_unit_guard",
        "factory_scope_immutable",
    ):
        op.execute(f"DROP FUNCTION {name}()")
    for table in reversed(FACTORY_TABLE_NAMES):
        op.execute("DROP TABLE " + table)
    op.drop_index("uq_internal_factory", table_name="virtual_companies")
    op.drop_constraint("ck_company_scope_kind", "virtual_companies", type_="check")
    op.drop_column("virtual_companies", "scope_kind")
