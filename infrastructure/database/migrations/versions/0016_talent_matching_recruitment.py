"""Append-only internal professional matching."""

from alembic import op
from sqlalchemy import text

revision = "0016_talent_matching_recruitment"
down_revision = "0015_digital_talent_bank"


def upgrade():
    op.execute("""
    CREATE TABLE talent_requests(
        id varchar(36) PRIMARY KEY, series varchar(36) NOT NULL, version integer NOT NULL CHECK(version>0),
        previous varchar(36) UNIQUE, company_id varchar(36) NOT NULL, unit_id varchar(36) NOT NULL,
        author varchar(36) NOT NULL REFERENCES users(id), blueprint varchar(36) NOT NULL,
        job varchar(36) NOT NULL, created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
        expires timestamptz NOT NULL CHECK(expires>created_at), spec jsonb NOT NULL,
        UNIQUE(id,unit_id), UNIQUE(series,version),
        FOREIGN KEY(previous,unit_id) REFERENCES talent_requests(id,unit_id),
        FOREIGN KEY(unit_id,company_id) REFERENCES factory_units(id,company_id),
        FOREIGN KEY(job,company_id) REFERENCES job_revisions(id,company_id),
        FOREIGN KEY(blueprint,company_id) REFERENCES blueprint_revisions(id,company_id)
    );
    CREATE INDEX talent_request_page ON talent_requests(unit_id,id);
    CREATE TABLE talent_actions(
        id varchar(36) PRIMARY KEY, request_id varchar(36) NOT NULL, unit_id varchar(36) NOT NULL,
        actor varchar(36) NOT NULL REFERENCES users(id), seq integer NOT NULL CHECK(seq>=0),
        kind text NOT NULL, state text NOT NULL, reason varchar(300) NOT NULL CHECK(length(trim(reason))>=4),
        created_at timestamptz NOT NULL DEFAULT clock_timestamp(), fingerprint varchar(64) NOT NULL,
        run varchar(36), shortlist jsonb NOT NULL, UNIQUE(request_id,seq), UNIQUE(id,request_id),
        FOREIGN KEY(request_id,unit_id) REFERENCES talent_requests(id,unit_id),
        FOREIGN KEY(run,request_id) REFERENCES talent_actions(id,request_id) DEFERRABLE INITIALLY DEFERRED
    );
    CREATE TABLE talent_matches(
        run varchar(36) NOT NULL, request_id varchar(36) NOT NULL,
        profile varchar(36) NOT NULL REFERENCES talent_profiles(id),
        employee varchar(36) NOT NULL REFERENCES manufactured_employees(id),
        verified_at timestamptz NOT NULL DEFAULT clock_timestamp(), result jsonb NOT NULL,
        PRIMARY KEY(run,profile), UNIQUE(run,employee),
        FOREIGN KEY(run,request_id) REFERENCES talent_actions(id,request_id) DEFERRABLE INITIALLY DEFERRED
    );
    CREATE INDEX talent_rank ON talent_matches(run,((result->>'eligible')::boolean) DESC,((result->>'earned')::integer) DESC,employee);
    CREATE FUNCTION recruitment_guard() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE r talent_requests%ROWTYPE; old_event talent_actions%ROWTYPE;
    BEGIN
      IF TG_OP<>'INSERT' THEN RAISE EXCEPTION 'Immutable recruitment history' USING ERRCODE='23514'; END IF;
      IF TG_TABLE_NAME='talent_requests' THEN
        IF NOT EXISTS(SELECT FROM blueprint_revisions b JOIN job_revisions j ON j.id=b.job_revision_id
          WHERE b.id=NEW.blueprint AND b.state='Approved' AND j.id=NEW.job AND b.unit_id=NEW.unit_id AND j.unit_id=NEW.unit_id)
          OR NOT academy_authorized(NEW.author,NEW.unit_id,'recruitment.create')
          OR NOT ((NEW.previous IS NULL AND NEW.version=1 AND NEW.series=NEW.id) OR EXISTS(
           SELECT FROM talent_requests q WHERE q.id=NEW.previous AND q.version+1=NEW.version AND q.series=NEW.series AND q.author=NEW.author))
        THEN RAISE EXCEPTION 'Invalid revision' USING ERRCODE='23514'; END IF;
        RETURN NEW;
      END IF;
      SELECT * INTO STRICT r FROM talent_requests WHERE id=NEW.request_id FOR UPDATE;
      IF TG_TABLE_NAME='talent_matches' THEN
        IF EXISTS(SELECT FROM talent_actions WHERE id=NEW.run) OR NOT EXISTS(SELECT FROM talent_profiles
            WHERE id=NEW.profile AND employee_id=NEW.employee AND unit_id=r.unit_id AND company_id=r.company_id)
        THEN RAISE EXCEPTION 'Invalid result scope or sealed run' USING ERRCODE='23514'; END IF;
        RETURN NEW;
      END IF;
      SELECT * INTO old_event FROM talent_actions WHERE request_id=r.id ORDER BY seq DESC LIMIT 1;
      IF NEW.seq<>coalesce(old_event.seq,-1)+1 OR
          (NEW.kind IN ('Approve','Recommend','Reject','Return') AND NEW.actor=r.author)
          OR NOT (
           (NEW.kind='Create' AND NEW.seq=0 AND NEW.state='Draft' AND NEW.actor=r.author)
           OR (NEW.kind='Submit' AND old_event.state='Draft' AND NEW.state='PendingReview')
           OR (NEW.kind='Approve' AND old_event.state='PendingReview' AND NEW.state='ApprovedForMatching')
           OR (NEW.kind='Match' AND old_event.state IN ('ApprovedForMatching','CandidatesReady') AND NEW.state='CandidatesReady' AND NEW.run=NEW.id)
           OR (NEW.kind IN ('Add','Remove') AND old_event.state='CandidatesReady' AND NEW.state='CandidatesReady')
           OR (NEW.kind='Review' AND old_event.state='CandidatesReady' AND NEW.state='UnderReview')
           OR (NEW.kind='Return' AND old_event.state='UnderReview' AND NEW.state='ApprovedForMatching')
           OR (NEW.kind IN ('Recommend','Reject') AND old_event.state='UnderReview' AND NEW.state=NEW.kind)
           OR (NEW.kind='Close' AND old_event.state IN ('Recommend','Reject') AND NEW.state='Closed')
           OR (NEW.kind='Cancel' AND old_event.state NOT IN ('Recommend','Reject','Closed','Cancelled') AND NEW.state='Cancelled')
          ) IS TRUE THEN RAISE EXCEPTION 'Invalid recruitment decision' USING ERRCODE='23514'; END IF;
      RETURN NEW;
    END $$;
    CREATE TRIGGER recruitment_request BEFORE INSERT OR UPDATE OR DELETE ON talent_requests FOR EACH ROW EXECUTE FUNCTION recruitment_guard();
    CREATE TRIGGER recruitment_action BEFORE INSERT OR UPDATE OR DELETE ON talent_actions FOR EACH ROW EXECUTE FUNCTION recruitment_guard();
    CREATE TRIGGER recruitment_result BEFORE INSERT OR UPDATE OR DELETE ON talent_matches FOR EACH ROW EXECUTE FUNCTION recruitment_guard();
    """)


def downgrade():
    if op.get_bind().scalar(text("SELECT EXISTS(SELECT FROM talent_requests)")):
        raise RuntimeError("Refusing downgrade with recruitment history")
    op.execute(
        "DROP TABLE talent_matches,talent_actions,talent_requests; DROP FUNCTION recruitment_guard()"
    )
