"""Scoped, expiring owner mandates and immutable workforce plans."""

from alembic import op
from sqlalchemy import text

revision = "0027_owner_workforce"
down_revision = "0026_position_requirements"

# Amend only the actor predicates. Fail migration on an unrecognized predecessor.
changes = {
    "academy_current(varchar)": [
        (
            "WHERE n.id=eid AND r.state=",
            "WHERE n.id=eid AND solo_current(p.id,'academy') AND solo_current(a.id,'academy') AND solo_current(c.id,'academy') AND solo_current(n.id,'assessment') AND r.state=",
        )
    ],
    "academy_guard()": [
        (
            "NEW.reviewed_by=NEW.created_by",
            "(NEW.reviewed_by=NEW.created_by AND NOT solo_ok(NEW.reviewed_by,NEW.unit_id,'academy'))",
        ),
        (
            "NEW.created_by=n.created_by",
            "(NEW.created_by=n.created_by AND NOT solo_ok(NEW.created_by,n.unit_id,'assessment'))",
        ),
        (
            "academy_conflict(x.enrollment_id,NEW.created_by)",
            "(academy_conflict(x.enrollment_id,NEW.created_by) AND NOT solo_ok(NEW.created_by,NEW.unit_id,'assessment'))",
        ),
    ],
    "academy_certifiable(varchar,varchar)": [
        (
            "academy_conflict(eid,actor)",
            "(academy_conflict(eid,actor) AND NOT solo_ok(actor,n.unit_id,'certification'))",
        ),
        (
            "NOT academy_conflict(eid,r.created_by)",
            "(NOT academy_conflict(eid,r.created_by) OR (r.created_by=actor AND solo_ok(actor,n.unit_id,'assessment')))",
        ),
    ],
    "governance_guard()": [
        (
            "NEW.created_by<>r.created_by",
            "(NEW.created_by<>r.created_by OR solo_ok(NEW.created_by,NEW.unit_id,'registry'))",
        )
    ],
    "talent_guard()": [
        (
            "NEW.actor<>p.created_by",
            "(NEW.actor<>p.created_by OR solo_ok(NEW.actor,p.unit_id,'talent'))",
        )
    ],
    "recruitment_guard()": [
        (
            "AND NEW.actor=r.author)",
            "AND NEW.actor=r.author AND (NEW.kind='Create' OR NOT solo_ok(NEW.actor,r.unit_id,'recruitment')))",
        )
    ],
    "foundry_assignment_guard()": [
        (
            "pauth.reviewer_id <> pr.requested_by",
            """(pauth.reviewer_id <> pr.requested_by OR EXISTS(
                    SELECT FROM initial_factory_placements i JOIN owner_mandates m ON m.id=i.mandate
                    WHERE i.id=pr.initial_factory_id AND pr.requested_by=i.actor AND pauth.reviewer_id=i.actor
                      AND pr.candidate_employee_id=i.employee AND pr.candidate_revision_id=i.revision
                      AND pr.company_id=m.company_id AND i.mandate::text=current_setting('factory.mandate',true)
                      AND solo_ok(i.actor,m.unit_id,'placement')))""",
        )
    ],
    "placement_agreement_guard()": [
        (
            "a.approved_by <> a.requested_by",
            "((a.approved_by <> a.requested_by AND NOT EXISTS(SELECT FROM placement_requests p WHERE p.id=NEW.placement_request_id AND p.initial_factory_id IS NOT NULL)) OR initial_runtime(NEW.id,a.approved_by))",
        )
    ],
    "foundry_task_guard()": [
        (
            "act.requested_by <> act.approved_by",
            "((act.requested_by <> act.approved_by AND pr.initial_factory_id IS NULL) OR initial_runtime(pa.id,act.approved_by))",
        )
    ],
}


def guards(reverse=False):
    db = op.get_bind()
    for fn, edits in changes.items():
        body = db.scalar(
            text("select pg_get_functiondef(cast(:fn as regprocedure))"), {"fn": fn}
        )
        for old, new in edits:
            if reverse:
                old, new = new, old
            if old not in body:
                raise RuntimeError(f"Unexpected {fn} predicate: {old}")
            body = body.replace(old, new)
        db.execute(text(body))


def upgrade():
    op.execute("""
    CREATE TABLE owner_mandates(
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), actor varchar REFERENCES users NOT NULL,
      unit_id varchar NOT NULL REFERENCES factory_units, company_id varchar NOT NULL REFERENCES virtual_companies,
      mode text NOT NULL CHECK(mode IN ('SoloOwnerGovernance','EnterpriseGovernance')),
      risks text NOT NULL CHECK(length(trim(risks))>=5), restrictions text NOT NULL CHECK(length(trim(restrictions))>=5),
      scopes text[] NOT NULL, created_at timestamptz DEFAULT clock_timestamp() NOT NULL,
      expires timestamptz NOT NULL, seq bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
      CHECK(expires>created_at AND expires<=created_at+interval '90 days'),
      CHECK(scopes <@ ARRAY['academy','assessment','certification','registry','talent','recruitment','placement','runtime']
        AND (mode='EnterpriseGovernance')=(cardinality(scopes)=0))
    );
    CREATE FUNCTION mandate_guard() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      PERFORM 1 FROM factory_units WHERE id=NEW.unit_id AND NOT archived FOR UPDATE;
      IF NOT FOUND OR NOT EXISTS(SELECT FROM users WHERE id=NEW.actor AND is_active AND role='owner')
        OR NEW.actor IS DISTINCT FROM current_setting('factory.owner',true) THEN RAISE EXCEPTION 'Owner session required'; END IF;
      NEW.created_at=clock_timestamp();
      RETURN NEW;
    END $$;
    CREATE TRIGGER mandate_auth BEFORE INSERT ON owner_mandates FOR EACH ROW EXECUTE FUNCTION mandate_guard();
    CREATE FUNCTION mandate_live(m uuid,cap text) RETURNS boolean LANGUAGE sql STABLE AS $$
      SELECT EXISTS(SELECT FROM owner_mandates x JOIN users u ON u.id=x.actor AND u.role='owner' AND u.is_active
        JOIN factory_units f ON f.id=x.unit_id AND NOT f.archived
        WHERE x.id=m AND x.mode='SoloOwnerGovernance' AND cap=ANY(x.scopes)
        AND x.expires>clock_timestamp() AND NOT EXISTS(SELECT FROM owner_mandates y WHERE y.unit_id=x.unit_id AND y.company_id=x.company_id AND y.seq>x.seq))
    $$;
    CREATE FUNCTION solo_ok(who varchar,unit varchar,cap text) RETURNS boolean LANGUAGE sql STABLE AS $$
      SELECT EXISTS(SELECT FROM owner_mandates x WHERE x.id::text=current_setting('factory.mandate',true)
        AND x.actor=who AND x.unit_id=unit AND current_setting('factory.owner',true)=who AND mandate_live(x.id,cap))
    $$;
    CREATE TABLE workforce_records(
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(), unit_id varchar NOT NULL REFERENCES factory_units,
      company_id varchar NOT NULL REFERENCES virtual_companies, actor varchar NOT NULL REFERENCES users,
      kind text NOT NULL, parent uuid REFERENCES workforce_records, body jsonb NOT NULL,
      digest text NOT NULL,
      created_at timestamptz NOT NULL DEFAULT clock_timestamp()
    );
    CREATE UNIQUE INDEX one_plan_approval ON workforce_records(parent) WHERE kind='Approved';
    CREATE TABLE workforce_queue(
      plan uuid REFERENCES workforce_records, slot int CHECK(slot>0), stage text NOT NULL,
      details jsonb NOT NULL DEFAULT '{}', PRIMARY KEY(plan,slot)
    );
    CREATE TABLE initial_factory_placements(
      id varchar PRIMARY KEY, employee varchar NOT NULL UNIQUE REFERENCES manufactured_employees,
      revision varchar NOT NULL REFERENCES employee_revisions, recommendation varchar NOT NULL UNIQUE REFERENCES talent_requests,
      binding varchar NOT NULL UNIQUE REFERENCES mobility_bindings, mandate uuid NOT NULL REFERENCES owner_mandates,
      actor varchar NOT NULL REFERENCES users, reason text NOT NULL CHECK(length(trim(reason))>=5),
      created_at timestamptz NOT NULL DEFAULT clock_timestamp()
    );
    ALTER TABLE placement_requests DROP CONSTRAINT placement_authority,
      ADD initial_factory_id varchar UNIQUE REFERENCES initial_factory_placements,
      ADD CONSTRAINT placement_authority CHECK(num_nonnulls(recruitment_request_id,mobility_request_id,initial_factory_id)=1);
    ALTER TABLE academy_certificates ADD owner_mandate varchar(36);
    CREATE INDEX workforce_subject ON workforce_records ((body->>'subject'),(body->>'scope')) WHERE kind='SoloOwnerGovernance';
    CREATE FUNCTION solo_current(subject_id varchar,cap text) RETURNS boolean LANGUAGE sql STABLE AS $$
      SELECT NOT EXISTS(SELECT FROM workforce_records w WHERE w.kind='SoloOwnerGovernance' AND w.body->>'scope'=cap
        AND w.body->>'subject'=subject_id AND NOT mandate_live((w.body->>'mandate')::uuid,cap))
    $$;
    CREATE FUNCTION workforce_label_guard() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE solo varchar;
    BEGIN
      SELECT w.body->>'mandate' INTO solo FROM academy_enrollments n JOIN academy_revisions p ON p.id=n.program_id
       JOIN workforce_records w ON w.kind='SoloOwnerGovernance' AND
        ((w.body->>'scope'='academy' AND w.body->>'subject' IN (n.assessment_id,n.program_id,p.framework_id))
        OR (w.body->>'scope'='assessment' AND (w.body->>'subject'=n.id OR EXISTS(
            SELECT FROM academy_activities a JOIN academy_evidence e ON e.activity_id=a.id WHERE a.enrollment_id=n.id AND e.id=w.body->>'subject'))))
        WHERE n.id=NEW.enrollment_id AND (w.body->>'mandate' IS DISTINCT FROM NEW.owner_mandate
          OR NOT mandate_live((w.body->>'mandate')::uuid,w.body->>'scope')) LIMIT 1;
      IF solo IS NOT NULL THEN RAISE EXCEPTION 'Cannot relabel or reuse expired solo evidence' USING ERRCODE='23514'; END IF;
      RETURN NEW;
    END $$;
    CREATE TRIGGER certificate_provenance BEFORE INSERT ON academy_certificates FOR EACH ROW EXECUTE FUNCTION workforce_label_guard();
    CREATE FUNCTION certificate_authority() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF NEW.owner_mandate IS NOT NULL THEN
        IF NOT solo_ok(NEW.created_by,NEW.unit_id,'certification') OR NEW.owner_mandate IS DISTINCT FROM current_setting('factory.mandate',true)
           THEN RAISE EXCEPTION 'Invalid owner certificate'; END IF;
      ELSIF academy_conflict(NEW.enrollment_id,NEW.created_by) THEN
        RAISE EXCEPTION 'Independent certificate cannot use owner exception';
      END IF;
      RETURN NEW;
    END $$;
    CREATE TRIGGER certificate_mode BEFORE INSERT ON academy_certificates FOR EACH ROW EXECUTE FUNCTION certificate_authority();
    CREATE FUNCTION first_hire_guard() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF TG_OP='UPDATE' AND OLD.initial_factory_id IS DISTINCT FROM NEW.initial_factory_id THEN
        RAISE EXCEPTION 'Cannot replace authority';
      END IF;
      IF NEW.initial_factory_id IS NULL THEN RETURN NEW; END IF;
      PERFORM 1 FROM manufactured_employees WHERE id=NEW.candidate_employee_id FOR UPDATE;
      IF TG_OP='UPDATE' AND (NEW.candidate_employee_id,NEW.candidate_revision_id,NEW.company_id,NEW.unit_id,NEW.cost_center_id,NEW.reserved_amount,NEW.start_at,NEW.end_at,NEW.requested_by)
          IS DISTINCT FROM (OLD.candidate_employee_id,OLD.candidate_revision_id,OLD.company_id,OLD.unit_id,OLD.cost_center_id,OLD.reserved_amount,OLD.start_at,OLD.end_at,OLD.requested_by)
         THEN RAISE EXCEPTION 'Immutable initial placement terms'; END IF;
      IF NOT EXISTS(SELECT FROM initial_factory_placements i
        JOIN owner_mandates m ON m.id=i.mandate AND m.actor=i.actor
        JOIN mobility_bindings b ON b.id=i.binding AND b.company_id=m.company_id
        JOIN employee_revisions er ON er.id=i.revision AND er.employee_id=i.employee AND er.state='TechnicallyValidated'
        JOIN talent_requests r ON r.id=i.recommendation AND r.unit_id=m.unit_id AND r.blueprint=b.blueprint_id
        JOIN talent_actions t ON t.request_id=r.id AND t.kind='Recommend'
        JOIN talent_matches tm ON tm.run=t.run AND tm.employee=i.employee AND (tm.result->>'eligible')::boolean
        JOIN talent_profiles tp ON tp.id=tm.profile AND tp.revision_id=i.revision
        JOIN company_cost_centers cc ON cc.id=NEW.cost_center_id AND cc.company_id=m.company_id
        WHERE i.id=NEW.initial_factory_id AND i.employee=NEW.candidate_employee_id
          AND i.revision=NEW.candidate_revision_id AND NEW.requested_by=i.actor
          AND m.company_id=NEW.company_id AND b.department_id=NEW.unit_id AND NEW.reserved_amount>0
          AND (TG_OP='UPDATE' OR (r.expires>clock_timestamp() AND solo_ok(i.actor,m.unit_id,'placement')
            AND solo_current(r.id,'recruitment') AND solo_current(tp.id,'talent')
            AND r.expires>NEW.start_at AND NEW.end_at<=m.expires AND NEW.end_at>NEW.start_at
            AND cc.status='Active' AND cc.allocated_budget-cc.reserved_budget>=NEW.reserved_amount
            AND t.shortlist @> jsonb_build_array(tp.id)
            AND NOT EXISTS(SELECT FROM talent_requests newer WHERE newer.previous=r.id)
            AND EXISTS(SELECT FROM academy_enrollments n JOIN academy_certificates cert ON cert.enrollment_id=n.id
              WHERE n.employee_revision_id=i.revision AND academy_current(n.id)
              AND (cert.owner_mandate IS NULL OR cert.owner_mandate=i.mandate::text)
              AND (cert.valid_until IS NULL OR cert.valid_until>clock_timestamp())
              AND NOT EXISTS(SELECT FROM academy_certificate_events ev WHERE ev.certificate_id=cert.id))
            AND i.mandate::text=current_setting('factory.mandate',true)
            AND NOT EXISTS(SELECT FROM talent_actions later WHERE later.request_id=r.id AND later.seq>t.seq)
            AND NOT EXISTS(SELECT FROM placement_agreements a WHERE a.candidate_employee_id=i.employee)
            AND EXISTS(SELECT FROM company_memberships cm WHERE cm.company_id=m.company_id AND cm.user_id=i.actor AND cm.role IN ('manager','owner'))
            AND NOT EXISTS(SELECT FROM employee_revisions v JOIN company_assignments ca ON ca.agent_id=v.agent_id
              WHERE v.employee_id=i.employee AND NOT ca.technical_validation))))
        THEN RAISE EXCEPTION 'Invalid first placement'; END IF;
      RETURN NEW;
    END $$;
    CREATE TRIGGER first_hire BEFORE INSERT OR UPDATE ON placement_requests FOR EACH ROW EXECUTE FUNCTION first_hire_guard();
    CREATE FUNCTION first_hire_complete() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF NOT EXISTS (
        SELECT FROM placement_requests r
        JOIN placement_authorizations auth ON auth.placement_request_id=r.id AND auth.decision='Approved'
        JOIN placement_agreements a ON a.placement_request_id=r.id AND a.candidate_employee_id=NEW.employee
        JOIN company_assignments ca ON ca.placement_agreement_id=a.id AND ca.id=a.assignment_id
        JOIN employee_revisions er ON er.id=NEW.revision AND er.agent_version_id=ca.version_id
        JOIN company_accounting_holds h ON h.placement_request_id=r.id AND h.company_id=r.company_id
        JOIN company_cost_centers cc ON cc.id=h.cost_center_id AND cc.company_id=h.company_id
        JOIN employee_capacity_windows w ON w.placement_request_id=r.id AND w.company_id=r.company_id
        JOIN owner_mandates m ON m.id=NEW.mandate AND m.company_id=r.company_id
        JOIN mobility_bindings b ON b.id=NEW.binding
        WHERE r.initial_factory_id=NEW.id AND r.status='Approved'
          AND a.status='Active' AND NOT a.runtime_activation_authorized AND a.company_id=r.company_id
          AND auth.reviewer_id=NEW.actor AND m.actor=NEW.actor AND r.requested_by=NEW.actor
          AND ca.agent_id=er.agent_id AND ca.company_id=r.company_id AND NOT ca.technical_validation
          AND ca.ended_at IS NULL AND h.status='Held' AND h.amount=r.reserved_amount
          AND cc.id=r.cost_center_id AND cc.reserved_budget>=h.amount AND cc.reserved_budget<=cc.allocated_budget
          AND w.status='Reserved' AND w.candidate_employee_id=NEW.employee AND w.start_at=r.start_at AND w.end_at=r.end_at
          AND NOT EXISTS(SELECT FROM employee_capacity_windows x WHERE x.candidate_employee_id=NEW.employee
            AND x.id<>w.id AND x.status='Reserved' AND x.start_at<w.end_at AND x.end_at>w.start_at)
          AND NOT EXISTS(SELECT FROM initial_factory_placements earlier JOIN mobility_bindings prev ON prev.id=earlier.binding
            WHERE earlier.id<>NEW.id AND prev.position_id=b.position_id)
          AND mandate_live(NEW.mandate,'placement')
          AND EXISTS(SELECT FROM workforce_records log WHERE log.kind='InitialFactoryPlacement'
            AND log.body->>'agreement'=a.id AND log.actor=NEW.actor AND log.company_id=r.company_id))
        THEN RAISE EXCEPTION 'Incomplete initial placement' USING ERRCODE='23514'; END IF;
      RETURN NULL;
    END $$;
    CREATE CONSTRAINT TRIGGER complete_first_hire AFTER INSERT ON initial_factory_placements
      DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION first_hire_complete();
    CREATE FUNCTION verify_plan() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF TG_TABLE_NAME='workforce_records' THEN
        IF NEW.digest<>encode(sha256(convert_to(NEW.body::text,'UTF8')),'hex') OR NOT EXISTS
          (SELECT FROM users WHERE id=NEW.actor AND role='owner' AND is_active) THEN RAISE EXCEPTION 'Invalid owner record'; END IF;
        IF NEW.kind='Approved' AND NOT EXISTS(SELECT FROM workforce_records r WHERE r.id=NEW.parent
          AND r.kind='Preview' AND r.actor=NEW.actor AND r.company_id=NEW.company_id AND r.unit_id=NEW.unit_id
          AND r.digest=NEW.body->>'digest') THEN RAISE EXCEPTION 'Wrong plan'; END IF;
      ELSIF NOT EXISTS(SELECT FROM workforce_records a JOIN workforce_records p ON a.parent=p.id
         WHERE p.id=NEW.plan AND a.kind='Approved' AND NEW.slot<=(p.body->'demand'->>'count')::int)
         THEN RAISE EXCEPTION 'Unapproved slot'; END IF;
      RETURN NEW;
    END $$;
    CREATE TRIGGER verify_record BEFORE INSERT ON workforce_records FOR EACH ROW EXECUTE FUNCTION verify_plan();
    CREATE TRIGGER verify_slot BEFORE INSERT OR UPDATE ON workforce_queue FOR EACH ROW EXECUTE FUNCTION verify_plan();
    CREATE FUNCTION initial_runtime(agreement varchar,who varchar) RETURNS boolean LANGUAGE sql STABLE AS $$
      SELECT EXISTS(SELECT FROM placement_agreements a JOIN placement_requests p ON p.id=a.placement_request_id
        JOIN initial_factory_placements i ON i.id=p.initial_factory_id JOIN owner_mandates m ON m.id=i.mandate
        JOIN company_accounting_holds h ON h.placement_request_id=p.id AND h.status='Held' AND h.amount=p.reserved_amount
        JOIN company_cost_centers cc ON cc.id=p.cost_center_id AND cc.id=h.cost_center_id AND cc.status='Active'
        JOIN employee_capacity_windows win ON win.placement_request_id=p.id AND win.status='Reserved'
        JOIN company_memberships cm ON cm.company_id=p.company_id AND cm.user_id=m.actor AND cm.role IN ('owner','manager')
        WHERE a.id=agreement AND i.actor=who AND p.company_id=m.company_id AND p.start_at<=clock_timestamp() AND p.end_at>clock_timestamp()
          AND solo_current(i.recommendation,'recruitment')
          AND EXISTS(SELECT FROM talent_requests tr WHERE tr.id=i.recommendation AND tr.expires>clock_timestamp()
             AND NOT EXISTS(SELECT FROM talent_requests r WHERE r.previous=tr.id)
             AND (SELECT ta.kind FROM talent_actions ta WHERE ta.request_id=tr.id ORDER BY ta.seq DESC LIMIT 1)='Recommend')
          AND EXISTS(SELECT FROM academy_certificates c JOIN academy_enrollments e ON e.id=c.enrollment_id
            WHERE e.employee_revision_id=i.revision AND academy_current(e.id) AND (c.valid_until IS NULL OR c.valid_until>clock_timestamp())
            AND (c.owner_mandate IS NULL OR c.owner_mandate=i.mandate::text) AND NOT EXISTS(SELECT FROM academy_certificate_events WHERE certificate_id=c.id))
          AND mandate_live(i.mandate,'placement') AND mandate_live(i.mandate,'runtime')
          AND EXISTS(SELECT FROM workforce_records w WHERE w.kind='Runtime' AND w.actor=who AND w.body->>'agreement'=a.id
            AND w.body->>'mandate'=i.mandate::text))
    $$;
    """)
    for table in ("owner_mandates", "workforce_records", "initial_factory_placements"):
        op.execute(
            f"CREATE TRIGGER immutable_workforce BEFORE UPDATE OR DELETE ON {table} FOR EACH ROW EXECUTE FUNCTION protect_mobility_binding()"
        )
    guards()


def downgrade():
    op.execute(
        """DO $$ BEGIN IF EXISTS(SELECT FROM owner_mandates) OR EXISTS(SELECT FROM workforce_records)
      THEN RAISE EXCEPTION 'Preserve workforce history'; END IF; END $$"""
    )
    guards(True)
    op.execute("""
    DROP TRIGGER first_hire ON placement_requests;
    DROP TRIGGER certificate_provenance ON academy_certificates;
    DROP FUNCTION workforce_label_guard(),solo_current(varchar,text);
    DROP TRIGGER certificate_mode ON academy_certificates;
    ALTER TABLE academy_certificates DROP COLUMN owner_mandate;
    DROP FUNCTION certificate_authority(),first_hire_guard();
    DROP FUNCTION initial_runtime(varchar,varchar);
    ALTER TABLE placement_requests DROP CONSTRAINT placement_authority, DROP COLUMN initial_factory_id,
      ADD CONSTRAINT placement_authority CHECK(num_nonnulls(recruitment_request_id,mobility_request_id)=1);
    DROP TABLE initial_factory_placements,workforce_queue,workforce_records,owner_mandates;
    DROP FUNCTION first_hire_complete(),verify_plan(),solo_ok(varchar,varchar,text),mandate_live(uuid,text),mandate_guard();
    """)
