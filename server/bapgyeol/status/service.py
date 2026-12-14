"""급식기 상태 저장과 응답 모양."""
from flask import current_app

from ..common import db, timeutil


def set_device_status(device_id, state, error_code):
    db.execute(
        "INSERT INTO device_status (device_id, state, error_code, last_seen_at) VALUES (%s, %s, %s, %s) "
        "ON DUPLICATE KEY UPDATE state = VALUES(state), error_code = VALUES(error_code), "
        "last_seen_at = VALUES(last_seen_at)",
        (device_id, state, error_code, timeutil.now()),
    )


def status_out(row):
    """마지막 보고가 ONLINE_WINDOW_SEC(30초) 안이면 online."""
    if row is None:
        return {"online": False, "last_seen_at": None, "state": None, "error_code": None}
    age = (timeutil.now() - row["last_seen_at"]).total_seconds()
    return {
        "online": age <= current_app.config["ONLINE_WINDOW_SEC"],
        "last_seen_at": timeutil.to_iso(row["last_seen_at"]),
        "state": row["state"],
        "error_code": row["error_code"],
    }
