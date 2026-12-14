"""밥결 서버 설정.

값은 환경변수에서 읽는다. server/.env 가 있으면 먼저 읽어서 환경변수로 넣는다
(이미 설정된 환경변수가 우선한다). 비밀값(DB 비밀번호, JWT 키)은 코드에 쓰지 않는다.
"""
import os
from pathlib import Path

ENV_FILE = Path(__file__).resolve().parent / ".env"


def _load_env_file(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


_load_env_file(ENV_FILE)


def _env(name: str, default=None, cast=str):
    value = os.environ.get(name)
    if value is None or value == "":
        return default
    return cast(value)


class Config:
    # DB
    DB_HOST = _env("BAPGYEOL_DB_HOST", "127.0.0.1")
    DB_PORT = _env("BAPGYEOL_DB_PORT", 3306, int)
    DB_USER = _env("BAPGYEOL_DB_USER", "bapgyeol")
    DB_PASSWORD = _env("BAPGYEOL_DB_PASSWORD", "")
    DB_NAME = _env("BAPGYEOL_DB_NAME", "bapgyeol")

    # 시간대: DB에는 한국 시간으로 저장하고 API에서 +09:00을 붙인다 (04-db-design 6)
    TIMEZONE = _env("BAPGYEOL_TIMEZONE", "Asia/Seoul")
    DB_TIME_ZONE_OFFSET = _env("BAPGYEOL_DB_TZ_OFFSET", "+09:00")

    # 보호자 토큰
    JWT_SECRET = _env("BAPGYEOL_JWT_SECRET")
    TOKEN_EXPIRES_SEC = _env("BAPGYEOL_TOKEN_EXPIRES_SEC", 86400, int)

    # 비밀번호·기기 키 해시 (bcrypt)
    BCRYPT_ROUNDS = _env("BAPGYEOL_BCRYPT_ROUNDS", 12, int)

    # 계산 규칙 (04-db-design 6, 02-features 6)
    MEAL_CLOSE_MIN = _env("BAPGYEOL_MEAL_CLOSE_MIN", 40, int)      # 급식기가 꺼졌거나 식사·회수 중이 아닐 때만 닫는다
    ONLINE_WINDOW_SEC = _env("BAPGYEOL_ONLINE_WINDOW_SEC", 30, int)
    HIGH_TEMP_C = _env("BAPGYEOL_HIGH_TEMP_C", 30.0, float)
    HIGH_HUMIDITY_PCT = _env("BAPGYEOL_HIGH_HUMIDITY_PCT", 65.0, float)

    # 시연 모드 모터 제어(/admin): 이 시간이 지나도록 급식기가 가져가지 않은 명령은 버린다. 늦게 모터가 도는 것을 막는다
    MOTOR_COMMAND_TTL_SEC = _env("BAPGYEOL_MOTOR_COMMAND_TTL_SEC", 10, int)

    # 서버 실행
    HOST = _env("BAPGYEOL_HOST", "0.0.0.0")
    PORT = _env("BAPGYEOL_PORT", 8080, int)

    # 보호자 웹 화면(정적 파일) 폴더. Flask가 / 에서 내려준다
    WEB_DIR = _env("BAPGYEOL_WEB_DIR", str(Path(__file__).resolve().parent.parent / "web"))
