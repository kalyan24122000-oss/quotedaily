"""License redemption, license plans, and redeem code request routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.security import limit_requests
from app.db.models import License, LicensePlan, RedeemRequest, User
from app.db.session import get_db
from app.schemas.schemas import (
    CreateRedeemRequestBody,
    RedeemCodeRequest,
    RedeemCodeResponse,
    RedeemRequestOut,
)
from app.services.quota_service import redeem_license_code

router = APIRouter(tags=["Licenses & Redemption"])


@router.get("/api/licenses/plans")
def list_public_license_plans(db: Session = Depends(get_db)):
    plans = (
        db.execute(
            select(LicensePlan)
            .where(LicensePlan.is_active.is_(True))
            .order_by(LicensePlan.credits_amount.asc())
        )
        .scalars()
        .all()
    )
    return [
        {
            "id": p.id,
            "name": p.name,
            "credits_amount": p.credits_amount,
            "description": p.description,
            "expires": None,
        }
        for p in plans
    ]


@router.post(
    "/api/redeem",
    response_model=RedeemCodeResponse,
    dependencies=[Depends(limit_requests("redeem_code", max_requests=20, window_seconds=60))],
)
def redeem_code(
    body: RedeemCodeRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    lic, balance, _tx = redeem_license_code(db, user, body.code)
    return RedeemCodeResponse(
        success=True,
        message=f"Successfully redeemed {lic.credits_amount} permanent quotation credits.",
        credits_granted=lic.credits_amount,
        remaining_balance=balance,
        license_masked=lic.code_masked,
        expires=None,
    )


@router.post(
    "/api/redeem-requests",
    response_model=RedeemRequestOut,
    dependencies=[Depends(limit_requests("redeem_request", max_requests=15, window_seconds=60))],
)
def submit_redeem_request(
    body: CreateRedeemRequestBody,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Submit a request for a redeem code. Does NOT grant credits automatically."""
    req = RedeemRequest(
        user_id=user.id,
        full_name=body.full_name.strip()[:120],
        email=str(body.email).strip().lower(),
        requested_quantity=body.requested_quantity,
        status="pending",
    )
    db.add(req)
    db.commit()
    db.refresh(req)
    return RedeemRequestOut(
        id=req.id,
        user_id=req.user_id,
        full_name=req.full_name,
        email=req.email,
        requested_quantity=req.requested_quantity,
        status=req.status,
        admin_notes=req.admin_notes,
        generated_license_id=req.generated_license_id,
        generated_license_masked=None,
        created_at=req.created_at,
        updated_at=req.updated_at,
    )


@router.get("/api/redeem-requests", response_model=list[RedeemRequestOut])
def list_user_redeem_requests(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.execute(
            select(RedeemRequest)
            .where((RedeemRequest.user_id == user.id) | (RedeemRequest.email == user.email))
            .order_by(RedeemRequest.created_at.desc())
        )
        .scalars()
        .all()
    )
    result: list[RedeemRequestOut] = []
    for req in rows:
        masked = None
        if req.generated_license_id:
            lic = db.get(License, req.generated_license_id)
            masked = lic.code_masked if lic else None
        result.append(
            RedeemRequestOut(
                id=req.id,
                user_id=req.user_id,
                full_name=req.full_name,
                email=req.email,
                requested_quantity=req.requested_quantity,
                status=req.status,
                admin_notes=req.admin_notes,
                generated_license_id=req.generated_license_id,
                generated_license_masked=masked,
                created_at=req.created_at,
                updated_at=req.updated_at,
            )
        )
    return result
