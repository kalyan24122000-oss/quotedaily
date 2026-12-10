"""User notification preferences and notification history routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.models import NotificationHistory, NotificationPreference, User
from app.db.session import get_db
from app.schemas.schemas import (
    NotificationHistoryOut,
    NotificationPreferencesOut,
    UpdateNotificationPreferencesRequest,
)

router = APIRouter(prefix="/api/notifications", tags=["Notifications"])


def _get_or_create_pref(db: Session, user_id: str) -> NotificationPreference:
    pref = db.execute(
        select(NotificationPreference).where(NotificationPreference.user_id == user_id)
    ).scalar_one_or_none()
    if pref:
        return pref
    pref = NotificationPreference(user_id=user_id)
    db.add(pref)
    db.commit()
    db.refresh(pref)
    return pref


@router.get("/preferences", response_model=NotificationPreferencesOut)
def get_preferences(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pref = _get_or_create_pref(db, user.id)
    return NotificationPreferencesOut(
        daily_enabled=pref.daily_enabled,
        announcements_enabled=pref.announcements_enabled,
        preferred_time_ist=pref.preferred_time_ist,
        updated_at=pref.updated_at,
    )


@router.put("/preferences", response_model=NotificationPreferencesOut)
def update_preferences(
    body: UpdateNotificationPreferencesRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pref = _get_or_create_pref(db, user.id)
    pref.daily_enabled = body.daily_enabled
    pref.announcements_enabled = body.announcements_enabled
    pref.preferred_time_ist = body.preferred_time_ist
    db.commit()
    db.refresh(pref)
    return NotificationPreferencesOut(
        daily_enabled=pref.daily_enabled,
        announcements_enabled=pref.announcements_enabled,
        preferred_time_ist=pref.preferred_time_ist,
        updated_at=pref.updated_at,
    )


@router.get("/history", response_model=list[NotificationHistoryOut])
def list_user_notifications(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.execute(
            select(NotificationHistory)
            .where(
                (NotificationHistory.target_user_id.is_(None))
                | (NotificationHistory.target_user_id == user.id)
            )
            .order_by(NotificationHistory.created_at.desc())
            .limit(100)
        )
        .scalars()
        .all()
    )
    return [
        NotificationHistoryOut(
            id=n.id,
            notification_type=n.notification_type,
            title=n.title,
            body=n.body,
            delivery_status=n.delivery_status,
            recipients_count=n.recipients_count,
            success_count=n.success_count,
            failure_count=n.failure_count,
            created_at=n.created_at,
        )
        for n in rows
    ]
