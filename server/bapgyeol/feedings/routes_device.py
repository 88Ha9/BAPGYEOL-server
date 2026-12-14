"""급식기가 부르는 급식 API (03-api-spec 7-2 ~ 7-4)."""
from flask import Blueprint, g

from ..common.auth import device_required
from ..common.errors import Validator, ok
from ..common.http import body
from .device_service import record_dispense, record_meal, request_feeding

device_bp = Blueprint("feedings_device", __name__)


# 13. 급식 요청
@device_bp.post("/feed-requests")
@device_required
def feed_request():
    v = Validator(body())
    trigger = v.choice("trigger", ("sit", "schedule"))
    requested_at = v.datetime("requested_at")
    local_id = v.string("local_id", max_len=64)
    local_reason = v.choice("local_reject_reason", ("NO_FOOD", "DEVICE_ERROR"), required=False)
    v.check()

    return ok(request_feeding(g.device_id, trigger, requested_at, local_id, local_reason))


# 14. 배출 결과 보고
@device_bp.patch("/feedings/<int:feeding_id>/dispense")
@device_required
def report_dispense(feeding_id):
    v = Validator(body())
    result = v.choice("result", ("ok", "failed"))
    is_ok = result == "ok"
    before = v.integer("tank_before_g", required=is_ok, min_value=0)
    after = v.integer("tank_after_g", required=is_ok, min_value=0)
    dispensed = v.integer("dispensed_g", required=is_ok, min_value=0)
    fail_reason = v.choice("fail_reason", ("NO_OUTPUT",), required=(result == "failed"))
    if before is not None and after is not None and dispensed is not None and dispensed != before - after:
        v.fail("dispensed_g", "배출 전 − 배출 후와 다름")
    v.check()

    return ok(record_dispense(g.device_id, g.device_user_id, feeding_id, result, before, after,
                              dispensed, fail_reason))


# 15. 식사 결과 보고
@device_bp.patch("/feedings/<int:feeding_id>/meal")
@device_required
def report_meal(feeding_id):
    v = Validator(body())
    reported_eaten = v.integer("eaten_g", required=False)  # 참고값. 저장은 서버 계산값
    left = v.integer("left_g", min_value=0)
    started = v.datetime("eat_started_at", required=False)
    ended = v.datetime("eat_ended_at")
    if started and ended and ended < started:
        v.fail("eat_ended_at", "시작 시각보다 빠름")
        v.check("식사 끝 시각이 시작 시각보다 빠릅니다.")
    v.check()

    return ok(record_meal(g.device_id, g.device_user_id, feeding_id, reported_eaten, left, started, ended))
