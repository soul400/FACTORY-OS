"""Opt-in talent publication. No legacy data adoption."""

from alembic import op
from sqlalchemy import text

revision = "0015_digital_talent_bank"
down_revision = "0014_competency_governance"


def upgrade():
    op.execute("""
    CREATE TABLE talent_profiles (
      id varchar(36) PRIMARY KEY,
      company_id varchar(36) NOT NULL,
      unit_id varchar(36) NOT NULL,
      employee_id varchar(36) NOT NULL,
      revision_id varchar(36) NOT NULL,
      created_by varchar(36) NOT NULL REFERENCES users(id),
      created_at timestamptz NOT NULL DEFAULT now(),
      version integer NOT NULL CHECK(version>0),
      display_name varchar(120) NOT NULL,
      headline varchar(160) NOT NULL,
      summary varchar(500) NOT NULL,
      specialties jsonb NOT NULL CHECK(jsonb_typeof(specialties)='array' AND jsonb_array_length(specialties)<=8),
      UNIQUE(employee_id,version),
      FOREIGN KEY(unit_id,company_id) REFERENCES factory_units(id,company_id),
      FOREIGN KEY(employee_id,company_id) REFERENCES manufactured_employees(id,company_id),
      FOREIGN KEY(revision_id,company_id) REFERENCES employee_revisions(id,company_id)
    );
    CREATE INDEX talent_directory ON talent_profiles(unit_id,employee_id,version DESC);
    CREATE INDEX talent_cursor ON talent_profiles(unit_id,md5(employee_id));
    CREATE TABLE talent_events (
      profile_id varchar(36) REFERENCES talent_profiles(id),
      seq int NOT NULL CHECK(seq>0),
      actor varchar(36) NOT NULL REFERENCES users(id),
      created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
      state text NOT NULL,
      reason varchar(300) NOT NULL CHECK(length(trim(reason))>=4),
      PRIMARY KEY(profile_id,seq)
    );
    CREATE TABLE talent_descriptions (
      job_revision_id varchar(36) PRIMARY KEY REFERENCES job_revisions(id),
      created_by varchar(36) NOT NULL REFERENCES users(id),
      created_at timestamptz NOT NULL DEFAULT now(),
      description_ar varchar(500) NOT NULL,
      description_en varchar(500) NOT NULL
    );
    CREATE FUNCTION talent_guard() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE p talent_profiles%ROWTYPE; s text; n integer;
    BEGIN
      IF TG_OP <> 'INSERT' THEN RAISE EXCEPTION 'Immutable talent history' USING ERRCODE='23514'; END IF;
      IF TG_TABLE_NAME='talent_profiles' THEN
        PERFORM 1 FROM manufactured_employees m JOIN employee_revisions r ON r.employee_id=m.id
         WHERE r.id=NEW.revision_id AND m.id=NEW.employee_id AND r.unit_id=NEW.unit_id AND m.unit_id=r.unit_id FOR UPDATE OF m;
        IF NOT FOUND OR NOT academy_authorized(NEW.created_by,NEW.unit_id,'talent.author') OR NEW.version<>(SELECT coalesce(max(version),0)+1 FROM talent_profiles WHERE employee_id=NEW.employee_id)
        THEN RAISE EXCEPTION 'Invalid profile pin' USING ERRCODE='23514'; END IF;
        RETURN NEW;
      END IF;
      SELECT * INTO STRICT p FROM talent_profiles WHERE id=NEW.profile_id FOR UPDATE;
      SELECT state,seq INTO s,n FROM talent_events WHERE profile_id=p.id ORDER BY seq DESC LIMIT 1;
      s:=coalesce(s,'Draft');
      IF NOT academy_authorized(NEW.actor,p.unit_id,'talent.discover') OR
        NOT academy_authorized(NEW.actor,p.unit_id,cast(CASE WHEN NEW.state='PendingReview' THEN 'talent.author'
          WHEN NEW.state IN ('Published','Rejected') THEN 'talent.review' ELSE 'talent.suspend' END as varchar))
        OR (NEW.state='Published' AND NOT academy_authorized(NEW.actor,p.unit_id,'talent.publish'))
        OR NEW.seq<>coalesce(n,0)+1 OR EXISTS(SELECT 1 FROM talent_profiles WHERE employee_id=p.employee_id AND version>p.version)
        OR NOT ((s='Draft' AND NEW.state='PendingReview' AND NEW.actor=p.created_by)
          OR (s='PendingReview' AND NEW.state IN ('Published','Rejected') AND NEW.actor<>p.created_by)
          OR (s='Published' AND NEW.state IN ('Suspended','Withdrawn'))
          OR (s IN ('Rejected','Withdrawn','Suspended') AND NEW.state='Archived'))
      THEN RAISE EXCEPTION 'Invalid publication decision' USING ERRCODE='23514'; END IF;
      RETURN NEW;
    END $$;
    CREATE TRIGGER talent_profile_guard BEFORE INSERT OR UPDATE OR DELETE ON talent_profiles FOR EACH ROW EXECUTE FUNCTION talent_guard();
    CREATE TRIGGER talent_event_guard BEFORE INSERT OR UPDATE OR DELETE ON talent_events FOR EACH ROW EXECUTE FUNCTION talent_guard();
    CREATE TRIGGER talent_description_guard BEFORE UPDATE OR DELETE ON talent_descriptions FOR EACH ROW EXECUTE FUNCTION talent_guard();
    """)


def downgrade():
    if op.get_bind().scalar(
        text(
            "SELECT EXISTS(SELECT FROM talent_profiles) OR EXISTS(SELECT FROM talent_descriptions)"
        )
    ):
        raise RuntimeError("Refusing downgrade with professional history")
    op.execute(
        "DROP TABLE talent_events, talent_profiles, talent_descriptions; DROP FUNCTION talent_guard()"
    )
