"""알림 API (03-api-spec 6-9 ~ 6-11)."""
from flask import Blueprint, g, request

from ..common import db, timeutil
from ..common.auth import user_required
from ..common.errors import ApiError, Validator, ok
from ..common.http import body
from .service import notification_out

user_bp = Blueprint("notifications", __name__)


# 9. 알림 목록
@user_bp.get("/notifications")
@user_required
def list_notifications():
    sql = (
        "SELECT n.id, n.type, n.title, n.message, n.feeding_id, n.is_read, n.created_at, "
        "f.eat_ended_at AS f_eat_ended_at, f.eaten_g AS f_eaten_g "
        "FROM notifications n LEFT JOIN feedings f ON f.id = n.feeding_id WHERE n.user_id = %s"
    )
    args = [g.user_id]
    unread = request.args.get("unread")
    if unread is not None and unread not in ("true", "false"):
        raise ApiError(400, "VALIDATION_ERROR", "unread는 true 또는 false입니다.",
                       [{"field": "unread", "reason": "true 또는 false"}])
    if unread == "true":
        sql += " AND n.is_read = 0"
    since = request.args.get("since")
    if since:
        try:
            since_dt = timeutil.parse_iso(since)
        except ValueError:
            raise ApiError(400, "VALIDATION_ERROR", "since 시각 형식이 올바르지 않습니다.",
                           [{"field": "since", "reason": "시각 형식이 아님"}])
        sql += " AND n.created_at > %s"
        args.append(since_dt)
    sql += " ORDER BY n.created_at DESC, n.id DESC"
    rows = db.query(sql, args)
    return ok({"items": [notification_out(r) for r in rows]})


# 10. 알림 읽음 처리
@user_bp.post("/notifications/<int:notification_id>/read")
@user_required
def read_notification(notification_id):
    row = db.one("SELECT id, user_id FROM notifications WHERE id = %s", (notification_id,))
    if not row:
        raise ApiError(404, "NOT_FOUND", "없는 알림입니다.")
    if row["user_id"] != g.user_id:
        raise ApiError(403, "FORBIDDEN", "다른 보호자의 알림입니다.")
    db.execute("UPDATE notifications SET is_read = 1 WHERE id = %s", (notification_id,))
    return ok({"id": notification_id, "is_read": True})


# 11. 웹 푸시 구독 등록 (MVP 이후) — 자리만 둔다. 저장하지 않는다.
@user_bp.post("/push-subscriptions")
@user_required
def push_subscriptions():
    v = Validator(body())
    v.string("endpoint")
    keys = v.body.get("keys")
    if not isinstance(keys, dict):
        v.fail("keys", "필수값")
    else:
        for k in ("p256dh", "auth"):
            if not isinstance(keys.get(k), str) or not keys.get(k):
                v.fail(f"keys.{k}", "필수값")
    v.check()
    raise ApiError(501, "NOT_IMPLEMENTED", "웹 푸시는 MVP 이후에 제공됩니다.")
