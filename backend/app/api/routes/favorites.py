"""User favorite quotations routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.models import Favorite, Quotation, User
from app.db.session import get_db
from app.schemas.schemas import QuotationOut
from app.services.serializers import serialize_quotations

router = APIRouter(prefix="/api/favorites", tags=["Favorites"])


@router.get("", response_model=list[QuotationOut])
def list_favorites(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.execute(
            select(Quotation)
            .join(Favorite, Favorite.quotation_id == Quotation.id)
            .where(Favorite.user_id == user.id)
            .order_by(Favorite.created_at.desc())
        )
        .scalars()
        .all()
    )
    return serialize_quotations(db, user, rows)


@router.post("/{quotation_id}")
def add_favorite(
    quotation_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    quote = db.get(Quotation, quotation_id)
    if not quote:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quotation not found.")

    existing = db.execute(
        select(Favorite).where(Favorite.user_id == user.id, Favorite.quotation_id == quotation_id)
    ).scalar_one_or_none()
    if not existing:
        db.add(Favorite(user_id=user.id, quotation_id=quotation_id))
        db.commit()
    return {"quotation_id": quotation_id, "is_favorite": True}


@router.delete("/{quotation_id}")
def remove_favorite(
    quotation_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    existing = db.execute(
        select(Favorite).where(Favorite.user_id == user.id, Favorite.quotation_id == quotation_id)
    ).scalar_one_or_none()
    if existing:
        db.delete(existing)
        db.commit()
    return {"quotation_id": quotation_id, "is_favorite": False}
