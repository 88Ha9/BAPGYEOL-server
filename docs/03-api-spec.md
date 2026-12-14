# 1.4 API 명세서 (v0.3)

> 출처: Notion WBS 1.4 (2026-11-23 기준). 서버(Flask)를 만들 때 이 문서가 기준이다.
> 2026-11-30: 서버를 만들면서 정한 것을 반영했다 (★ 표시). Notion 1.4에도 같은 내용을 넣는다.
> 2026-12-14: 서버 코드(Flask·MySQL)와 보호자 웹은 `BAPGYEOL-server` 저장소로 나눴다. 이 문서는 급식기가 부르는 방법을 정하는 기준으로 그대로 쓴다. 서버를 급식기 Pi에 같이 두면 주소는 `http://localhost:8080`이다.

## 1. 이 문서는?

밥결 서버(Flask)가 제공하는 API를 정리한 문서다. 보호자 웹 화면과 급식기(Raspberry Pi)가 서버와 어떻게 주고받는지 정한다. MVP 기능만 다룬다. (v0.3, 2026-11-23)

- 보호자 웹 → 서버: 가입·로그인, 급식 설정, 기록 확인, 알림 확인, 사료통 상태 확인
- 급식기(Pi) → 서버: 급식 요청, 배출·식사 결과 보고, 상태 보고, 사료통 상태 보고
- 기능 번호(F-xx)는 1.3 기능명세서 기준이다.

### 1-1. 전체 구조

| 구성 | 장비 | 하는 일 |
| --- | --- | --- |
| 보호자 웹 | 폰·PC 브라우저 | 가입·로그인, 급식 설정, 기록·알림 확인 |
| 서버 | Raspberry Pi (Flask + MySQL) | 이 문서의 API를 제공한다. 기록을 DB에 저장하고 식사 알림을 만든다. 웹 화면도 Pi가 보내 준다 |
| 급식기 | 같은 Raspberry Pi의 급식 프로그램 + STM32 | Pi가 카메라로 앉기를 인식하고 급식 순서를 진행한다. STM32가 로드셀·모터·그릇 위치 센서를 다룬다 |
| 참고 | 같은 Pi 안 | 서버와 급식기가 한 대의 Pi 안에 있어서, 급식기는 서버 API를 같은 Pi 안에서 부른다. |

### 1-2. 보호자가 접속하는 순서

1. 보호자가 Pi의 웹 주소로 들어간다. 예: `http://<Pi 주소>:8080/` ★ (2026-12-07) Arduino 연결 확인·리다이렉트는 MVP에서 뺐다.
2. 가입 화면에서 기기 코드를 직접 입력한다. ★ (2026-12-01) QR로 기기 코드를 자동 입력하는 것은 MVP 이후다.
3. 이후 화면과 데이터는 모두 Pi가 준다. 웹은 5초마다 상태와 알림을 다시 불러온다.

### 1-3. 급식 한 번의 동작 (요약)

강아지가 앉는다 → 급식기가 서버에 급식 요청 → 서버가 확인 → STM32가 사료 배출 → 강아지가 먹는다 → 급식기가 식사 시각·섭취량을 서버에 보고 → 서버가 DB에 저장하고 알림 생성 → 웹에 "초코가 오전 8:12에 98g 잘 먹었어요" 표시

## 2. 공통 규칙

| 항목 | 규칙 |
| --- | --- |
| 기본 주소 | /api/v1 |
| 형식 | 요청·응답 모두 JSON |
| 시간 | 2026-11-23T08:12:00+09:00 형식 (한국 시간) |
| 양 | 그램(g), 정수 |
| 보호자 인증 | 로그인해서 받은 토큰을 Authorization: Bearer 토큰 으로 보낸다 |
| 급식기 인증 | 급식기마다 정해진 기기 키를 X-Device-Key: 기기키 로 보낸다 |
| 기록 조회 기간 | from, to (예: 2026-11-23). 없으면 오늘 |
| 화면 갱신 | 웹 화면은 5초마다 기기 상태와 알림을 다시 불러온다 |

## 3. 공통 응답 형식

성공했을 때:

```json
{ "success": true, "data": { ... } }
```

실패했을 때:

```json
{
  "success": false,
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "1회 급여량은 하루 최대 급여량보다 클 수 없습니다.",
    "fields": [ { "field": "per_meal_g", "reason": "하루 최대보다 큼" } ]
  }
}
```

- 성공하면 HTTP 200(새로 만들었으면 201)과 success: true를 준다. 내용은 data 안에 있다.
- 실패하면 아래 에러 코드 표의 HTTP 상태와 code를 준다. message는 사람이 읽는 말이고, fields는 입력이 잘못됐을 때만 있다.
- 목록은 data.items 배열로 준다. 값이 없으면 null이다.
- 급식 거절(하루 총량 초과 등)은 에러가 아니다. 정상 응답(200)에 allowed: false와 이유를 담는다.

## 4. 에러 코드

공통 에러:

| HTTP | code | 언제 |
| --- | --- | --- |
| 400 | VALIDATION_ERROR | 필수값이 없거나 형식·범위가 틀렸다 |
| 401 | UNAUTHORIZED | 로그인하지 않았다, 토큰이 만료됐다, 기기 키가 틀렸다 |
| 403 | FORBIDDEN | 다른 사람의 급식기·기록에 접근했다 |
| 404 | NOT_FOUND | 없는 기록·알림이다 |
| 409 | CONFLICT | 이미 처리된 요청이다 (중복) |
| 500 | SERVER_ERROR | 서버 안에서 오류가 났다 |

기능별 에러:

| HTTP | code | 언제 | API |
| --- | --- | --- | --- |
| 409 | EMAIL_EXISTS | 이미 가입한 이메일이다 | 회원가입, 이메일 바꾸기 |
| 400 | DEVICE_CODE_INVALID | 없는 급식기 코드다 | 회원가입, 급식기 바꾸기 |
| 409 | DEVICE_ALREADY_LINKED | 이미 다른 보호자와 연결된 급식기다 | 회원가입, 급식기 바꾸기 |
| 401 | INVALID_CREDENTIALS | 이메일 또는 비밀번호가 틀렸다 | 로그인 |
| 400 | PASSWORD_INCORRECT | ★ 현재 비밀번호가 틀렸다 | 비밀번호 바꾸기, 이메일 바꾸기 |
| 501 | NOT_IMPLEMENTED | ★ MVP 이후 기능이다 (자리만 둠) | 웹 푸시 구독 |
| 403 | DEMO_ONLY | ★ 시연용 계정이 아니다 | 모터 제어 명령 만들기 |
| 409 | BUSY | ★ 급식기가 가져가지 않은 명령이 5개 쌓였다 (멈춤은 받는다) | 모터 제어 명령 만들기 |
| 409 | ALREADY_REPORTED | ★ 이미 결과를 보고한 명령이다 | 모터 명령 결과 보고 |

- ★ DISPENSE_FAILED는 HTTP 에러가 아니다. 기기 상태의 error_code(6-5)와 알림 type(6-9)으로만 나온다.

## 5. API 한눈에 보기

| 번호 | 메서드·주소 | 하는 일 | 호출 | 기능 |
| --- | --- | --- | --- | --- |
| 1 | POST /auth/signup | 회원가입 | 웹 | F-17 |
| 2 | POST /auth/login | 로그인 | 웹 | F-17 |
| 3 | GET /settings | 급식 설정 보기 | 웹 | F-12 |
| 4 | PUT /settings | 급식 설정 바꾸기 | 웹 | F-12 |
| 5 | GET /status | 급식기 상태 보기 | 웹 | F-16 |
| 6 | GET /feedings | 급식·식사 기록 목록 | 웹 | F-07, F-05 |
| 7 | GET /feedings/{id} | 급식·식사 기록 한 건 | 웹 | F-07, F-05 |
| 8 | GET /feedings/summary | 하루 요약 | 웹 | F-07 |
| 9 | GET /notifications | 알림 목록 | 웹 | F-18, F-14 |
| 10 | POST /notifications/{id}/read | 알림 읽음 처리 | 웹 | F-18 |
| 11 | POST /push-subscriptions | 웹 푸시 구독 등록 (MVP 이후) | 웹 | F-18 |
| 12 | GET /device/settings | 급식 설정 가져오기 | 급식기 | F-12 |
| 13 | POST /device/feed-requests | 급식 요청 | 급식기 | F-01, F-02 |
| 14 | PATCH /device/feedings/{id}/dispense | 배출 결과 보고 | 급식기 | F-03 |
| 15 | PATCH /device/feedings/{id}/meal | 식사 결과 보고 | 급식기 | F-05, F-07, F-18 |
| 16 | POST /device/status | 기기 상태 보고 | 급식기 | F-16 |
| 17 | GET /storage | 사료통 상태 보기 | 웹 | F-08, F-09 |
| 18 | POST /device/storage | 사료통 상태 보고 | 급식기 | F-08, F-09 |
| 19 | GET /account | ★ 계정 정보 보기 | 웹 | F-17 |
| 20 | PUT /account/password | ★ 비밀번호 바꾸기 | 웹 | F-17 |
| 21 | PUT /account/device | ★ 연결된 급식기 바꾸기 | 웹 | F-17 |
| 22 | PUT /account/pet | ★ 반려견 이름 바꾸기 | 웹 | F-17, F-18 |
| 23 | POST /device/details | ★ 기기 세부정보 보고 | 급식기 | F-16 |
| 24 | GET /device-details | ★ 기기 세부정보 보기 | 웹 | F-16 |
| 25 | PUT /account/name | ★ 보호자 이름 바꾸기 | 웹 | F-17 |
| 26 | PUT /account/email | ★ 이메일 바꾸기 | 웹 | F-17 |
| 27 | GET /admin/commands | ★ 모터 제어 명령 보기 (/admin 페이지) | 웹 | 시연 |
| 28 | POST /admin/commands | ★ 모터 제어 명령 만들기 (시연용 계정만) | 웹 | 시연 |
| 29 | GET /device/motor-commands | ★ 급식기가 모터 명령 가져가기 (시연 모드일 때 1초마다) | 급식기 | 시연 |
| 30 | PATCH /device/motor-commands/{id} | ★ 모터 명령 결과 보고 | 급식기 | 시연 |

## 6. 보호자 웹 API

### 6-1. 회원가입 POST /auth/signup

- 요청: email, password(8자 이상, 영어·숫자·특수문자를 하나씩 이상 ★ 2026-12-04), name(보호자 이름), pet_name(반려견 이름, 1~20자 ★ 2026-12-04), device_code(급식기에 적힌 기기 코드를 직접 입력한다 ★)
- 응답(201): user_id, name
- 에러: EMAIL_EXISTS, DEVICE_CODE_INVALID, DEVICE_ALREADY_LINKED, VALIDATION_ERROR

### 6-2. 로그인 POST /auth/login

- 요청: email, password
- 응답: token, expires_in(초), user(id, name, pet_name ★). 이름을 받기 전에 가입한 계정은 pet_name이 null이다.
- 에러: INVALID_CREDENTIALS

```json
{ "success": true, "data": { "token": "eyJhbGciOi...", "expires_in": 86400, "user": { "id": 1, "name": "여은혜", "pet_name": "초코" } } }
```

### 6-3. 급식 설정 보기 GET /settings

- 응답: daily_max_g(하루 최대 급여량), per_meal_g(1회 급여량), min_interval_min(최소 급여 간격, 분), updated_at
- ★ 설정을 저장하기 전에는 200 응답에 data가 null이다. (7-1도 같다)

```json
{ "success": true, "data": { "daily_max_g": 300, "per_meal_g": 100, "min_interval_min": 180, "updated_at": "2026-11-23T07:50:00+09:00" } }
```

### 6-4. 급식 설정 바꾸기 PUT /settings

- 요청: daily_max_g, per_meal_g, min_interval_min (세 값 모두 보낸다)
- 응답: 6-3과 같다
- 에러: VALIDATION_ERROR (1회 급여량이 하루 최대보다 크면 안 된다, 0 이하 값 불가)
- 저장하면 급식기가 5초마다 설정을 확인해서 가져간다. (목표: 10초 안에 반영)

### 6-5. 급식기 상태 보기 GET /status

- 응답: online(켜져 있는지), last_seen_at(마지막 보고 시각), state, error_code
- state: idle(대기), dispensing(배출), eating(식사), retrieving(회수), error(오류)
- error_code: 없으면 null. DISPENSE_FAILED(배출 실패), BOWL_POSITION_ERROR(그릇 위치 이상), CAMERA_ERROR(카메라 오류)
- 마지막 보고가 30초보다 오래되면 online은 false다.
- 서버(Pi) 자체가 꺼져 있으면 이 API는 응답하지 않는다. 웹은 열려 있던 화면에서 "급식기가 꺼져 있어요"를 보여준다. 처음 들어갈 때 꺼져 있으면 브라우저가 연결 오류를 보여준다. ★ (2026-12-07)

```json
{ "success": true, "data": { "online": true, "last_seen_at": "2026-11-23T08:12:30+09:00", "state": "eating", "error_code": null } }
```

### 6-6. 급식·식사 기록 목록 GET /feedings

- 요청: from, to (선택)
- 응답: items 배열 (최신순). 한 건의 필드:

| 필드 | 설명 |
| --- | --- |
| id | 기록 번호 |
| trigger | 급식 요청 방식. sit(앉기), schedule(예약) |
| requested_at | 급식 요청 시각 |
| result | in_progress(진행 중), done(정상), rejected(거절됨), failed(배출 실패) |
| reject_reason | 거절 이유. 거절이 아니면 null (7-2 표 참고) |
| target_g | 주기로 한 양 |
| dispensed_g | 실제로 나온 양 (배출 전 − 배출 후 사료통 무게) |
| eat_started_at | 식사 시작 시각 |
| eat_ended_at | 식사 끝 시각 |
| eaten_g | 먹은 양 (dispensed_g − left_g). 식사 결과가 오지 않아 닫힌 기록은 null (측정 안 됨) |
| left_g | 남은 양. 회수 직전에 잰 그릇 무게, 곧 회수한 양이다 |

```json
{ "success": true, "data": { "items": [
  { "id": 41, "trigger": "sit", "requested_at": "2026-11-23T08:00:10+09:00", "result": "done", "reject_reason": null,
    "target_g": 100, "dispensed_g": 102, "eat_started_at": "2026-11-23T08:00:40+09:00",
    "eat_ended_at": "2026-11-23T08:12:00+09:00", "eaten_g": 98, "left_g": 4 }
] } }
```

### 6-7. 급식·식사 기록 한 건 GET /feedings/{id}

- 응답: 6-6의 한 건과 같다
- 에러: NOT_FOUND, FORBIDDEN

### 6-8. 하루 요약 GET /feedings/summary

- 요청: date (선택, 없으면 오늘)
- 응답: date, meal_count(식사 횟수), total_dispensed_g, total_eaten_g, daily_max_g, last_meal(eat_ended_at, eaten_g)

```json
{ "success": true, "data": { "date": "2026-11-23", "meal_count": 2, "total_dispensed_g": 200, "total_eaten_g": 190,
  "daily_max_g": 300, "last_meal": { "eat_ended_at": "2026-11-23T08:12:00+09:00", "eaten_g": 98 } } }
```

### 6-9. 알림 목록 GET /notifications

- 요청: unread=true(안 읽은 것만, 선택), since(이 시각 이후, 선택)
- 응답: items 배열 (최신순). 한 건: id, type, title, message, data, created_at, is_read
- 알림 종류(type):

| type | 언제 | data |
| --- | --- | --- |
| MEAL_DONE | 강아지가 식사를 마쳤을 때. 언제 몇 g 먹었는지 알려준다 | feeding_id, eat_ended_at, eaten_g |
| DISPENSE_FAILED | 사료가 나오지 않아 급식을 멈췄을 때 | feeding_id |

- ★ 제목·문구:

| type | title | message |
| --- | --- | --- |
| MEAL_DONE | 식사 완료 | "초코가 오전 8:12에 98g 잘 먹었어요." |
| MEAL_DONE (먹은 양 0) | 식사 완료 | "초코가 오전 8:42까지 먹지 않아 남은 사료를 회수했어요." |
| DISPENSE_FAILED | 배출 실패 | "사료가 나오지 않아 급식을 멈췄어요. 사료통을 확인해 주세요." |

- ★ 식사 알림은 반려견 이름으로 시작한다. 이름 끝에 받침이 있으면 "이"를 붙인다(콩 → 콩이가, 초코 → 초코가). 이름이 없는 계정은 이름을 빼고 "오전 8:12에 98g 잘 먹었어요."로 쓴다. 배출 실패 알림에는 이름을 쓰지 않는다. (2026-12-04)
- 섭취량 급변·온습도 이상 같은 다른 이상 알림은 MVP 이후에 종류를 추가한다.

```json
{ "success": true, "data": { "items": [
  { "id": 17, "type": "MEAL_DONE", "title": "식사 완료", "message": "초코가 오전 8:12에 98g 잘 먹었어요.",
    "data": { "feeding_id": 41, "eat_ended_at": "2026-11-23T08:12:00+09:00", "eaten_g": 98 },
    "created_at": "2026-11-23T08:12:02+09:00", "is_read": false }
] } }
```

### 6-10. 알림 읽음 처리 POST /notifications/{id}/read

- 응답: id, is_read(true)
- 에러: NOT_FOUND, FORBIDDEN

### 6-11. 웹 푸시 구독 등록 POST /push-subscriptions (MVP 이후)

- 요청: endpoint, keys(p256dh, auth) — 브라우저가 알림 허용을 받을 때 만들어 주는 값
- 응답(201): id
- MVP에서는 만들지 않는다. 화면 알림(웹이 5초마다 불러오기)으로 시작하고, 이후에 브라우저를 닫아도 알림이 오도록 웹 푸시를 붙인다.
- ★ MVP 서버는 자리만 둔다. 입력을 검사한 뒤 저장하지 않고 501 NOT_IMPLEMENTED를 준다. 입력이 틀리면 먼저 VALIDATION_ERROR.

### 6-12. 사료통 상태 보기 GET /storage

- 응답: temperature_c(온도, °C), humidity_pct(습도, %), remaining_g(남은 사료, g), measured_at(측정 시각), warning
- warning: 없으면 null. HIGH_TEMP(온도 30°C 이상), HIGH_HUMIDITY(습도 65% 이상). 둘 다면 HIGH_TEMP를 준다.
- 급식기가 가장 최근에 보고한 값을 준다. 아직 보고가 없으면 data는 null이다.
- 값은 1분마다 바뀐다. 웹은 measured_at을 보고 오래된 값이면 몇 분 전 값인지 보여준다.

```json
{ "success": true, "data": { "temperature_c": 24.5, "humidity_pct": 48.0, "remaining_g": 820,
  "measured_at": "2026-11-23T08:12:00+09:00", "warning": null } }
```

### 6-13. 계정 정보 보기 GET /account ★ (2026-12-04)

- 응답: email, name, pet_name(없으면 null), device(device_code, linked_at). 연결된 급식기가 없으면 device는 null이다.
- ★ demo(true/false): 시연용 계정이면 true. 웹 홈에 "시연 모드"를 표시한다. (2026-12-07)

```json
{ "success": true, "data": { "email": "name@example.com", "name": "여은혜", "pet_name": "초코",
  "device": { "device_code": "BG-0001", "linked_at": "2026-11-23T07:40:00+09:00" } } }
```

### 6-14. 비밀번호 바꾸기 PUT /account/password ★ (2026-12-04)

- 요청: current_password, new_password(가입과 같은 규칙)
- 응답: changed(true). 로그인은 그대로 유지한다.
- 에러: PASSWORD_INCORRECT, VALIDATION_ERROR

### 6-15. 연결된 급식기 바꾸기 PUT /account/device ★ (2026-12-04)

- 요청: device_code(새 급식기의 기기 코드)
- 응답: 6-13과 같다
- 급식 기록과 급식 설정은 새 급식기로 옮긴다. 이전 급식기는 연결이 끊겨 다른 보호자가 쓸 수 있고, 내 기록은 보이지 않는다. 사료통 측정값과 기기 상태는 옮기지 않는다.
- 에러: DEVICE_CODE_INVALID, DEVICE_ALREADY_LINKED, CONFLICT(지금 연결된 급식기이거나 급식이 진행 중일 때), VALIDATION_ERROR

### 6-16. 반려견 이름 바꾸기 PUT /account/pet ★ (2026-12-04)

- 요청: pet_name(1~20자)
- 응답: 6-13과 같다
- 바꾼 뒤에 만드는 알림부터 새 이름을 쓴다. 이미 만든 알림 문장은 바꾸지 않는다.
- 에러: VALIDATION_ERROR

### 6-17. 보호자 이름 바꾸기 PUT /account/name ★ (2026-12-14)

- 요청: name(1~50자)
- 응답: 6-13과 같다
- 에러: VALIDATION_ERROR

### 6-18. 이메일 바꾸기 PUT /account/email ★ (2026-12-14)

- 요청: email(가입과 같은 형식), current_password(현재 비밀번호)
- 응답: 6-13과 같다
- 새 이메일로 인증 메일은 보내지 않고 바로 바뀐다. 로그인은 그대로 유지되고, 다음 로그인부터 새 이메일을 쓴다. 내 이메일 그대로 보내면 아무것도 바뀌지 않고 성공한다.
- 에러: PASSWORD_INCORRECT, EMAIL_EXISTS(남이 쓰는 이메일. 대소문자만 달라도 같은 이메일이다), VALIDATION_ERROR

### 6-19. 시연 모드 모터 제어 GET·POST /admin/commands ★ (2026-12-14)

발표 시연에서 급식기의 모터를 사람이 직접 움직이는 데 쓴다. 화면은 `/admin` 페이지(web/admin.html)이고, 보호자 웹 어디에도 링크가 없다. 주소를 직접 쳐서 들어가며, 보호자 웹과 같은 로그인을 쓴다. 시연용 계정(`users.demo_mode = 1`, `manage.py demo 이메일 on`)이 아니면 만들 수 없다.

**GET /admin/commands** — 응답: demo(true/false), commands(최근 10개, 최신 순). 시연용 계정이 아니면 demo가 false이고 commands는 빈 배열이다. 연결된 급식기가 없으면 FORBIDDEN(403).

**POST /admin/commands** — 요청: action과 그 값. STM32 펌웨어가 아는 명령만 있다 (BAPGYEOL 저장소 `docs/07-stm32-protocol.md`).

| action | 값 | STM32로 가는 명령 |
| --- | --- | --- |
| dispense | g(1~500) | `dispense` 급식 모터(MG996R)를 돌려 g만큼 배출. 서버 급식 기록은 만들지 않는다 |
| retrieve | — | `retrieve` 그릇을 옮기고 칸막이(SG90)로 남은 사료 회수. SG90이 없거나 보류면 기기가 DISABLED로 거절한다 |
| tray | dir(in, out, stop) | `tray` 하단 모터를 안쪽·앞으로, 또는 멈춤. 펌웨어 0.2부터. 멈추지 않아도 5초 뒤 멈춘다 |
| stop | — | `stop`과 `tray stop`. 배출·회수·하단 모터를 모두 멈춘다 |

- 응답 201: id, action, args, status(pending). 목록의 항목은 id, action, args, status, result_code, created_at, finished_at이다.
- status: pending(급식기가 아직 안 가져감), sent(가져감), done(STM32가 시작했다고 답함), failed(result_code에 이유), expired(10초 안에 못 가져가 버림), canceled(멈춤이나 시연 모드 끄기로 취소).
- 틀린 값은 VALIDATION_ERROR(400), 본문에 없는 칸은 버린다. 시연용 계정이 아니면 DEMO_ONLY(403).
- 안전: 급식기가 `BAPGYEOL_MOTOR_COMMAND_TTL_SEC`(기본 10초) 안에 가져가지 않은 명령은 버린다. 급식기가 꺼져 있다 켜져도 한참 전에 누른 버튼으로 모터가 돌지 않는다. 멈춤을 누르면 대기 중인 명령은 모두 취소된다. 못 가져간 명령이 5개 쌓이면 새 명령은 BUSY(409)로 거절하되, 멈춤은 언제나 받는다.

## 7. 급식기(Pi) API

### 7-1. 급식 설정 가져오기 GET /device/settings

- 응답: 6-3과 같다. 급식기가 5초마다 부르고, updated_at이 바뀌었으면 새 값을 쓴다.
- ★ 응답에 demo(true/false)를 더한다. 연결된 계정이 시연용(users.demo_mode)이면 true다. 급식기는 부를 때마다 demo를 보고 판정 대상(사람/강아지)과 시간을 바꾼다. 설정 전(data null)이면 일반으로 본다. (2026-12-07)

### 7-2. 급식 요청 POST /device/feed-requests

강아지가 앉기를 3초 유지하면(또는 예약 시각이 되면) 급식해도 되는지 서버에 묻는다.

- 요청: trigger(sit 또는 schedule), requested_at, local_id(기기에서 만든 번호. 같은 요청이 두 번 올라와도 한 건만 기록한다), local_reject_reason(기기가 직접 거절했을 때만. NO_FOOD 또는 DEVICE_ERROR)
- 응답: allowed(true/false), feeding_id(거절돼도 기록되므로 항상 있다), amount_g(허용일 때 줄 양), reason(거절일 때 이유)
- 서버가 하루 총량, 급식 간격, 식사 중 여부를 기록으로 확인한다. 급식 설정이 아직 저장되지 않았으면 NOT_CONFIGURED(화면 문구: 설정이 되지 않았습니다)로 거절한다.
- 거절 이유(reason):

| reason | 뜻 |
| --- | --- |
| DAILY_LIMIT | 오늘 총량을 넘는다 |
| TOO_SOON | 지난 급식 후 간격이 부족하다 |
| EATING | 아직 식사 중이다 |
| NO_FOOD | 저장통에 사료가 없다 (기기가 알려줌) |
| DEVICE_ERROR | 기기 상태가 정상이 아니다 (기기가 알려줌) |
| NOT_CONFIGURED | 급식 설정이 아직 저장되지 않았다 (설정이 되지 않았습니다) |

- ★ 검사 순서: 기기 거절(NO_FOOD, DEVICE_ERROR) → NOT_CONFIGURED → EATING → DAILY_LIMIT → TOO_SOON. 여러 개에 걸리면 앞의 것을 준다.
- ★ 같은 local_id가 다시 오면 새로 기록하지 않고 처음 응답을 그대로 준다.

```json
{ "success": true, "data": { "allowed": true, "feeding_id": 41, "amount_g": 100, "reason": null } }
```

```json
{ "success": true, "data": { "allowed": false, "feeding_id": 42, "amount_g": null, "reason": "TOO_SOON" } }
```

### 7-3. 배출 결과 보고 PATCH /device/feedings/{id}/dispense

- 요청: result(ok 또는 failed), tank_before_g(배출 전 사료통 무게), tank_after_g(배출 후 사료통 무게), dispensed_g(실제로 나온 양, 전 − 후), fail_reason(failed일 때. NO_OUTPUT: 정해진 시간 안에 사료가 나오지 않음, 막힘·사료 부족 의심)
- 응답: feeding_id, result
- result가 failed이면 서버는 기록을 배출 실패로 바꾸고, 보호자에게 DISPENSE_FAILED 알림을 보낸다. 해결될 때까지 급식은 멈춘다. (기기 상태는 error)
- ★ dispensed_g가 tank_before_g − tank_after_g와 다르면 VALIDATION_ERROR. 실패를 받으면 서버가 기기 상태를 error / DISPENSE_FAILED로 바꾼다.
- 에러: NOT_FOUND, CONFLICT(이미 보고함)

### 7-4. 식사 결과 보고 PATCH /device/feedings/{id}/meal

강아지가 간 것을 확인하고(배출 20분 뒤부터, 있으면 5분마다) 남은 사료를 회수하고 나면, ★ (2026-12-04) 식사 시각과 회수한 양, 먹은 양을 서버에 올린다. 서버는 DB에 저장하고 바로 보호자에게 알림을 보낸다.

- 요청: eat_started_at, eat_ended_at, eaten_g, left_g(회수 직전에 잰 그릇 무게, 곧 회수한 양)
- 먹은 양은 나간 양 − 회수한 양이다. eaten_g = dispensed_g − left_g
- ★ 서버가 max(0, dispensed_g − left_g)로 계산해 저장한다. 기기가 보낸 eaten_g는 참고만 하고(보내지 않아도 된다), 다르면 서버 로그에 경고만 남긴다.
- ★ 먹은 양이 0이면(안 먹고 회수) eat_started_at은 null이어도 되고, eat_ended_at은 회수 시각이다.
- 서버는 요청 후 40분이 지나도 이 보고가 없으면 기록을 닫는다. 단, 7-5로 eating이나 retrieving을 보고하고 있고 마지막 보고가 30초 안이면 닫지 않는다. ★ (2026-12-04)
- ★ 급식기는 이 보고를 보낸 다음에 상태를 idle로 바꾼다. 먼저 idle로 바꾸면 40분이 지난 기록이 닫혀 CONFLICT가 된다.
- 응답: feeding_id, notification_id
- 서버가 하는 일: ① 기록을 정상(done)으로 저장 ② MEAL_DONE 알림 만들기 (예: "초코가 오전 8:12에 98g 잘 먹었어요.") ③ 웹 푸시는 MVP 이후에 추가
- 에러: NOT_FOUND, CONFLICT(이미 보고함), VALIDATION_ERROR(끝 시각이 시작 시각보다 빠름)

```json
{ "success": true, "data": { "feeding_id": 41, "notification_id": 17 } }
```

### 7-5. 기기 상태 보고 POST /device/status

- 요청: state(idle, dispensing, eating, retrieving, error), error_code(없으면 null)
- 응답: received_at
- 급식기가 10초마다 보낸다. 6-5의 online 판단에 쓴다.

### 7-6. 사료통 상태 보고 POST /device/storage

- 요청: temperature_c(온도, °C), humidity_pct(습도, %), tank_weight_g(사료통 안 사료 무게, g), measured_at(측정 시각)
- 응답: received_at
- 급식기가 1분마다 보낸다. 서버는 sensor_readings에 저장하고, 6-12에서 tank_weight_g를 remaining_g로 보여준다.

```json
{ "temperature_c": 24.5, "humidity_pct": 48.0, "tank_weight_g": 820, "measured_at": "2026-11-23T08:12:00+09:00" }
```

### 7-7. 기기 세부정보 보고 POST /device/details ★ (2026-12-14)

- 요청: measured_at(측정 시각, 필수), stm32, motor, power
- 응답: received_at
- 급식기가 60초마다 보내고, 전원·연결 상태가 바뀌면 바로 보낸다. ★ 시연 모드(7-1의 demo)에서는 1초마다 보내고, 웹의 추가정보 팝업도 열려 있는 동안 1초마다 읽는다. (2026-12-14) 서버는 기기마다 가장 최근 값 한 줄만 두고(device_details), 7-5, 7-6처럼 상태 칸에 쌓지 않는다.
- 본문에 없는 칸은 저장하지 않고 버린다 (아래 표의 칸만 저장한다). 틀리면 VALIDATION_ERROR(400)와 fields를 준다. 안쪽 칸 이름은 stm32.connected, power.v12_mv처럼 나온다.
- 늦게 도착한 예전 보고(measured_at이 저장된 값보다 앞선 것)는 받기만 하고 저장하지 않는다. 그래서 최신 값을 덮지 않는다. (7-6의 "늦게 도착한 값" 규칙과 같다)

| 칸 | 타입 | 설명 |
| --- | --- | --- |
| measured_at | 시각(ISO) | 필수 |
| stm32 | 객체 | 필수 |
| stm32.connected | true/false | 필수. STM32와 통신이 되는지 |
| stm32.fw | 문자열(32자 이하) 또는 null | STM32 펌웨어 버전 |
| motor | 객체 또는 null | STM32가 끊기면 null |
| motor.state | idle, dispensing, retrieving, error 또는 null | 모터 상태 |
| motor.bowl_home | true/false 또는 null | 그릇이 제자리에 있는지 |
| motor.lower_motor_enabled | true/false 또는 null | 아래쪽 모터를 쓰는 중인지 |
| power | 객체 또는 null | STM32가 끊겼거나 전원 기판을 못 읽으면 null |
| power.state | 문자열(24자 이하) 또는 null | 지금은 init, usb_only, pd, battery, low_batt, fault. 펌웨어가 값을 늘릴 수 있어서 값은 막지 않고 길이만 본다 |
| power.fault | 문자열(24자 이하) 또는 null | 지금은 12v_uv, 12v_ov, watchdog. 이것도 길이만 본다 |
| power.out_12v | true/false 또는 null | 12V 출력이 켜져 있는지 |
| power.v12_mv, power.v5_mv | 정수 또는 null | 전압(mV). 0 이상 100000 이하 |

```json
{ "measured_at": "2026-12-14T15:20:00+09:00",
  "stm32": { "connected": true, "fw": "0.1" },
  "motor": { "state": "idle", "bowl_home": null, "lower_motor_enabled": false },
  "power": { "state": "battery", "fault": null, "out_12v": true, "v12_mv": 12030, "v5_mv": 5012 } }
```

**보호자 웹이 읽는 쪽: GET /device-details**

- 응답: received_at, measured_at, stm32, motor, power (모양은 위 요청과 같다). 한 번도 받은 적 없으면 data가 null이다. 연결된 급식기가 없으면 FORBIDDEN(403).
- 경고(전압이 범위를 벗어났는지 등)는 아직 만들지 않았다. 12V 허용 범위가 정해지지 않았다.

### 7-8. 모터 명령 가져가기·결과 보고 GET·PATCH /device/motor-commands ★ (2026-12-14)

시연 모드(7-1의 demo가 true)일 때만 쓴다. 시연 모드에서 급식기가 STM32로 보내는 모터 명령은 이 명령뿐이다. 앉기·회수·시간 초과로 저절로 보내던 `dispense`, `retrieve`, `stop`은 보내지 않는다. 센서(`read`, `power`)와 보고(7-5, 7-6, 7-7)는 그대로 한다.

**GET /device/motor-commands** — 응답: commands(오래된 것부터 최대 10개). 각 항목은 id, action, 그 값(g, dir)이다. 한 번 준 명령은 다시 주지 않는다(모터가 두 번 돌면 안 된다). 시연용 계정이 아니면 빈 배열을 주고, 남은 명령은 취소한다. 급식기는 시연 모드일 때 1초마다 부른다. 서버에 닿지 않으면 5초 쉰다. 서버가 이 주소를 모르면(404) 한 번 로그만 남긴다.

**PATCH /device/motor-commands/{id}** — 요청: status(done, failed), code(실패 이유. 30자 이하). 응답: received_at. `sent`인 명령만 끝낼 수 있다. 없거나 다른 기기의 명령이면 NOT_FOUND(404), 이미 보고했으면 ALREADY_REPORTED(409). 급식기가 알려 주는 code: DISABLED, BUSY(STM32가 다른 동작 중), NO_STM32, NO_ANSWER, NOT_DEMO, BAD_VALUE, BAD_COMMAND, 또는 STM32의 에러 코드.

## 8. 급식 한 번의 호출 순서

1. 급식기가 앉기 3초를 인식하고 7-2로 급식을 요청한다.
2. 서버가 검사한다. 안 되면 allowed가 false이고 기록만 남은 채 끝난다.
3. 급식기가 사료통 무게를 재고 사료를 내보낸 뒤 다시 재서 7-3으로 결과를 알린다. 실패하면 서버가 알림을 보내고 급식을 멈춘다.
4. 강아지가 먹는다. 배출 20분 뒤부터 강아지가 갔는지 확인하고, 갔으면 급식기가 그릇 무게를 재고 남은 사료를 회수한 뒤, ★ (2026-12-04) 7-4로 식사 시각, 회수한 양, 먹은 양을 올린다.
5. 서버가 DB에 저장하고 MEAL_DONE 알림을 만든다.
6. 웹이 5초마다 6-9를 불러서 "초코가 오전 8:12에 98g 잘 먹었어요"를 보여준다.

## 9. MVP에 없는 것 (이후에 추가)

- 예약 급식(F-04): 설정에 예약 시각을 추가하고, 7-2의 trigger를 schedule로 쓴다.
- 사료 잔량 %와 '채움 완료' 버튼(F-09), 온습도 그래프(F-08): 저장된 센서 값을 기간으로 조회하는 API를 이후에 추가한다.
- 이상 알림의 나머지 종류(F-14), 식습관 분석·그래프(F-13): 기록 조회 API(6-6)로 만들 수 있어서 별도 API는 나중에 정한다.
- 실시간 영상(F-15), 개봉일·세척 기록(F-10, F-11), 원격 수동 급식

## 10. 정한 것과 확인할 것

정한 것 (2026-11-23)

1. 서버: Raspberry Pi 4에서 Flask와 DB를 돌린다. ★ (2026-12-11) Pi의 DB는 MariaDB다(Pi OS 기본, MySQL과 같은 SQL). 개발용 맥은 MySQL이다. 카메라 AI도 같은 Pi에서 돌린다. 서버가 Pi 안에 있어서, 인터넷이 끊겨도 같은 와이파이 안에서는 동작한다.
2. 연결 확인: ~~Arduino UNO R4가 Pi가 살아 있는지 확인해 Pi 주소로 보낸다.~~ ★ (2026-12-07) MVP에서 뺐다. 보호자는 Pi 웹 주소로 바로 들어간다.
3. 급식기 연결: 가입 화면에서 급식기의 기기 코드를 직접 입력한다. ★ (2026-12-01) QR 자동 입력은 MVP 이후.
4. 알림: 화면 알림(웹이 5초마다 불러오기)으로 한다. 웹 푸시는 MVP 이후에 붙인다.
5. 상태 보고: 급식기가 10초마다 보내고, 30초 동안 없으면 꺼진 것으로 본다.
6. 사료통 상태: 급식기가 온도·습도·사료통 무게를 1분마다 보낸다. 웹은 가장 최근 값을 보여주고, 온도 30°C 이상이나 습도 65% 이상이면 warning을 준다.
7. 먹은 양: 나간 양(사료통 무게 전후 차이)에서 회수한 양(회수 직전 그릇 무게)을 뺀 값이다. 서버가 기록을 닫는 기준은 요청 후 40분이다. 급식기가 켜져 있고 식사 중이거나 회수 중이면 닫지 않는다. ★ (2026-12-04)

확인할 것

- Pi 주소: ★ (2026-12-11) Pi 이름을 `bapgyeol`로 하고 `http://bapgyeol.local:8080/`로 들어간다. 이름 찾기가 막힌 와이파이에서는 Pi IP로 들어간다.
- Pi 부담: 카메라 AI와 서버를 같은 Pi 4에서 같이 돌리기로 정했다. CPU와 메모리가 충분한지는 먼저 시험해서 확인한다.
- 집 밖 접속: 필요하면 서버를 클라우드로 옮긴다. API는 그대로 쓴다.
