"""User & Admin authentication routes."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import create_access_token, limit_requests, verify_password
from app.db.models import Admin, NotificationPreference, RedeemedBalance, User
from app.db.session import get_db
from app.schemas.schemas import (
    AdminLoginRequest,
    AdminLoginResponse,
    EmailLoginRequest,
    EmailLoginResponse,
)
from app.services.serializers import build_user_summary

router = APIRouter(prefix="/api/auth", tags=["Authentication"])

EMAIL_AUTH_DISCLOSURE = (
    "Email-only login identifies your account by email address without OTP, password, or external email verification. "
    "Possession of an email address here is not proof of email ownership."
)


@router.post(
    "/login",
    response_model=EmailLoginResponse,
    dependencies=[Depends(limit_requests("user_login", max_requests=30, window_seconds=60))],
)
def email_login(body: EmailLoginRequest, db: Session = Depends(get_db)):
    normalized_email = str(body.email).strip().lower()
    user = db.execute(select(User).where(User.email == normalized_email)).scalar_one_or_none()
    is_new_user = False

    if user:
        if user.is_blocked:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This account has been blocked by an administrator.",
            )
        if body.full_name.strip() and not user.full_name:
            user.full_name = body.full_name.strip()[:120]
        user.last_active_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(user)
    else:
        is_new_user = True
        default_name = body.full_name.strip()[:120] or normalized_email.split("@")[0]
        user = User(
            email=normalized_email,
            full_name=default_name,
            last_active_at=datetime.now(timezone.utc),
        )
        db.add(user)
        try:
            db.flush()
            db.add(RedeemedBalance(user_id=user.id, balance=0, total_granted=0, total_consumed=0))
            db.add(NotificationPreference(user_id=user.id))
            db.commit()
            db.refresh(user)
        except IntegrityError:
            db.rollback()
            user = db.execute(select(User).where(User.email == normalized_email)).scalar_one()
            is_new_user = False

    token = create_access_token(
        subject=user.id,
        role="user",
        extra_claims={"email": user.email},
    )
    return EmailLoginResponse(
        access_token=token,
        is_new_user=is_new_user,
        auth_disclosure=EMAIL_AUTH_DISCLOSURE,
        user=build_user_summary(db, user),
    )


@router.post(
    "/admin/login",
    response_model=AdminLoginResponse,
    dependencies=[Depends(limit_requests("admin_login", max_requests=15, window_seconds=60))],
)
def admin_login(body: AdminLoginRequest, db: Session = Depends(get_db)):
    email = str(body.email).strip().lower()
    admin = db.execute(select(Admin).where(Admin.email == email)).scalar_one_or_none()
    if not admin or not admin.is_active or not verify_password(body.password, admin.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid administrator credentials.",
        )
    admin.last_login_at = datetime.now(timezone.utc)
    db.commit()
    token = create_access_token(
        subject=admin.id,
        role="admin",
        extra_claims={"email": admin.email},
    )
    return AdminLoginResponse(
        access_token=token,
        admin_id=admin.id,
        email=admin.email,
        full_name=admin.full_name,
    )
