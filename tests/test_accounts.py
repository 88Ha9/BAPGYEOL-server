"""가입·로그인·인증 실패·권한."""
from datetime import datetime, timedelta, timezone

import jwt

import manage
from bapgyeol.notifications.service import meal_message
from conftest import PASSWORD, add_device, make_owner


def err(r):
    body = r.get_json()
    assert body["success"] is False
    return body["error"]


def test_signup_and_login_shape(client, sql):
    add_device(sql)
    r = client.post("/api/v1/auth/signup", json={
        "email": "a@example.com", "password": PASSWORD, "name": "여은혜", "pet_name": "초코", "device_code": "BG-0001"})
    assert r.status_code == 201
    assert r.get_json() == {"success": True, "data": {"user_id": 1, "name": "여은혜"}}
    # 기기가 보호자와 연결된다
    assert sql("SELECT user_id, linked_at FROM devices")[0]["user_id"] == 1

    r = client.post("/api/v1/auth/login", json={"email": "a@example.com", "password": PASSWORD})
    d = r.get_json()["data"]
    assert r.status_code == 200
    assert d["expires_in"] == 86400 and d["user"] == {"id": 1, "name": "여은혜", "pet_name": "초코"} and d["token"]


def test_password_is_hashed(client, sql):
    make_owner(client, sql)
    row = sql("SELECT password_hash FROM users")[0]
    assert row["password_hash"] != PASSWORD
    assert row["password_hash"].startswith("$2b$")


def test_device_key_stored_as_sha256(client, sql, owner):
    import hashlib
    row = sql("SELECT device_key_hash FROM devices")[0]
    assert row["device_key_hash"] == hashlib.sha256(owner.key.encode()).hexdigest()
    assert owner.dev("GET", "/settings").status_code == 200


def test_signup_validation(client, sql):
    add_device(sql)
    r = client.post("/api/v1/auth/signup", json={"email": "bad", "password": "short", "name": "", "device_code": "BG-0001"})
    e = err(r)
    assert r.status_code == 400 and e["code"] == "VALIDATION_ERROR"
    assert {f["field"] for f in e["fields"]} == {"email", "password", "name", "pet_name"}
    # JSON이 아닌 본문
    r = client.post("/api/v1/auth/signup", data="x", content_type="text/plain")
    assert r.status_code == 400 and err(r)["code"] == "VALIDATION_ERROR"


def test_signup_errors(client, sql):
    make_owner(client, sql)  # owner@example.com + BG-0001
    add_device(sql, "BG-0002")
    body = {"password": PASSWORD, "name": "x", "pet_name": "초코"}
    r = client.post("/api/v1/auth/signup", json={**body, "email": "owner@example.com", "device_code": "BG-0002"})
    assert r.status_code == 409 and err(r)["code"] == "EMAIL_EXISTS"
    r = client.post("/api/v1/auth/signup", json={**body, "email": "n@example.com", "device_code": "NOPE"})
    assert r.status_code == 400 and err(r)["code"] == "DEVICE_CODE_INVALID"
    r = client.post("/api/v1/auth/signup", json={**body, "email": "n@example.com", "device_code": "BG-0001"})
    assert r.status_code == 409 and err(r)["code"] == "DEVICE_ALREADY_LINKED"
    # 실패한 가입은 사용자를 남기지 않는다
    assert len(sql("SELECT id FROM users")) == 1


def test_login_invalid_credentials(client, sql):
    make_owner(client, sql)
    for body in ({"email": "owner@example.com", "password": "wrong-password"},
                 {"email": "nobody@example.com", "password": PASSWORD}):
        r = client.post("/api/v1/auth/login", json=body)
        assert r.status_code == 401 and err(r)["code"] == "INVALID_CREDENTIALS"


def test_user_auth_failures(app, client, sql, owner):
    for headers in ({}, {"Authorization": "Bearer nope"}, {"Authorization": owner.token}):
        r = client.get("/api/v1/status", headers=headers)
        assert r.status_code == 401 and err(r)["code"] == "UNAUTHORIZED"
    expired = jwt.encode({"sub": str(owner.user_id), "exp": datetime.now(timezone.utc) - timedelta(seconds=1)},
                         app.config["JWT_SECRET"], algorithm="HS256")
    r = client.get("/api/v1/status", headers={"Authorization": f"Bearer {expired}"})
    assert r.status_code == 401 and err(r)["code"] == "UNAUTHORIZED"
    forged = jwt.encode({"sub": str(owner.user_id), "exp": datetime.now(timezone.utc) + timedelta(hours=1)},
                        "other-secret-that-is-long-enough-32b", algorithm="HS256")
    r = client.get("/api/v1/status", headers={"Authorization": f"Bearer {forged}"})
    assert r.status_code == 401


def test_device_auth_failures(client, owner):
    for headers in ({}, {"X-Device-Key": "wrong"}):
        r = client.get("/api/v1/device/settings", headers=headers)
        assert r.status_code == 401 and err(r)["code"] == "UNAUTHORIZED"
    # 보호자 토큰으로는 급식기 API를 못 쓴다
    r = client.get("/api/v1/device/settings", headers={"Authorization": f"Bearer {owner.token}"})
    assert r.status_code == 401
    # 급식기 키로는 보호자 API를 못 쓴다
    r = client.get("/api/v1/status", headers={"X-Device-Key": owner.key})
    assert r.status_code == 401


def test_forbidden_other_owner(client, sql, owner, clock):
    other = make_owner(client, sql, email="other@example.com", code="BG-0002")
    owner.configure()
    fid = owner.full_meal(clock.t - timedelta(minutes=20))
    nid = owner.get("/notifications").get_json()["data"]["items"][0]["id"]

    r = other.get(f"/feedings/{fid}")
    assert r.status_code == 403 and err(r)["code"] == "FORBIDDEN"
    r = other.post(f"/notifications/{nid}/read")
    assert r.status_code == 403 and err(r)["code"] == "FORBIDDEN"
    assert other.get("/feedings").get_json()["data"]["items"] == []
    assert other.get("/notifications").get_json()["data"]["items"] == []
    # 다른 급식기의 기록에 보고할 수 없다
    r = other.dev("PATCH", f"/feedings/{fid}/dispense",
                  {"result": "ok", "tank_before_g": 1, "tank_after_g": 0, "dispensed_g": 1})
    assert r.status_code == 404 and err(r)["code"] == "NOT_FOUND"


def test_not_found(owner):
    assert owner.get("/feedings/999").status_code == 404
    assert owner.post("/notifications/999/read").status_code == 404
    r = owner.get("/nope")
    assert r.status_code == 404 and err(r)["code"] == "NOT_FOUND"


def test_push_subscription_placeholder(owner):
    r = owner.post("/push-subscriptions", {"endpoint": "https://push.example", "keys": {"p256dh": "a", "auth": "b"}})
    assert r.status_code == 501 and err(r)["code"] == "NOT_IMPLEMENTED"
    r = owner.post("/push-subscriptions", {"endpoint": "https://push.example"})
    assert r.status_code == 400 and err(r)["code"] == "VALIDATION_ERROR"


# ---- 계정 정보 (6-13~6-15) ----

def test_account_info(client, owner):
    d = owner.get("/account").get_json()["data"]
    assert d["email"] == "owner@example.com" and d["name"] == "보호자" and d["pet_name"] == "초코"
    assert d["device"]["device_code"] == "BG-0001" and d["device"]["linked_at"].endswith("+09:00")
    assert "password" not in str(d)
    for method, path in (("get", "/account"), ("put", "/account/password"), ("put", "/account/device"),
                         ("put", "/account/pet"), ("put", "/account/name"),
                         ("put", "/account/email")):
        assert getattr(client, method)("/api/v1" + path).status_code == 401


def test_change_password(client, owner):
    r = owner.put("/account/password", {"current_password": "wrong-pass", "new_password": "new-pass-5678"})
    assert r.status_code == 400 and err(r)["code"] == "PASSWORD_INCORRECT"
    r = owner.put("/account/password", {"current_password": PASSWORD, "new_password": "short"})
    assert r.status_code == 400 and err(r)["fields"][0]["field"] == "new_password"

    r = owner.put("/account/password", {"current_password": PASSWORD, "new_password": " new pass 5678! "})
    assert r.status_code == 200
    assert owner.get("/account").status_code == 200  # 로그인 유지
    login = lambda p: client.post("/api/v1/auth/login", json={"email": "owner@example.com", "password": p})
    assert login(PASSWORD).status_code == 401
    assert login(" new pass 5678! ").status_code == 200  # 앞뒤 공백도 비밀번호다


def test_change_device_moves_records_and_settings(client, sql, owner, clock):
    owner.configure(daily=400, per_meal=80, interval=120)
    meal_at = clock.t - timedelta(minutes=20)
    fid = owner.full_meal(meal_at)
    new_key = add_device(sql, "BG-0002", "key-BG-0002")

    r = owner.put("/account/device", {"device_code": "BG-0002"})
    assert r.status_code == 200 and r.get_json()["data"]["device"]["device_code"] == "BG-0002"
    # 0시 직후에 돌리면 20분 전 식사는 어제 기록이라 그 날짜로 본다
    items = owner.get(f"/feedings?from={meal_at.date().isoformat()}").get_json()["data"]["items"]
    assert [f["id"] for f in items] == [fid]
    assert owner.get("/settings").get_json()["data"]["per_meal_g"] == 80

    get_settings = lambda key: client.get("/api/v1/device/settings", headers={"X-Device-Key": key}).get_json()["data"]
    assert get_settings(new_key)["daily_max_g"] == 400
    assert get_settings(owner.key) is None

    # 이전 급식기는 다른 보호자가 쓸 수 있고, 내 기록은 보이지 않는다
    r = client.post("/api/v1/auth/signup", json={
        "email": "next@example.com", "password": PASSWORD, "name": "다음", "pet_name": "콩", "device_code": "BG-0001"})
    assert r.status_code == 201
    token = client.post("/api/v1/auth/login", json={
        "email": "next@example.com", "password": PASSWORD}).get_json()["data"]["token"]
    r = client.get("/api/v1/feedings", headers={"Authorization": f"Bearer {token}"})
    assert r.get_json()["data"]["items"] == []


def test_change_device_errors(client, sql, owner, clock):
    make_owner(client, sql, email="other@example.com", code="BG-0002")
    add_device(sql, "BG-0003", "key-BG-0003")
    for code, status, name in (("NOPE", 400, "DEVICE_CODE_INVALID"), ("BG-0002", 409, "DEVICE_ALREADY_LINKED"),
                               ("BG-0001", 409, "CONFLICT"), ("", 400, "VALIDATION_ERROR")):
        r = owner.put("/account/device", {"device_code": code})
        assert r.status_code == status and err(r)["code"] == name, code
    # 식사 중에는 바꿀 수 없다
    owner.configure()
    owner.feed(clock.t)
    r = owner.put("/account/device", {"device_code": "BG-0003"})
    assert r.status_code == 409 and err(r)["code"] == "CONFLICT"
    assert owner.get("/account").get_json()["data"]["device"]["device_code"] == "BG-0001"


def test_change_pet_name(owner, sql, clock):
    assert owner.put("/account/pet", {"pet_name": ""}).status_code == 400
    assert owner.put("/account/pet", {"pet_name": "가" * 21}).status_code == 400
    r = owner.put("/account/pet", {"pet_name": " 콩 "})
    assert r.status_code == 200 and r.get_json()["data"]["pet_name"] == "콩"
    owner.configure()
    owner.full_meal(clock.t - timedelta(minutes=20))
    message = lambda: owner.get("/notifications").get_json()["data"]["items"][0]["message"]
    assert message().startswith("콩이가 오") and message().endswith("98g 잘 먹었어요.")


def test_change_name(owner):
    assert owner.put("/account/name", {"name": "  "}).status_code == 400
    assert owner.put("/account/name", {"name": "가" * 51}).status_code == 400
    r = owner.put("/account/name", {"name": " 여은혜 "})
    assert r.status_code == 200 and r.get_json()["data"]["name"] == "여은혜"
    assert owner.get("/account").get_json()["data"]["name"] == "여은혜"


def test_change_email(client, sql, owner):
    make_owner(client, sql, email="other@example.com", code="BG-0002")
    # 틀린 비밀번호, 형식, 필수값
    r = owner.put("/account/email", {"email": "new@example.com", "current_password": "wrong-pass"})
    assert r.status_code == 400 and err(r)["code"] == "PASSWORD_INCORRECT"
    assert sql("SELECT email FROM users WHERE id = %s", (owner.user_id,))[0]["email"] == "owner@example.com"
    r = owner.put("/account/email", {"email": "bad", "current_password": PASSWORD})
    assert r.status_code == 400 and err(r)["fields"][0]["field"] == "email"
    assert owner.put("/account/email", {"email": "new@example.com"}).status_code == 400
    # 남이 쓰는 이메일 (대소문자만 달라도 중복)
    for taken in ("other@example.com", "OTHER@example.com"):
        r = owner.put("/account/email", {"email": taken, "current_password": PASSWORD})
        assert r.status_code == 409 and err(r)["code"] == "EMAIL_EXISTS"
    # 내 이메일 그대로는 에러가 아니다
    r = owner.put("/account/email", {"email": "owner@example.com", "current_password": PASSWORD})
    assert r.status_code == 200
    # 성공: 앞뒤 공백은 잘리고, 로그인 이메일이 바뀌고, 토큰은 유지된다
    r = owner.put("/account/email", {"email": " new@example.com ", "current_password": PASSWORD})
    assert r.status_code == 200 and r.get_json()["data"]["email"] == "new@example.com"
    assert owner.get("/account").status_code == 200
    login = lambda e: client.post("/api/v1/auth/login", json={"email": e, "password": PASSWORD})
    assert login("owner@example.com").status_code == 401
    assert login("new@example.com").status_code == 200


def test_change_email_race_is_conflict(client, sql, owner, monkeypatch):
    """조회 때는 비어 있었는데 UPDATE 때 DB UNIQUE에 걸리는 경우도 EMAIL_EXISTS."""
    make_owner(client, sql, email="other@example.com", code="BG-0002")
    from bapgyeol.common import db
    real_one = db.one
    monkeypatch.setattr(db, "one", lambda q, a=None: None if "WHERE email" in q else real_one(q, a))
    r = owner.put("/account/email", {"email": "other@example.com", "current_password": PASSWORD})
    assert r.status_code == 409 and err(r)["code"] == "EMAIL_EXISTS"


def test_meal_message_names():
    at = datetime(2026, 12, 4, 8, 12)
    assert meal_message(at, 98, "초코") == "초코가 오전 8:12에 98g 잘 먹었어요."
    assert meal_message(at, 98, "봄") == "봄이가 오전 8:12에 98g 잘 먹었어요."
    assert meal_message(at, 98, "Max") == "Max가 오전 8:12에 98g 잘 먹었어요."
    assert meal_message(at, 0, "초코") == "초코가 오전 8:12까지 먹지 않아 남은 사료를 회수했어요."
    assert meal_message(at, 98, None) == "오전 8:12에 98g 잘 먹었어요."  # 이름을 받기 전에 가입한 계정


def test_migrate_adds_pet_name_once(app, sql):
    sql("ALTER TABLE users DROP COLUMN pet_name")
    assert manage.migrate(app.config["DB_NAME"]) == ["users.pet_name"]
    assert manage.migrate(app.config["DB_NAME"]) == []


def test_password_rule(client, sql, owner):
    add_device(sql, "BG-0002", "key-BG-0002")
    body = {"email": "n@example.com", "name": "x", "pet_name": "초코", "device_code": "BG-0002"}
    for bad in ("abcdefgh", "12345678", "abcd1234", "abcd!!!!", "1234!!!!", "비밀번호1234!", "a1!", "abcd 1234"):
        for r, field in ((client.post("/api/v1/auth/signup", json={**body, "password": bad}), "password"),
                         (owner.put("/account/password", {"current_password": PASSWORD, "new_password": bad}), "new_password")):
            assert r.status_code == 400 and [f["field"] for f in err(r)["fields"]] == [field], bad
    assert client.post("/api/v1/auth/signup", json={**body, "password": "abcd123!"}).status_code == 201


def test_old_password_can_still_login(client, sql, owner):
    """규칙이 생기기 전에 정한 비밀번호로도 로그인할 수 있다."""
    import bcrypt
    sql("UPDATE users SET password_hash = %s", (bcrypt.hashpw(b"oldpassword", bcrypt.gensalt(4)).decode(),))
    r = client.post("/api/v1/auth/login", json={"email": "owner@example.com", "password": "oldpassword"})
    assert r.status_code == 200


# ---- 시연 모드 (2026-12-07) ----

def test_demo_mode_only_for_marked_account(app, client, sql, owner):
    other = make_owner(client, sql, email="other@example.com", code="BG-0002")
    for o in (owner, other):
        o.configure()
    device_settings = lambda o: client.get("/api/v1/device/settings", headers={"X-Device-Key": o.key}).get_json()["data"]
    # 새로 가입한 계정은 시연 모드가 아니다
    assert owner.get("/account").get_json()["data"]["demo"] is False
    assert device_settings(owner)["demo"] is False

    assert manage.set_demo(app.config["DB_NAME"], "owner@example.com", True)
    assert owner.get("/account").get_json()["data"]["demo"] is True
    assert device_settings(owner)["demo"] is True
    assert device_settings(other)["demo"] is False          # 다른 계정은 그대로
    assert owner.get("/settings").get_json()["data"].get("demo") is None   # 보호자 설정 응답은 그대로

    assert manage.set_demo(app.config["DB_NAME"], "owner@example.com", False)
    assert device_settings(owner)["demo"] is False
    assert not manage.set_demo(app.config["DB_NAME"], "nobody@example.com", True)


def test_migrate_adds_demo_mode(app, sql):
    sql("ALTER TABLE users DROP COLUMN demo_mode")
    assert manage.migrate(app.config["DB_NAME"]) == ["users.demo_mode"]
    assert manage.migrate(app.config["DB_NAME"]) == []


def test_qr_svg(tmp_path):
    """보호자가 찍을 QR: 주소 두 개(이름·IP)와 SVG 파일"""
    urls = manage.web_urls(8080)
    assert urls["name"].endswith(".local:8080/")
    path = manage.make_qr("http://bapgyeol.local:8080/", tmp_path / "q.svg")
    assert path.read_text().lstrip().startswith("<?xml") and "<svg" in path.read_text()
