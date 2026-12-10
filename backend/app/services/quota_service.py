"""Quota, daily free usage, license redemption, and permanent credit ledger services."""

from __future__ import annotations

from datetime import date

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings, today_ist
from app.core.security import hash_license_code, normalize_license_code
from app.db.models import (
    Admin,
    ApplicationSetting,
    CreditTransaction,
    DailyQuoteAccess,
    DailyUsage,
    License,
    LicenseRedemption,
    Quotation,
    RedeemedBalance,
    User,
)
from app.services.audit_service import record_admin_audit


def get_daily_free_limit(db: Session, settings: Settings | None = None) -> int:
    cfg = settings or get_settings()
    row = db.get(ApplicationSetting, "daily_free_quota")
    if row and row.value.isdigit() and int(row.value) > 0:
        return int(row.value)
    return cfg.daily_free_quota


def get_or_create_daily_usage(
    db: Session, user_id: str, usage_date: date | None = None, settings: Settings | None = None
) -> DailyUsage:
    target = usage_date or today_ist(settings)
    limit = get_daily_free_limit(db, settings)
    usage = db.execute(
        select(DailyUsage).where(DailyUsage.user_id == user_id, DailyUsage.usage_date == target)
    ).scalar_one_or_none()
    if usage:
        return usage

    usage = DailyUsage(user_id=user_id, usage_date=target, free_used_count=0, free_limit=limit)
    db.add(usage)
    try:
        db.commit()
        db.refresh(usage)
        return usage
    except IntegrityError:
        db.rollback()
        return db.execute(
            select(DailyUsage).where(DailyUsage.user_id == user_id, DailyUsage.usage_date == target)
        ).scalar_one()


def get_accessed_quote_ids(db: Session, user_id: str, usage_date: date | None = None) -> list[str]:
    target = usage_date or today_ist()
    rows = db.execute(
        select(DailyQuoteAccess.quotation_id).where(
            DailyQuoteAccess.user_id == user_id, DailyQuoteAccess.usage_date == target
        )
    ).all()
    return [r[0] for r in rows]


def record_daily_quote_access(
    db: Session,
    user: User,
    quotation_id: str,
    usage_date: date | None = None,
    settings: Settings | None = None,
) -> tuple[DailyUsage, bool]:
    """Record 1 free daily access for `quotation_id` on IST `usage_date` (idempotent per quote/day).

    Returns (daily_usage, newly_counted).
    Raises 403 if daily free quota (5) is already exhausted and this quote wasn't already accessed today.
    """
    target = usage_date or today_ist(settings)
    quote = db.get(Quotation, quotation_id)
    if not quote or quote.source_type != "daily":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Daily quotation not found.")

    existing_access = db.execute(
        select(DailyQuoteAccess).where(
            DailyQuoteAccess.user_id == user.id,
            DailyQuoteAccess.quotation_id == quotation_id,
            DailyQuoteAccess.usage_date == target,
        )
    ).scalar_one_or_none()

    usage = get_or_create_daily_usage(db, user.id, target, settings)
    if existing_access:
        return usage, False

    if usage.free_used_count >= usage.free_limit:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Daily free quota exhausted for today (IST). Use redeemed credits to generate more quotations.",
        )

    db.add(DailyQuoteAccess(user_id=user.id, quotation_id=quotation_id, usage_date=target))
    usage.free_used_count += 1
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        usage = get_or_create_daily_usage(db, user.id, target, settings)
        return usage, False

    db.refresh(usage)
    return usage, True


def get_or_create_redeemed_balance(db: Session, user_id: str) -> RedeemedBalance:
    bal = db.execute(
        select(RedeemedBalance).where(RedeemedBalance.user_id == user_id)
    ).scalar_one_or_none()
    if bal:
        return bal
    bal = RedeemedBalance(user_id=user_id, balance=0, total_granted=0, total_consumed=0)
    db.add(bal)
    try:
        db.commit()
        db.refresh(bal)
        return bal
    except IntegrityError:
        db.rollback()
        return db.execute(
            select(RedeemedBalance).where(RedeemedBalance.user_id == user_id)
        ).scalar_one()


def redeem_license_code(db: Session, user: User, raw_code: str) -> tuple[License, int, CreditTransaction]:
    """Atomically validate and redeem a permanent license code. Credits NEVER expire."""
    if user.is_blocked:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Your account is currently suspended.")

    normalized = normalize_license_code(raw_code)
    if len(normalized) < 6:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid license code format.")

    code_hash = hash_license_code(normalized)
    dialect = db.bind.dialect.name if db.bind is not None else ""

    stmt = select(License).where(License.code_hash == code_hash)
    if dialect == "postgresql":
        stmt = stmt.with_for_update()
    lic = db.execute(stmt).scalar_one_or_none()

    if not lic:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="License code not found.")
    if lic.status == "revoked":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="This license code has been revoked.")

    already_by_user = db.execute(
        select(LicenseRedemption).where(
            LicenseRedemption.license_id == lic.id,
            LicenseRedemption.user_id == user.id,
        )
    ).scalar_one_or_none()
    if already_by_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You have already redeemed this license code.",
        )

    if lic.status != "active" or lic.redemption_count >= lic.max_redemptions:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This license code has already been redeemed.",
        )

    bal_stmt = select(RedeemedBalance).where(RedeemedBalance.user_id == user.id)
    if dialect == "postgresql":
        bal_stmt = bal_stmt.with_for_update()
    bal = db.execute(bal_stmt).scalar_one_or_none()
    if not bal:
        bal = RedeemedBalance(user_id=user.id, balance=0, total_granted=0, total_consumed=0)
        db.add(bal)
        db.flush()

    lic.redemption_count += 1
    if lic.redemption_count >= lic.max_redemptions:
        lic.status = "redeemed"

    bal.balance += lic.credits_amount
    bal.total_granted += lic.credits_amount

    db.add(
        LicenseRedemption(
            license_id=lic.id,
            user_id=user.id,
            credits_granted=lic.credits_amount,
        )
    )
    tx = CreditTransaction(
        user_id=user.id,
        transaction_type="license_redeem",
        delta=lic.credits_amount,
        balance_after=bal.balance,
        license_id=lic.id,
        description=f"Redeemed license {lic.code_masked} (+{lic.credits_amount} permanent credits)",
    )
    db.add(tx)
    db.commit()
    db.refresh(tx)
    db.refresh(lic)
    return lic, bal.balance, tx


def admin_adjust_credits(
    db: Session,
    admin: Admin,
    target_user: User,
    delta: int,
    reason: str,
) -> tuple[RedeemedBalance, CreditTransaction]:
    """Explicit audited admin grant or revocation of permanent credits."""
    if delta == 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Credit delta cannot be zero.")
    clean_reason = reason.strip()
    if len(clean_reason) < 3:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="An audit reason is required.")

    bal = get_or_create_redeemed_balance(db, target_user.id)
    if bal.balance + delta < 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot revoke {abs(delta)} credits; user only has {bal.balance} available.",
        )

    bal.balance += delta
    if delta > 0:
        bal.total_granted += delta
        tx_type = "admin_grant"
    else:
        tx_type = "admin_revoke"

    tx = CreditTransaction(
        user_id=target_user.id,
        transaction_type=tx_type,
        delta=delta,
        balance_after=bal.balance,
        admin_id=admin.id,
        description=f"Admin adjustment: {clean_reason}",
    )
    db.add(tx)
    record_admin_audit(
        db=db,
        admin=admin,
        action=tx_type,
        target_type="user",
        target_id=target_user.id,
        details={"email": target_user.email, "delta": delta, "balance_after": bal.balance, "reason": clean_reason},
    )
    db.commit()
    db.refresh(bal)
    db.refresh(tx)
    return bal, tx
