"""공통 응답 형식과 에러 (03-api-spec 3, 4)."""
import logging

from flask import jsonify
from werkzeug.exceptions import HTTPException

log = logging.getLogger("bapgyeol")


class ApiError(Exception):
    def __init__(self, status, code, message, fields=None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.fields = fields


def ok(data, status=200):
    return jsonify({"success": True, "data": data}), status


def error_body(code, message, fields=None):
    err = {"code": code, "message": message}
    if fields:
        err["fields"] = fields
    return {"success": False, "error": err}


class Validator:
    """입력 검증. 틀린 칸을 모아서 VALIDATION_ERROR 하나로 돌려준다."""

    def __init__(self, body):
        self.body = body if isinstance(body, dict) else {}
        self.fields = []
        if not isinstance(body, dict):
            self.fields.append({"field": "body", "reason": "JSON 객체가 아님"})

    def fail(self, field, reason):
        self.fields.append({"field": field, "reason": reason})

    def has(self, name):
        return name in self.body and self.body[name] is not None

    def string(self, name, required=True, min_len=1, max_len=None):
        v = self.body.get(name)
        if v is None:
            if required:
                self.fail(name, "필수값")
            return None
        if not isinstance(v, str):
            self.fail(name, "문자열이 아님")
            return None
        v = v if name.endswith("password") else v.strip()
        if len(v) < min_len:
            self.fail(name, f"{min_len}자 이상" if min_len > 1 else "필수값")
            return None
        if max_len and len(v) > max_len:
            self.fail(name, f"{max_len}자 이하")
            return None
        return v

    def integer(self, name, required=True, min_value=None):
        v = self.body.get(name)
        if v is None:
            if required:
                self.fail(name, "필수값")
            return None
        if isinstance(v, bool) or not isinstance(v, int):
            self.fail(name, "정수가 아님")
            return None
        if min_value is not None and v < min_value:
            self.fail(name, "0 이하 불가" if min_value == 1 else f"{min_value} 이상")
            return None
        return v

    def boolean(self, name, required=True):
        v = self.body.get(name)
        if v is None:
            if required:
                self.fail(name, "필수값")
            return None
        if not isinstance(v, bool):
            self.fail(name, "true/false가 아님")
            return None
        return v

    def number(self, name, required=True):
        v = self.body.get(name)
        if v is None:
            if required:
                self.fail(name, "필수값")
            return None
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            self.fail(name, "숫자가 아님")
            return None
        return float(v)

    def choice(self, name, choices, required=True):
        v = self.body.get(name)
        if v is None:
            if required:
                self.fail(name, "필수값")
            return None
        if v not in choices:
            self.fail(name, "허용되지 않는 값")
            return None
        return v

    def datetime(self, name, required=True):
        from . import timeutil

        v = self.body.get(name)
        if v is None:
            if required:
                self.fail(name, "필수값")
            return None
        try:
            return timeutil.parse_iso(v)
        except (ValueError, TypeError):
            self.fail(name, "시각 형식이 아님")
            return None

    def check(self, message="입력값을 확인해 주세요."):
        if self.fields:
            raise ApiError(400, "VALIDATION_ERROR", message, self.fields)


def register_error_handlers(app):
    @app.errorhandler(ApiError)
    def _api_error(e):
        return jsonify(error_body(e.code, e.message, e.fields)), e.status

    @app.errorhandler(HTTPException)
    def _http_error(e):
        mapping = {
            400: ("VALIDATION_ERROR", "요청 형식이 올바르지 않습니다."),
            401: ("UNAUTHORIZED", "인증이 필요합니다."),
            403: ("FORBIDDEN", "접근 권한이 없습니다."),
            404: ("NOT_FOUND", "찾을 수 없습니다."),
            405: ("NOT_FOUND", "지원하지 않는 메서드입니다."),
        }
        code, message = mapping.get(e.code, ("SERVER_ERROR", "서버 오류가 발생했습니다."))
        return jsonify(error_body(code, message)), e.code

    @app.errorhandler(Exception)
    def _server_error(e):
        # 요청 본문·헤더는 남기지 않는다 (비밀번호·기기 키 보호)
        log.exception("unhandled error: %s", type(e).__name__)
        return jsonify(error_body("SERVER_ERROR", "서버 오류가 발생했습니다.")), 500
