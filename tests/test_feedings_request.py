"""급식 요청과 거절 사유 (03-api-spec 7-2, 04-db-design 6)."""
from datetime import timedelta

from conftest import meal_at


def test_not_configured(owner, clock):
    d = owner.feed(clock.t)
    assert d == {"allowed": False, "feeding_id": d["feeding_id"], "amount_g": None, "reason": "NOT_CONFIGURED"}
    item = owner.get("/feedings").get_json()["data"]["items"][0]
    assert item["result"] == "rejected" and item["reject_reason"] == "NOT_CONFIGURED"


def test_allowed(owner, clock):
    owner.configure(300, 100, 180)
    d = owner.feed(clock.t)
    assert d["allowed"] is True and d["amount_g"] == 100 and d["reason"] is None
    item = owner.get(f"/feedings/{d['feeding_id']}").get_json()["data"]
    assert item["result"] == "in_progress" and item["target_g"] == 100 and item["trigger"] == "sit"


def test_eating(owner, clock):
    owner.configure(300, 100, 1)
    first = owner.feed(clock.t, local_id="a")
    owner.dispense(first["feeding_id"])
    d = owner.feed(clock.t + timedelta(minutes=5), local_id="b")
    assert d["allowed"] is False and d["reason"] == "EATING"


def test_too_soon(owner, clock):
    owner.configure(300, 100, 180)
    start = clock.t - timedelta(minutes=30)
    owner.full_meal(start)
    d = owner.feed(start + timedelta(minutes=179), local_id="soon")
    assert d["reason"] == "TOO_SOON"
    d = owner.feed(start + timedelta(minutes=180), local_id="ok")
    assert d["allowed"] is True


def test_daily_limit_uses_dispensed_g(owner, clock):
    owner.configure(200, 100, 1)
    start = clock.t.replace(hour=1, minute=0)
    clock.set(start + timedelta(minutes=30))
    owner.full_meal(start, out_g=102)              # 오늘 준 양 102
    d = owner.feed(start + timedelta(minutes=20), local_id="x")
    assert d["reason"] == "DAILY_LIMIT"           # 102 + 100 > 200


def test_daily_limit_exactly_at_max_is_allowed(owner, clock):
    owner.configure(200, 100, 1)
    start = clock.t.replace(hour=1, minute=0)
    clock.set(start + timedelta(minutes=30))
    owner.full_meal(start, out_g=100)
    d = owner.feed(start + timedelta(minutes=20), local_id="x")
    assert d["allowed"] is True                   # 100 + 100 = 200, 넘지 않음


def test_daily_limit_uses_target_g_when_not_dispensed(owner, clock):
    """배출 보고 없이 40분이 지나 닫힌 기록은 target_g로 센다."""
    owner.configure(150, 100, 1)
    start = clock.t.replace(hour=1, minute=0)
    clock.set(start + timedelta(minutes=41))
    owner.feed(start, local_id="a")               # 배출 보고 없음
    d = owner.feed(start + timedelta(minutes=41), local_id="b")
    assert d["reason"] == "DAILY_LIMIT"           # 닫힌 기록 target 100 + 100 > 150


def test_rejected_and_failed_not_counted(owner, clock):
    owner.configure(100, 100, 1)
    start = clock.t.replace(hour=1, minute=0)
    clock.set(start + timedelta(minutes=10))
    owner.feed(start, local_id="nf", local_reject_reason="NO_FOOD")
    d = owner.feed(start + timedelta(minutes=1), local_id="f")
    r = owner.dev("PATCH", f"/feedings/{d['feeding_id']}/dispense",
                  {"result": "failed", "tank_before_g": 0, "tank_after_g": 0, "dispensed_g": 0, "fail_reason": "NO_OUTPUT"})
    assert r.status_code == 200
    d = owner.feed(start + timedelta(minutes=3), local_id="ok")
    assert d["allowed"] is True


def test_yesterday_not_counted(owner, clock):
    owner.configure(100, 100, 1)
    today_1am = clock.t.replace(hour=1, minute=0)
    clock.set(today_1am)
    meal_at(owner, clock, today_1am - timedelta(hours=2))  # 어제 23시
    d = owner.feed(today_1am, local_id="today")
    assert d["allowed"] is True


def test_local_reject_reasons(owner, clock):
    owner.configure()
    for i, reason in enumerate(("NO_FOOD", "DEVICE_ERROR")):
        d = owner.feed(clock.t + timedelta(seconds=i), local_id=reason, local_reject_reason=reason)
        assert d["allowed"] is False and d["reason"] == reason


def test_duplicate_local_id_records_once(owner, clock, sql):
    owner.configure()
    a = owner.feed(clock.t, local_id="same")
    b = owner.feed(clock.t, local_id="same")
    assert a == b
    assert len(sql("SELECT id FROM feedings")) == 1


def test_schedule_trigger(owner, clock):
    owner.configure()
    d = owner.feed(clock.t, trigger="schedule")
    assert owner.get(f"/feedings/{d['feeding_id']}").get_json()["data"]["trigger"] == "schedule"


def test_feed_request_validation(owner, clock):
    bad = [
        ({}, {"trigger", "requested_at", "local_id"}),
        ({"trigger": "bark", "requested_at": "어제", "local_id": "x" * 65}, {"trigger", "requested_at", "local_id"}),
        ({"trigger": "sit", "requested_at": "2026-11-23T08:00:00+09:00", "local_id": "a",
          "local_reject_reason": "EATING"}, {"local_reject_reason"}),
    ]
    for body, fields in bad:
        r = owner.dev("POST", "/feed-requests", body)
        e = r.get_json()["error"]
        assert r.status_code == 400 and e["code"] == "VALIDATION_ERROR"
        assert {f["field"] for f in e["fields"]} == fields


def test_daily_limit_checked_before_too_soon(owner, clock):
    """하루 총량과 간격 부족이 둘 다 해당하면 DAILY_LIMIT."""
    owner.configure(150, 100, 180)
    start = clock.t.replace(hour=1, minute=0)
    clock.set(start + timedelta(minutes=30))
    owner.full_meal(start)                          # 102g, 간격 180분
    d = owner.feed(start + timedelta(minutes=20), local_id="both")
    assert d["reason"] == "DAILY_LIMIT"
