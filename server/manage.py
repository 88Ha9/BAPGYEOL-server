"""관리 명령.

  python server/manage.py init-db [--db 이름] [--reset]   schema.sql로 테이블을 만든다
  python server/manage.py migrate                         이미 있는 DB에 새로 생긴 컬럼만 더한다 (기록은 그대로)
  python server/manage.py add-device 기기코드              급식기를 등록하고 기기 키를 한 번만 보여준다
  python server/manage.py demo 이메일 on|off               시연용 계정으로 표시하거나 끈다 (발표 시연용)
  python server/manage.py qr [--url 주소]                  보호자가 찍을 QR(SVG)을 qr/ 폴더에 만든다 (이름 주소, IP 주소 두 장)

기기 키는 DB에 SHA-256 해시로만 저장한다. 키를 잃어버리면 새 기기 코드로 다시 등록한다.
"""
import argparse
import hashlib
import re
import secrets
import socket
import sys
from pathlib import Path

import pymysql

sys.path.insert(0, str(Path(__file__).resolve().parent))
from config import Config  # noqa: E402

SCHEMA = Path(__file__).resolve().parent / "schema.sql"
TABLES_DROP_ORDER = (
    "motor_commands", "notifications", "sensor_readings", "device_status", "device_details", "feedings",
    "feeding_settings", "devices", "users",
)


def _connect(db_name):
    return pymysql.connect(
        host=Config.DB_HOST, port=Config.DB_PORT, user=Config.DB_USER,
        password=Config.DB_PASSWORD, database=db_name, charset="utf8mb4",
        init_command=f"SET time_zone = '{Config.DB_TIME_ZONE_OFFSET}'",
    )


def schema_statements():
    text = SCHEMA.read_text(encoding="utf-8")
    text = re.sub(r"--[^\n]*", "", text)
    return [s.strip() for s in text.split(";") if s.strip()]


def init_db(db_name, reset=False):
    conn = _connect(db_name)
    try:
        with conn.cursor() as cur:
            if reset:
                for t in TABLES_DROP_ORDER:
                    cur.execute(f"DROP TABLE IF EXISTS {t}")
            for stmt in schema_statements():
                cur.execute(stmt)
        conn.commit()
    finally:
        conn.close()


# 처음 만든 뒤에 더한 컬럼. (테이블, 컬럼, 정의)
NEW_COLUMNS = (
    ("users", "pet_name", "VARCHAR(20) NULL AFTER name"),  # 2026-12-04 반려견 이름
    ("users", "demo_mode", "TINYINT(1) NOT NULL DEFAULT 0 AFTER pet_name"),  # 2026-12-07 시연용 계정
)


# 처음 만든 뒤에 더한 테이블. 만드는 SQL은 schema.sql에서 가져온다.
NEW_TABLES = (
    "device_details",  # 2026-12-14 기기 세부정보
    "motor_commands",  # 2026-12-14 시연 모드 모터 제어 (/admin)
)


def migrate(db_name):
    """없는 테이블과 컬럼만 더한다. 여러 번 실행해도 된다. 더한 테이블·컬럼 이름을 돌려준다."""
    added = []
    conn = _connect(db_name)
    try:
        with conn.cursor() as cur:
            for table in NEW_TABLES:
                cur.execute(
                    "SELECT 1 FROM information_schema.tables WHERE table_schema = %s AND table_name = %s",
                    (db_name, table))
                if cur.fetchone():
                    continue
                create = next(s for s in schema_statements() if s.startswith(f"CREATE TABLE {table} "))
                cur.execute(create.replace("CREATE TABLE", "CREATE TABLE IF NOT EXISTS", 1))
                added.append(table)
            for table, column, ddl in NEW_COLUMNS:
                cur.execute(
                    "SELECT 1 FROM information_schema.columns "
                    "WHERE table_schema = %s AND table_name = %s AND column_name = %s", (db_name, table, column))
                if not cur.fetchone():
                    cur.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")
                    added.append(f"{table}.{column}")
        conn.commit()
    finally:
        conn.close()
    return added


def add_device(db_name, code):
    key = secrets.token_urlsafe(32)  # 256비트 임의값
    key_hash = hashlib.sha256(key.encode("utf-8")).hexdigest()
    conn = _connect(db_name)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO devices (device_code, device_key_hash) VALUES (%s, %s)", (code, key_hash)
            )
        conn.commit()
    finally:
        conn.close()
    return key


def set_demo(db_name, email, on):
    """시연용 표시를 켜거나 끈다. 그 이메일의 계정이 없으면 False"""
    conn = _connect(db_name)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM users WHERE email = %s", (email,))
            if not cur.fetchone():
                return False
            cur.execute("UPDATE users SET demo_mode = %s WHERE email = %s", (1 if on else 0, email))
        conn.commit()
    finally:
        conn.close()
    return True


def web_urls(port=Config.PORT):
    """이 컴퓨터(맥·Pi)에 폰이 들어올 주소: 이름 주소(.local)와 지금 와이파이의 IP 주소"""
    name = socket.gethostname().split(".")[0]
    urls = {"name": f"http://{name}.local:{port}/"}
    try:  # 실제로 보내지 않고, 밖으로 나갈 때 쓰는 내 IP만 알아낸다
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            urls["ip"] = f"http://{s.getsockname()[0]}:{port}/"
    except OSError:
        pass
    return urls


def make_qr(url, path):
    """url을 담은 QR을 SVG로 저장한다 (인쇄해도 깨지지 않는다)"""
    import qrcode
    import qrcode.image.svg
    img = qrcode.make(url, image_factory=qrcode.image.svg.SvgPathImage, box_size=20, border=4)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(str(path))
    return path


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--db", default=Config.DB_NAME)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("init-db")
    s.add_argument("--reset", action="store_true", help="테이블 8개를 지우고 새로 만든다")
    sub.add_parser("migrate")
    s = sub.add_parser("add-device")
    s.add_argument("device_code")
    s.add_argument("--key-file", help="기기 키를 화면 대신 이 파일에 쓴다 (권한 600)")
    s = sub.add_parser("demo")
    s.add_argument("email")
    s.add_argument("switch", choices=("on", "off"))
    s = sub.add_parser("qr")
    s.add_argument("--url", help="이 주소로만 만든다 (기본: 이 컴퓨터의 이름 주소와 IP 주소)")
    s.add_argument("--out", default=str(Path(__file__).resolve().parent.parent / "qr"))
    args = p.parse_args()

    if args.cmd == "init-db":
        init_db(args.db, args.reset)
        print(f"{args.db}: 테이블을 만들었습니다.")
    elif args.cmd == "migrate":
        added = migrate(args.db)
        print(f"{args.db}: " + (f"{', '.join(added)}을(를) 더했습니다." if added else "바꿀 것이 없습니다."))
    elif args.cmd == "qr":
        urls = {"custom": args.url} if args.url else web_urls()
        for kind, url in urls.items():
            print(f"{make_qr(url, Path(args.out) / f'밥결-{kind}.svg')}  ←  {url}")
        print("폰 카메라로 찍어 열리는지 먼저 확인한다. 학교 와이파이에서 이름 주소가 안 열리면 IP 쪽을 쓴다.")
    elif args.cmd == "demo":
        if not set_demo(args.db, args.email, args.switch == "on"):
            sys.exit("그 이메일의 계정이 없습니다.")
        print(f"{args.email}: 시연 모드를 {'켰습니다' if args.switch == 'on' else '껐습니다'}.")
    elif args.cmd == "add-device":
        if not 1 <= len(args.device_code) <= 32:
            sys.exit("기기 코드는 1~32자입니다.")
        path = Path(args.key_file) if args.key_file else None
        if path:  # DB에 넣기 전에 파일을 쓸 수 있는지 먼저 확인한다
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch(mode=0o600, exist_ok=True)
            path.chmod(0o600)
        try:
            key = add_device(args.db, args.device_code)
        except pymysql.err.IntegrityError:
            sys.exit("이미 있는 기기 코드입니다.")
        if path:
            path.write_text(key + "\n", encoding="utf-8")
            print(f"기기 {args.device_code}를 등록했습니다. 기기 키는 {path}에 저장했습니다.")
        else:
            print(f"기기 {args.device_code}를 등록했습니다.")
            print(f"기기 키(다시 볼 수 없습니다): {key}")


if __name__ == "__main__":
    main()
