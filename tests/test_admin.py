"""시연 모드 모터 제어 (03-api-spec 7-8). /admin 페이지가 만든 명령을 급식기가 가져가 실행한다."""
import pytest

from conftest import make_owner


@pytest.fixture()
def demo(owner, sql):
    sql("UPDATE users SET demo_mode = 1 WHERE id = %s", (owner.user_id,))
    return owner


def send(o, **body):
    return o.post("/admin/commands", body)


def take(o):
    r = o.dev("GET", "/motor-commands")
    assert r.status_code == 200, r.get_json()
    return r.get_json()["data"]["commands"]


def history(o):
    return o.get("/admin/commands").get_json()["data"]


def test_login_required(client):
    assert client.get("/api/v1/admin/commands").status_code == 401
    assert client.post("/api/v1/admin/commands", json={"action": "stop"}).status_code == 401
    assert client.get("/api/v1/device/motor-commands").status_code == 401
    assert client.patch("/api/v1/device/motor-commands/1", json={"status": "done"}).status_code == 401


def test_only_demo_account_can_command(owner):
    r = send(owner, action="stop")
    assert r.status_code == 403 and r.get_json()["error"]["code"] == "DEMO_ONLY"
    assert history(owner) == {"demo": False, "commands": []}
    assert take(owner) == []


def test_page_served_but_not_linked(client):
    r = client.get("/admin")
    assert r.status_code == 200 and "text/html" in r.content_type
    for path in ("/", "/js/app.js", "/js/ui.js", "/js/views/home.js", "/js/views/account.js"):
        assert "admin" not in client.get(path).get_data(as_text=True).lower(), path


def test_command_reaches_device_once(demo):
    r = send(demo, action="tray", dir="out")
    assert r.status_code == 201
    cid = r.get_json()["data"]["id"]
    assert send(demo, action="dispense", g=100).status_code == 201
    assert send(demo, action="retrieve").status_code == 201

    cmds = take(demo)
    assert cmds[0] == {"id": cid, "action": "tray", "dir": "out"}
    assert [c["action"] for c in cmds] == ["tray", "dispense", "retrieve"]
    assert cmds[1]["g"] == 100
    assert take(demo) == []  # 한 번 가져간 명령은 다시 주지 않는다 (모터가 두 번 돌면 안 된다)
    assert {c["status"] for c in history(demo)["commands"]} == {"sent"}

    assert demo.dev("PATCH", f"/motor-commands/{cid}", {"status": "done"}).status_code == 200
    done = [c for c in history(demo)["commands"] if c["id"] == cid][0]
    assert done["status"] == "done" and done["finished_at"].endswith("+09:00")


def test_validation(demo):
    bad = [
        {"action": "spin"}, {}, {"action": "run", "motor": "feeder", "speed": 50, "ms": 1000},  # 펌웨어에 없는 명령
        {"action": "angle", "motor": "divider", "deg": 90},
        {"action": "tray"}, {"action": "tray", "dir": "up"}, {"action": "tray", "dir": 1},
        {"action": "dispense", "g": 0}, {"action": "dispense", "g": 501}, {"action": "dispense"},
        {"action": "dispense", "g": "100"}, {"action": "dispense", "g": 1.5},
    ]
    for body in bad:
        r = send(demo, **body)
        assert r.status_code == 400 and r.get_json()["error"]["code"] == "VALIDATION_ERROR", body
    assert take(demo) == []


def test_extra_fields_are_dropped(demo):
    send(demo, action="retrieve", g=100, dir="in", evil="x")
    assert take(demo)[0].keys() == {"id", "action"}


def test_stale_command_is_never_delivered(demo, clock):
    send(demo, action="tray", dir="in")
    clock.advance(seconds=11)  # 급식기가 꺼져 있다가 켜졌다. 한참 전에 누른 버튼으로 모터가 돌면 안 된다
    assert take(demo) == []
    assert history(demo)["commands"][0]["status"] == "expired"


def test_stop_cancels_waiting_commands(demo):
    send(demo, action="tray", dir="out")
    send(demo, action="dispense", g=100)
    assert send(demo, action="stop").status_code == 201
    cmds = take(demo)
    assert [c["action"] for c in cmds] == ["stop"]
    statuses = [c["status"] for c in history(demo)["commands"]]  # 최근 것부터
    assert statuses == ["sent", "canceled", "canceled"]


def test_too_many_waiting_but_stop_always_allowed(demo):
    for _ in range(5):
        assert send(demo, action="retrieve").status_code == 201
    r = send(demo, action="retrieve")
    assert r.status_code == 409 and r.get_json()["error"]["code"] == "BUSY"
    assert send(demo, action="stop").status_code == 201


def test_demo_off_drops_waiting_commands(demo, sql):
    send(demo, action="tray", dir="in")
    sql("UPDATE users SET demo_mode = 0 WHERE id = %s", (demo.user_id,))
    assert take(demo) == []
    sql("UPDATE users SET demo_mode = 1 WHERE id = %s", (demo.user_id,))
    assert take(demo) == []  # 다시 켜도 돌아오지 않는다
    assert history(demo)["commands"][0]["status"] == "canceled"


def test_report_result_rules(demo, client, sql):
    cid = send(demo, action="tray", dir="stop").get_json()["data"]["id"]
    assert demo.dev("PATCH", f"/motor-commands/{cid}", {"status": "done"}).status_code == 409  # 아직 안 가져갔다
    take(demo)
    assert demo.dev("PATCH", f"/motor-commands/{cid}", {"status": "busy"}).status_code == 400
    r = demo.dev("PATCH", f"/motor-commands/{cid}", {"status": "failed", "code": "DISABLED"})
    assert r.status_code == 200
    assert history(demo)["commands"][0]["result_code"] == "DISABLED"
    assert demo.dev("PATCH", f"/motor-commands/{cid}", {"status": "done"}).status_code == 409
    assert demo.dev("PATCH", "/motor-commands/99999", {"status": "done"}).status_code == 404

    other = make_owner(client, sql, email="b@example.com", code="BG-0002")  # 다른 기기의 명령은 건드릴 수 없다
    assert other.dev("PATCH", f"/motor-commands/{cid}", {"status": "done"}).status_code == 404
