"""User profile, balance, history, and FCM token routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.models import CreditTransaction, License, LicenseRedemption, User
from app.db.session import get_db
from app.schemas.schemas import (
    CreditTransactionOut,
    FcmTokenRequest,
    LicenseRedemptionHistoryOut,
    UpdateProfileRequest,
    UserSummary,
)
from app.services.serializers import build_user_summary

router = APIRouter(prefix="/api/users", tags=["Users"])


@router.get("/me", response_model=UserSummary)
def get_me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return build_user_summary(db, user)


@router.patch("/me", response_model=UserSummary)
def update_profile(
    body: UpdateProfileRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user.full_name = body.full_name.strip()[:120]
    db.commit()
    db.refresh(user)
    return build_user_summary(db, user)


@router.post("/me/fcm-token")
def register_fcm_token(
    body: FcmTokenRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user.fcm_token = body.fcm_token.strip()
    db.commit()
    return {"status": "ok", "message": "FCM token registered."}


@router.get("/me/credit-transactions", response_model=list[CreditTransactionOut])
def get_credit_transactions(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.execute(
            select(CreditTransaction)
            .where(CreditTransaction.user_id == user.id)
            .order_by(CreditTransaction.created_at.desc())
            .limit(200)
        )
        .scalars()
        .all()
    )
    return [
        CreditTransactionOut(
            id=tx.id,
            transaction_type=tx.transaction_type,
            delta=tx.delta,
            balance_after=tx.balance_after,
            license_id=tx.license_id,
            quotation_id=tx.quotation_id,
            description=tx.description,
            created_at=tx.created_at,
        )
        for tx in rows
    ]


@router.get("/me/license-history", response_model=list[LicenseRedemptionHistoryOut])
def get_license_history(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(LicenseRedemption, License)
        .join(License, License.id == LicenseRedemption.license_id)
        .where(LicenseRedemption.user_id == user.id)
        .order_by(LicenseRedemption.redeemed_at.desc())
    ).all()
    return [
        LicenseRedemptionHistoryOut(
            id=red.id,
            license_id=red.license_id,
            code_masked=lic.code_masked,
            credits_granted=red.credits_granted,
            redeemed_at=red.redeemed_at,
        )
        for red, lic in rows
    ]
