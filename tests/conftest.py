"""테스트 공통 준비.

이 저장소는 서버(BAPGYEOL-server)만 담는다. 테스트는 MySQL의 별도 DB(BAPGYEOL_TEST_DB_NAME, 기본 bapgyeol_test)를 쓴다.
DB를 쓰는 테스트가 처음 돌 때 schema.sql로 테이블을 새로 만들고, 그런 테스트마다 모든 테이블을 비운다.
급식기(라즈베리파이) 쪽 프로그램과 그 테스트는 BAPGYEOL 저장소에 있다.
"""
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

import hashlib
import pymysql
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "server"))

from config import Config  # noqa: E402
import manage  # noqa: E402

from bapgyeol import create_app  # noqa: E402
from bapgyeol.common import timeutil  # noqa: E402

TEST_DB = os.environ.get("BAPGYEOL_TEST_DB_NAME", "bapgyeol_test")
assert TEST_DB != Config.DB_NAME, "테스트 DB 이름이 운영 DB와 같으면 안 된다"

TABLES = ("motor_commands", "notifications", "sensor_readings", "device_status", "device_details", "feedings",
          "feeding_settings", "devices", "users")
PASSWORD = "test-pass-1234"


def kst(dt):
    """naive 한국 시각 → '+09:00' ISO 문자열"""
    return timeutil.to_iso(dt)


@pytest.fixture(scope="session")
def app():
    manage.init_db(TEST_DB, reset=True)
    return create_app({"DB_NAME": TEST_DB, "BCRYPT_ROUNDS": 4, "TESTING": True})


def _raw_conn():
    return pymysql.connect(
        host=Config.DB_HOST, port=Config.DB_PORT, user=Config.DB_USER,
        password=Config.DB_PASSWORD, database=TEST_DB, charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor, autocommit=True,
        init_command="SET time_zone = '+09:00'",
    )


@pytest.fixture()
def sql(app):
    conn = _raw_conn()

    def run(stmt, args=None):
        with conn.cursor() as cur:
            cur.execute(stmt, args)
            return cur.fetchall()

    yield run
    conn.close()


@pytest.fixture(autouse=True)
def clean_db(request):
    """DB를 쓰는 테스트(app 픽스처를 쓰는 테스트)만 시작 전에 테이블을 비운다."""
    if "app" not in request.fixturenames:
        yield
        return
    request.getfixturevalue("app")
    conn = _raw_conn()
    with conn.cursor() as cur:
        cur.execute("SET FOREIGN_KEY_CHECKS = 0")
        for t in TABLES:
            cur.execute(f"TRUNCATE TABLE {t}")
        cur.execute("SET FOREIGN_KEY_CHECKS = 1")
    conn.close()
    yield


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def clock(monkeypatch):
    """서버의 '지금'을 바꿀 수 있는 시계. clock.set(dt), clock.advance(minutes=..)"""

    class _Clock:
        def __init__(self):
            self.t = datetime.now(timeutil.tz()).replace(tzinfo=None, microsecond=0)

        def __call__(self):
            return self.t

        def set(self, dt):
            self.t = dt

        def advance(self, **kw):
            self.t += timedelta(**kw)

    c = _Clock()
    monkeypatch.setattr(timeutil, "now", c)
    return c


def add_device(sql, code="BG-0001", key="device-key-0001"):
    h = hashlib.sha256(key.encode()).hexdigest()
    sql("INSERT INTO devices (device_code, device_key_hash) VALUES (%s, %s)", (code, h))
    return key


class Owner:
    """보호자 한 명 + 연결된 급식기 한 대를 다루는 도우미."""

    def __init__(self, client, token, device_key, user_id):
        self.c = client
        self.token = token
        self.key = device_key
        self.user_id = user_id

    # 보호자 웹 API
    def get(self, path, **kw):
        return self.c.get("/api/v1" + path, headers={"Authorization": f"Bearer {self.token}"}, **kw)

    def put(self, path, body):
        return self.c.put("/api/v1" + path, json=body, headers={"Authorization": f"Bearer {self.token}"})

    def post(self, path, body=None):
        return self.c.post("/api/v1" + path, json=body, headers={"Authorization": f"Bearer {self.token}"})

    def configure(self, daily=300, per_meal=100, interval=180):
        r = self.put("/settings", {"daily_max_g": daily, "per_meal_g": per_meal, "min_interval_min": interval})
        assert r.status_code == 200, r.get_json()
        return r.get_json()["data"]

    # 급식기 API
    def dev(self, method, path, body=None):
        return self.c.open("/api/v1/device" + path, method=method, json=body,
                           headers={"X-Device-Key": self.key})

    def feed(self, requested_at, local_id=None, trigger="sit", local_reject_reason=None):
        body = {"trigger": trigger, "requested_at": kst(requested_at),
                "local_id": local_id or f"l-{requested_at.isoformat()}"}
        if local_reject_reason:
            body["local_reject_reason"] = local_reject_reason
        r = self.dev("POST", "/feed-requests", body)
        assert r.status_code == 200, r.get_json()
        return r.get_json()["data"]

    def dispense(self, fid, out_g=102, before=1000):
        r = self.dev("PATCH", f"/feedings/{fid}/dispense",
                     {"result": "ok", "tank_before_g": before, "tank_after_g": before - out_g,
                      "dispensed_g": out_g})
        assert r.status_code == 200, r.get_json()

    def meal(self, fid, start, end, eaten, left):
        return self.dev("PATCH", f"/feedings/{fid}/meal",
                        {"eat_started_at": kst(start) if start else None, "eat_ended_at": kst(end),
                         "eaten_g": eaten, "left_g": left})

    def full_meal(self, at, out_g=102, left=4, local_id=None):
        d = self.feed(at, local_id=local_id)
        assert d["allowed"], d
        self.dispense(d["feeding_id"], out_g)
        r = self.meal(d["feeding_id"], at + timedelta(minutes=1), at + timedelta(minutes=12), out_g - left, left)
        assert r.status_code == 200, r.get_json()
        return d["feeding_id"]


def meal_at(owner, clock, at, **kw):
    """지난 시각의 식사를 기록한다. 그 시각으로 서버 시계를 잠깐 돌려 40분 닫기에 걸리지 않게 한다."""
    saved = clock.t
    clock.set(at + timedelta(minutes=15))
    fid = owner.full_meal(at, **kw)
    clock.set(saved)
    return fid


def make_owner(client, sql, email="owner@example.com", code="BG-0001", key=None):
    key = add_device(sql, code, key or f"key-{code}")
    r = client.post("/api/v1/auth/signup", json={
        "email": email, "password": PASSWORD, "name": "보호자", "pet_name": "초코", "device_code": code})
    assert r.status_code == 201, r.get_json()
    user_id = r.get_json()["data"]["user_id"]
    r = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200, r.get_json()
    return Owner(client, r.get_json()["data"]["token"], key, user_id)


@pytest.fixture()
def owner(client, sql):
    return make_owner(client, sql)


