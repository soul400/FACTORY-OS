"""B6.4.1 placement agreement lifecycle and revoked_at consistency hardening."""

from alembic import op

revision = "0020_b6_4_1_agreement_hardening"
down_revision = "0019_b6_4_controlled_assignment"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE OR REPLACE FUNCTION placement_agreement_guard() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          IF TG_OP = 'DELETE' THEN
            RAISE EXCEPTION 'Placement agreement cannot be deleted' USING ERRCODE = '23514';
          END IF;
          IF NEW.placement_request_id IS DISTINCT FROM OLD.placement_request_id
             OR NEW.company_id IS DISTINCT FROM OLD.company_id
             OR NEW.candidate_employee_id IS DISTINCT FROM OLD.candidate_employee_id
             OR NEW.runtime_activation_authorized IS DISTINCT FROM OLD.runtime_activation_authorized THEN
            RAISE EXCEPTION 'Placement agreement identity is immutable' USING ERRCODE = '23514';
          END IF;
          IF OLD.assignment_id IS NOT NULL AND NEW.assignment_id IS DISTINCT FROM OLD.assignment_id THEN
            RAISE EXCEPTION 'Placement agreement assignment_id cannot be reassigned' USING ERRCODE = '23514';
          END IF;
          IF OLD.status = 'Revoked' AND NEW.status IS DISTINCT FROM OLD.status THEN
            RAISE EXCEPTION 'Revoked placement agreement cannot be reopened' USING ERRCODE = '23514';
          END IF;
          IF NEW.status = 'Revoked' AND NEW.revoked_at IS NULL THEN
            RAISE EXCEPTION 'Revoked placement agreement requires revoked_at' USING ERRCODE = '23514';
          END IF;
          IF NEW.status = 'Active' AND NEW.revoked_at IS NOT NULL THEN
            RAISE EXCEPTION 'Active placement agreement cannot have revoked_at' USING ERRCODE = '23514';
          END IF;
          RETURN NEW;
        END $$
        """
    )


def downgrade() -> None:
    op.execute(
        """
        CREATE OR REPLACE FUNCTION placement_agreement_guard() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          IF TG_OP = 'DELETE' THEN
            RAISE EXCEPTION 'Placement agreement cannot be deleted' USING ERRCODE = '23514';
          END IF;
          IF NEW.placement_request_id IS DISTINCT FROM OLD.placement_request_id
             OR NEW.company_id IS DISTINCT FROM OLD.company_id
             OR NEW.candidate_employee_id IS DISTINCT FROM OLD.candidate_employee_id
             OR NEW.runtime_activation_authorized IS DISTINCT FROM OLD.runtime_activation_authorized THEN
            RAISE EXCEPTION 'Placement agreement identity is immutable' USING ERRCODE = '23514';
          END IF;
          IF OLD.assignment_id IS NOT NULL AND NEW.assignment_id IS DISTINCT FROM OLD.assignment_id THEN
            RAISE EXCEPTION 'Placement agreement assignment_id cannot be reassigned' USING ERRCODE = '23514';
          END IF;
          IF OLD.status = 'Revoked' AND NEW.status IS DISTINCT FROM OLD.status THEN
            RAISE EXCEPTION 'Revoked placement agreement cannot be reopened' USING ERRCODE = '23514';
          END IF;
          RETURN NEW;
        END $$
        """
    )
