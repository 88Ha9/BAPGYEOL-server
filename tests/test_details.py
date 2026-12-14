"""기기 세부정보 보고·조회 (03-api-spec 7-7, 04-db-design 4-8)."""
import json
from datetime import timedelta

import pytest

from conftest import make_owner

AT = "2026-12-14T15:20:00+09:00"


def report_body(**over):
    body = {
        "measured_at": AT,
        "stm32": {"connected": True, "fw": "0.1"},
        "motor": {"state": "idle", "bowl_home": None, "lower_motor_enabled": False},
        "power": {"state": "battery", "fault": None, "out_12v": True, "v12_mv": 12030, "v5_mv": 5012},
    }
    body.update(over)
    return body


def fields(r):
    assert r.status_code == 400 and r.get_json()["error"]["code"] == "VALIDATION_ERROR"
    return {f["field"] for f in r.get_json()["error"]["fields"]}


def test_report_then_get_same_values(owner, clock):
    assert owner.get("/device-details").get_json() == {"success": True, "data": None}
    t0 = clock.t
    r = owner.dev("POST", "/details", report_body())
    assert r.status_code == 200
    assert r.get_json()["data"] == {"received_at": t0.isoformat() + "+09:00"}
    assert owner.get("/device-details").get_json()["data"] == {
        "received_at": t0.isoformat() + "+09:00", "measured_at": AT,
        "stm32": {"connected": True, "fw": "0.1"},
        "motor": {"state": "idle", "bowl_home": None, "lower_motor_enabled": False},
        "power": {"state": "battery", "fault": None, "out_12v": True, "v12_mv": 12030, "v5_mv": 5012},
    }


def test_motor_and_power_null_and_stm32_disconnected(owner):
    body = report_body(stm32={"connected": False, "fw": None}, motor=None, power=None)
    assert owner.dev("POST", "/details", body).status_code == 200
    d = owner.get("/device-details").get_json()["data"]
    assert d["stm32"] == {"connected": False, "fw": None} and d["motor"] is None and d["power"] is None
    # motor, power 키가 아예 없어도 null로 본다
    body = {"measured_at": AT, "stm32": {"connected": True}}
    assert owner.dev("POST", "/details", body).status_code == 200
    d = owner.get("/device-details").get_json()["data"]
    assert d["stm32"] == {"connected": True, "fw": None} and d["motor"] is None and d["power"] is None


def test_unknown_power_state_and_boundaries_are_accepted(owner):
    """펌웨어가 값을 늘릴 수 있어 state·fault는 길이만 본다. 전압은 0과 100000이 경계."""
    power = {"state": "x" * 24, "fault": "y" * 24, "out_12v": False, "v12_mv": 0, "v5_mv": 100000}
    assert owner.dev("POST", "/details", report_body(power=power)).status_code == 200
    assert owner.get("/device-details").get_json()["data"]["power"] == power
    assert owner.dev("POST", "/details", report_body(stm32={"connected": True, "fw": "f" * 32})).status_code == 200


def test_validation_failures(owner):
    ok = report_body()

    def without(key, sub=None):
        body = json.loads(json.dumps(ok))
        if sub:
            del body[key][sub]
        else:
            del body[key]
        return body

    assert fields(owner.dev("POST", "/details", without("stm32", "connected"))) == {"stm32.connected"}
    assert fields(owner.dev("POST", "/details", without("measured_at"))) == {"measured_at"}
    assert fields(owner.dev("POST", "/details", without("stm32"))) == {"stm32"}
    assert fields(owner.dev("POST", "/details", report_body(measured_at="어제"))) == {"measured_at"}

    power = dict(ok["power"], v12_mv="12030")
    assert fields(owner.dev("POST", "/details", report_body(power=power))) == {"power.v12_mv"}
    for bad in (-1, 100001, 12.5, True):
        power = dict(ok["power"], v5_mv=bad)
        assert fields(owner.dev("POST", "/details", report_body(power=power))) == {"power.v5_mv"}, bad

    power = dict(ok["power"], state=3, fault="z" * 25, out_12v="yes")
    assert fields(owner.dev("POST", "/details", report_body(power=power))) == {
        "power.state", "power.fault", "power.out_12v"}
    motor = {"state": "sleeping", "bowl_home": 1, "lower_motor_enabled": "no"}
    assert fields(owner.dev("POST", "/details", report_body(motor=motor))) == {
        "motor.state", "motor.bowl_home", "motor.lower_motor_enabled"}
    assert fields(owner.dev("POST", "/details", report_body(stm32={"connected": 1, "fw": "f" * 33}))) == {
        "stm32.connected", "stm32.fw"}
    assert fields(owner.dev("POST", "/details", report_body(motor="idle", power=[]))) == {"motor", "power"}
    # 본문이 객체가 아님 (기존 API처럼 body와 빠진 필수 칸이 함께 나온다)
    for body in ([1, 2], "x", None):
        assert fields(owner.dev("POST", "/details", body)) == {"body", "measured_at", "stm32"}
    # 실패한 보고는 아무것도 저장하지 않는다
    assert owner.get("/device-details").get_json()["data"] is None


def test_unknown_keys_are_not_stored(owner, sql):
    body = report_body(secret="top", extra={"a": 1})
    body["stm32"]["debug"] = "x"
    body["motor"]["rpm"] = 100
    body["power"]["temp_c"] = 40
    assert owner.dev("POST", "/details", body).status_code == 200
    stored = json.loads(sql("SELECT details FROM device_details")[0]["details"])
    assert set(stored) == {"stm32", "motor", "power"}
    assert set(stored["stm32"]) == {"connected", "fw"}
    assert set(stored["motor"]) == {"state", "bowl_home", "lower_motor_enabled"}
    assert set(stored["power"]) == {"state", "fault", "out_12v", "v12_mv", "v5_mv"}
    assert set(owner.get("/device-details").get_json()["data"]) == {
        "received_at", "measured_at", "stm32", "motor", "power"}
    assert len(sql("SELECT device_id FROM device_details")) == 1


def test_late_older_report_does_not_overwrite(owner, clock):
    t = clock.t
    at = lambda m: (t + timedelta(minutes=m)).isoformat() + "+09:00"
    owner.dev("POST", "/details", report_body(measured_at=at(0), stm32={"connected": True, "fw": "new"}))
    clock.advance(minutes=1)
    r = owner.dev("POST", "/details", report_body(measured_at=at(-10), stm32={"connected": False, "fw": "old"}))
    assert r.status_code == 200  # 받기는 하지만 저장하지 않는다
    d = owner.get("/device-details").get_json()["data"]
    assert d["stm32"] == {"connected": True, "fw": "new"} and d["measured_at"] == at(0)
    assert d["received_at"] == t.isoformat() + "+09:00"
    # 더 새로운 보고는 덮어쓴다
    owner.dev("POST", "/details", report_body(measured_at=at(5), stm32={"connected": True, "fw": "newer"}))
    d = owner.get("/device-details").get_json()["data"]
    assert d["stm32"]["fw"] == "newer" and d["measured_at"] == at(5)


def test_auth_and_isolation(client, sql, owner):
    assert client.post("/api/v1/device/details", json=report_body()).status_code == 401
    r = client.post("/api/v1/device/details", json=report_body(), headers={"X-Device-Key": "wrong"})
    assert r.status_code == 401
    assert client.get("/api/v1/device-details").status_code == 401

    other = make_owner(client, sql, email="other@example.com", code="BG-0002")
    owner.dev("POST", "/details", report_body(stm32={"connected": True, "fw": "mine"}))
    assert other.get("/device-details").get_json()["data"] is None  # 남의 급식기 값은 보이지 않는다
    other.dev("POST", "/details", report_body(stm32={"connected": False, "fw": "theirs"}))
    assert owner.get("/device-details").get_json()["data"]["stm32"]["fw"] == "mine"
    assert other.get("/device-details").get_json()["data"]["stm32"]["fw"] == "theirs"


def test_no_linked_device_is_forbidden(owner, sql):
    sql("UPDATE devices SET user_id = NULL")
    assert owner.get("/device-details").status_code == 403


def test_migrate_creates_device_details_once(app, sql):
    import manage
    sql("DROP TABLE device_details")
    assert manage.migrate(app.config["DB_NAME"]) == ["device_details"]
    assert manage.migrate(app.config["DB_NAME"]) == []
    sql("INSERT INTO devices (device_code, device_key_hash) VALUES ('BG-9', 'h')")
    sql("INSERT INTO device_details (device_id, measured_at, details, received_at) "
        "VALUES (1, NOW(), '{}', NOW())")  # 만든 테이블이 쓸 수 있는 모양이다
