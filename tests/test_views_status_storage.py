"""상태·기록·요약·사료통 조회 (04-db-design 6 계산 규칙)."""
from datetime import timedelta

from conftest import meal_at


def test_status_online_window(owner, clock):
    t0 = clock.t
    r = owner.dev("POST", "/status", {"state": "eating", "error_code": None})
    assert r.get_json()["data"]["received_at"] == t0.isoformat() + "+09:00"
    clock.set(t0 + timedelta(seconds=30))
    s = owner.get("/status").get_json()["data"]
    assert s == {"online": True, "last_seen_at": t0.isoformat() + "+09:00", "state": "eating", "error_code": None}
    clock.set(t0 + timedelta(seconds=31))
    assert owner.get("/status").get_json()["data"]["online"] is False


def test_status_validation(owner):
    assert owner.dev("POST", "/status", {"state": "sleeping"}).status_code == 400
    assert owner.dev("POST", "/status", {"state": "error", "error_code": "BOOM"}).status_code == 400
    assert owner.dev("POST", "/status", {"state": "error", "error_code": "CAMERA_ERROR"}).status_code == 200


def test_feedings_range_and_order(owner, clock):
    owner.configure(1000, 100, 1)
    today = clock.t.replace(hour=12, minute=0)
    clock.set(today)
    yesterday = today - timedelta(days=1)
    meal_at(owner, clock, yesterday, local_id="y")
    meal_at(owner, clock, today - timedelta(hours=3), local_id="t1")
    meal_at(owner, clock, today - timedelta(hours=1), local_id="t2")
    items = owner.get("/feedings").get_json()["data"]["items"]
    assert [i["requested_at"][11:16] for i in items] == ["11:00", "09:00"]  # 오늘, 최신순
    d_y = yesterday.date().isoformat()
    d_t = today.date().isoformat()
    assert len(owner.get(f"/feedings?from={d_y}&to={d_y}").get_json()["data"]["items"]) == 1
    assert len(owner.get(f"/feedings?from={d_y}&to={d_t}").get_json()["data"]["items"]) == 3
    assert owner.get(f"/feedings?from={d_t}&to={d_y}").status_code == 400
    assert owner.get("/feedings?from=2026/11/23").status_code == 400
    keys = {"id", "trigger", "requested_at", "result", "reject_reason", "target_g", "dispensed_g",
            "eat_started_at", "eat_ended_at", "eaten_g", "left_g"}
    assert set(items[0]) == keys


def test_summary(owner, clock):
    owner.configure(300, 100, 1)
    noon = clock.t.replace(hour=12, minute=0)
    clock.set(noon)
    meal_at(owner, clock, noon - timedelta(days=1), local_id="y", out_g=100, left=0)  # 어제: 빼야 함
    meal_at(owner, clock, noon - timedelta(hours=4), local_id="a", out_g=102, left=4)  # 98
    meal_at(owner, clock, noon - timedelta(hours=2), local_id="b", out_g=98, left=6)   # 92
    owner.feed(noon - timedelta(hours=1), local_id="r", local_reject_reason="NO_FOOD")
    s = owner.get("/feedings/summary").get_json()["data"]
    assert s == {
        "date": noon.date().isoformat(), "meal_count": 2, "total_dispensed_g": 200, "total_eaten_g": 190,
        "daily_max_g": 300,
        "last_meal": {"eat_ended_at": (noon - timedelta(hours=2) + timedelta(minutes=12)).isoformat() + "+09:00",
                      "eaten_g": 92},
    }
    y = owner.get(f"/feedings/summary?date={(noon - timedelta(days=1)).date()}").get_json()["data"]
    assert y["meal_count"] == 1 and y["total_eaten_g"] == 100
    empty = owner.get("/feedings/summary?date=2020-01-01").get_json()["data"]
    assert empty["meal_count"] == 0 and empty["last_meal"] is None and empty["total_eaten_g"] == 0
    assert owner.get("/feedings/summary?date=today").status_code == 400


def test_storage(owner, clock):
    assert owner.get("/storage").get_json() == {"success": True, "data": None}

    def report(temp, hum, g, at):
        r = owner.dev("POST", "/storage", {"temperature_c": temp, "humidity_pct": hum,
                                            "tank_weight_g": g, "measured_at": at.isoformat() + "+09:00"})
        assert r.status_code == 200, r.get_json()

    t = clock.t
    report(24.5, 48.0, 820, t)
    assert owner.get("/storage").get_json()["data"] == {
        "temperature_c": 24.5, "humidity_pct": 48.0, "remaining_g": 820,
        "measured_at": t.isoformat() + "+09:00", "warning": None}
    report(24.0, 65.0, 810, t + timedelta(minutes=1))
    assert owner.get("/storage").get_json()["data"]["warning"] == "HIGH_HUMIDITY"
    report(30.0, 70.0, 800, t + timedelta(minutes=2))
    d = owner.get("/storage").get_json()["data"]
    assert d["warning"] == "HIGH_TEMP" and d["remaining_g"] == 800   # 둘 다면 HIGH_TEMP
    report(29.9, 64.9, 790, t + timedelta(minutes=3))
    assert owner.get("/storage").get_json()["data"]["warning"] is None
    # 늦게 도착한 예전 측정값은 최신 값을 덮지 않는다
    report(35.0, 90.0, 100, t - timedelta(minutes=10))
    assert owner.get("/storage").get_json()["data"]["remaining_g"] == 790


def test_storage_validation(owner):
    bad = {"temperature_c": "hot", "humidity_pct": 120, "tank_weight_g": -5, "measured_at": None}
    r = owner.dev("POST", "/storage", bad)
    assert r.status_code == 400
    assert {f["field"] for f in r.get_json()["error"]["fields"]} == {
        "temperature_c", "humidity_pct", "tank_weight_g", "measured_at"}
