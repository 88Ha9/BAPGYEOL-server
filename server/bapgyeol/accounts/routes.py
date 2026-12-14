"""회원가입·로그인·계정 정보 API (03-api-spec 6-1, 6-2, 6-13~6-16)."""
import pymysql
from flask import Blueprint, g

from ..common import db, timeutil
from ..common.auth import check_secret, hash_secret, issue_token, user_required
from ..common.errors import ApiError, Validator, ok
from ..common.http import body, require_device
from ..feedings.rules import close_stale_feedings
from .service import account_out, find_free_device, new_email, new_password

user_bp = Blueprint("accounts", __name__)

# 없는 이메일로 로그인할 때도 bcrypt 비교 시간을 비슷하게 맞추기 위한 값
_dummy_hash = None


def _dummy():
    global _dummy_hash
    if _dummy_hash is None:
        _dummy_hash = hash_secret("not-a-real-password")
    return _dummy_hash


# 1. 회원가입
@user_bp.post("/auth/signup")
def signup():
    v = Validator(body())
    email = new_email(v, "email")
    password = new_password(v, "password")
    name = v.string("name", max_len=50)
    pet_name = v.string("pet_name", max_len=20)
    device_code = v.string("device_code", max_len=32)
    v.check()

    if db.one("SELECT id FROM users WHERE email = %s", (email,)):
        raise ApiError(409, "EMAIL_EXISTS", "이미 가입한 이메일입니다.")
    device = find_free_device(device_code)

    now = timeutil.now()
    try:
        user_id, _ = db.execute(
            "INSERT INTO users (email, password_hash, name, pet_name, created_at) VALUES (%s, %s, %s, %s, %s)",
            (email, hash_secret(password), name, pet_name, now),
        )
    except pymysql.err.IntegrityError:
        raise ApiError(409, "EMAIL_EXISTS", "이미 가입한 이메일입니다.")
    db.execute(
        "UPDATE devices SET user_id = %s, linked_at = %s WHERE id = %s",
        (user_id, now, device["id"]),
    )
    return ok({"user_id": user_id, "name": name}, 201)


# 2. 로그인
@user_bp.post("/auth/login")
def login():
    v = Validator(body())
    email = v.string("email", max_len=255)
    password = v.string("password", min_len=1)
    v.check()
    user = db.one("SELECT id, name, pet_name, password_hash FROM users WHERE email = %s", (email,))
    if not user:
        check_secret(password, _dummy())
        raise ApiError(401, "INVALID_CREDENTIALS", "이메일 또는 비밀번호가 틀렸습니다.")
    if not check_secret(password, user["password_hash"]):
        raise ApiError(401, "INVALID_CREDENTIALS", "이메일 또는 비밀번호가 틀렸습니다.")
    token, expires = issue_token(user["id"])
    return ok({"token": token, "expires_in": expires, "user": {
        "id": user["id"], "name": user["name"], "pet_name": user["pet_name"]}})


# 19. 계정 정보 보기
@user_bp.get("/account")
@user_required
def get_account():
    return ok(account_out(g.user_id))


# 20. 비밀번호 바꾸기. 로그인은 그대로 유지한다
@user_bp.put("/account/password")
@user_required
def change_password():
    v = Validator(body())
    current = v.string("current_password")
    password = new_password(v, "new_password")
    v.check()
    user = db.one("SELECT password_hash FROM users WHERE id = %s", (g.user_id,))
    if not check_secret(current, user["password_hash"]):
        raise ApiError(400, "PASSWORD_INCORRECT", "현재 비밀번호가 맞지 않습니다.")
    db.execute("UPDATE users SET password_hash = %s WHERE id = %s", (hash_secret(password), g.user_id))
    return ok({"changed": True})


# 21. 연결된 급식기 바꾸기. 급식 기록과 급식 설정은 새 급식기로 옮긴다
@user_bp.put("/account/device")
@user_required
def change_device():
    old_id = require_device()
    v = Validator(body())
    device_code = v.string("device_code", max_len=32)
    v.check()
    db.one("SELECT id FROM devices WHERE id = %s FOR UPDATE", (old_id,))
    new = find_free_device(device_code, my_device_id=old_id)
    close_stale_feedings(old_id)
    if db.one("SELECT id FROM feedings WHERE device_id = %s AND result = 'in_progress' LIMIT 1", (old_id,)):
        raise ApiError(409, "CONFLICT", "식사가 끝난 뒤에 바꿀 수 있습니다.")

    # 한 보호자에 한 대라서 이전 급식기를 먼저 끊는다
    db.execute("UPDATE devices SET user_id = NULL, linked_at = NULL WHERE id = %s", (old_id,))
    db.execute("UPDATE devices SET user_id = %s, linked_at = %s WHERE id = %s",
               (g.user_id, timeutil.now(), new["id"]))
    db.execute("UPDATE feedings SET device_id = %s WHERE device_id = %s", (new["id"], old_id))
    db.execute("DELETE FROM feeding_settings WHERE device_id = %s", (new["id"],))
    db.execute("UPDATE feeding_settings SET device_id = %s WHERE device_id = %s", (new["id"], old_id))
    return ok(account_out(g.user_id))


# 22. 반려견 이름 바꾸기. 바꾼 뒤에 만드는 알림부터 새 이름을 쓴다
@user_bp.put("/account/pet")
@user_required
def change_pet():
    v = Validator(body())
    pet_name = v.string("pet_name", max_len=20)
    v.check()
    db.execute("UPDATE users SET pet_name = %s WHERE id = %s", (pet_name, g.user_id))
    return ok(account_out(g.user_id))


# 25. 보호자 이름 바꾸기
@user_bp.put("/account/name")
@user_required
def change_name():
    v = Validator(body())
    name = v.string("name", max_len=50)
    v.check()
    db.execute("UPDATE users SET name = %s WHERE id = %s", (name, g.user_id))
    return ok(account_out(g.user_id))


# 26. 이메일 바꾸기. 로그인 ID라서 현재 비밀번호를 확인한다. 로그인은 그대로 유지한다
@user_bp.put("/account/email")
@user_required
def change_email():
    v = Validator(body())
    email = new_email(v, "email")
    current = v.string("current_password")
    v.check()
    user = db.one("SELECT password_hash FROM users WHERE id = %s", (g.user_id,))
    if not check_secret(current, user["password_hash"]):
        raise ApiError(400, "PASSWORD_INCORRECT", "현재 비밀번호가 맞지 않습니다.")
    if db.one("SELECT id FROM users WHERE email = %s AND id <> %s", (email, g.user_id)):
        raise ApiError(409, "EMAIL_EXISTS", "이미 가입한 이메일입니다.")
    try:
        db.execute("UPDATE users SET email = %s WHERE id = %s", (email, g.user_id))
    except pymysql.err.IntegrityError:
        raise ApiError(409, "EMAIL_EXISTS", "이미 가입한 이메일입니다.")
    return ok(account_out(g.user_id))
