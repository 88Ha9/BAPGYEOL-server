"""보호자 Bearer 토큰과 급식기 X-Device-Key 인증."""
import hashlib
from datetime import datetime, timedelta, timezone
from functools import wraps

import bcrypt
import jwt
from flask import current_app, g, request

from . import db
from .errors import ApiError


def hash_secret(secret: str) -> str:
    rounds = current_app.config["BCRYPT_ROUNDS"]
    return bcrypt.hashpw(secret.encode("utf-8"), bcrypt.gensalt(rounds)).decode("ascii")


def check_secret(secret: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(secret.encode("utf-8"), hashed.encode("ascii"))
    except ValueError:
        return False


# ---- 보호자 토큰 ----

def issue_token(user_id: int):
    expires = current_app.config["TOKEN_EXPIRES_SEC"]
    payload = {
        "sub": str(user_id),
        "exp": datetime.now(timezone.utc) + timedelta(seconds=expires),
    }
    token = jwt.encode(payload, current_app.config["JWT_SECRET"], algorithm="HS256")
    return token, expires


def _unauthorized(message="로그인이 필요합니다."):
    return ApiError(401, "UNAUTHORIZED", message)


def user_required(fn):
    """g.user_id, g.device_id(연결된 급식기)를 채운다."""

    @wraps(fn)
    def wrapper(*args, **kwargs):
        header = request.headers.get("Authorization", "")
        if not header.startswith("Bearer "):
            raise _unauthorized()
        token = header[len("Bearer "):].strip()
        try:
            payload = jwt.decode(token, current_app.config["JWT_SECRET"], algorithms=["HS256"])
            user_id = int(payload["sub"])
        except jwt.ExpiredSignatureError:
            raise _unauthorized("로그인이 만료되었습니다.")
        except (jwt.InvalidTokenError, KeyError, ValueError):
            raise _unauthorized()
        user = db.one("SELECT id FROM users WHERE id = %s", (user_id,))
        if not user:
            raise _unauthorized()
        device = db.one("SELECT id FROM devices WHERE user_id = %s", (user_id,))
        g.user_id = user_id
        g.device_id = device["id"] if device else None
        return fn(*args, **kwargs)

    return wrapper


# ---- 급식기 키 ----
# 기기 키는 서버가 만든 긴 임의값이라 SHA-256 해시로 저장하고, 해시값으로 바로 찾는다.
# (사람이 정하는 비밀번호만 bcrypt)

def hash_device_key(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def _find_device_by_key(key: str):
    return db.one(
        "SELECT id, user_id FROM devices WHERE device_key_hash = %s", (hash_device_key(key),)
    )


def device_required(fn):
    """g.device_id, g.device_user_id를 채운다."""

    @wraps(fn)
    def wrapper(*args, **kwargs):
        key = request.headers.get("X-Device-Key", "")
        if not key:
            raise _unauthorized("기기 키가 필요합니다.")
        device = _find_device_by_key(key)
        if not device:
            raise _unauthorized("기기 키가 올바르지 않습니다.")
        g.device_id = device["id"]
        g.device_user_id = device["user_id"]
        return fn(*args, **kwargs)

    return wrapper
