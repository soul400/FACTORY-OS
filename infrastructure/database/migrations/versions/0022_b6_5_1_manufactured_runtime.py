"""B6.5.1 dual-path foundry_task_guard for authorized manufactured operational tasks."""

from alembic import op
import sqlalchemy as sa

revision = "0022_b6_5_1_manufactured_runtime"
down_revision = "0021_b6_5_employee_lifecycle"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE OR REPLACE FUNCTION foundry_task_guard() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          IF NEW.academy_activity_id IS NOT NULL THEN
            RETURN NEW;
          END IF;
          IF TG_OP = 'UPDATE' AND NEW.foundry_revision_id IS DISTINCT FROM OLD.foundry_revision_id THEN
            RAISE EXCEPTION 'Task purpose is immutable' USING ERRCODE = '23514';
          END IF;

          IF EXISTS(SELECT 1 FROM agents WHERE id = NEW.agent_id AND manufactured) THEN
            IF NEW.foundry_revision_id IS NOT NULL THEN
              -- Path A: Model-only technical validation (exact 0011 rules)
              IF NEW.parent_task_id IS NOT NULL
                 OR NEW.workspace_id IS NOT NULL
                 OR NEW.requested_tool IS NOT NULL
                 OR NEW.requested_permission IS NOT NULL
                 OR NOT EXISTS(
                   SELECT 1 FROM employee_revisions r
                   JOIN company_assignments a ON a.version_id = r.agent_version_id AND a.agent_id = r.agent_id AND a.company_id = r.company_id
                   JOIN factory_placements p ON p.assignment_id = a.id AND p.company_id = a.company_id
                   WHERE r.id = NEW.foundry_revision_id
                     AND r.agent_id = NEW.agent_id
                     AND r.company_id = NEW.company_id
                     AND a.id = NEW.assignment_id
                     AND a.technical_validation
                     AND p.unit_id = r.unit_id
                 ) THEN
                RAISE EXCEPTION 'Manufactured task requires pinned model-only validation' USING ERRCODE = '23514';
              END IF;
            ELSE
              -- Path B: Authorized operational execution via B6.5 PlacementAgreement
              IF NEW.assignment_id IS NULL OR NEW.company_id IS NULL OR NOT EXISTS(
                SELECT 1
                FROM company_assignments a
                JOIN placement_agreements pa ON pa.id = a.placement_agreement_id
                JOIN placement_requests pr ON pr.id = pa.placement_request_id
                JOIN employee_revisions er ON er.id = pr.candidate_revision_id
                JOIN employee_lifecycle_activations act ON act.placement_agreement_id = pa.id
                WHERE a.id = NEW.assignment_id
                  AND a.company_id = NEW.company_id
                  AND a.agent_id = NEW.agent_id
                  AND a.technical_validation = FALSE
                  AND a.ended_at IS NULL
                  AND pa.company_id = NEW.company_id
                  AND pa.assignment_id = a.id
                  AND pa.status = 'Active'
                  AND pa.runtime_activation_authorized = TRUE
                  AND er.employee_id = pa.candidate_employee_id
                  AND er.agent_id = NEW.agent_id
                  AND er.agent_version_id = a.version_id
                  AND er.state = 'TechnicallyValidated'
                  AND act.company_id = NEW.company_id
                  AND act.decision = 'Approved'
                  AND act.approved_by <> act.requested_by
              ) THEN
                RAISE EXCEPTION 'Manufactured task requires pinned model-only validation' USING ERRCODE = '23514';
              END IF;
            END IF;
          ELSIF NEW.foundry_revision_id IS NOT NULL THEN
            RAISE EXCEPTION 'Legacy task cannot impersonate validation' USING ERRCODE = '23514';
          END IF;

          RETURN NEW;
        END $$
        """
    )


def downgrade() -> None:
    bind = op.get_bind()
    cnt = bind.execute(
        sa.text(
            "SELECT count(*) FROM tasks t JOIN agents a ON a.id = t.agent_id "
            "WHERE a.manufactured = TRUE AND t.foundry_revision_id IS NULL"
        )
    ).scalar_one()
    if cnt:
        raise RuntimeError("Refusing downgrade with populated B6.5.1 manufactured operational tasks")
    op.execute(
        """
        CREATE OR REPLACE FUNCTION foundry_task_guard() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
          IF NEW.academy_activity_id IS NOT NULL THEN RETURN NEW; END IF;
          IF TG_OP='UPDATE' AND NEW.foundry_revision_id IS DISTINCT FROM OLD.foundry_revision_id THEN RAISE EXCEPTION 'Task purpose is immutable' USING ERRCODE='23514'; END IF;
          IF EXISTS(SELECT 1 FROM agents WHERE id=NEW.agent_id AND manufactured) THEN
            IF NEW.foundry_revision_id IS NULL OR NEW.parent_task_id IS NOT NULL OR NEW.workspace_id IS NOT NULL OR NEW.requested_tool IS NOT NULL OR NEW.requested_permission IS NOT NULL OR NOT EXISTS(SELECT 1 FROM employee_revisions r JOIN company_assignments a ON a.version_id=r.agent_version_id AND a.agent_id=r.agent_id AND a.company_id=r.company_id JOIN factory_placements p ON p.assignment_id=a.id AND p.company_id=a.company_id WHERE r.id=NEW.foundry_revision_id AND r.agent_id=NEW.agent_id AND r.company_id=NEW.company_id AND a.id=NEW.assignment_id AND a.technical_validation AND p.unit_id=r.unit_id) THEN RAISE EXCEPTION 'Manufactured task requires pinned model-only validation' USING ERRCODE='23514'; END IF;
          ELSIF NEW.foundry_revision_id IS NOT NULL THEN RAISE EXCEPTION 'Legacy task cannot impersonate validation' USING ERRCODE='23514'; END IF;
          RETURN NEW; END $$
        """
    )
