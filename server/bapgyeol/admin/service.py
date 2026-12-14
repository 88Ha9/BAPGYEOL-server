"""시연 모드 모터 제어 명령의 검증·저장과 응답 모양."""
import json
from datetime import timedelta

from flask import current_app

from ..common import db, timeutil
from ..common.errors import ApiError

# STM32 펌웨어가 아는 명령만 쓴다 (BAPGYEOL 저장소 docs/07-stm32-protocol.md)
#   dispense: 급식 모터(MG996R)를 돌려 g만큼 배출   retrieve: 그릇 옮기기 + 칸막이(SG90)로 회수
#   tray: 하단 모터를 안쪽(in)·앞(out)으로, 멈춤(stop)   stop: 배출·회수·하단 모터를 모두 멈춤
ACTIONS = ("dispense", "retrieve", "tray", "stop")
TRAY_DIRS = ("in", "out", "stop")
MAX_WAITING = 5                  # 급식기가 아직 가져가지 않은 명령은 이만큼까지만 쌓는다
RESULTS = ("done", "failed")


def _int_in(v, name, low, high):
    value = v.integer(name)
    if value is not None and not low <= value <= high:
        v.fail(name, f"{low}~{high}")
        return None
    return value


def parse_command(v):
    """본문 검증. (action, args)를 돌려준다. 허용 목록의 칸만 담고 나머지는 버린다."""
    action = v.choice("action", ACTIONS)
    args = {}
    if action == "dispense":
        args["g"] = _int_in(v, "g", 1, 500)
    elif action == "tray":
        args["dir"] = v.choice("dir", TRAY_DIRS)
    return action, args


def expire_stale(device_id):
    """급식기가 제때 가져가지 않은 명령을 버린다."""
    limit = timeutil.now() - timedelta(seconds=current_app.config["MOTOR_COMMAND_TTL_SEC"])
    db.execute(
        "UPDATE motor_commands SET status = 'expired' "
        "WHERE device_id = %s AND status = 'pending' AND created_at < %s", (device_id, limit))


def cancel_waiting(device_id):
    """아직 가져가지 않은 명령을 모두 취소한다. 취소한 개수를 돌려준다."""
    return db.execute(
        "UPDATE motor_commands SET status = 'canceled', finished_at = %s "
        "WHERE device_id = %s AND status = 'pending'", (timeutil.now(), device_id))[1]


def create_command(device_id, action, args):
    now = timeutil.now()
    if action == "stop":
        cancel_waiting(device_id)  # 멈춤을 누르면 대기 중이던 명령은 돌지 않는다
    else:
        expire_stale(device_id)
        waiting = db.one(
            "SELECT COUNT(*) AS n FROM motor_commands WHERE device_id = %s AND status = 'pending'",
            (device_id,))["n"]
        if waiting >= MAX_WAITING:
            raise ApiError(409, "BUSY", "처리하지 못한 명령이 쌓여 있습니다. 멈춤을 누르거나 잠시 뒤에 다시 해 주세요.")
    command_id, _ = db.execute(
        "INSERT INTO motor_commands (device_id, action, args, created_at) VALUES (%s, %s, %s, %s)",
        (device_id, action, json.dumps(args, ensure_ascii=False), now))
    return command_id


def take_waiting(device_id):
    """급식기에 줄 명령을 오래된 것부터 꺼내 '보냄'으로 바꾼다. 한 번 준 명령은 다시 주지 않는다."""
    expire_stale(device_id)
    rows = db.query(
        "SELECT id, action, args FROM motor_commands WHERE device_id = %s AND status = 'pending' "
        "ORDER BY id LIMIT 10 FOR UPDATE", (device_id,))
    if rows:
        marks = ",".join(["%s"] * len(rows))
        db.execute(f"UPDATE motor_commands SET status = 'sent', sent_at = %s WHERE id IN ({marks})",
                   (timeutil.now(), *[r["id"] for r in rows]))
    return [{"id": r["id"], "action": r["action"], **_args(r["args"])} for r in rows]


def finish_command(device_id, command_id, status, code):
    """급식기가 보고한 결과를 적는다. 보낸 명령만 끝낼 수 있다."""
    _, changed = db.execute(
        "UPDATE motor_commands SET status = %s, result_code = %s, finished_at = %s "
        "WHERE id = %s AND device_id = %s AND status = 'sent'",
        (status, code, timeutil.now(), command_id, device_id))
    if changed:
        return
    if not db.one("SELECT 1 FROM motor_commands WHERE id = %s AND device_id = %s", (command_id, device_id)):
        raise ApiError(404, "NOT_FOUND", "명령을 찾을 수 없습니다.")
    raise ApiError(409, "ALREADY_REPORTED", "이미 결과를 받은 명령입니다.")


def _args(stored):
    """MariaDB는 JSON 컬럼을 문자열로 돌려주므로 읽을 때 풀어 준다."""
    return json.loads(stored) if isinstance(stored, (str, bytes)) else stored


def command_out(row):
    return {
        "id": row["id"],
        "action": row["action"],
        "args": _args(row["args"]),
        "status": row["status"],
        "result_code": row["result_code"],
        "created_at": timeutil.to_iso(row["created_at"]),
        "finished_at": timeutil.to_iso(row["finished_at"]),
    }


def recent_commands(device_id, limit=10):
    expire_stale(device_id)
    rows = db.query(
        "SELECT id, action, args, status, result_code, created_at, finished_at FROM motor_commands "
        "WHERE device_id = %s ORDER BY id DESC LIMIT %s", (device_id, limit))
    return [command_out(r) for r in rows]
