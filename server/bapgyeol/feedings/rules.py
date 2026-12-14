"""급식 규칙 (04-db-design 6)."""
from datetime import timedelta

from flask import current_app

from ..common import db, timeutil

ACTIVE = ("in_progress", "done")  # 오늘 준 양·급식 간격 계산에 들어가는 결과


def close_stale_feedings(device_id):
    """요청 후 40분이 지나도 식사 결과가 없는 in_progress 기록을 done으로 닫는다.
    강아지가 갈 때까지 회수를 미루므로, 급식기가 켜져 있고 식사 중·회수 중이면 닫지 않는다.
    식사 끝 시각과 먹은 양은 비우고, 알림은 만들지 않는다.
    따로 도는 작업 없이, 급식 요청·보고와 기록 조회 때 먼저 부른다."""
    now = timeutil.now()
    limit = now - timedelta(minutes=current_app.config["MEAL_CLOSE_MIN"])
    online_since = now - timedelta(seconds=current_app.config["ONLINE_WINDOW_SEC"])
    db.execute(
        "UPDATE feedings SET result = 'done', eat_ended_at = NULL, eaten_g = NULL "
        "WHERE device_id = %s AND result = 'in_progress' AND requested_at <= %s "
        "AND NOT EXISTS (SELECT 1 FROM device_status s WHERE s.device_id = feedings.device_id "
        "AND s.state IN ('eating','retrieving') AND s.last_seen_at >= %s)",
        (device_id, limit, online_since),
    )


def given_on_day(device_id, day):
    """오늘 준 양: in_progress·done 기록의 dispensed_g 합. 배출 전이면 target_g."""
    start, end = timeutil.day_range(day)
    row = db.one(
        "SELECT COALESCE(SUM(COALESCE(dispensed_g, target_g, 0)), 0) AS total FROM feedings "
        "WHERE device_id = %s AND result IN ('in_progress','done') "
        "AND requested_at >= %s AND requested_at < %s",
        (device_id, start, end),
    )
    return int(row["total"])


def decide_reject_reason(device_id, requested_at, local_reject_reason, settings):
    """거절 이유를 돌려준다. 허용이면 None.
    순서: 기기가 직접 거절 → 설정 없음 → 식사 중 → 하루 총량 → 간격 부족."""
    if local_reject_reason:
        return local_reject_reason
    if settings is None:
        return "NOT_CONFIGURED"
    eating = db.one(
        "SELECT id FROM feedings WHERE device_id = %s AND result = 'in_progress' LIMIT 1",
        (device_id,),
    )
    if eating:
        return "EATING"
    if given_on_day(device_id, requested_at.date()) + settings["per_meal_g"] > settings["daily_max_g"]:
        return "DAILY_LIMIT"
    last = db.one(
        "SELECT requested_at FROM feedings WHERE device_id = %s AND result IN ('in_progress','done') "
        "ORDER BY requested_at DESC, id DESC LIMIT 1",
        (device_id,),
    )
    if last and requested_at < last["requested_at"] + timedelta(minutes=settings["min_interval_min"]):
        return "TOO_SOON"
    return None
