"""사료통 상태 응답 모양."""
from flask import current_app

from ..common import timeutil


def storage_out(row):
    """온도 30°C 이상이면 HIGH_TEMP, 아니고 습도 65% 이상이면 HIGH_HUMIDITY."""
    if row is None:
        return None
    temp = float(row["temperature_c"])
    hum = float(row["humidity_pct"])
    warning = None
    if temp >= current_app.config["HIGH_TEMP_C"]:
        warning = "HIGH_TEMP"
    elif hum >= current_app.config["HIGH_HUMIDITY_PCT"]:
        warning = "HIGH_HUMIDITY"
    return {
        "temperature_c": temp,
        "humidity_pct": hum,
        "remaining_g": row["tank_weight_g"],
        "measured_at": timeutil.to_iso(row["measured_at"]),
        "warning": warning,
    }
