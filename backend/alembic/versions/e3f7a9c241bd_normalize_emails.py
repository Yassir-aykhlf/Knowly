"""Enforce email normalization at database level."""

from alembic import op


revision = "e3f7a9c241bd"
down_revision = "c8a184f2d903"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_check_constraint(
        "ck_users_email_normalized",
        "users",
        "email IS NULL OR email = lower(trim(email))",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_users_email_normalized",
        "users",
        type_="check",
    )
