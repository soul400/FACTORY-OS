"""B6.3.1 placement hardening: Numeric(14, 2) precision for financial columns."""

from alembic import op
import sqlalchemy as sa

revision = "0018_b6_3_1_placement_hardening"
down_revision = "0017_b6_3_operational_placement"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("company_cost_centers", "allocated_budget", type_=sa.Numeric(14, 2), existing_type=sa.Float())
    op.alter_column("company_cost_centers", "reserved_budget", type_=sa.Numeric(14, 2), existing_type=sa.Float())
    op.alter_column("placement_requests", "reserved_amount", type_=sa.Numeric(14, 2), existing_type=sa.Float())
    op.alter_column("company_accounting_holds", "amount", type_=sa.Numeric(14, 2), existing_type=sa.Float())


def downgrade() -> None:
    op.alter_column("company_accounting_holds", "amount", type_=sa.Float(), existing_type=sa.Numeric(14, 2))
    op.alter_column("placement_requests", "reserved_amount", type_=sa.Float(), existing_type=sa.Numeric(14, 2))
    op.alter_column("company_cost_centers", "reserved_budget", type_=sa.Float(), existing_type=sa.Numeric(14, 2))
    op.alter_column("company_cost_centers", "allocated_budget", type_=sa.Float(), existing_type=sa.Numeric(14, 2))
