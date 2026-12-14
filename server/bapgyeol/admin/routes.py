"""시연 모드 모터 제어 API (03-api-spec 6-19, 7-8).

보호자(시연용 계정)가 /admin 페이지에서 명령을 만들고, 급식기가 1초마다 가져가 실행한다.
시연용 계정이 아니면 만들 수도 가져갈 수도 없다.
"""
from flask import Blueprint, g

from ..common import timeutil
from ..common.auth import device_required, user_required
from ..common.errors import ApiError, Validator, ok
from ..common.http import body, require_device
from ..settings.service import is_demo_device
from .service import (RESULTS, cancel_waiting, create_command, finish_command, parse_command, recent_commands,
                      take_waiting)

user_bp = Blueprint("admin_user", __name__)
device_bp = Blueprint("admin_device", __name__)


# 27. 모터 제어 명령 보기
@user_bp.get("/admin/commands")
@user_required
def list_commands():
    device_id = require_device()
    demo = is_demo_device(device_id)
    return ok({"demo": demo, "commands": recent_commands(device_id) if demo else []})


# 28. 모터 제어 명령 만들기 (시연용 계정만)
@user_bp.post("/admin/commands")
@user_required
def post_command():
    device_id = require_device()
    if not is_demo_device(device_id):
        raise ApiError(403, "DEMO_ONLY", "시연 모드 계정에서만 쓸 수 있습니다.")
    v = Validator(body())
    action, args = parse_command(v)
    v.check()
    command_id = create_command(device_id, action, args)
    return ok({"id": command_id, "action": action, "args": args, "status": "pending"}, 201)


# 29. 급식기가 명령 가져가기 (시연 모드일 때 1초마다)
@device_bp.get("/motor-commands")
@device_required
def take_commands():
    if not is_demo_device(g.device_id):
        cancel_waiting(g.device_id)  # 시연 모드가 꺼졌으면 남은 명령은 돌리지 않는다
        return ok({"commands": []})
    return ok({"commands": take_waiting(g.device_id)})


# 30. 급식기가 명령 결과 보고
@device_bp.patch("/motor-commands/<int:command_id>")
@device_required
def report_command(command_id):
    v = Validator(body())
    status = v.choice("status", RESULTS)
    code = v.string("code", required=False, max_len=30)
    v.check()
    finish_command(g.device_id, command_id, status, code)
    return ok({"received_at": timeutil.to_iso(timeutil.now())})
