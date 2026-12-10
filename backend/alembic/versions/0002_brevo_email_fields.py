"""Add Brevo email tracking fields to redeem_requests.

Revision ID: 0002_brevo_email_fields
Revises: 0001_initial_schema
Create Date: 2026-12-10
"""

from alembic import op
import sqlalchemy as sa


revision = "0002_brevo_email_fields"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("redeem_requests", sa.Column("email_status", sa.String(length=24), nullable=True))
    op.add_column("redeem_requests", sa.Column("email_message_id", sa.String(length=255), nullable=True))
    op.add_column("redeem_requests", sa.Column("email_sent_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("redeem_requests", sa.Column("email_error", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("redeem_requests", "email_error")
    op.drop_column("redeem_requests", "email_sent_at")
    op.drop_column("redeem_requests", "email_message_id")
    op.drop_column("redeem_requests", "email_status")
