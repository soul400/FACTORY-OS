"""B6.5.1 terminal cancellation guard for suspended operational tasks.

Revision ID: 0023_b6_5_1_terminal_cancel
Revises: 0022_b6_5_1_manufactured_runtime
Create Date: 2026-12-26
"""

from alembic import op


revision = "0023_b6_5_1_terminal_cancel"
down_revision = "0022_b6_5_1_manufactured_runtime"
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
            IF TG_OP = 'UPDATE'
               AND OLD.foundry_revision_id IS NULL
               AND OLD.status IN ('Queued', 'Running', 'CancellationRequested', 'WaitingApproval')
               AND NEW.status IN ('Cancelled', 'Failed')
               AND NEW.id = OLD.id
               AND NEW.agent_id = OLD.agent_id
               AND NEW.company_id IS NOT DISTINCT FROM OLD.company_id
               AND NEW.assignment_id IS NOT DISTINCT FROM OLD.assignment_id
               AND NEW.foundry_revision_id IS NOT DISTINCT FROM OLD.foundry_revision_id
               AND NEW.academy_activity_id IS NOT DISTINCT FROM OLD.academy_activity_id
            THEN
              RETURN NEW;
            END IF;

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
                  AND act.requested_by <> act.approved_by
              ) THEN
                RAISE EXCEPTION 'Manufactured task requires pinned model-only validation' USING ERRCODE = '23514';
              END IF;
            END IF;
          END IF;
          RETURN NEW;
        END;
        $$;
        """
    )


def downgrade() -> None:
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
                  AND act.requested_by <> act.approved_by
              ) THEN
                RAISE EXCEPTION 'Manufactured task requires pinned model-only validation' USING ERRCODE = '23514';
              END IF;
            END IF;
          END IF;
          RETURN NEW;
        END;
        $$;
        """
    )
