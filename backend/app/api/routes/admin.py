"""Protected Admin Dashboard, Analytics, License, Quotation, and Notification routes."""

from __future__ import annotations

import csv
import io
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_brevo_email_client, get_current_admin, get_daily_quote_generator
from app.core.config import today_ist
from app.core.security import (
    decrypt_license_code,
    encrypt_license_code,
    generate_license_code,
    hash_license_code,
    mask_license_code,
)
from app.db.models import (
    Admin,
    AdminAuditLog,
    ApplicationSetting,
    CreditTransaction,
    DailyQuoteBatch,
    DailyUsage,
    GenerationLog,
    License,
    LicensePlan,
    LicenseRedemption,
    NotificationHistory,
    Quotation,
    RedeemRequest,
    RedeemedBalance,
    User,
)
from app.db.session import get_db
from app.schemas.schemas import (
    AdminAnnouncementRequest,
    AdminBlockUserRequest,
    AdminCreateLicensePlanRequest,
    AdminCreateManualQuoteRequest,
    AdminCreditAdjustmentRequest,
    AdminEditQuotationRequest,
    AdminGenerateLicensesRequest,
    AdminRedeemRequestActionRequest,
    AdminRegenerateBatchRequest,
    AdminSendLicenseEmailRequest,
    AdminTestEmailRequest,
    AdminUpdateSettingsRequest,
)
from app.services.audit_service import record_admin_audit
from app.services.email_service import (
    BrevoEmailClient,
    BrevoEmailError,
    mask_api_key,
    render_license_email_html,
    render_license_email_subject,
    resolve_brevo_config,
)
from app.services.gemini_service import DailyQuoteGenerator
from app.services.notification_service import send_push_notification
from app.services.quota_service import admin_adjust_credits, get_or_create_daily_usage, get_or_create_redeemed_balance

router = APIRouter(tags=["Admin & Analytics"])


# ---------------------------------------------------------------------------
# A. Analytics & Dashboard Overview
# ---------------------------------------------------------------------------
@router.get("/api/analytics/overview")
def admin_overview(
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    today = today_ist()
    total_users = db.execute(select(func.count()).select_from(User)).scalar_one()
    active_users = db.execute(
        select(func.count()).select_from(User).where(User.is_blocked.is_(False))
    ).scalar_one()
    daily_active_users = db.execute(
        select(func.count(func.distinct(DailyUsage.user_id)))
        .select_from(DailyUsage)
        .where(DailyUsage.usage_date == today, DailyUsage.free_used_count > 0)
    ).scalar_one()

    users_with_credits = db.execute(
        select(func.count()).select_from(RedeemedBalance).where(RedeemedBalance.balance > 0)
    ).scalar_one()
    free_users = max(0, total_users - users_with_credits)

    total_redeemed_credits = db.execute(
        select(func.coalesce(func.sum(RedeemedBalance.balance), 0))
    ).scalar_one()
    total_quotations_generated = db.execute(select(func.count()).select_from(Quotation)).scalar_one()
    total_licenses = db.execute(select(func.count()).select_from(License)).scalar_one()
    pending_redeem_requests = db.execute(
        select(func.count()).select_from(RedeemRequest).where(RedeemRequest.status == "pending")
    ).scalar_one()

    today_batch = db.execute(
        select(DailyQuoteBatch).where(DailyQuoteBatch.batch_date == today)
    ).scalar_one_or_none()

    return {
        "today_ist": today.isoformat(),
        "total_registered_users": total_users,
        "active_users": active_users,
        "daily_active_users": daily_active_users,
        "free_users": free_users,
        "users_with_redeemed_credits": users_with_credits,
        "total_redeemed_credits": int(total_redeemed_credits or 0),
        "total_quotations_generated": total_quotations_generated,
        "daily_quotation_status": today_batch.status if today_batch else "not_generated",
        "daily_batch_model": today_batch.gemini_model if today_batch else None,
        "total_licenses": total_licenses,
        "pending_license_requests": pending_redeem_requests,
    }


# ---------------------------------------------------------------------------
# B. User Management
# ---------------------------------------------------------------------------
@router.get("/api/admin/users")
def admin_list_users(
    search: str = Query(default="", max_length=120),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    today = today_ist()
    base = select(User)
    count_q = select(func.count()).select_from(User)
    if search.strip():
        pattern = f"%{search.strip().lower()}%"
        base = base.where(User.email.ilike(pattern) | User.full_name.ilike(pattern))
        count_q = count_q.where(User.email.ilike(pattern) | User.full_name.ilike(pattern))

    total = db.execute(count_q).scalar_one()
    users = (
        db.execute(base.order_by(User.created_at.desc()).offset((page - 1) * page_size).limit(page_size))
        .scalars()
        .all()
    )

    items = []
    for u in users:
        usage = get_or_create_daily_usage(db, u.id, today)
        bal = get_or_create_redeemed_balance(db, u.id)
        items.append(
            {
                "id": u.id,
                "email": u.email,
                "full_name": u.full_name,
                "is_blocked": u.is_blocked,
                "blocked_reason": u.blocked_reason,
                "daily_used": usage.free_used_count,
                "daily_limit": usage.free_limit,
                "redeemed_balance": bal.balance,
                "total_granted": bal.total_granted,
                "total_consumed": bal.total_consumed,
                "last_active_at": u.last_active_at,
                "created_at": u.created_at,
            }
        )

    return {"total": total, "page": page, "page_size": page_size, "items": items}


@router.get("/api/admin/users/{user_id}")
def admin_user_detail(
    user_id: str,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    today = today_ist()
    usage = get_or_create_daily_usage(db, u.id, today)
    bal = get_or_create_redeemed_balance(db, u.id)
    quotes = (
        db.execute(
            select(Quotation)
            .where(Quotation.source_type == "redeemed", Quotation.owner_user_id == u.id)
            .order_by(Quotation.created_at.desc())
            .limit(50)
        )
        .scalars()
        .all()
    )
    txs = (
        db.execute(
            select(CreditTransaction)
            .where(CreditTransaction.user_id == u.id)
            .order_by(CreditTransaction.created_at.desc())
            .limit(50)
        )
        .scalars()
        .all()
    )
    return {
        "user": {
            "id": u.id,
            "email": u.email,
            "full_name": u.full_name,
            "is_blocked": u.is_blocked,
            "blocked_reason": u.blocked_reason,
            "created_at": u.created_at,
            "last_active_at": u.last_active_at,
        },
        "daily_usage": {
            "usage_date": today.isoformat(),
            "free_used_count": usage.free_used_count,
            "free_limit": usage.free_limit,
        },
        "redeemed_balance": {
            "balance": bal.balance,
            "total_granted": bal.total_granted,
            "total_consumed": bal.total_consumed,
        },
        "redeemed_quotations": [
            {
                "id": q.id,
                "quotation_text": q.quotation_text,
                "author": q.author,
                "category": q.category,
                "gemini_model": q.gemini_model,
                "created_at": q.created_at,
            }
            for q in quotes
        ],
        "credit_transactions": [
            {
                "id": t.id,
                "transaction_type": t.transaction_type,
                "delta": t.delta,
                "balance_after": t.balance_after,
                "description": t.description,
                "created_at": t.created_at,
            }
            for t in txs
        ],
    }


@router.patch("/api/admin/users/{user_id}/block")
def admin_block_user(
    user_id: str,
    body: AdminBlockUserRequest,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    u.is_blocked = body.is_blocked
    u.blocked_reason = body.reason.strip() if body.is_blocked else None
    record_admin_audit(
        db=db,
        admin=admin,
        action="block_user" if body.is_blocked else "unblock_user",
        target_type="user",
        target_id=u.id,
        details={"email": u.email, "reason": body.reason},
    )
    db.commit()
    return {"id": u.id, "is_blocked": u.is_blocked, "blocked_reason": u.blocked_reason}


@router.post("/api/admin/users/{user_id}/credits")
def admin_update_user_credits(
    user_id: str,
    body: AdminCreditAdjustmentRequest,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    bal, tx = admin_adjust_credits(db, admin, u, body.delta, body.reason)
    return {
        "user_id": u.id,
        "balance": bal.balance,
        "transaction_id": tx.id,
        "transaction_type": tx.transaction_type,
        "delta": tx.delta,
    }


# ---------------------------------------------------------------------------
# C. Daily Quotation Management
# ---------------------------------------------------------------------------
@router.get("/api/admin/daily-batches")
def admin_list_daily_batches(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=15, ge=1, le=60),
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    total = db.execute(select(func.count()).select_from(DailyQuoteBatch)).scalar_one()
    batches = (
        db.execute(
            select(DailyQuoteBatch)
            .order_by(DailyQuoteBatch.batch_date.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    items = []
    for b in batches:
        quotes = (
            db.execute(
                select(Quotation)
                .where(Quotation.batch_id == b.id)
                .order_by(Quotation.position_in_batch.asc(), Quotation.created_at.asc())
            )
            .scalars()
            .all()
        )
        items.append(
            {
                "id": b.id,
                "batch_date": b.batch_date.isoformat(),
                "status": b.status,
                "gemini_model": b.gemini_model,
                "retry_count": b.retry_count,
                "error_message": b.error_message,
                "created_at": b.created_at,
                "approved_at": b.approved_at,
                "quotations": [
                    {
                        "id": q.id,
                        "position_in_batch": q.position_in_batch,
                        "quotation_text": q.quotation_text,
                        "author": q.author,
                        "category": q.category,
                        "language": q.language,
                        "approval_status": q.approval_status,
                        "is_manual": q.is_manual,
                        "created_at": q.created_at,
                    }
                    for q in quotes
                ],
            }
        )
    return {"total": total, "page": page, "page_size": page_size, "items": items}


@router.post("/api/admin/daily-batches/regenerate")
def admin_regenerate_daily_batch(
    body: AdminRegenerateBatchRequest,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
    generator: DailyQuoteGenerator = Depends(get_daily_quote_generator),
):
    if not body.confirm:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit confirmation (confirm=true) is required to regenerate a daily batch.",
        )
    target = body.batch_date or today_ist()
    batch = generator.get_or_generate_for_date(db=db, target_date=target, force_regenerate=True)
    record_admin_audit(
        db=db,
        admin=admin,
        action="regenerate_daily_batch",
        target_type="daily_quote_batch",
        target_id=batch.id,
        details={"batch_date": target.isoformat(), "model": batch.gemini_model},
    )
    db.commit()
    return {"batch_id": batch.id, "batch_date": batch.batch_date.isoformat(), "status": batch.status}


@router.post("/api/admin/daily-batches/{batch_id}/publish")
def admin_publish_daily_batch(
    batch_id: str,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    batch = db.get(DailyQuoteBatch, batch_id)
    if not batch:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Daily batch not found.")
    batch.status = "published"
    batch.approved_by_admin_id = admin.id
    batch.approved_at = datetime.now(timezone.utc)
    for q in batch.quotations:
        if q.approval_status == "pending":
            q.approval_status = "approved"
    record_admin_audit(
        db=db,
        admin=admin,
        action="publish_daily_batch",
        target_type="daily_quote_batch",
        target_id=batch.id,
        details={"batch_date": batch.batch_date.isoformat()},
    )
    db.commit()
    return {"batch_id": batch.id, "status": batch.status}


@router.post("/api/admin/daily-quotations/manual")
def admin_create_manual_daily_quote(
    body: AdminCreateManualQuoteRequest,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    target = body.batch_date or today_ist()
    batch = db.execute(
        select(DailyQuoteBatch).where(DailyQuoteBatch.batch_date == target)
    ).scalar_one_or_none()
    if not batch:
        batch = DailyQuoteBatch(
            batch_date=target,
            status="published",
            gemini_model="manual",
            approved_by_admin_id=admin.id,
            approved_at=datetime.now(timezone.utc),
        )
        db.add(batch)
        db.flush()

    pos = body.position_in_batch or (len(batch.quotations) + 1)
    q = Quotation(
        source_type="daily",
        batch_id=batch.id,
        position_in_batch=pos,
        quotation_text=body.quotation_text.strip(),
        author=body.author.strip(),
        category=body.category.strip(),
        language=body.language.strip(),
        approval_status="approved",
        is_manual=True,
        gemini_model="manual",
    )
    db.add(q)
    db.flush()
    record_admin_audit(
        db=db,
        admin=admin,
        action="create_manual_daily_quote",
        target_type="quotation",
        target_id=q.id,
        details={"batch_date": target.isoformat()},
    )
    db.commit()
    return {"id": q.id, "batch_id": batch.id, "batch_date": target.isoformat()}


@router.patch("/api/admin/quotations/{quotation_id}")
def admin_edit_quotation(
    quotation_id: str,
    body: AdminEditQuotationRequest,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    q = db.get(Quotation, quotation_id)
    if not q:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quotation not found.")

    if body.quotation_text is not None:
        q.quotation_text = body.quotation_text.strip()
    if body.author is not None:
        q.author = body.author.strip()
    if body.category is not None:
        q.category = body.category.strip()
    if body.language is not None:
        q.language = body.language.strip()
    if body.approval_status is not None:
        q.approval_status = body.approval_status

    record_admin_audit(
        db=db,
        admin=admin,
        action="edit_quotation",
        target_type="quotation",
        target_id=q.id,
        details={"approval_status": q.approval_status},
    )
    db.commit()
    db.refresh(q)
    return {
        "id": q.id,
        "quotation_text": q.quotation_text,
        "author": q.author,
        "category": q.category,
        "language": q.language,
        "approval_status": q.approval_status,
    }


# ---------------------------------------------------------------------------
# D. Redeemed Quotation & Generation Failure Management
# ---------------------------------------------------------------------------
@router.get("/api/admin/redeemed-quotations")
def admin_list_redeemed_quotations(
    email: str = Query(default="", max_length=120),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    base = (
        select(Quotation, User, CreditTransaction)
        .join(User, User.id == Quotation.owner_user_id)
        .outerjoin(CreditTransaction, CreditTransaction.quotation_id == Quotation.id)
        .where(Quotation.source_type == "redeemed")
    )
    count_q = (
        select(func.count())
        .select_from(Quotation)
        .join(User, User.id == Quotation.owner_user_id)
        .where(Quotation.source_type == "redeemed")
    )
    if email.strip():
        pat = f"%{email.strip().lower()}%"
        base = base.where(User.email.ilike(pat))
        count_q = count_q.where(User.email.ilike(pat))

    total = db.execute(count_q).scalar_one()
    rows = db.execute(
        base.order_by(Quotation.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()

    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "id": q.id,
                "user_id": u.id,
                "user_email": u.email,
                "quotation_text": q.quotation_text,
                "author": q.author,
                "category": q.category,
                "gemini_model": q.gemini_model,
                "transaction_id": tx.id if tx else None,
                "transaction_delta": tx.delta if tx else None,
                "balance_after": tx.balance_after if tx else None,
                "created_at": q.created_at,
            }
            for q, u, tx in rows
        ],
    }


@router.get("/api/admin/generation-logs")
def admin_list_generation_logs(
    status_filter: str = Query(default=""),
    generator_type: str = Query(default=""),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    q = select(GenerationLog)
    cq = select(func.count()).select_from(GenerationLog)
    if status_filter:
        q = q.where(GenerationLog.status == status_filter)
        cq = cq.where(GenerationLog.status == status_filter)
    if generator_type:
        q = q.where(GenerationLog.generator_type == generator_type)
        cq = cq.where(GenerationLog.generator_type == generator_type)

    total = db.execute(cq).scalar_one()
    rows = (
        db.execute(
            q.order_by(GenerationLog.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
        )
        .scalars()
        .all()
    )
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "id": r.id,
                "generator_type": r.generator_type,
                "batch_id": r.batch_id,
                "user_id": r.user_id,
                "quotation_id": r.quotation_id,
                "gemini_model": r.gemini_model,
                "status": r.status,
                "attempt_number": r.attempt_number,
                "latency_ms": r.latency_ms,
                "error_message": r.error_message,
                "created_at": r.created_at,
            }
            for r in rows
        ],
    }


# ---------------------------------------------------------------------------
# E. License Plans & License Code Management
# ---------------------------------------------------------------------------
@router.get("/api/admin/license-plans")
def admin_list_license_plans(
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    plans = db.execute(select(LicensePlan).order_by(LicensePlan.credits_amount.asc())).scalars().all()
    return [
        {
            "id": p.id,
            "name": p.name,
            "credits_amount": p.credits_amount,
            "description": p.description,
            "is_active": p.is_active,
            "expires": None,
            "created_at": p.created_at,
        }
        for p in plans
    ]


@router.post("/api/admin/license-plans")
def admin_create_license_plan(
    body: AdminCreateLicensePlanRequest,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    existing = db.execute(select(LicensePlan).where(LicensePlan.name == body.name.strip())).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A plan with this name already exists.")
    plan = LicensePlan(
        name=body.name.strip(),
        credits_amount=body.credits_amount,
        description=body.description.strip() or f"{body.credits_amount} permanent credits (never expire)",
    )
    db.add(plan)
    db.flush()
    record_admin_audit(
        db=db,
        admin=admin,
        action="create_license_plan",
        target_type="license_plan",
        target_id=plan.id,
        details={"name": plan.name, "credits_amount": plan.credits_amount},
    )
    db.commit()
    return {"id": plan.id, "name": plan.name, "credits_amount": plan.credits_amount}


def _create_single_license(
    db: Session,
    admin: Admin,
    credits_amount: int,
    plan_id: str | None = None,
    prefix: str = "QD",
    notes: str = "",
) -> tuple[License, str]:
    for _ in range(10):
        raw_code = generate_license_code(credits_amount, prefix=prefix)
        code_hash = hash_license_code(raw_code)
        exists = db.execute(select(License).where(License.code_hash == code_hash)).scalar_one_or_none()
        if not exists:
            lic = License(
                plan_id=plan_id,
                code_hash=code_hash,
                code_masked=mask_license_code(raw_code),
                code_encrypted=encrypt_license_code(raw_code),
                credits_amount=credits_amount,
                status="active",
                max_redemptions=1,
                notes=notes.strip() or None,
                created_by_admin_id=admin.id,
            )
            db.add(lic)
            db.flush()
            return lic, raw_code
    raise HTTPException(status_code=500, detail="Unable to generate a unique license code.")


@router.post("/api/admin/licenses/generate")
def admin_generate_licenses(
    body: AdminGenerateLicensesRequest,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    generated = []
    for _ in range(body.count):
        lic, raw_code = _create_single_license(
            db=db,
            admin=admin,
            credits_amount=body.credits_amount,
            plan_id=body.plan_id,
            prefix=body.prefix,
            notes=body.notes,
        )
        generated.append(
            {
                "id": lic.id,
                "code": raw_code,
                "code_masked": lic.code_masked,
                "credits_amount": lic.credits_amount,
                "status": lic.status,
                "expires": None,
                "created_at": lic.created_at,
            }
        )

    record_admin_audit(
        db=db,
        admin=admin,
        action="generate_licenses",
        target_type="license",
        target_id=generated[0]["id"] if generated else None,
        details={"count": len(generated), "credits_amount": body.credits_amount},
    )
    db.commit()
    return {"count": len(generated), "licenses": generated}


@router.get("/api/admin/licenses")
def admin_list_licenses(
    status_filter: str = Query(default=""),
    search: str = Query(default=""),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    q = select(License)
    cq = select(func.count()).select_from(License)
    if status_filter:
        q = q.where(License.status == status_filter)
        cq = cq.where(License.status == status_filter)
    if search.strip():
        pat = f"%{search.strip()}%"
        q = q.where(License.code_masked.ilike(pat) | License.notes.ilike(pat))
        cq = cq.where(License.code_masked.ilike(pat) | License.notes.ilike(pat))

    total = db.execute(cq).scalar_one()
    rows = (
        db.execute(q.order_by(License.created_at.desc()).offset((page - 1) * page_size).limit(page_size))
        .scalars()
        .all()
    )

    items = []
    for lic in rows:
        redemption = db.execute(
            select(LicenseRedemption, User)
            .join(User, User.id == LicenseRedemption.user_id)
            .where(LicenseRedemption.license_id == lic.id)
        ).first()
        items.append(
            {
                "id": lic.id,
                "code": decrypt_license_code(lic.code_encrypted) if lic.status == "active" else None,
                "code_masked": lic.code_masked,
                "credits_amount": lic.credits_amount,
                "status": lic.status,
                "notes": lic.notes,
                "expires": None,
                "redeemed_by_email": redemption[1].email if redemption else None,
                "redeemed_at": redemption[0].redeemed_at if redemption else None,
                "created_at": lic.created_at,
            }
        )
    return {"total": total, "page": page, "page_size": page_size, "items": items}


@router.post("/api/admin/licenses/{license_id}/revoke")
def admin_revoke_license(
    license_id: str,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    lic = db.get(License, license_id)
    if not lic:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="License not found.")
    if lic.status != "active":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Only active unused licenses can be revoked (current status: {lic.status}).",
        )
    lic.status = "revoked"
    lic.revoked_by_admin_id = admin.id
    lic.revoked_at = datetime.now(timezone.utc)
    record_admin_audit(
        db=db,
        admin=admin,
        action="revoke_license",
        target_type="license",
        target_id=lic.id,
        details={"code_masked": lic.code_masked},
    )
    db.commit()
    return {"id": lic.id, "status": lic.status}


@router.get("/api/admin/licenses/export/csv")
def admin_export_licenses_csv(
    status_filter: str = Query(default=""),
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    q = select(License).order_by(License.created_at.desc())
    if status_filter:
        q = q.where(License.status == status_filter)
    rows = db.execute(q).scalars().all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        ["license_id", "code_masked", "plaintext_code_if_active", "credits_amount", "status", "expires", "notes", "created_at"]
    )
    for lic in rows:
        plain = decrypt_license_code(lic.code_encrypted) if lic.status == "active" else ""
        writer.writerow(
            [
                lic.id,
                lic.code_masked,
                plain or "",
                lic.credits_amount,
                lic.status,
                "Never",
                lic.notes or "",
                lic.created_at.isoformat(),
            ]
        )

    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="quotedaily_licenses.csv"'},
    )


@router.post("/api/admin/licenses/{license_id}/send-email")
def admin_send_license_email(
    license_id: str,
    body: AdminSendLicenseEmailRequest,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
    email_client: BrevoEmailClient = Depends(get_brevo_email_client),
):
    """Send an active license code directly via Brevo transactional email."""
    lic = db.get(License, license_id)
    if not lic:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="License not found.")
    if lic.status != "active":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Only active unused licenses can be emailed (current status: {lic.status}).",
        )
    raw_code = decrypt_license_code(lic.code_encrypted)
    if not raw_code:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="License plaintext code unavailable.")

    recipient_email = str(body.email).strip().lower()
    recipient_name = body.full_name.strip() or recipient_email.split("@")[0]

    try:
        result = email_client.send_license_email(
            db=db,
            recipient_email=recipient_email,
            recipient_name=recipient_name,
            license_code=raw_code,
            credits_amount=lic.credits_amount,
            admin_notes=body.admin_notes,
        )
    except BrevoEmailError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

    record_admin_audit(
        db=db,
        admin=admin,
        action="send_license_email",
        target_type="license",
        target_id=lic.id,
        details={
            "email": recipient_email,
            "code_masked": lic.code_masked,
            "message_id": result.message_id,
        },
    )
    db.commit()
    return {
        "status": "sent",
        "license_id": lic.id,
        "recipient_email": recipient_email,
        "message_id": result.message_id,
        "subject": result.subject,
        "html_preview": result.html_content,
    }


# ---------------------------------------------------------------------------
# F. Redeem Request Management
# ---------------------------------------------------------------------------
@router.get("/api/admin/redeem-requests")
def admin_list_redeem_requests(
    status_filter: str = Query(default=""),
    search: str = Query(default=""),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    q = select(RedeemRequest)
    cq = select(func.count()).select_from(RedeemRequest)
    if status_filter:
        q = q.where(RedeemRequest.status == status_filter)
        cq = cq.where(RedeemRequest.status == status_filter)
    if search.strip():
        pat = f"%{search.strip()}%"
        q = q.where(RedeemRequest.email.ilike(pat) | RedeemRequest.full_name.ilike(pat))
        cq = cq.where(RedeemRequest.email.ilike(pat) | RedeemRequest.full_name.ilike(pat))

    total = db.execute(cq).scalar_one()
    rows = (
        db.execute(q.order_by(RedeemRequest.created_at.desc()).offset((page - 1) * page_size).limit(page_size))
        .scalars()
        .all()
    )
    items = []
    for r in rows:
        lic = db.get(License, r.generated_license_id) if r.generated_license_id else None
        items.append(
            {
                "id": r.id,
                "user_id": r.user_id,
                "full_name": r.full_name,
                "email": r.email,
                "requested_quantity": r.requested_quantity,
                "status": r.status,
                "admin_notes": r.admin_notes,
                "generated_license_id": r.generated_license_id,
                "generated_license_masked": lic.code_masked if lic else None,
                "generated_license_code": decrypt_license_code(lic.code_encrypted) if lic else None,
                "email_status": r.email_status or "not_sent",
                "email_message_id": r.email_message_id,
                "email_sent_at": r.email_sent_at,
                "email_error": r.email_error,
                "created_at": r.created_at,
                "updated_at": r.updated_at,
                "fulfilled_at": r.fulfilled_at,
            }
        )
    return {"total": total, "page": page, "page_size": page_size, "items": items}


@router.get("/api/admin/redeem-requests/{request_id}/email-preview")
def admin_preview_redeem_request_email(
    request_id: str,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Render the styled HTML email preview for a redeem request."""
    req = db.get(RedeemRequest, request_id)
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Redeem request not found.")

    lic = db.get(License, req.generated_license_id) if req.generated_license_id else None
    code = decrypt_license_code(lic.code_encrypted) if lic else None
    if not code:
        code = f"QD-PREVIEW-{req.requested_quantity:04d}-XXXX"
    credits = lic.credits_amount if lic else req.requested_quantity
    cfg = resolve_brevo_config(db)

    return {
        "request_id": req.id,
        "recipient_email": req.email,
        "recipient_name": req.full_name,
        "credits_amount": credits,
        "license_code": code,
        "is_placeholder_code": lic is None,
        "subject": render_license_email_subject(credits),
        "html_content": render_license_email_html(
            recipient_name=req.full_name,
            recipient_email=req.email,
            license_code=code,
            credits_amount=credits,
            request_id=req.id,
            admin_notes=req.admin_notes,
            sender_name=cfg.sender_name,
        ),
    }


@router.post("/api/admin/redeem-requests/{request_id}/action")
def admin_action_redeem_request(
    request_id: str,
    body: AdminRedeemRequestActionRequest,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
    email_client: BrevoEmailClient = Depends(get_brevo_email_client),
):
    req = db.get(RedeemRequest, request_id)
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Redeem request not found.")

    now = datetime.now(timezone.utc)
    generated_code: str | None = None
    generated_masked: str | None = None
    credits_for_email = req.requested_quantity
    email_subject: str | None = None
    email_html_preview: str | None = None

    if body.admin_notes.strip():
        req.admin_notes = body.admin_notes.strip()

    if body.action == "approve":
        req.status = "approved"
    elif body.action == "reject":
        req.status = "rejected"
    elif body.action == "generate_license":
        if req.generated_license_id:
            existing_lic = db.get(License, req.generated_license_id)
            if existing_lic:
                generated_code = decrypt_license_code(existing_lic.code_encrypted)
                generated_masked = existing_lic.code_masked
                credits_for_email = existing_lic.credits_amount
        else:
            qty = body.credits_amount or req.requested_quantity
            lic, raw_code = _create_single_license(
                db=db,
                admin=admin,
                credits_amount=qty,
                notes=f"Request {req.id} for {req.email}",
            )
            req.generated_license_id = lic.id
            if req.status == "pending":
                req.status = "approved"
            generated_code = raw_code
            generated_masked = lic.code_masked
            credits_for_email = lic.credits_amount

        if body.send_email and generated_code:
            try:
                send_res = email_client.send_license_email(
                    db=db,
                    recipient_email=req.email,
                    recipient_name=req.full_name,
                    license_code=generated_code,
                    credits_amount=credits_for_email,
                    request_id=req.id,
                    admin_notes=req.admin_notes,
                )
                req.email_status = "sent"
                req.email_message_id = send_res.message_id
                req.email_sent_at = now
                req.email_error = None
                req.status = "fulfilled"
                req.fulfilled_at = now
                email_subject = send_res.subject
                email_html_preview = send_res.html_content
            except BrevoEmailError as exc:
                req.email_status = "failed"
                req.email_error = str(exc)
    elif body.action == "send_email":
        if not req.generated_license_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Generate a license code before sending an email.",
            )
        existing_lic = db.get(License, req.generated_license_id)
        if not existing_lic:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Linked license not found.")
        if existing_lic.status == "revoked":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot email a revoked license code.",
            )
        generated_code = decrypt_license_code(existing_lic.code_encrypted)
        generated_masked = existing_lic.code_masked
        credits_for_email = existing_lic.credits_amount
        if not generated_code:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Plaintext license code unavailable for email delivery.",
            )

        try:
            send_res = email_client.send_license_email(
                db=db,
                recipient_email=req.email,
                recipient_name=req.full_name,
                license_code=generated_code,
                credits_amount=credits_for_email,
                request_id=req.id,
                admin_notes=req.admin_notes,
            )
        except BrevoEmailError as exc:
            req.email_status = "failed"
            req.email_error = str(exc)
            req.reviewed_by_admin_id = admin.id
            req.reviewed_at = now
            record_admin_audit(
                db=db,
                admin=admin,
                action="redeem_request_email_failed",
                target_type="redeem_request",
                target_id=req.id,
                details={"email": req.email, "error": str(exc)},
            )
            db.commit()
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

        req.email_status = "sent"
        req.email_message_id = send_res.message_id
        req.email_sent_at = now
        req.email_error = None
        if req.status in ("pending", "approved"):
            req.status = "fulfilled"
            req.fulfilled_at = now
        email_subject = send_res.subject
        email_html_preview = send_res.html_content
    elif body.action == "fulfill":
        req.status = "fulfilled"
        req.fulfilled_at = now
        if req.generated_license_id:
            existing_lic = db.get(License, req.generated_license_id)
            if existing_lic:
                generated_code = decrypt_license_code(existing_lic.code_encrypted)
                generated_masked = existing_lic.code_masked

    req.reviewed_by_admin_id = admin.id
    req.reviewed_at = now

    record_admin_audit(
        db=db,
        admin=admin,
        action=f"redeem_request_{body.action}",
        target_type="redeem_request",
        target_id=req.id,
        details={
            "email": req.email,
            "status": req.status,
            "license_id": req.generated_license_id,
            "email_status": req.email_status,
            "email_message_id": req.email_message_id,
        },
    )
    db.commit()
    db.refresh(req)

    return {
        "id": req.id,
        "status": req.status,
        "generated_license_id": req.generated_license_id,
        "generated_license_code": generated_code,
        "generated_license_masked": generated_masked,
        "email": req.email,
        "full_name": req.full_name,
        "requested_quantity": req.requested_quantity,
        "email_status": req.email_status or "not_sent",
        "email_message_id": req.email_message_id,
        "email_sent_at": req.email_sent_at,
        "email_error": req.email_error,
        "email_subject": email_subject,
        "email_html_preview": email_html_preview,
    }


# ---------------------------------------------------------------------------
# G. Notification & Application Settings Management
# ---------------------------------------------------------------------------
@router.post("/api/admin/notifications/send")
def admin_send_notification(
    body: AdminAnnouncementRequest,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Send FCM announcement or daily digest notification without invoking Gemini."""
    history = send_push_notification(
        db=db,
        notification_type=body.notification_type,
        title=body.title.strip(),
        body=body.body.strip(),
        target_user_id=body.target_user_id,
        sent_by_admin=admin,
    )
    record_admin_audit(
        db=db,
        admin=admin,
        action="send_notification",
        target_type="notification_history",
        target_id=history.id,
        details={"type": body.notification_type, "recipients": history.recipients_count},
    )
    db.commit()
    return {
        "id": history.id,
        "notification_type": history.notification_type,
        "delivery_status": history.delivery_status,
        "recipients_count": history.recipients_count,
        "success_count": history.success_count,
        "failure_count": history.failure_count,
        "created_at": history.created_at,
    }


@router.get("/api/admin/notifications/history")
def admin_notification_history(
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    rows = (
        db.execute(select(NotificationHistory).order_by(NotificationHistory.created_at.desc()).limit(100))
        .scalars()
        .all()
    )
    return [
        {
            "id": n.id,
            "notification_type": n.notification_type,
            "title": n.title,
            "body": n.body,
            "delivery_status": n.delivery_status,
            "recipients_count": n.recipients_count,
            "success_count": n.success_count,
            "failure_count": n.failure_count,
            "error_detail": n.error_detail,
            "created_at": n.created_at,
        }
        for n in rows
    ]


@router.get("/api/settings")
def get_application_settings(
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    rows = db.execute(select(ApplicationSetting)).scalars().all()
    return {
        r.key: {
            "value": mask_api_key(r.value) if r.key == "brevo_api_key" else r.value,
            "description": r.description,
            "updated_at": r.updated_at,
        }
        for r in rows
    }


@router.put("/api/settings")
def update_application_settings(
    body: AdminUpdateSettingsRequest,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    updates: dict[str, str] = {}
    if body.daily_notification_time_ist is not None:
        updates["daily_notification_time_ist"] = body.daily_notification_time_ist
    if body.daily_notifications_enabled is not None:
        updates["daily_notifications_enabled"] = "true" if body.daily_notifications_enabled else "false"
    if body.require_admin_approval_before_publish is not None:
        updates["require_admin_approval_before_publish"] = (
            "true" if body.require_admin_approval_before_publish else "false"
        )
    if body.daily_free_quota is not None:
        updates["daily_free_quota"] = str(body.daily_free_quota)
    if body.brevo_api_key is not None:
        cleaned_key = body.brevo_api_key.strip()
        if cleaned_key and "••••" not in cleaned_key:
            updates["brevo_api_key"] = cleaned_key
    if body.brevo_sender_email is not None:
        updates["brevo_sender_email"] = str(body.brevo_sender_email).strip().lower()
    if body.brevo_sender_name is not None:
        updates["brevo_sender_name"] = body.brevo_sender_name.strip() or "QuoteDaily"

    for k, v in updates.items():
        row = db.get(ApplicationSetting, k)
        if row:
            row.value = v
        else:
            db.add(ApplicationSetting(key=k, value=v))

    audit_details = {
        k: ("***updated***" if k == "brevo_api_key" else v) for k, v in updates.items()
    }
    record_admin_audit(
        db=db,
        admin=admin,
        action="update_settings",
        target_type="application_settings",
        details=audit_details,
    )
    db.commit()
    return {"status": "ok", "updated": audit_details}


@router.get("/api/admin/email/status")
def admin_brevo_email_status(
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    cfg = resolve_brevo_config(db)
    return {
        "configured": cfg.is_configured,
        "source": cfg.source,
        "sender_email": cfg.sender_email,
        "sender_name": cfg.sender_name,
        "api_key_masked": mask_api_key(cfg.api_key),
    }


@router.post("/api/admin/email/test")
def admin_send_test_brevo_email(
    body: AdminTestEmailRequest,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
    email_client: BrevoEmailClient = Depends(get_brevo_email_client),
):
    recipient_email = str(body.recipient_email).strip().lower()
    recipient_name = body.recipient_name.strip() or "QuoteDaily Admin"
    try:
        res = email_client.send_license_email(
            db=db,
            recipient_email=recipient_email,
            recipient_name=recipient_name,
            license_code="QD-TEST-0250-DEMO",
            credits_amount=250,
            admin_notes="This is a live Brevo HTML template test email from your QuoteDaily Admin Dashboard.",
        )
    except BrevoEmailError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

    record_admin_audit(
        db=db,
        admin=admin,
        action="send_test_brevo_email",
        target_type="email",
        details={"recipient_email": recipient_email, "message_id": res.message_id},
    )
    db.commit()
    return {
        "status": "sent",
        "recipient_email": recipient_email,
        "message_id": res.message_id,
        "subject": res.subject,
        "html_preview": res.html_content,
    }


@router.get("/api/admin/audit-logs")
def admin_list_audit_logs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=30, ge=1, le=100),
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    total = db.execute(select(func.count()).select_from(AdminAuditLog)).scalar_one()
    rows = (
        db.execute(
            select(AdminAuditLog)
            .order_by(AdminAuditLog.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "id": a.id,
                "admin_email": a.admin_email,
                "action": a.action,
                "target_type": a.target_type,
                "target_id": a.target_id,
                "details_json": a.details_json,
                "created_at": a.created_at,
            }
            for a in rows
        ],
    }
