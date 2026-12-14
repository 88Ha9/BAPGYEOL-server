"""배출·식사 결과 보고, 먹은 양 계산, 알림 생성, 40분 닫기."""
from datetime import timedelta

import pytest


@pytest.fixture()
def fed(owner, clock):
    """배출까지 끝난 급식 한 건 (나간 양 102g)."""
    owner.configure(300, 100, 1)
    at = clock.t - timedelta(minutes=15)
    d = owner.feed(at, local_id="fed")
    owner.dispense(d["feeding_id"], out_g=102, before=1000)
    return d["feeding_id"], at


# ---- 먹은 양 = 나간 양 − 회수한 양 ----

def test_eaten_equals_dispensed_minus_left(owner, fed, sql):
    fid, at = fed
    r = owner.meal(fid, at + timedelta(minutes=1), at + timedelta(minutes=12), 98, 4)
    assert r.status_code == 200
    item = owner.get(f"/feedings/{fid}").get_json()["data"]
    assert item["result"] == "done"
    assert (item["dispensed_g"], item["left_g"], item["eaten_g"]) == (102, 4, 98)
    row = sql("SELECT tank_before_g, tank_after_g FROM feedings WHERE id=%s", (fid,))[0]
    assert (row["tank_before_g"], row["tank_after_g"]) == (1000, 898)


@pytest.mark.parametrize("sent,left,stored", [
    (90, 4, 98),     # 기기 값이 틀림 → 서버 값
    (100, 4, 98),
    (-2, 104, 0),    # 회수한 양이 나간 양보다 큼 → 0
    (0, 103, 0),
    (None, 4, 98),   # 기기가 eaten_g를 안 보내도 된다
])
def test_server_computes_eaten(owner, fed, caplog, sent, left, stored):
    fid, at = fed
    with caplog.at_level("WARNING", logger="bapgyeol.feedings"):
        r = owner.meal(fid, at + timedelta(minutes=1), at + timedelta(minutes=12), sent, left)
    assert r.status_code == 200, r.get_json()
    item = owner.get(f"/feedings/{fid}").get_json()["data"]
    assert item["result"] == "done" and item["eaten_g"] == stored and item["left_g"] == left
    n = owner.get("/notifications").get_json()["data"]["items"][0]
    assert n["data"]["eaten_g"] == stored
    mismatch = sent is not None and sent != stored
    assert any("서버 계산값" in m for m in caplog.messages) == mismatch


def test_eaten_zero_allows_no_start(owner, fed):
    """회수한 양이 나간 양 이상이면 먹은 양 0 → 시작 시각 없이 받는다."""
    fid, at = fed
    r = owner.meal(fid, None, at + timedelta(minutes=30), 5, 110)
    assert r.status_code == 200
    assert owner.get(f"/feedings/{fid}").get_json()["data"]["eaten_g"] == 0


def test_meal_end_before_start(owner, fed):
    fid, at = fed
    r = owner.meal(fid, at + timedelta(minutes=12), at + timedelta(minutes=1), 98, 4)
    e = r.get_json()["error"]
    assert r.status_code == 400 and e["code"] == "VALIDATION_ERROR"
    assert e["fields"][0]["field"] == "eat_ended_at"


def test_meal_validation(owner, fed):
    fid, at = fed
    r = owner.dev("PATCH", f"/feedings/{fid}/meal", {"eaten_g": "98", "left_g": -1, "eat_ended_at": "x"})
    e = r.get_json()["error"]
    assert r.status_code == 400
    assert {f["field"] for f in e["fields"]} == {"eaten_g", "left_g", "eat_ended_at"}
    # 먹었는데 시작 시각이 없음
    r = owner.meal(fid, None, at + timedelta(minutes=12), 98, 4)
    assert r.status_code == 400
    assert r.get_json()["error"]["fields"][0]["field"] == "eat_started_at"


def test_not_eaten_retrieved(owner, fed):
    """30분 동안 안 먹고 회수: 시작 시각 없음, 먹은 양 0, 회수한 양 = 나간 양."""
    fid, at = fed
    end = at.replace(second=0) + timedelta(minutes=30)
    r = owner.meal(fid, None, end, 0, 102)
    assert r.status_code == 200
    item = owner.get(f"/feedings/{fid}").get_json()["data"]
    assert item["eaten_g"] == 0 and item["left_g"] == 102 and item["eat_started_at"] is None
    n = owner.get("/notifications").get_json()["data"]["items"][0]
    assert n["type"] == "MEAL_DONE" and "먹지 않아" in n["message"]


def test_meal_conflicts(owner, fed, clock):
    fid, at = fed
    assert owner.meal(fid, at + timedelta(minutes=1), at + timedelta(minutes=12), 98, 4).status_code == 200
    r = owner.meal(fid, at + timedelta(minutes=1), at + timedelta(minutes=12), 98, 4)
    assert r.status_code == 409 and r.get_json()["error"]["code"] == "CONFLICT"
    # 배출 보고 전 식사 보고
    d = owner.feed(clock.t, local_id="new")
    r = owner.meal(d["feeding_id"], clock.t, clock.t + timedelta(minutes=5), 0, 0)
    assert r.status_code == 409
    # 거절된 기록에는 보고할 수 없다
    rej = owner.feed(clock.t + timedelta(minutes=1), local_id="rej")
    assert rej["reason"] == "EATING"
    r = owner.dev("PATCH", f"/feedings/{rej['feeding_id']}/dispense",
                  {"result": "ok", "tank_before_g": 10, "tank_after_g": 0, "dispensed_g": 10})
    assert r.status_code == 409
    assert owner.dev("PATCH", "/feedings/9999/meal", {"eat_ended_at": "2026-11-23T08:00:00+09:00",
                                                     "eaten_g": 0, "left_g": 0}).status_code == 404


# ---- 배출 보고 ----

def test_dispense_validation_and_conflict(owner, clock):
    owner.configure()
    d = owner.feed(clock.t)
    fid = d["feeding_id"]
    r = owner.dev("PATCH", f"/feedings/{fid}/dispense",
                  {"result": "ok", "tank_before_g": 1000, "tank_after_g": 900, "dispensed_g": 102})
    assert r.status_code == 400
    assert r.get_json()["error"]["fields"][0]["field"] == "dispensed_g"
    r = owner.dev("PATCH", f"/feedings/{fid}/dispense", {"result": "failed"})
    assert r.status_code == 400  # fail_reason 필요
    r = owner.dev("PATCH", f"/feedings/{fid}/dispense", {"result": "maybe"})
    assert r.status_code == 400
    owner.dispense(fid)
    r = owner.dev("PATCH", f"/feedings/{fid}/dispense",
                  {"result": "ok", "tank_before_g": 1000, "tank_after_g": 898, "dispensed_g": 102})
    assert r.status_code == 409 and r.get_json()["error"]["code"] == "CONFLICT"


# ---- 알림 생성 ----

def test_meal_done_notification(owner, fed):
    fid, at = fed
    end = at.replace(hour=8, minute=12, second=0)
    start = end - timedelta(minutes=11)
    r = owner.meal(fid, start, end, 98, 4)
    nid = r.get_json()["data"]["notification_id"]
    assert r.get_json()["data"] == {"feeding_id": fid, "notification_id": nid}
    items = owner.get("/notifications").get_json()["data"]["items"]
    assert len(items) == 1
    n = items[0]
    assert n["id"] == nid and n["type"] == "MEAL_DONE" and n["title"] == "식사 완료"
    assert n["message"] == "초코가 오전 8:12에 98g 잘 먹었어요."
    assert n["data"] == {"feeding_id": fid, "eat_ended_at": end.isoformat() + "+09:00", "eaten_g": 98}
    assert n["is_read"] is False and n["created_at"].endswith("+09:00")


def test_afternoon_message(owner, fed):
    fid, at = fed
    end = at.replace(hour=13, minute=5, second=0)
    owner.meal(fid, end - timedelta(minutes=5), end, 98, 4)
    assert owner.get("/notifications").get_json()["data"]["items"][0]["message"] == "초코가 오후 1:05에 98g 잘 먹었어요."


def test_dispense_failed_notification_and_status(owner, clock):
    owner.configure()
    d = owner.feed(clock.t)
    r = owner.dev("PATCH", f"/feedings/{d['feeding_id']}/dispense",
                  {"result": "failed", "tank_before_g": 800, "tank_after_g": 800, "dispensed_g": 0,
                   "fail_reason": "NO_OUTPUT"})
    assert r.get_json()["data"] == {"feeding_id": d["feeding_id"], "result": "failed"}
    item = owner.get(f"/feedings/{d['feeding_id']}").get_json()["data"]
    assert item["result"] == "failed"
    n = owner.get("/notifications").get_json()["data"]["items"][0]
    assert n["type"] == "DISPENSE_FAILED" and n["data"] == {"feeding_id": d["feeding_id"]}
    st = owner.get("/status").get_json()["data"]
    assert st["state"] == "error" and st["error_code"] == "DISPENSE_FAILED"
    # 배출 실패 뒤에는 식사 중이 아니므로 다음 요청은 EATING이 아니다
    assert owner.feed(clock.t + timedelta(minutes=1), local_id="next")["reason"] is None


def test_notifications_filters_and_read(owner, clock):
    owner.configure(300, 100, 1)
    t0 = clock.t - timedelta(hours=2)
    clock.set(t0)
    owner.full_meal(t0 - timedelta(minutes=13), local_id="a")
    clock.set(t0 + timedelta(minutes=30))
    owner.full_meal(t0 + timedelta(minutes=5), local_id="b")
    items = owner.get("/notifications").get_json()["data"]["items"]
    assert [i["data"]["feeding_id"] for i in items] == [2, 1]  # 최신순
    first_id = items[1]["id"]
    r = owner.post(f"/notifications/{first_id}/read")
    assert r.get_json()["data"] == {"id": first_id, "is_read": True}
    unread = owner.get("/notifications?unread=true").get_json()["data"]["items"]
    assert [i["id"] for i in unread] == [items[0]["id"]]
    since = (t0 + timedelta(minutes=1)).isoformat() + "+09:00"
    recent = owner.get("/notifications", query_string={"since": since}).get_json()["data"]["items"]
    assert [i["id"] for i in recent] == [items[0]["id"]]
    assert owner.get("/notifications?since=yesterday").status_code == 400
    assert owner.get("/notifications?unread=yes").status_code == 400


# ---- 40분 닫기 ----

def test_close_after_40_minutes(owner, clock, sql):
    owner.configure(300, 100, 1)
    at = clock.t
    d = owner.feed(at, local_id="slow")
    owner.dispense(d["feeding_id"])
    clock.set(at + timedelta(minutes=39, seconds=59))
    assert owner.get(f"/feedings/{d['feeding_id']}").get_json()["data"]["result"] == "in_progress"
    assert owner.feed(at + timedelta(minutes=39), local_id="x")["reason"] == "EATING"

    clock.set(at + timedelta(minutes=40))
    item = owner.get(f"/feedings/{d['feeding_id']}").get_json()["data"]
    assert item["result"] == "done"
    assert item["eaten_g"] is None and item["eat_ended_at"] is None
    assert item["dispensed_g"] == 102                       # 나간 양은 남는다
    assert sql("SELECT COUNT(*) AS n FROM notifications")[0]["n"] == 0  # 알림 없음

    # 닫힌 뒤 늦게 온 식사 결과는 받지 않는다
    r = owner.meal(d["feeding_id"], at + timedelta(minutes=1), at + timedelta(minutes=12), 98, 4)
    assert r.status_code == 409
    # 이제 식사 중이 아니다
    assert owner.feed(at + timedelta(minutes=41), local_id="y")["allowed"] is True

    s = owner.get("/feedings/summary").get_json()["data"]
    assert s["meal_count"] == 1 and s["total_dispensed_g"] == 102 and s["total_eaten_g"] == 0
    assert s["last_meal"] is None


@pytest.mark.parametrize("state", ["eating", "retrieving"])
def test_not_closed_while_device_waits(owner, clock, state):
    """강아지가 갈 때까지 기다리는 동안은 40분이 지나도 닫지 않고, 식사 결과를 받는다."""
    owner.configure(300, 100, 1)
    at = clock.t
    fid = owner.feed(at, local_id="long")["feeding_id"]
    owner.dispense(fid)
    clock.set(at + timedelta(minutes=70))
    owner.dev("POST", "/status", {"state": state, "error_code": None})
    clock.advance(seconds=30)
    assert owner.get(f"/feedings/{fid}").get_json()["data"]["result"] == "in_progress"
    assert owner.feed(clock.t, local_id="x")["reason"] == "EATING"
    r = owner.meal(fid, at + timedelta(minutes=1), at + timedelta(minutes=12), 98, 4)
    assert r.status_code == 200
    item = owner.get(f"/feedings/{fid}").get_json()["data"]
    assert (item["result"], item["eaten_g"]) == ("done", 98)
    assert len(owner.get("/notifications").get_json()["data"]["items"]) == 1


@pytest.mark.parametrize("state,after_sec", [("eating", 31), ("idle", 0), ("error", 0)])
def test_closed_when_device_gone_or_not_eating(owner, clock, state, after_sec):
    """보고가 끊겼거나(30초 초과) 식사·회수 중이 아니면 40분 뒤 닫는다."""
    owner.configure(300, 100, 1)
    at = clock.t
    fid = owner.feed(at, local_id="gone")["feeding_id"]
    owner.dispense(fid)
    clock.set(at + timedelta(minutes=50))
    owner.dev("POST", "/status", {"state": state, "error_code": "CAMERA_ERROR" if state == "error" else None})
    clock.advance(seconds=after_sec)
    item = owner.get(f"/feedings/{fid}").get_json()["data"]
    assert item["result"] == "done" and item["eaten_g"] is None


def test_close_runs_on_feed_request(owner, clock):
    """웹을 열지 않아도 다음 급식 요청 때 닫힌다."""
    owner.configure(300, 100, 1)
    at = clock.t
    d = owner.feed(at, local_id="a")
    clock.set(at + timedelta(minutes=45))
    nxt = owner.feed(at + timedelta(minutes=45), local_id="b")
    assert nxt["allowed"] is True
    assert owner.get(f"/feedings/{d['feeding_id']}").get_json()["data"]["result"] == "done"
