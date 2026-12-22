"""Allow requests that do not require approval.

Revision ID: 0007
Revises: 0006
"""

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

CONSTRAINT = "ck_procurement_request_approval_status"
TABLE = "procurement_requests"


def upgrade() -> None:
    op.drop_constraint(CONSTRAINT, TABLE, type_="check")
    op.create_check_constraint(
        CONSTRAINT, TABLE,
        "approval_status IN ('pending', 'approved', 'rejected', 'not_required')",
    )


def downgrade() -> None:
    op.execute("UPDATE procurement_requests SET approval_status = 'pending' "
               "WHERE approval_status = 'not_required'")
    op.drop_constraint(CONSTRAINT, TABLE, type_="check")
    op.create_check_constraint(
        CONSTRAINT, TABLE, "approval_status IN ('pending', 'approved', 'rejected')"
    )
