"""Backend notification publishing for Android WorkManager sync (no Gemini calls, no Firebase)."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Admin, NotificationHistory, NotificationPreference, User


def send_push_notification(
    db: Session,
    notification_type: str,
    title: str,
    body: str,
    target_user_id: str | None = None,
    sent_by_admin: Admin | None = None,
    data_payload: dict[str, str] | None = None,
) -> NotificationHistory:
    """Publish a notification into NotificationHistory for Android WorkManager sync.

    Never invokes Gemini API and requires no Firebase credentials.
    """
    query = select(User).where(User.is_blocked.is_(False))
    if target_user_id:
        query = query.where(User.id == target_user_id)

    users = db.execute(query).scalars().all()
    eligible_count = 0

    for u in users:
        pref = db.execute(
            select(NotificationPreference).where(NotificationPreference.user_id == u.id)
        ).scalar_one_or_none()
        if pref:
            if notification_type == "daily_digest" and not pref.daily_enabled:
                continue
            if notification_type == "announcement" and not pref.announcements_enabled:
                continue
        eligible_count += 1

    history = NotificationHistory(
        notification_type=notification_type,
        title=title,
        body=body,
        target_user_id=target_user_id,
        sent_by_admin_id=sent_by_admin.id if sent_by_admin else None,
        delivery_status="sent",
        recipients_count=eligible_count,
        success_count=eligible_count,
        failure_count=0,
        error_detail=None,
    )
    db.add(history)
    db.commit()
    db.refresh(history)
    return history
