import json
import logging
from urllib.request import Request, urlopen

from pywebpush import WebPushException, webpush
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import PushSubscription, Role, User

logger = logging.getLogger(__name__)


def send_alert_notifications(db: Session, title: str, message: str) -> None:
    """库存已经提交后尽力通知；任何通知故障都不能影响库存结果。"""
    settings = get_settings()
    payload = json.dumps({"title": title, "body": message}, ensure_ascii=False)
    if settings.vapid_private_key and settings.vapid_subject:
        subscriptions = db.execute(
            select(PushSubscription)
            .join(User, User.id == PushSubscription.user_id)
            .where(User.role == Role.ADMIN, User.active.is_(True))
        ).scalars()
        for item in subscriptions:
            try:
                webpush(
                    subscription_info={
                        "endpoint": item.endpoint,
                        "keys": {"p256dh": item.p256dh, "auth": item.auth},
                    },
                    data=payload,
                    vapid_private_key=settings.vapid_private_key,
                    vapid_claims={"sub": settings.vapid_subject},
                    ttl=300,
                )
            except WebPushException:
                logger.exception("Web Push 发送失败：subscription=%s", item.id)
    if settings.alert_webhook_url:
        try:
            request = Request(
                settings.alert_webhook_url,
                data=payload.encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            urlopen(request, timeout=5).close()
        except OSError:
            logger.exception("预警 webhook 发送失败")
