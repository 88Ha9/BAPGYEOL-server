# 4.1 DB 설계 (ERD)·MySQL 스키마 (v0.2)

> 출처: Notion WBS 4.1 (2026-11-23 기준). 같은 SQL이 `server/schema.sql`에 들어 있다. 둘이 다르면 Notion을 먼저 확인한다.

## 1. 이 문서는

밥결 서버(Raspberry Pi의 MySQL)에 저장할 테이블을 정한 문서다. 1.4 API 명세서의 이름과 값에 맞췄다. MVP에 필요한 7개 테이블을 다룬다. ★ 기기 세부정보용 device_details를 더했다. (v0.2, 2026-11-23, 2026-12-14)

## 2. 테이블 한눈에 보기

| 테이블 | 하는 일 | 쓰는 API |
| --- | --- | --- |
| users | 보호자 계정 | 회원가입, 로그인 |
| devices | 급식기 한 대. 기기 코드로 보호자와 연결한다 | 회원가입, 급식기 인증 |
| feeding_settings | 급식 설정 (하루 최대, 1회 양, 최소 간격) | 설정 보기·바꾸기, 설정 가져오기 |
| feedings | 급식 요청 한 건과 그 결과 (배출, 식사 시각, 섭취량) | 급식 요청, 배출·식사 보고, 기록 조회 |
| notifications | 보호자에게 보여줄 알림 | 알림 목록, 읽음 처리 |
| device_status | 급식기의 마지막 상태 | 상태 보고, 상태 보기 |
| sensor_readings | 사료통 온도·습도·사료 무게를 1분마다 쌓는다 | 사료통 상태 보고, 사료통 상태 보기 |
| device_details ★ | 기기 세부정보(STM32 연결, 모터, 전원)의 마지막 보고 | 기기 세부정보 보고, 기기 세부정보 보기 |
| motor_commands ★ | 시연 모드에서 /admin이 만든 모터 명령과 그 결과 | 모터 제어 명령, 급식기의 명령 가져가기·결과 보고 |

## 3. 관계 (ERD)

```mermaid
erDiagram
  users ||--o| devices : "연결"
  devices ||--o| feeding_settings : "설정"
  devices ||--o| device_status : "상태"
  devices ||--o{ feedings : "급식 기록"
  devices ||--o{ sensor_readings : "사료통 측정"
  devices ||--o| device_details : "세부정보"
  users ||--o{ notifications : "알림"
  feedings ||--o| notifications : "알림 생성"
```

- 보호자 한 명에 급식기 한 대, 급식기 한 대에 강아지 한 마리다. (MVP)
- 급식기 한 대에 설정 하나, 상태 하나, 세부정보 하나, 급식 기록 여러 개, 사료통 측정값 여러 개가 있다.
- 알림은 보호자에게 가고, 급식 기록 한 건과 이어진다.

## 4. 테이블 상세

### 4-1. users

| 컬럼 | 타입 | 설명 |
| --- | --- | --- |
| id | INT | 기본키 |
| email | VARCHAR(255) | 로그인 아이디. 중복 불가 |
| password_hash | VARCHAR(255) | 암호화한 비밀번호. 원문은 저장하지 않는다. ★ bcrypt (2026-11-30) |
| name | VARCHAR(50) | 보호자 이름 |
| pet_name | VARCHAR(20) | ★ 반려견 이름. 가입할 때 받는다. 이름을 받기 전에 가입한 계정은 비어 있다 (2026-12-04) |
| demo_mode | TINYINT(1) | ★ 시연용 계정이면 1 (기본 0). 연결된 급식기가 사람 앉기·짧은 시간으로 돈다. `manage.py demo 이메일 on/off`로만 바꾼다 (2026-12-07) |
| created_at | DATETIME | 가입 시각 |

### 4-2. devices

급식기를 만들 때 코드(device_code)와 키를 미리 넣어 둔다. 보호자가 가입하면서 user_id가 채워진다. ★ 급식기를 바꾸면 이전 급식기의 user_id와 linked_at을 비우고, feedings와 feeding_settings의 device_id를 새 급식기로 바꾼다. (2026-12-04)

| 컬럼 | 타입 | 설명 |
| --- | --- | --- |
| id | INT | 기본키 |
| device_code | VARCHAR(32) | 급식기에 적힌 기기 코드. 가입할 때 직접 입력한다. 중복 불가 |
| device_key_hash | VARCHAR(255) | 급식기 인증 키의 해시. ★ SHA-256으로 저장하고, 요청 헤더의 기기 키를 해시해 이 값으로 바로 찾는다 (2026-11-30) |
| user_id | INT | 연결된 보호자. 연결 전에는 비어 있다. 한 보호자에 한 대만 연결한다 |
| linked_at | DATETIME | 연결 시각 |
| created_at | DATETIME | 등록 시각 |

### 4-3. feeding_settings

| 컬럼 | 타입 | 설명 |
| --- | --- | --- |
| device_id | INT | 기본키. devices의 id |
| daily_max_g | INT | 하루 최대 급여량 (g) |
| per_meal_g | INT | 1회 급여량 (g) |
| min_interval_min | INT | 최소 급여 간격 (분) |
| updated_at | DATETIME | 바꾼 시각. 저장할 때 자동으로 바뀐다. 급식기는 이 값이 달라졌는지 보고 새 설정을 가져간다 |

### 4-4. feedings

급식 요청이 올 때마다 한 줄이 생긴다. 거절된 요청도 이유와 함께 남는다.

| 컬럼 | 타입 | 설명 |
| --- | --- | --- |
| id | BIGINT | 기록 번호 |
| device_id | INT | 급식기 |
| local_id | VARCHAR(64) | 급식기가 만든 요청 번호. 같은 요청이 두 번 와도 한 건만 남긴다 (device_id와 함께 중복 불가) |
| trigger_type | ENUM(sit, schedule) | 급식 요청 방식. API의 trigger와 같다. trigger는 MySQL 예약어라 이름을 바꿨다 |
| requested_at | DATETIME | 급식 요청 시각 |
| result | ENUM(in_progress, done, rejected, failed) | 진행 중, 정상, 거절됨, 배출 실패 |
| reject_reason | ENUM(DAILY_LIMIT, TOO_SOON, EATING, NO_FOOD, DEVICE_ERROR, NOT_CONFIGURED) | 거절 이유. 거절이 아니면 비어 있다 |
| fail_reason | VARCHAR(30) | 배출 실패 이유 (NO_OUTPUT). 실패가 아니면 비어 있다 |
| target_g | INT | 주기로 한 양 |
| dispensed_g | INT | 실제로 나온 양 (tank_before_g − tank_after_g) |
| eat_started_at | DATETIME | 식사 시작 시각 |
| eat_ended_at | DATETIME | 식사 끝 시각 |
| eaten_g | INT | 먹은 양 (dispensed_g − left_g) |
| left_g | INT | 남은 양. 회수 직전에 잰 그릇 무게, 곧 회수한 양이다 |
| created_at | DATETIME | 기록 생성 시각 |
| updated_at | DATETIME | 마지막 수정 시각 |
| tank_before_g | INT | 배출 전 사료통 무게 (g) |
| tank_after_g | INT | 배출 후 사료통 무게 (g) |

result가 바뀌는 순서는 다음과 같다.

- 급식 요청이 허용되면 in_progress로 시작한다.
- 식사 결과를 받으면 done이 된다. 40분이 지나도 결과가 없으면 서버가 done으로 닫는다. (섭취량은 비운다) 급식기가 켜져 있고 식사 중이거나 회수 중이면 닫지 않는다. ★ (2026-12-04)
- 요청이 거절되면 처음부터 rejected이다.
- 사료가 나오지 않았다고 보고하면 failed가 된다.

### 4-5. notifications

| 컬럼 | 타입 | 설명 |
| --- | --- | --- |
| id | BIGINT | 알림 번호 |
| user_id | INT | 받는 보호자 |
| type | ENUM(MEAL_DONE, DISPENSE_FAILED) | 식사 완료, 배출 실패 |
| title | VARCHAR(100) | 제목 |
| message | VARCHAR(255) | 알림 문장. 예: 초코가 오전 8:12에 98g 잘 먹었어요. |
| feeding_id | BIGINT | 관련 급식 기록. API의 data(feeding_id, eat_ended_at, eaten_g)는 이 기록에서 만들어 준다 |
| is_read | TINYINT(1) | 읽었는지 (0 또는 1) |
| created_at | DATETIME | 알림 생성 시각 |

### 4-6. device_status

급식기 한 대에 한 줄만 두고, 상태를 보고받을 때마다 덮어쓴다.

| 컬럼 | 타입 | 설명 |
| --- | --- | --- |
| device_id | INT | 기본키. devices의 id |
| state | ENUM(idle, dispensing, eating, retrieving, error) | 대기, 배출, 식사, 회수, 오류 |
| error_code | VARCHAR(30) | 오류 코드. 없으면 비어 있다 |
| last_seen_at | DATETIME | 마지막 보고 시각. 30초가 넘으면 꺼진 것으로 본다 |

### 4-7. sensor_readings

급식기가 1분마다 보내는 사료통 측정값을 한 줄씩 쌓는다. 화면에는 가장 최근 한 줄을 보여준다.

| 컬럼 | 타입 | 설명 |
| --- | --- | --- |
| id | BIGINT | 기본키 |
| device_id | INT | 급식기 |
| temperature_c | DECIMAL(4,1) | 사료통 온도 (°C) |
| humidity_pct | DECIMAL(4,1) | 사료통 습도 (%) |
| tank_weight_g | INT | 사료통 안 사료 무게 (g). 화면의 남은 사료로 쓴다 |
| measured_at | DATETIME | 측정 시각 |
| created_at | DATETIME | 저장 시각 |

### 4-8. device_details ★ (2026-12-14)

급식기 한 대에 한 줄만 두고, 보고를 받을 때마다 덮어쓴다. 단, 늦게 도착한 예전 보고(measured_at이 저장된 값보다 앞선 것)는 덮어쓰지 않는다.

| 컬럼 | 타입 | 설명 |
| --- | --- | --- |
| device_id | INT | 기본키. devices의 id |
| measured_at | DATETIME | 급식기가 잰 시각. 늦게 온 보고를 가리는 기준 |
| details | JSON | 검증한 stm32, motor, power. 허용 목록의 칸만 저장한다. JSON을 문자열로 돌려주는 MariaDB도 읽을 때 풀어 쓴다 |
| received_at | DATETIME | 서버가 받은 시각 |

이미 만든 DB에는 `python server/manage.py migrate`가 이 테이블을 `CREATE TABLE IF NOT EXISTS`로 만든다.

### 4-9. motor_commands ★ (2026-12-14)

시연 모드의 /admin 페이지가 만든 모터 명령. 급식기가 가져가 실행하고 결과를 적는다. 오래된 줄은 지우지 않는다(시연 기록).

| 컬럼 | 타입 | 설명 |
| --- | --- | --- |
| id | BIGINT | 기본키 |
| device_id | INT | devices의 id |
| action | VARCHAR(12) | dispense, retrieve, tray, stop |
| args | JSON | 검증한 값(g, dir). 허용 목록의 칸만 저장한다 |
| status | ENUM | pending, sent, done, failed, expired, canceled |
| result_code | VARCHAR(30) | 실패 이유. 없으면 NULL |
| created_at, sent_at, finished_at | DATETIME | 만든·급식기가 가져간·끝난 시각 |

이미 만든 DB에는 `python server/manage.py migrate`가 이 테이블을 만든다.

## 5. 만드는 SQL

`server/schema.sql`을 본다. (4-1~4-9의 표와 같은 내용이다.)

## 6. 계산 규칙

서버가 급식 요청을 확인하거나 화면에 보여줄 값을 만들 때 이 기록을 이렇게 쓴다.

| 항목 | 계산 방법 |
| --- | --- |
| 하루 기준 | 한국 시간 0시부터 24시까지. DB에는 한국 시간으로 저장하고, API에서 +09:00을 붙여 준다 |
| 오늘 준 양 | 오늘 기록 중 result가 in_progress 또는 done인 것의 dispensed_g를 더한다. 배출 전이면 target_g를 쓴다. 거절·배출 실패는 뺀다 |
| 급식 간격 확인 | 가장 최근 in_progress 또는 done 기록의 requested_at에서 min_interval_min이 지났는지 본다 |
| 식사 중 여부 | in_progress 기록이 있으면 식사 중이다. 요청 후 40분이 지나도 식사 결과가 없으면 서버가 그 기록을 done으로 닫는다. 단, device_status가 eating이나 retrieving이고 last_seen_at이 30초 안이면 닫지 않는다. ★ (2026-12-04) 식사 끝 시각과 섭취량은 비우고 알림은 보내지 않는다 |
| 하루 요약 | 오늘 done 기록의 건수, dispensed_g 합, eaten_g 합. 마지막 식사는 eat_ended_at이 가장 늦은 done 기록이다 |
| 급식기 켜짐 | 지금 시각 − last_seen_at이 30초 이하이면 켜짐이다 |
| 먹은 양 | dispensed_g − left_g. left_g는 회수 직전에 잰 그릇 무게(회수한 양)다. 결과가 오지 않아 닫힌 기록은 비워 둔다 |
| 사료통 상태 | sensor_readings에서 급식기의 가장 최근 한 줄. 온도 30°C 이상이면 HIGH_TEMP, 습도 65% 이상이면 HIGH_HUMIDITY 주의를 붙인다 |

## 7. MVP 이후에 추가할 테이블

- push_subscriptions: 웹 푸시 구독 정보 (user_id, endpoint, 키)
- feeding_schedules: 예약 급식 시각
- 센서 기록 정리: sensor_readings에서 30일 지난 값 삭제, 그래프용 기간 조회

## 8. 정한 것

1. 설정이 없을 때: 보호자가 설정을 저장하기 전에 급식 요청이 오면 NOT_CONFIGURED(설정이 되지 않았습니다)로 거절한다. (정함)
2. 식사 결과 보고가 오지 않을 때: 40분이 지나도 in_progress로 남은 기록은 서버가 done으로 닫는다. 급식기가 켜져 있고 식사 중이거나 회수 중이면 닫지 않는다. ★ 식사 끝 시각과 섭취량은 비워 두고(측정 안 됨), 알림은 보내지 않는다. (정함)
3. 비밀번호 암호화: bcrypt를 쓴다. 기기 키는 SHA-256 해시로 저장한다. ★ (2026-11-30 정함)
4. 기록 삭제: MVP에서는 기록을 지우지 않는다.
5. 센서 값: 1분마다 쌓여 하루에 약 1,440줄이 된다. MVP 기간에는 지우지 않고, 30일 정리는 이후에 한다.
