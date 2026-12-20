"""Administrative snapshots and decisions only."""

from alembic import op

revision = "0013_coordination"
down_revision = "0012_workforce_academy"
branch_labels = depends_on = None


def upgrade():
    op.execute("""
 CREATE TABLE coordination_revisions (
 id varchar(36) PRIMARY KEY, company_id varchar(36) NOT NULL, unit_id varchar(36) NOT NULL,
 created_by varchar(36) NOT NULL REFERENCES users(id), created_at timestamptz NOT NULL,
 kind text NOT NULL CHECK(kind IN ('Team','Plan','Workflow')), series varchar(36) NOT NULL,
 version integer NOT NULL CHECK(version>0), previous varchar(36), body jsonb NOT NULL,
 UNIQUE(id,company_id,unit_id), UNIQUE(id,company_id,unit_id,kind,series),
 UNIQUE(series,version), UNIQUE(previous),
 FOREIGN KEY(unit_id,company_id) REFERENCES factory_units(id,company_id),
 FOREIGN KEY(previous,company_id,unit_id,kind,series) REFERENCES coordination_revisions(id,company_id,unit_id,kind,series),
 CHECK((previous IS NULL AND version=1 AND series=id) OR (previous IS NOT NULL AND version>1)),
 CHECK(jsonb_typeof(body->'steps')='array' AND jsonb_array_length(body->'steps') BETWEEN 1 AND 50 AND body ? 'steps'));
 CREATE INDEX coordination_scope ON coordination_revisions(company_id,unit_id,created_at);
 CREATE TABLE coordination_events (
 id varchar(36) PRIMARY KEY, company_id varchar(36) NOT NULL, unit_id varchar(36) NOT NULL,
 created_by varchar(36) NOT NULL REFERENCES users(id), created_at timestamptz NOT NULL,
 revision_id varchar(36) NOT NULL, seq integer NOT NULL CHECK(seq>0),
 action text NOT NULL, note text NOT NULL CHECK(length(trim(note)) BETWEEN 1 AND 1000),
 step integer NOT NULL, request_id varchar(36) NOT NULL,
 UNIQUE(revision_id,seq), UNIQUE(created_by,request_id),
 FOREIGN KEY(revision_id,company_id,unit_id) REFERENCES coordination_revisions(id,company_id,unit_id));
 CREATE FUNCTION coordination_guard() RETURNS trigger LANGUAGE plpgsql AS $$
 DECLARE r coordination_revisions; n integer; item jsonb; i integer:=0; state text;
 BEGIN
 IF TG_OP <> 'INSERT' THEN RAISE EXCEPTION 'Immutable history' USING ERRCODE='23514'; END IF;
 IF NOT EXISTS (SELECT FROM factory_units u JOIN virtual_companies c ON c.id=u.company_id WHERE u.id=NEW.unit_id AND c.id=NEW.company_id AND c.scope_kind='INTERNAL_FACTORY' AND NOT u.archived AND u.kind IN ('department','team')) THEN RAISE EXCEPTION 'Invalid scope' USING ERRCODE='23514'; END IF;
 IF TG_TABLE_NAME='coordination_revisions' THEN
 IF NEW.previous IS NOT NULL THEN
 SELECT * INTO r FROM coordination_revisions WHERE id=NEW.previous FOR UPDATE;
 IF NOT FOUND OR NEW.version<>r.version+1 THEN RAISE EXCEPTION 'Invalid predecessor' USING ERRCODE='23514'; END IF;
 END IF;
 FOR item IN SELECT jsonb_array_elements(NEW.body->'steps') LOOP
 i:=i+1;
 IF item->>'after' IS NULL OR (item->>'after')::int NOT BETWEEN 0 AND i-1 THEN RAISE EXCEPTION 'Invalid predecessor' USING ERRCODE='23514'; END IF;
 IF item->>'candidate' IS NOT NULL AND (NEW.kind<>'Team' OR NOT EXISTS (SELECT FROM employee_revisions e WHERE e.id=item->>'candidate' AND e.company_id=NEW.company_id AND e.unit_id=NEW.unit_id)) THEN RAISE EXCEPTION 'Invalid nomination' USING ERRCODE='23514'; END IF;
 END LOOP;
 ELSE
 SELECT * INTO r FROM coordination_revisions WHERE id=NEW.revision_id FOR UPDATE;
 SELECT count(*) INTO n FROM coordination_events WHERE revision_id=r.id;
 SELECT action INTO state FROM coordination_events WHERE revision_id=r.id AND action IN ('Submit','Review','Approve','Reject','Cancel') ORDER BY seq DESC LIMIT 1;
 IF NEW.seq<>n+1 OR EXISTS(SELECT FROM coordination_revisions WHERE previous=r.id)
 OR NOT COALESCE(CASE NEW.action
 WHEN 'Submit' THEN state IS NULL AND NEW.created_by=r.created_by
 WHEN 'Review' THEN state='Submit' AND NEW.created_by<>r.created_by
 WHEN 'Approve' THEN state='Review' AND NEW.created_by<>r.created_by AND NOT EXISTS(SELECT FROM coordination_events WHERE revision_id=r.id AND action='Review' AND created_by=NEW.created_by)
 WHEN 'Reject' THEN state IN ('Submit','Review') AND NEW.created_by<>r.created_by AND NOT EXISTS(SELECT FROM coordination_events WHERE revision_id=r.id AND action='Review' AND created_by=NEW.created_by)
 ELSE state='Approve' AND NEW.action IN ('Cancel','Progress','Complete','Handoff','Block','Resolve','Escalate','RequestReview','Accept','Decision','Change','Risk','CloseRisk') END,false)
 OR NEW.step NOT BETWEEN 1 AND jsonb_array_length(r.body->'steps')
 THEN RAISE EXCEPTION 'Invalid transition' USING ERRCODE='23514'; END IF;
 END IF;
 RETURN NEW;
 END $$;
 CREATE TRIGGER coordination_revision_guard BEFORE INSERT OR UPDATE OR DELETE ON coordination_revisions FOR EACH ROW EXECUTE FUNCTION coordination_guard();
 CREATE TRIGGER coordination_event_guard BEFORE INSERT OR UPDATE OR DELETE ON coordination_events FOR EACH ROW EXECUTE FUNCTION coordination_guard();
 """)


def downgrade():
    if (
        op.get_bind()
        .exec_driver_sql("select exists(select from coordination_revisions)")
        .scalar()
    ):
        raise RuntimeError("Refusing downgrade with coordination history")
    op.drop_table("coordination_events")
    op.drop_table("coordination_revisions")
    op.execute("DROP FUNCTION coordination_guard()")
