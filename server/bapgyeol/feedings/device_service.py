"""급식기가 보낸 요청·보고를 처리한다. 입력 검사는 routes_device가 하고, 여기서는 규칙과 DB만 다룬다."""
import logging

import pymysql

from ..common import db, timeutil
from ..common.errors import ApiError
from ..notifications.service import create_notification, meal_message
from ..accounts.service import pet_name_of
from ..settings.service import get_settings
from ..status.service import set_device_status
from .rules import close_stale_feedings, decide_reject_reason
from .service import feed_request_out

log = logging.getLogger("bapgyeol.feedings")


def _lock_device(device_id):
    """같은 급식기의 요청·보고가 동시에 들어와도 검사가 꼬이지 않도록 기기 줄을 잠근다."""
    db.one("SELECT id FROM devices WHERE id = %s FOR UPDATE", (device_id,))


def _get_own_feeding(device_id, feeding_id):
    row = db.one(
        "SELECT id, device_id, result, target_g, dispensed_g FROM feedings WHERE id = %s FOR UPDATE",
        (feeding_id,),
    )
    if not row or row["device_id"] != device_id:
        raise ApiError(404, "NOT_FOUND", "없는 기록입니다.")
    return row


def request_feeding(device_id, trigger, requested_at, local_id, local_reason):
    _lock_device(device_id)
    existing = db.one(
        "SELECT id, result, target_g, reject_reason FROM feedings WHERE device_id = %s AND local_id = %s",
        (device_id, local_id),
    )
    if existing:  # 같은 요청이 다시 왔다: 새로 기록하지 않고 처음 결과를 돌려준다
        return feed_request_out(existing)

    close_stale_feedings(device_id)
    settings = get_settings(device_id)
    reason = decide_reject_reason(device_id, requested_at, local_reason, settings)
    if reason is None:
        result, target = "in_progress", settings["per_meal_g"]
    else:
        result, target = "rejected", None
    now = timeutil.now()
    try:
        fid, _ = db.execute(
            "INSERT INTO feedings (device_id, local_id, trigger_type, requested_at, result, reject_reason, "
            "target_g, created_at, updated_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (device_id, local_id, trigger, requested_at, result, reason, target, now, now),
        )
    except pymysql.err.IntegrityError:
        raise ApiError(409, "CONFLICT", "이미 처리된 요청입니다.")
    return {
        "allowed": reason is None,
        "feeding_id": fid,
        "amount_g": target,
        "reason": reason,
    }


def record_dispense(device_id, user_id, feeding_id, result, before, after, dispensed, fail_reason):
    is_ok = result == "ok"
    _lock_device(device_id)
    close_stale_feedings(device_id)
    row = _get_own_feeding(device_id, feeding_id)
    if row["result"] != "in_progress" or row["dispensed_g"] is not None:
        raise ApiError(409, "CONFLICT", "이미 보고된 기록입니다.")

    if is_ok:
        db.execute(
            "UPDATE feedings SET tank_before_g = %s, tank_after_g = %s, dispensed_g = %s, updated_at = %s "
            "WHERE id = %s",
            (before, after, dispensed, timeutil.now(), feeding_id),
        )
    else:
        db.execute(
            "UPDATE feedings SET result = 'failed', fail_reason = %s, tank_before_g = %s, tank_after_g = %s, "
            "dispensed_g = %s, updated_at = %s WHERE id = %s",
            (fail_reason, before, after, dispensed, timeutil.now(), feeding_id),
        )
        create_notification(
            user_id, "DISPENSE_FAILED", "배출 실패",
            "사료가 나오지 않아 급식을 멈췄어요. 사료통을 확인해 주세요.", feeding_id,
        )
        # 해결될 때까지 급식은 멈춘다 (기기 상태는 error)
        set_device_status(device_id, "error", "DISPENSE_FAILED")
    return {"feeding_id": feeding_id, "result": "ok" if is_ok else "failed"}


def record_meal(device_id, user_id, feeding_id, reported_eaten, left, started, ended):
    _lock_device(device_id)
    close_stale_feedings(device_id)
    row = _get_own_feeding(device_id, feeding_id)
    if row["result"] != "in_progress":
        raise ApiError(409, "CONFLICT", "이미 처리된 기록입니다.")
    if row["dispensed_g"] is None:
        raise ApiError(409, "CONFLICT", "배출 결과가 먼저 보고되어야 합니다.")
    # 먹은 양 = 나간 양 − 회수한 양 (서버가 계산한다. 음수면 0)
    eaten = max(0, row["dispensed_g"] - left)
    if reported_eaten is not None and reported_eaten != eaten:
        log.warning(
            "feeding %s: 기기가 보낸 eaten_g=%s, 서버 계산값=%s (dispensed_g=%s, left_g=%s) → 서버 값 저장",
            feeding_id, reported_eaten, eaten, row["dispensed_g"], left,
        )
    # 안 먹고 회수한 경우(먹은 양 0)에만 식사 시작 시각을 비울 수 있다
    if eaten > 0 and started is None:
        raise ApiError(400, "VALIDATION_ERROR", "식사 시작 시각이 필요합니다.",
                       [{"field": "eat_started_at", "reason": "필수값"}])

    db.execute(
        "UPDATE feedings SET result = 'done', eat_started_at = %s, eat_ended_at = %s, eaten_g = %s, "
        "left_g = %s, updated_at = %s WHERE id = %s",
        (started, ended, eaten, left, timeutil.now(), feeding_id),
    )
    nid = create_notification(
        user_id, "MEAL_DONE", "식사 완료", meal_message(ended, eaten, pet_name_of(user_id)), feeding_id,
    )
    return {"feeding_id": feeding_id, "notification_id": nid}
