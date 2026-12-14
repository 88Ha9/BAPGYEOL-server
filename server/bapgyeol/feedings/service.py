"""급식 기록 응답 모양과 하루 요약."""
from ..common import db, timeutil
from ..settings.service import get_settings

FEEDING_COLUMNS = (
    "id, device_id, trigger_type, requested_at, result, reject_reason, target_g, dispensed_g, "
    "eat_started_at, eat_ended_at, eaten_g, left_g"
)


def feed_request_out(row):
    allowed = row["result"] != "rejected"
    return {
        "allowed": allowed,
        "feeding_id": row["id"],
        "amount_g": row["target_g"] if allowed else None,
        "reason": row["reject_reason"] if not allowed else None,
    }


def feeding_out(row):
    return {
        "id": row["id"],
        "trigger": row["trigger_type"],
        "requested_at": timeutil.to_iso(row["requested_at"]),
        "result": row["result"],
        "reject_reason": row["reject_reason"],
        "target_g": row["target_g"],
        "dispensed_g": row["dispensed_g"],
        "eat_started_at": timeutil.to_iso(row["eat_started_at"]),
        "eat_ended_at": timeutil.to_iso(row["eat_ended_at"]),
        "eaten_g": row["eaten_g"],
        "left_g": row["left_g"],
    }


def day_summary(device_id, day):
    start, end = timeutil.day_range(day)
    agg = db.one(
        "SELECT COUNT(*) AS meal_count, COALESCE(SUM(dispensed_g), 0) AS total_dispensed_g, "
        "COALESCE(SUM(eaten_g), 0) AS total_eaten_g FROM feedings "
        "WHERE device_id = %s AND result = 'done' AND requested_at >= %s AND requested_at < %s",
        (device_id, start, end),
    )
    last = db.one(
        "SELECT eat_ended_at, eaten_g FROM feedings "
        "WHERE device_id = %s AND result = 'done' AND eat_ended_at IS NOT NULL "
        "AND requested_at >= %s AND requested_at < %s "
        "ORDER BY eat_ended_at DESC, id DESC LIMIT 1",
        (device_id, start, end),
    )
    settings = get_settings(device_id)
    return {
        "date": day.isoformat(),
        "meal_count": int(agg["meal_count"]),
        "total_dispensed_g": int(agg["total_dispensed_g"]),
        "total_eaten_g": int(agg["total_eaten_g"]),
        "daily_max_g": settings["daily_max_g"] if settings else None,
        "last_meal": (
            {"eat_ended_at": timeutil.to_iso(last["eat_ended_at"]), "eaten_g": last["eaten_g"]}
            if last else None
        ),
    }
