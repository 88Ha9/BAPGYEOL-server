"""기기 세부정보 API (03-api-spec 7-7)."""
from flask import Blueprint, g

from ..common import db, timeutil
from ..common.auth import device_required, user_required
from ..common.errors import Validator, ok
from ..common.http import body, require_device
from .service import details_out, parse_report, save_details

user_bp = Blueprint("details_user", __name__)
device_bp = Blueprint("details_device", __name__)


# 24. 기기 세부정보 보기
@user_bp.get("/device-details")
@user_required
def get_details():
    row = db.one(
        "SELECT measured_at, details, received_at FROM device_details WHERE device_id = %s",
        (require_device(),),
    )
    return ok(details_out(row))


# 23. 기기 세부정보 보고 (급식기가 60초마다, 전원·연결 상태가 바뀌면 바로)
@device_bp.post("/details")
@device_required
def report_details():
    v = Validator(body())
    measured_at, details = parse_report(v)
    v.check()
    save_details(g.device_id, measured_at, details)
    return ok({"received_at": timeutil.to_iso(timeutil.now())})
