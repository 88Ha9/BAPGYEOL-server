"""보호자 웹이 부르는 급식 기록 API (03-api-spec 6-6 ~ 6-8)."""
from flask import Blueprint, request

from ..common import db, timeutil
from ..common.auth import user_required
from ..common.errors import ApiError, ok
from ..common.http import require_device
from .rules import close_stale_feedings
from .service import FEEDING_COLUMNS, day_summary, feeding_out

user_bp = Blueprint("feedings_user", __name__)


def _date_arg(name, default):
    raw = request.args.get(name)
    if raw is None or raw == "":
        return default
    try:
        return timeutil.parse_date(raw)
    except ValueError:
        raise ApiError(400, "VALIDATION_ERROR", "날짜 형식은 YYYY-MM-DD입니다.",
                       [{"field": name, "reason": "날짜 형식이 아님"}])


# 6. 급식·식사 기록 목록
@user_bp.get("/feedings")
@user_required
def list_feedings():
    device_id = require_device()
    today = timeutil.today()
    d_from = _date_arg("from", today)
    d_to = _date_arg("to", today)
    if d_from > d_to:
        raise ApiError(400, "VALIDATION_ERROR", "시작 날짜가 끝 날짜보다 늦습니다.",
                       [{"field": "from", "reason": "to보다 늦음"}])
    close_stale_feedings(device_id)
    start, _ = timeutil.day_range(d_from)
    _, end = timeutil.day_range(d_to)
    rows = db.query(
        f"SELECT {FEEDING_COLUMNS} FROM feedings WHERE device_id = %s "
        "AND requested_at >= %s AND requested_at < %s ORDER BY requested_at DESC, id DESC",
        (device_id, start, end),
    )
    return ok({"items": [feeding_out(r) for r in rows]})


# 8. 하루 요약 (7번보다 먼저 등록해도 int 변환기 덕분에 겹치지 않는다)
@user_bp.get("/feedings/summary")
@user_required
def feedings_summary():
    device_id = require_device()
    day = _date_arg("date", timeutil.today())
    close_stale_feedings(device_id)
    return ok(day_summary(device_id, day))


# 7. 급식·식사 기록 한 건
@user_bp.get("/feedings/<int:feeding_id>")
@user_required
def get_feeding(feeding_id):
    device_id = require_device()
    close_stale_feedings(device_id)
    row = db.one(f"SELECT {FEEDING_COLUMNS} FROM feedings WHERE id = %s", (feeding_id,))
    if not row:
        raise ApiError(404, "NOT_FOUND", "없는 기록입니다.")
    if row["device_id"] != device_id:
        raise ApiError(403, "FORBIDDEN", "다른 급식기의 기록입니다.")
    return ok(feeding_out(row))
