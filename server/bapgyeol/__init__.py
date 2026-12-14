"""밥결 Flask 서버.

기능별 폴더 (WBS 번호):
  common/         DB, 응답·에러 형식, 한국 시간, 인증 (4.2)
  accounts/       회원가입·로그인·계정 정보 (4.3)
  settings/       급식 설정 (4.4)
  feedings/       급식 요청·배출·식사 보고, 기록 조회, 섭취량·40분 닫기 (4.4~4.6)
  notifications/  화면 알림 (4.6)
  status/         급식기 상태 (4.5)
  details/        기기 세부정보 (STM32 연결, 모터, 전원)
  admin/          시연 모드 모터 제어 (/admin 페이지가 쓰는 API)
  storage/        사료통 온도·습도·무게 (4.5)
  web/            보호자 웹 화면 내려주기
"""
import logging
import sys
from pathlib import Path

from flask import Flask

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # server/config.py

from config import Config  # noqa: E402

from .common import db, timeutil  # noqa: E402
from .common.errors import register_error_handlers  # noqa: E402


def create_app(overrides=None):
    app = Flask(__name__, static_folder=None)
    app.config.from_object(Config)
    if overrides:
        app.config.update(overrides)
    if not app.config.get("JWT_SECRET"):
        raise RuntimeError("BAPGYEOL_JWT_SECRET 환경변수(또는 server/.env)가 필요합니다.")
    app.json.ensure_ascii = False
    app.json.sort_keys = False
    timeutil.configure(app.config["TIMEZONE"])
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    from .accounts import routes as accounts
    from .admin import routes as admin
    from .details import routes as details
    from .feedings import routes_device as feedings_device
    from .feedings import routes_user as feedings_user
    from .notifications import routes as notifications
    from .settings import routes as settings
    from .status import routes as status
    from .storage import routes as storage
    from .web import routes as web

    # 보호자 웹 API: /api/v1/...
    for bp in (accounts.user_bp, settings.user_bp, status.user_bp, feedings_user.user_bp,
               notifications.user_bp, storage.user_bp, details.user_bp, admin.user_bp):
        app.register_blueprint(bp, url_prefix="/api/v1")
    # 급식기 API: /api/v1/device/...
    for bp in (settings.device_bp, feedings_device.device_bp, status.device_bp, storage.device_bp,
               details.device_bp, admin.device_bp):
        app.register_blueprint(bp, url_prefix="/api/v1/device")
    app.register_blueprint(web.bp)  # 마지막: / 와 web/ 정적 파일

    app.teardown_appcontext(db.close_db)
    register_error_handlers(app)
    return app
