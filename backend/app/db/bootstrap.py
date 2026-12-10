"""Database bootstrap and default seed data (idempotent)."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.models import Admin, ApplicationSetting, LicensePlan, QuotationCategory


DEFAULT_CATEGORIES = [
    ("Inspiration", "inspiration", "Uplifting daily wisdom and motivation"),
    ("Discipline", "discipline", "Focus, consistency, and habit mastery"),
    ("Leadership", "leadership", "Courage, vision, and responsibility"),
    ("Mindfulness", "mindfulness", "Clarity, calm, and presence"),
    ("Resilience", "resilience", "Perseverance through challenges"),
    ("Creativity", "creativity", "Curiosity, craft, and bold thinking"),
]

DEFAULT_PLANS = [
    ("Starter 50", 50, "50 permanent quotation credits (never expire)"),
    ("Standard 100", 100, "100 permanent quotation credits (never expire)"),
    ("Plus 250", 250, "250 permanent quotation credits (never expire)"),
    ("Pro 500", 500, "500 permanent quotation credits (never expire)"),
    ("Enterprise 1000", 1000, "1,000 permanent quotation credits (never expire)"),
]

DEFAULT_SETTINGS = [
    ("daily_notification_time_ist", "08:00", "Default daily push notification time in HH:MM (Asia/Kolkata)"),
    ("daily_notifications_enabled", "true", "Master toggle for scheduled daily digest notifications"),
    ("require_admin_approval_before_publish", "false", "If true, daily Gemini batches wait for admin approval before becoming visible"),
    ("daily_free_quota", "5", "Daily free quotation accesses per user per IST calendar day"),
    ("brevo_sender_email", "", "Verified Brevo sender email for license delivery"),
    ("brevo_sender_name", "QuoteDaily", "Display name for Brevo transactional emails"),
]


def seed_initial_data(db: Session) -> None:
    """Ensure default categories, plans, settings, and admin account exist."""
    settings = get_settings()

    for name, slug, desc in DEFAULT_CATEGORIES:
        existing = db.execute(
            select(QuotationCategory).where(QuotationCategory.slug == slug)
        ).scalar_one_or_none()
        if not existing:
            db.add(QuotationCategory(name=name, slug=slug, description=desc))

    for name, credits, desc in DEFAULT_PLANS:
        existing = db.execute(select(LicensePlan).where(LicensePlan.name == name)).scalar_one_or_none()
        if not existing:
            db.add(LicensePlan(name=name, credits_amount=credits, description=desc))

    for key, val, desc in DEFAULT_SETTINGS:
        existing = db.get(ApplicationSetting, key)
        if not existing:
            db.add(ApplicationSetting(key=key, value=val, description=desc))

    # Bootstrap admin if ADMIN_EMAIL is configured and password hash is available
    admin_email = settings.admin_email.strip().lower()
    if admin_email:
        existing_admin = db.execute(select(Admin).where(Admin.email == admin_email)).scalar_one_or_none()
        if not existing_admin:
            pw_hash = settings.admin_password_hash.strip()
            if not pw_hash or "replace_with" in pw_hash:
                if settings.app_env != "production":
                    # Development-only default bootstrap password when no hash is configured
                    pw_hash = hash_password("Admin@QuoteDaily2026")
            if pw_hash and "replace_with" not in pw_hash:
                db.add(
                    Admin(
                        email=admin_email,
                        full_name=settings.admin_default_name,
                        password_hash=pw_hash,
                        is_active=True,
                    )
                )

    db.commit()
