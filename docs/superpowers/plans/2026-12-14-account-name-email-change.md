# 보호자 이름·이메일 바꾸기 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 계정 정보 화면에서 보호자 이름과 이메일을 바꿀 수 있게 한다.

**Architecture:** 비밀번호·반려견 이름 바꾸기와 같은 방식으로 `PUT /account/name`, `PUT /account/email`을 `accounts` 블루프린트에 추가하고, 계정 정보 화면의 "내 정보" 칸에 "바꾸기" 폼 두 개를 단다. 이메일 형식 검사는 가입 코드 안에 있던 것을 `accounts/service.py`의 `new_email`로 빼서 가입과 이메일 바꾸기가 같이 쓴다.

**Tech Stack:** Flask, PyMySQL(MySQL), pytest, 바닐라 JS(ES 모듈).

**Spec:** 이 대화에서 승인된 설계 (별도 설계 문서 없음). 요약: 이름은 입력 후 저장(1~50자). 이메일은 현재 비밀번호 확인 + 가입과 같은 형식 검사 + 중복이면 `EMAIL_EXISTS`(409). 메일 인증은 없다(메일 발송 기능이 없음). 로그인 토큰은 `users.id`를 담아서 바꾼 뒤에도 로그인이 유지된다.

## Global Constraints

- 응답 형식은 기존과 같다: 성공 시 `ok(account_out(g.user_id))` (03-api-spec 6-13과 같은 모양).
- 문구는 한국어, 화면 문구는 "~요" 체 (예: "이메일을 바꿨어요").
- 이메일은 `users.email`(VARCHAR(255), UNIQUE) 한 칸만 바꾼다. 다른 테이블은 `users.id`로 연결되어 있어 건드리지 않는다.
- `Validator.string`은 `password`로 끝나는 이름이 아니면 앞뒤 공백을 자른다.
- 테스트는 MySQL이 필요하다 (`tests/conftest.py`, 테스트 DB 기본 `bapgyeol_test`). 설정은 `server/.env.example`을 따른다.

## Review Focus

- 내 현재 이메일로 "바꾸기": 에러 없이 200 (자기 자신은 중복이 아니다).
- 대소문자만 다른 남의 이메일(`OTHER@example.com` vs `other@example.com`): MySQL 기본 정렬이 대소문자를 구분하지 않으므로 `EMAIL_EXISTS`(409).
- 바꾼 뒤 옛 이메일로 로그인 불가, 새 이메일로 로그인 가능, 기존 토큰은 계속 유효.
- 현재 비밀번호가 틀리면 이메일이 바뀌지 않는다 (`PASSWORD_INCORRECT`, 400).
- 이름이 공백뿐이거나 51자면 400, 앞뒤 공백은 잘려 저장된다.
- 조회와 갱신 사이에 같은 이메일이 가입돼 DB `IntegrityError`가 나도 500이 아니라 `EMAIL_EXISTS`.

---

### Task 1: 서버 — 이름·이메일 바꾸기 API

**Files:**
- Modify: `server/bapgyeol/accounts/service.py`
- Modify: `server/bapgyeol/accounts/routes.py`
- Test: `tests/test_accounts.py`

**Interfaces:**
- Produces: `new_email(v: Validator, field: str) -> str | None` in `accounts/service.py` — `v.string(field, max_len=255)`를 하고 `@`가 없거나 `@`로 시작·끝나면 `v.fail(field, "이메일 형식이 아님")`. 값을 돌려준다(검사 실패면 None일 수 있다).
- Produces: `PUT /account/name` (body `{name}`), `PUT /account/email` (body `{email, current_password}`) — 둘 다 `user_required`, 성공 시 `account_out` 모양의 200.

- [ ] **Step 1: 실패하는 테스트를 쓴다** — `tests/test_accounts.py`에 추가. `test_account_info`의 401 목록에는 `("put", "/account/name")`, `("put", "/account/email")`도 넣는다.

```python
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
```

- [ ] **Step 2: 실패를 확인한다**

Run: `cd /home/user/BAPGYEOL-server && pytest tests/test_accounts.py -k "change_name or change_email or account_info" -v`
Expected: 새 테스트가 404/405로 FAIL (MySQL이 없으면 먼저 준비한다: 환경에 mariadb-server를 설치하고 `.env.example`대로 접속 정보를 맞춘다).

- [ ] **Step 3: `new_email(v, field)`를 `accounts/service.py`에 만들고, `routes.py`의 `signup()`이 이 함수를 쓰게 바꾼다.** 기존 가입 검사(`@` 없음, `@`로 시작, `@`로 끝남)와 문구 "이메일 형식이 아님"을 그대로 옮긴다. `test_signup_validation`이 계속 통과해야 한다.

- [ ] **Step 4: `PUT /account/name`을 `routes.py`에 추가한다.** `change_pet`을 본뜬다: `v.string("name", max_len=50)` → `v.check()` → `UPDATE users SET name` → `ok(account_out(g.user_id))`. 주석 번호는 `# 23.`.

- [ ] **Step 5: `PUT /account/email`을 `routes.py`에 추가한다 (`# 24.`).** 순서: `new_email(v, "email")`, `v.string("current_password")`, `v.check()` → 현재 비밀번호를 `check_secret`으로 확인(틀리면 `ApiError(400, "PASSWORD_INCORRECT", "현재 비밀번호가 맞지 않습니다.")`) → `SELECT id FROM users WHERE email = %s AND id <> %s`에 걸리면 `ApiError(409, "EMAIL_EXISTS", "이미 가입한 이메일입니다.")` → `UPDATE users SET email`을 `try`로 감싸 `pymysql.err.IntegrityError`도 같은 `EMAIL_EXISTS`로. 내 이메일 그대로면 UPDATE가 변화 없이 지나가므로 따로 처리하지 않는다.

- [ ] **Step 6: 통과를 확인한다**

Run: `cd /home/user/BAPGYEOL-server && pytest tests/test_accounts.py -v`
Expected: 전부 PASS (기존 가입·로그인 테스트 포함).

- [ ] **Step 7: Commit**

```bash
git add server/bapgyeol/accounts/service.py server/bapgyeol/accounts/routes.py tests/test_accounts.py
git commit -m "보호자 이름·이메일 바꾸기 API 추가"
```

---

### Task 2: 웹 — 계정 정보 화면에 "바꾸기" 폼

**Files:**
- Modify: `web/js/api.js`
- Modify: `web/js/views/account.js`

**Interfaces:**
- Consumes: Task 1의 `PUT /account/name`, `PUT /account/email`. 에러 코드 `EMAIL_EXISTS`는 `web/js/util.js`의 `FIELD_OF`가 `email` 칸에, `PASSWORD_INCORRECT`는 `current_password` 칸에 이미 연결되어 있고 `niceError`가 문구를 정해 준다 (손대지 않는다).
- Produces: `Api.changeName(b)`, `Api.changeEmail(b)`.

- [ ] **Step 1: `api.js`의 반환 객체에 `changeName: (b) => request("PUT", "/account/name", b)`, `changeEmail: (b) => request("PUT", "/account/email", b)`를 `changePet` 옆에 추가한다.**

- [ ] **Step 2: `account.js`의 "내 정보" 섹션을 바꾼다.** `row("보호자", …)`와 `row("이메일", …)`에 `open("name", "바꾸기")`, `open("email", "바꾸기")` 버튼을 달고, 각 줄 아래에 숨겨진 폼 `#name`, `#email`을 둔다(`#pw`와 같은 `acc-form` 모양, `actions()` 사용). 칸 구성:
  - `#name`: `field("name", "보호자 이름", 'autocomplete="name" maxlength="50"')`, 제출 버튼 "저장하기"
  - `#email`: `field("email", "새 이메일", 'type="email" autocomplete="email" placeholder="name@example.com"')` + `pwField("current_password", "현재 비밀번호", "current-password")`, 제출 버튼 "이메일 바꾸기". 비밀번호 폼 `#pw`의 숨은 `username` 칸은 그대로 둔다.

- [ ] **Step 3: `submit(...)`으로 두 폼을 연결한다.**
  - `name`: 검사 `v.name.trim() ? null : ["name", "보호자 이름을 입력해 주세요"]`, 전송 `Api.changeName({ name: v.name })`, 성공 시 `toast("ok", "보호자 이름을 저장했어요")`.
  - `email`: 검사 `!v.email.trim() ? ["email", "이메일을 입력해 주세요"] : !v.current_password ? ["current_password", "현재 비밀번호를 입력해 주세요"] : null`, 전송 `Api.changeEmail({ email: v.email, current_password: v.current_password })`, 성공 시 `toast("ok", "이메일을 바꿨어요")`.
  - 둘 다 성공하면 반려견 이름 폼처럼 `if (location.hash === "#/account") accountView();`로 다시 그리고, 왼쪽 메뉴의 `.me` 영역(`<b>이름님</b><span>이메일</span>`)도 새 값으로 고친다 (`store`에 저장하는 값은 `accountView`가 다시 불러올 때 갱신된다. `.me`는 `app.js`의 `drawSidebar` 안에 있으므로, `account.js`에서 `document.querySelector(".me b")`와 `.me span`의 `textContent`를 직접 고치는 작은 함수 `refreshMe(a)`를 쓴다).

- [ ] **Step 4: 화면에서 확인한다.** 서버를 띄우고(`server/README.md`의 실행 방법) Playwright로 `#/account`를 열어 다음을 본다: 보호자·이메일 줄에 "바꾸기"가 보인다 → 이름 저장 후 줄과 왼쪽 메뉴 이름이 바뀐다 → 이메일을 남의 이메일로 바꾸면 이메일 칸 아래에 "이미 가입한 이메일이에요" → 틀린 비밀번호면 비밀번호 칸 아래에 "현재 비밀번호가 맞지 않아요" → 성공하면 토스트와 함께 새 이메일이 보이고, 로그아웃 후 새 이메일로 로그인된다. 스크린샷으로 레이아웃이 비밀번호 폼과 어긋나지 않는지 본다.

- [ ] **Step 5: 기존 웹 테스트가 그대로 통과하는지 본다**

Run: `cd /home/user/BAPGYEOL-server && pytest tests/test_web.py -v`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add web/js/api.js web/js/views/account.js
git commit -m "계정 정보 화면에서 보호자 이름·이메일 바꾸기"
```

---

### Task 3: 문서

**Files:**
- Modify: `docs/03-api-spec.md`
- Modify: `docs/02-features.md`
- Modify: `docs/06-screens.md`
- Modify: `docs/기능명세서.md`

- [ ] **Step 1: `docs/03-api-spec.md`** — 5번 표에 `| 23 | PUT /account/name | ★ 보호자 이름 바꾸기 | 웹 | F-17 |`, `| 24 | PUT /account/email | ★ 이메일 바꾸기 | 웹 | F-17 |`을 추가하고, 6-16 뒤에 `### 6-17. 보호자 이름 바꾸기 PUT /account/name ★ (2026-12-14)`(요청 name 1~50자, 응답 6-13과 같다, 에러 VALIDATION_ERROR)와 `### 6-18. 이메일 바꾸기 PUT /account/email ★ (2026-12-14)`(요청 email, current_password. 응답 6-13과 같다. 새 이메일 인증 메일은 보내지 않고 바로 바뀐다. 로그인은 유지되고 다음 로그인부터 새 이메일을 쓴다. 에러 PASSWORD_INCORRECT, EMAIL_EXISTS, VALIDATION_ERROR)를 쓴다. 4번 기능별 에러 표의 `EMAIL_EXISTS` 줄 "API" 칸에 "이메일 바꾸기"를, `PASSWORD_INCORRECT` 줄에도 "이메일 바꾸기"를 덧붙인다.

- [ ] **Step 2: `docs/02-features.md`의 F-17 줄, `docs/기능명세서.md` 109번째 줄** — "비밀번호, 반려견 이름, 연결된 급식기를 바꿀 수 있다"를 "보호자 이름, 이메일, 비밀번호, 반려견 이름, 연결된 급식기를 바꿀 수 있다"로 고치고 02-features에는 `(2026-12-14)`를 덧붙인다.

- [ ] **Step 3: `docs/06-screens.md`** — 화면 목록 표(18번째 줄)의 API 목록에 `PUT /account/name, PUT /account/email`을 넣고, 4-6의 "내 정보" 줄을 "이름, 이름 바꾸기, 이메일, 이메일 바꾸기(새 이메일, 현재 비밀번호), 비밀번호 바꾸기(…)"로 고친다.

- [ ] **Step 4: Commit**

```bash
git add docs/03-api-spec.md docs/02-features.md docs/06-screens.md docs/기능명세서.md docs/superpowers/plans/2026-12-14-account-name-email-change.md
git commit -m "이름·이메일 바꾸기 문서와 계획 추가"
```

---

## Self-Review

- **Spec coverage:** 이름 바꾸기(Task 1 Step 4, Task 2), 이메일 바꾸기 + 현재 비밀번호 확인 + 형식 검사 + 중복 거절 + IntegrityError 처리(Task 1 Step 3·5), 화면(Task 2), 문서와 테스트(Task 3, Task 1). 빠진 요구 없음.
- **Types:** `new_email(v, field)`는 Task 1 Step 3에서 정의하고 Step 5·`signup`에서 같은 시그니처로 쓴다. `Api.changeName/changeEmail`은 Task 2 Step 1에서 정의하고 Step 3에서 쓴다.
- **Review Focus:** 6개 모두 Task 1 테스트에 들어 있다 (자기 이메일 = `200` 케이스, 대소문자 중복, 로그인/토큰, 틀린 비밀번호, 이름 경계, `test_change_email_race_is_conflict`).
