"""급식 설정 읽기와 응답 모양."""
from ..common import db, timeutil


def get_settings(device_id):
    return db.one(
        "SELECT daily_max_g, per_meal_g, min_interval_min, updated_at "
        "FROM feeding_settings WHERE device_id = %s",
        (device_id,),
    )


def is_demo_device(device_id):
    """연결된 계정이 시연용이면 True. 연결된 계정이 없으면 False"""
    row = db.one(
        "SELECT u.demo_mode FROM devices d JOIN users u ON u.id = d.user_id WHERE d.id = %s", (device_id,))
    return bool(row and row["demo_mode"])


def settings_out(row):
    """설정 전이면 None (응답은 200 + data null)."""
    if row is None:
        return None
    return {
        "daily_max_g": row["daily_max_g"],
        "per_meal_g": row["per_meal_g"],
        "min_interval_min": row["min_interval_min"],
        "updated_at": timeutil.to_iso(row["updated_at"]),
    }
