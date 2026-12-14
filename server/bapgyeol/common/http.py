"""라우트에서 자주 쓰는 도우미."""
from flask import g, request

from .errors import ApiError


def body():
    """JSON 본문. 형식이 틀리면 None (Validator가 400으로 처리한다)."""
    return request.get_json(silent=True)


def require_device():
    """로그인한 보호자와 연결된 급식기 id. 없으면 403."""
    if g.device_id is None:
        raise ApiError(403, "FORBIDDEN", "연결된 급식기가 없습니다.")
    return g.device_id
