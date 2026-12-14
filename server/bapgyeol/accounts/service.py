"""계정 응답 모양과 가입·계정 정보에서 같이 쓰는 검사."""
import re

from ..common import db, timeutil
from ..common.errors import ApiError


def account_out(user_id):
    user = db.one("SELECT email, name, pet_name, demo_mode FROM users WHERE id = %s", (user_id,))
    device = db.one("SELECT device_code, linked_at FROM devices WHERE user_id = %s", (user_id,))
    return {
        "email": user["email"],
        "name": user["name"],
        "pet_name": user["pet_name"],
        "demo": bool(user["demo_mode"]),
        "device": {
            "device_code": device["device_code"],
            "linked_at": timeutil.to_iso(device["linked_at"]),
        } if device else None,
    }


def pet_name_of(user_id):
    user = db.one("SELECT pet_name FROM users WHERE id = %s", (user_id,)) if user_id else None
    return user["pet_name"] if user else None


def new_email(v, field):
    """새로 정하는 이메일. 가입과 이메일 바꾸기에서 같이 쓴다."""
    email = v.string(field, max_len=255)
    if email and ("@" not in email or email.startswith("@") or email.endswith("@")):
        v.fail(field, "이메일 형식이 아님")
    return email


def new_password(v, field):
    """새로 정하는 비밀번호. 8자 이상, 영어·숫자·특수문자를 하나씩 이상, bcrypt가 보는 72바이트 이하.
    로그인에서는 검사하지 않아서 규칙이 생기기 전에 정한 비밀번호도 그대로 쓴다."""
    password = v.string(field, min_len=8)
    if not password:
        return password
    if not (re.search(r"[A-Za-z]", password) and re.search(r"[0-9]", password)
            and re.search(r"[!-/:-@\[-`{-~]", password)):
        v.fail(field, "영어, 숫자, 특수문자를 모두 포함")
    elif len(password.encode("utf-8")) > 72:
        v.fail(field, "72바이트 이하")
    return password


def find_free_device(device_code, my_device_id=None):
    """연결할 수 있는 급식기를 찾아 잠근다."""
    device = db.one(
        "SELECT id, user_id FROM devices WHERE device_code = %s FOR UPDATE", (device_code,)
    )
    if not device:
        raise ApiError(400, "DEVICE_CODE_INVALID", "없는 급식기 코드입니다.")
    if my_device_id is not None and device["id"] == my_device_id:
        raise ApiError(409, "CONFLICT", "지금 연결된 급식기입니다.")
    if device["user_id"] is not None:
        raise ApiError(409, "DEVICE_ALREADY_LINKED", "이미 다른 보호자와 연결된 급식기입니다.")
    return device
