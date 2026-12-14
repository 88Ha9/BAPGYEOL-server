"""기기 세부정보 검증·저장과 응답 모양."""
import json

from ..common import db, timeutil
from ..common.errors import Validator

MOTOR_STATES = ("idle", "dispensing", "retrieving", "error")
MAX_MV = 100000


def _section(v, name, required):
    """객체 칸을 꺼낸다. 객체 또는 null이어야 하고, required면 null도 안 된다."""
    value = v.body.get(name)
    if value is None:
        if required:
            v.fail(name, "필수값")
        return None
    if not isinstance(value, dict):
        v.fail(name, "객체가 아님")
        return None
    return value


def _sub(v, name, section):
    """객체 안의 칸을 검사하는 Validator. 틀린 칸 이름은 'power.v12_mv'처럼 나온다."""
    sub = Validator(section)
    return sub, lambda: [v.fail(f"{name}.{f['field']}", f["reason"]) for f in sub.fields]


def _millivolt(sub, name):
    value = sub.integer(name, required=False, min_value=0)
    if value is not None and value > MAX_MV:
        sub.fail(name, f"{MAX_MV} 이하")
        return None
    return value


def parse_report(v):
    """보고 본문 검증. (measured_at, details)를 돌려준다. 허용 목록의 칸만 담고 나머지는 버린다."""
    measured_at = v.datetime("measured_at")
    details = {"stm32": None, "motor": None, "power": None}

    section = _section(v, "stm32", required=True)
    if section is not None:
        sub, merge = _sub(v, "stm32", section)
        details["stm32"] = {
            "connected": sub.boolean("connected"),
            "fw": sub.string("fw", required=False, min_len=0, max_len=32),
        }
        merge()

    section = _section(v, "motor", required=False)
    if section is not None:
        sub, merge = _sub(v, "motor", section)
        details["motor"] = {
            "state": sub.choice("state", MOTOR_STATES, required=False),
            "bowl_home": sub.boolean("bowl_home", required=False),
            "lower_motor_enabled": sub.boolean("lower_motor_enabled", required=False),
        }
        merge()

    section = _section(v, "power", required=False)
    if section is not None:
        sub, merge = _sub(v, "power", section)
        details["power"] = {
            # 펌웨어가 값을 늘릴 수 있어서 state, fault는 길이만 본다
            "state": sub.string("state", required=False, min_len=0, max_len=24),
            "fault": sub.string("fault", required=False, min_len=0, max_len=24),
            "out_12v": sub.boolean("out_12v", required=False),
            "v12_mv": _millivolt(sub, "v12_mv"),
            "v5_mv": _millivolt(sub, "v5_mv"),
        }
        merge()
    return measured_at, details


def save_details(device_id, measured_at, details):
    """기기마다 한 줄. 늦게 도착한 예전 보고(measured_at이 저장된 값보다 이전)는 덮어쓰지 않는다.
    MySQL은 SET을 왼쪽부터 처리하므로 비교에 쓰는 measured_at을 맨 마지막에 바꾼다."""
    newer = "VALUES(measured_at) >= measured_at"
    db.execute(
        "INSERT INTO device_details (device_id, measured_at, details, received_at) VALUES (%s, %s, %s, %s) "
        f"ON DUPLICATE KEY UPDATE details = IF({newer}, VALUES(details), details), "
        f"received_at = IF({newer}, VALUES(received_at), received_at), "
        "measured_at = GREATEST(measured_at, VALUES(measured_at))",
        (device_id, measured_at, json.dumps(details, ensure_ascii=False), timeutil.now()),
    )


def details_out(row):
    """한 번도 받은 적 없으면 None. MariaDB는 JSON 컬럼을 문자열로 돌려주므로 읽을 때 풀어 준다."""
    if row is None:
        return None
    stored = row["details"]
    if isinstance(stored, (str, bytes)):
        stored = json.loads(stored)
    return {
        "received_at": timeutil.to_iso(row["received_at"]),
        "measured_at": timeutil.to_iso(row["measured_at"]),
        "stm32": stored["stm32"],
        "motor": stored["motor"],
        "power": stored["power"],
    }
