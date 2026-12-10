"""Initial QuoteDaily PostgreSQL schema.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-10
"""

from alembic import op
import sqlalchemy as sa


revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("full_name", sa.String(length=120), nullable=False, server_default=""),
        sa.Column("is_blocked", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("blocked_reason", sa.Text(), nullable=True),
        sa.Column("fcm_token", sa.String(length=512), nullable=True),
        sa.Column("last_active_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.create_index("ix_users_fcm_token", "users", ["fcm_token"], unique=False)

    op.create_table(
        "admins",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("full_name", sa.String(length=120), nullable=False, server_default="Admin"),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_admins_email", "admins", ["email"], unique=True)

    op.create_table(
        "quotation_categories",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("slug", sa.String(length=80), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_quotation_categories_name", "quotation_categories", ["name"], unique=True)
    op.create_index("ix_quotation_categories_slug", "quotation_categories", ["slug"], unique=True)

    op.create_table(
        "daily_quote_batches",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("batch_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="generating"),
        sa.Column("gemini_model", sa.String(length=120), nullable=False, server_default=""),
        sa.Column("prompt_version", sa.String(length=40), nullable=False, server_default="v1"),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("triggered_by_user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("approved_by_admin_id", sa.String(length=36), sa.ForeignKey("admins.id", ondelete="SET NULL"), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_daily_quote_batches_batch_date", "daily_quote_batches", ["batch_date"], unique=True)
    op.create_index("ix_daily_quote_batches_status", "daily_quote_batches", ["status"], unique=False)

    op.create_table(
        "quotations",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("source_type", sa.String(length=24), nullable=False),
        sa.Column("batch_id", sa.String(length=36), sa.ForeignKey("daily_quote_batches.id", ondelete="CASCADE"), nullable=True),
        sa.Column("position_in_batch", sa.Integer(), nullable=True),
        sa.Column("owner_user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
        sa.Column("category_id", sa.String(length=36), sa.ForeignKey("quotation_categories.id", ondelete="SET NULL"), nullable=True),
        sa.Column("quotation_text", sa.Text(), nullable=False),
        sa.Column("author", sa.String(length=160), nullable=False, server_default="Unknown"),
        sa.Column("category", sa.String(length=80), nullable=False, server_default="Inspiration"),
        sa.Column("language", sa.String(length=32), nullable=False, server_default="en"),
        sa.Column("approval_status", sa.String(length=24), nullable=False, server_default="approved"),
        sa.Column("is_manual", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("gemini_model", sa.String(length=120), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_quotations_source_type", "quotations", ["source_type"], unique=False)
    op.create_index("ix_quotations_batch_id", "quotations", ["batch_id"], unique=False)
    op.create_index("ix_quotations_owner_user_id", "quotations", ["owner_user_id"], unique=False)
    op.create_index("ix_quotations_category", "quotations", ["category"], unique=False)
    op.create_index("ix_quotations_approval_status", "quotations", ["approval_status"], unique=False)
    op.create_index("ix_quotations_source_owner_created", "quotations", ["source_type", "owner_user_id", "created_at"], unique=False)

    op.create_table(
        "daily_usage",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("usage_date", sa.Date(), nullable=False),
        sa.Column("free_used_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("free_limit", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "usage_date", name="uq_daily_usage_user_date"),
        sa.CheckConstraint("free_used_count >= 0", name="ck_daily_usage_non_negative"),
    )
    op.create_index("ix_daily_usage_user_id", "daily_usage", ["user_id"], unique=False)
    op.create_index("ix_daily_usage_usage_date", "daily_usage", ["usage_date"], unique=False)

    op.create_table(
        "daily_quote_accesses",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("quotation_id", sa.String(length=36), sa.ForeignKey("quotations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("usage_date", sa.Date(), nullable=False),
        sa.Column("accessed_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "quotation_id", "usage_date", name="uq_daily_quote_access_once"),
    )
    op.create_index("ix_daily_quote_accesses_user_id", "daily_quote_accesses", ["user_id"], unique=False)

    op.create_table(
        "redeemed_balances",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("balance", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_granted", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_consumed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("balance >= 0", name="ck_redeemed_balance_non_negative"),
    )
    op.create_index("ix_redeemed_balances_user_id", "redeemed_balances", ["user_id"], unique=True)

    op.create_table(
        "license_plans",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("name", sa.String(length=120), nullable=False, unique=True),
        sa.Column("credits_amount", sa.Integer(), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("credits_amount > 0", name="ck_license_plan_credits_positive"),
    )

    op.create_table(
        "licenses",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("plan_id", sa.String(length=36), sa.ForeignKey("license_plans.id", ondelete="SET NULL"), nullable=True),
        sa.Column("code_hash", sa.String(length=64), nullable=False),
        sa.Column("code_masked", sa.String(length=48), nullable=False),
        sa.Column("code_encrypted", sa.Text(), nullable=True),
        sa.Column("credits_amount", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="active"),
        sa.Column("max_redemptions", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("redemption_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("notes", sa.String(length=255), nullable=True),
        sa.Column("created_by_admin_id", sa.String(length=36), sa.ForeignKey("admins.id", ondelete="SET NULL"), nullable=True),
        sa.Column("revoked_by_admin_id", sa.String(length=36), sa.ForeignKey("admins.id", ondelete="SET NULL"), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("credits_amount > 0", name="ck_license_credits_positive"),
    )
    op.create_index("ix_licenses_code_hash", "licenses", ["code_hash"], unique=True)
    op.create_index("ix_licenses_status", "licenses", ["status"], unique=False)

    op.create_table(
        "redeem_requests",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("requested_quantity", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="pending"),
        sa.Column("admin_notes", sa.Text(), nullable=True),
        sa.Column("generated_license_id", sa.String(length=36), sa.ForeignKey("licenses.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reviewed_by_admin_id", sa.String(length=36), sa.ForeignKey("admins.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("fulfilled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("requested_quantity > 0", name="ck_redeem_request_qty_positive"),
    )
    op.create_index("ix_redeem_requests_email", "redeem_requests", ["email"], unique=False)
    op.create_index("ix_redeem_requests_status", "redeem_requests", ["status"], unique=False)

    op.create_table(
        "license_redemptions",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("license_id", sa.String(length=36), sa.ForeignKey("licenses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("credits_granted", sa.Integer(), nullable=False),
        sa.Column("redeemed_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("license_id", "user_id", name="uq_license_redemption_once_per_user"),
    )
    op.create_index("ix_license_redemptions_license_id", "license_redemptions", ["license_id"], unique=False)
    op.create_index("ix_license_redemptions_user_id", "license_redemptions", ["user_id"], unique=False)

    op.create_table(
        "credit_transactions",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("transaction_type", sa.String(length=32), nullable=False),
        sa.Column("delta", sa.Integer(), nullable=False),
        sa.Column("balance_after", sa.Integer(), nullable=False),
        sa.Column("license_id", sa.String(length=36), sa.ForeignKey("licenses.id", ondelete="SET NULL"), nullable=True),
        sa.Column("quotation_id", sa.String(length=36), sa.ForeignKey("quotations.id", ondelete="SET NULL"), nullable=True),
        sa.Column("admin_id", sa.String(length=36), sa.ForeignKey("admins.id", ondelete="SET NULL"), nullable=True),
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
        sa.Column("description", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "idempotency_key", name="uq_credit_tx_user_idempotency"),
    )
    op.create_index("ix_credit_transactions_user_id", "credit_transactions", ["user_id"], unique=False)
    op.create_index("ix_credit_transactions_created_at", "credit_transactions", ["created_at"], unique=False)

    op.create_table(
        "favorites",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("quotation_id", sa.String(length=36), sa.ForeignKey("quotations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "quotation_id", name="uq_favorite_user_quote"),
    )

    op.create_table(
        "notification_preferences",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("daily_enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("announcements_enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("preferred_time_ist", sa.String(length=8), nullable=False, server_default="08:00"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_notification_preferences_user_id", "notification_preferences", ["user_id"], unique=True)

    op.create_table(
        "notification_history",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("notification_type", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("target_user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
        sa.Column("sent_by_admin_id", sa.String(length=36), sa.ForeignKey("admins.id", ondelete="SET NULL"), nullable=True),
        sa.Column("delivery_status", sa.String(length=24), nullable=False, server_default="sent"),
        sa.Column("recipients_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("success_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("failure_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_detail", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_notification_history_created_at", "notification_history", ["created_at"], unique=False)

    op.create_table(
        "admin_audit_logs",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("admin_id", sa.String(length=36), sa.ForeignKey("admins.id", ondelete="SET NULL"), nullable=True),
        sa.Column("admin_email", sa.String(length=255), nullable=False),
        sa.Column("action", sa.String(length=80), nullable=False),
        sa.Column("target_type", sa.String(length=48), nullable=False),
        sa.Column("target_id", sa.String(length=64), nullable=True),
        sa.Column("details_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_admin_audit_logs_created_at", "admin_audit_logs", ["created_at"], unique=False)

    op.create_table(
        "application_settings",
        sa.Column("key", sa.String(length=80), primary_key=True),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "generation_logs",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("generator_type", sa.String(length=32), nullable=False),
        sa.Column("batch_id", sa.String(length=36), sa.ForeignKey("daily_quote_batches.id", ondelete="SET NULL"), nullable=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("quotation_id", sa.String(length=36), sa.ForeignKey("quotations.id", ondelete="SET NULL"), nullable=True),
        sa.Column("gemini_model", sa.String(length=120), nullable=False, server_default=""),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("attempt_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_generation_logs_created_at", "generation_logs", ["created_at"], unique=False)


def downgrade() -> None:
    for tbl in [
        "generation_logs",
        "application_settings",
        "admin_audit_logs",
        "notification_history",
        "notification_preferences",
        "favorites",
        "credit_transactions",
        "license_redemptions",
        "redeem_requests",
        "licenses",
        "license_plans",
        "redeemed_balances",
        "daily_quote_accesses",
        "daily_usage",
        "quotations",
        "daily_quote_batches",
        "quotation_categories",
        "admins",
        "users",
    ]:
        op.drop_table(tbl)
