"""급식 설정 API (03-api-spec 6-3, 6-4, 7-1)."""
from flask import Blueprint, g

from ..common import db, timeutil
from ..common.auth import device_required, user_required
from ..common.errors import Validator, ok
from ..common.http import body, require_device
from .service import get_settings, is_demo_device, settings_out

user_bp = Blueprint("settings_user", __name__)
device_bp = Blueprint("settings_device", __name__)


# 3. 급식 설정 보기
@user_bp.get("/settings")
@user_required
def user_get_settings():
    return ok(settings_out(get_settings(require_device())))


# 4. 급식 설정 바꾸기
@user_bp.put("/settings")
@user_required
def user_put_settings():
    device_id = require_device()
    v = Validator(body())
    daily = v.integer("daily_max_g", min_value=1)
    per_meal = v.integer("per_meal_g", min_value=1)
    interval = v.integer("min_interval_min", min_value=1)
    if daily is not None and per_meal is not None and per_meal > daily:
        v.fail("per_meal_g", "하루 최대보다 큼")
        v.check("1회 급여량은 하루 최대 급여량보다 클 수 없습니다.")
    v.check()
    db.execute(
        "INSERT INTO feeding_settings (device_id, daily_max_g, per_meal_g, min_interval_min, updated_at) "
        "VALUES (%s, %s, %s, %s, %s) ON DUPLICATE KEY UPDATE daily_max_g = VALUES(daily_max_g), "
        "per_meal_g = VALUES(per_meal_g), min_interval_min = VALUES(min_interval_min), "
        "updated_at = VALUES(updated_at)",
        (device_id, daily, per_meal, interval, timeutil.now()),
    )
    return ok(settings_out(get_settings(device_id)))


# 12. 급식기가 설정 가져오기
@device_bp.get("/settings")
@device_required
def device_get_settings():
    data = settings_out(get_settings(g.device_id))
    if data is not None:
        data["demo"] = is_demo_device(g.device_id)  # 시연용 계정이면 사람 앉기·짧은 시간 (2026-12-07)
    return ok(data)
