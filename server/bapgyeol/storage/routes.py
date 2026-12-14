"""사료통 상태 API (03-api-spec 6-12, 7-6)."""
from flask import Blueprint, g

from ..common import db, timeutil
from ..common.auth import device_required, user_required
from ..common.errors import Validator, ok
from ..common.http import body, require_device
from .service import storage_out

user_bp = Blueprint("storage_user", __name__)
device_bp = Blueprint("storage_device", __name__)


# 17. 사료통 상태 보기
@user_bp.get("/storage")
@user_required
def get_storage():
    row = db.one(
        "SELECT temperature_c, humidity_pct, tank_weight_g, measured_at FROM sensor_readings "
        "WHERE device_id = %s ORDER BY measured_at DESC, id DESC LIMIT 1",
        (require_device(),),
    )
    return ok(storage_out(row))


# 18. 사료통 상태 보고 (급식기가 1분마다)
@device_bp.post("/storage")
@device_required
def report_storage():
    v = Validator(body())
    temp = v.number("temperature_c")
    hum = v.number("humidity_pct")
    tank = v.integer("tank_weight_g", min_value=0)
    measured_at = v.datetime("measured_at")
    if temp is not None and not -99.9 <= temp <= 999.9:
        v.fail("temperature_c", "범위를 벗어남")
    if hum is not None and not 0 <= hum <= 100:
        v.fail("humidity_pct", "0~100 사이가 아님")
    v.check()
    now = timeutil.now()
    db.execute(
        "INSERT INTO sensor_readings (device_id, temperature_c, humidity_pct, tank_weight_g, measured_at, "
        "created_at) VALUES (%s, %s, %s, %s, %s, %s)",
        (g.device_id, round(temp, 1), round(hum, 1), tank, measured_at, now),
    )
    return ok({"received_at": timeutil.to_iso(now)})
