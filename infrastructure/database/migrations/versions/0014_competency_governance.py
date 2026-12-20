"""Scoped, immutable governance decisions. No adoption of legacy strings."""

from alembic import op

revision = "0014_competency_governance"
down_revision = "0013_coordination"
branch_labels = depends_on = None


def upgrade():
    op.execute("""
 CREATE TABLE governance_revisions(
 id varchar(36) PRIMARY KEY, company_id varchar(36) NOT NULL,unit_id varchar(36) NOT NULL,
 created_by varchar(36) NOT NULL REFERENCES users(id), created_at timestamptz NOT NULL,
 request_id varchar(36) NOT NULL,kind text NOT NULL CHECK(kind IN ('Framework','Competency','Equivalence','Mapping','Classification')),
 series varchar(36) NOT NULL,version integer NOT NULL CHECK(version>0),previous varchar(36) UNIQUE,
 scope_key text NOT NULL,body jsonb NOT NULL, digest varchar(64) NOT NULL,
 framework_id varchar(36),source_id varchar(36),target_id varchar(36),
 effective timestamptz NOT NULL,expires timestamptz,
 UNIQUE(created_by,request_id),UNIQUE(series,version),UNIQUE(id,company_id,unit_id),
 UNIQUE(company_id,unit_id,kind,scope_key,version),
 FOREIGN KEY(unit_id,company_id) REFERENCES factory_units(id,company_id),
 FOREIGN KEY(previous,company_id,unit_id) REFERENCES governance_revisions(id,company_id,unit_id),
 FOREIGN KEY(framework_id,company_id,unit_id) REFERENCES governance_revisions(id,company_id,unit_id),
 FOREIGN KEY(source_id,company_id,unit_id) REFERENCES governance_revisions(id,company_id,unit_id),
 FOREIGN KEY(target_id,company_id,unit_id) REFERENCES governance_revisions(id,company_id,unit_id),
 CHECK((kind='Competency')=(framework_id IS NOT NULL)),
 CHECK((kind='Equivalence')=(source_id IS NOT NULL)),
 CHECK((kind IN ('Mapping','Equivalence'))=(target_id IS NOT NULL)),
 CHECK(source_id IS DISTINCT FROM target_id OR target_id IS NULL),
 CHECK(expires IS NULL OR expires>effective),
 CHECK((previous IS NULL AND series=id AND version=1) OR (previous IS NOT NULL AND version>1)),
 CHECK(jsonb_typeof(body)='object' AND digest=encode(sha256(convert_to(body::text,'UTF8')),'hex'))
 );
 CREATE INDEX ix_governance_unit ON governance_revisions(company_id,unit_id,id);
 CREATE TABLE governance_decisions(
 id varchar(36) PRIMARY KEY,company_id varchar(36) NOT NULL,unit_id varchar(36) NOT NULL,
 created_by varchar(36) NOT NULL REFERENCES users(id),created_at timestamptz NOT NULL,
 request_id varchar(36) NOT NULL,revision_id varchar(36) NOT NULL,
 seq integer NOT NULL CHECK(seq>0),state text NOT NULL,reason text NOT NULL CHECK(length(trim(reason)) BETWEEN 1 AND 500),
 UNIQUE(created_by,request_id),UNIQUE(revision_id,seq),
 FOREIGN KEY(revision_id,company_id,unit_id) REFERENCES governance_revisions(id,company_id,unit_id)
 );
 CREATE FUNCTION governance_guard() RETURNS trigger LANGUAGE plpgsql AS $$
 DECLARE r governance_revisions; st text; n int;
 BEGIN
 IF TG_OP<>'INSERT' THEN RAISE EXCEPTION 'Immutable governance history' USING ERRCODE='23514'; END IF;
 IF NOT EXISTS(SELECT 1 FROM factory_units u JOIN virtual_companies c ON c.id=u.company_id WHERE u.id=NEW.unit_id AND c.id=NEW.company_id AND NOT u.archived AND c.scope_kind='INTERNAL_FACTORY' AND c.status='Active') THEN RAISE EXCEPTION 'Inactive scope' USING ERRCODE='23514'; END IF;
 IF TG_TABLE_NAME='governance_revisions' THEN
 IF NOT academy_authorized(NEW.created_by,NEW.unit_id,'registry.author') OR NOT academy_authorized(NEW.created_by,NEW.unit_id,'registry.read') THEN RAISE EXCEPTION 'Unauthorized author' USING ERRCODE='23514'; END IF;
 IF NEW.kind='Framework' AND NOT coalesce(jsonb_typeof(NEW.body->'scale')='array' AND jsonb_array_length(NEW.body->'scale') BETWEEN 1 AND 12 AND jsonb_array_length(NEW.body->'scale')=(SELECT count(DISTINCT lower(value)) FROM jsonb_array_elements_text(NEW.body->'scale')),false) THEN RAISE EXCEPTION 'Invalid scale' USING ERRCODE='23514'; END IF;
 IF NEW.kind='Competency' AND NOT EXISTS(SELECT FROM governance_revisions f WHERE f.id=NEW.framework_id AND f.body->'scale' ? (NEW.body->>'level')) THEN RAISE EXCEPTION 'Unknown level' USING ERRCODE='23514'; END IF;
 IF NEW.kind='Classification' AND NOT EXISTS(SELECT FROM factory_references fr WHERE fr.id=NEW.body->>'reference_id' AND fr.unit_id=NEW.unit_id AND fr.company_id=NEW.company_id AND fr.kind='knowledge' AND fr.state='Approved' AND fr.digest=NEW.body->>'reference_digest' AND (fr.assignment_id IS NULL OR NEW.body->>'classification' IN ('RESTRICTED','ASSIGNMENT_PRIVATE')) AND (NEW.body->>'portable_request'='false' OR NEW.body->>'classification'='GLOBAL_PROFESSIONAL')) THEN RAISE EXCEPTION 'Invalid knowledge scope' USING ERRCODE='23514'; END IF;
 IF NEW.kind='Mapping' AND NOT coalesce(CASE NEW.body->>'origin'
 WHEN 'Academy' THEN EXISTS(SELECT FROM academy_revisions a WHERE a.id=NEW.body->>'origin_id' AND a.kind='Framework' AND a.unit_id=NEW.unit_id AND a.state='Approved' AND EXISTS(SELECT FROM jsonb_array_elements(a.snapshot::jsonb->'competencies') c WHERE c->>'code'=NEW.body->>'legacy'))
 WHEN 'Team' THEN EXISTS(SELECT FROM coordination_revisions a WHERE a.id=NEW.body->>'origin_id' AND a.kind='Team' AND a.unit_id=NEW.unit_id AND (NEW.body->>'step')::int>0 AND (a.body->'steps'->((NEW.body->>'step')::int-1)->'competencies') ? (NEW.body->>'legacy'))
 WHEN 'Job' THEN EXISTS(SELECT FROM job_revisions j WHERE j.id=NEW.body->>'origin_id' AND j.unit_id=NEW.unit_id AND (j.snapshot::jsonb->'competencies') ? (NEW.body->>'legacy'))
 WHEN 'Blueprint' THEN EXISTS(SELECT FROM blueprint_revisions b JOIN job_revisions j ON j.id=b.job_revision_id WHERE b.id=NEW.body->>'origin_id' AND b.unit_id=NEW.unit_id AND j.unit_id=NEW.unit_id AND b.state='Approved' AND (j.snapshot::jsonb->'competencies') ? (NEW.body->>'legacy')) END,false) THEN RAISE EXCEPTION 'Invalid mapping source' USING ERRCODE='23514'; END IF;
 IF NEW.previous IS NOT NULL AND NOT EXISTS(SELECT FROM governance_revisions WHERE id=NEW.previous AND version+1=NEW.version AND series=NEW.series AND scope_key=NEW.scope_key AND kind=NEW.kind) THEN RAISE EXCEPTION 'Invalid revision' USING ERRCODE='23514'; END IF;
 IF NEW.body->>'kind' IS DISTINCT FROM NEW.kind OR NEW.body->>'framework_id' IS DISTINCT FROM NEW.framework_id OR NEW.body->>'source_id' IS DISTINCT FROM NEW.source_id OR NEW.body->>'target_id' IS DISTINCT FROM NEW.target_id THEN RAISE EXCEPTION 'Pin mismatch' USING ERRCODE='23514'; END IF;
 IF NEW.framework_id IS NOT NULL AND NOT EXISTS(SELECT FROM governance_revisions WHERE id=NEW.framework_id AND kind='Framework') OR EXISTS(SELECT FROM governance_revisions WHERE id IN (NEW.source_id,NEW.target_id) AND kind<>'Competency') THEN RAISE EXCEPTION 'Wrong pin type' USING ERRCODE='23514'; END IF;
 ELSE
 SELECT * INTO r FROM governance_revisions WHERE id=NEW.revision_id FOR UPDATE;
 IF NOT academy_authorized(NEW.created_by,NEW.unit_id,'registry.read') OR NOT academy_authorized(NEW.created_by,NEW.unit_id,(CASE WHEN NEW.state='PendingReview' THEN 'registry.author' ELSE 'registry.review' END)::varchar) THEN RAISE EXCEPTION 'Unauthorized decision' USING ERRCODE='23514'; END IF;
 IF NEW.state IN ('PendingReview','Approved') AND (r.expires<=now() OR EXISTS(SELECT FROM governance_revisions WHERE previous=r.id)) THEN RAISE EXCEPTION 'Stale approval' USING ERRCODE='23514'; END IF;
 SELECT seq,state INTO n,st FROM governance_decisions WHERE revision_id=r.id ORDER BY seq DESC LIMIT 1;
 IF NEW.seq<>coalesce(n,0)+1 OR NOT COALESCE(CASE NEW.state
 WHEN 'PendingReview' THEN st IS NULL AND NEW.created_by=r.created_by
 WHEN 'Approved' THEN st='PendingReview' AND NEW.created_by<>r.created_by
 WHEN 'Rejected' THEN st='PendingReview' AND NEW.created_by<>r.created_by
 WHEN 'Deprecated' THEN st='Approved'
 WHEN 'Revoked' THEN st IN ('Approved','Deprecated')
 WHEN 'Archived' THEN st IN ('Revoked','Deprecated','Rejected')
 ELSE false END,false) THEN RAISE EXCEPTION 'Invalid governance decision' USING ERRCODE='23514'; END IF;
 END IF;
 RETURN NEW;
 END $$;
 CREATE TRIGGER governance_revision_guard BEFORE INSERT OR UPDATE OR DELETE ON governance_revisions FOR EACH ROW EXECUTE FUNCTION governance_guard();
 CREATE TRIGGER governance_decision_guard BEFORE INSERT OR UPDATE OR DELETE ON governance_decisions FOR EACH ROW EXECUTE FUNCTION governance_guard();
 CREATE INDEX ix_b51_scope_task ON tasks(company_id,created_at DESC,id);
 CREATE INDEX ix_b51_scope_audit ON audit_events(company_id,created_at DESC,id);
 """)


def downgrade():
    if (
        op.get_bind()
        .exec_driver_sql("select exists(select from governance_revisions)")
        .scalar()
    ):
        raise RuntimeError("Refusing downgrade with governance history")
    op.drop_index("ix_b51_scope_task", table_name="tasks")
    op.drop_index("ix_b51_scope_audit", table_name="audit_events")
    op.drop_table("governance_decisions")
    op.drop_table("governance_revisions")
    op.execute("DROP FUNCTION governance_guard()")
