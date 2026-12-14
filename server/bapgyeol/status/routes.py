"""급식기 상태 API (03-api-spec 6-5, 7-5)."""
from flask import Blueprint, g

from ..common import db, timeutil
from ..common.auth import device_required, user_required
from ..common.errors import Validator, ok
from ..common.http import body, require_device
from .service import set_device_status, status_out

user_bp = Blueprint("status_user", __name__)
device_bp = Blueprint("status_device", __name__)

STATES = ("idle", "dispensing", "eating", "retrieving", "error")
ERROR_CODES = ("DISPENSE_FAILED", "BOWL_POSITION_ERROR", "CAMERA_ERROR")


# 5. 급식기 상태 보기
@user_bp.get("/status")
@user_required
def get_status():
    row = db.one(
        "SELECT state, error_code, last_seen_at FROM device_status WHERE device_id = %s",
        (require_device(),),
    )
    return ok(status_out(row))


# 16. 기기 상태 보고
@device_bp.post("/status")
@device_required
def report_status():
    v = Validator(body())
    state = v.choice("state", STATES)
    error_code = v.choice("error_code", ERROR_CODES, required=False)
    v.check()
    set_device_status(g.device_id, state, error_code)
    return ok({"received_at": timeutil.to_iso(timeutil.now())})
