# 밥결 서버 (BAPGYEOL-server)

밥결(BAPGYEOL) 스마트 자율 급식기의 **서버**다. 보호자 웹사이트와 급식기 API, MySQL 기록을 맡는다.

라즈베리파이에서 도는 급식기 프로그램(카메라 AI, STM32 통역, 가짜 급식기)은 별도 저장소 **[BAPGYEOL](https://github.com/88Ha9/BAPGYEOL)** 에 있다.

팀 88Ag9: 구범준(하드웨어·AI), 여은혜(기획·백엔드·프론트)

## 저장소 나눔

| 저장소 | 어디서 도나 | 하는 일 |
| --- | --- | --- |
| [BAPGYEOL](https://github.com/88Ha9/BAPGYEOL) | 라즈베리파이 4 | 카메라 AI(앉기 판정), STM32↔서버 통역(C++), 가짜 급식기(`device/sim`) |
| **BAPGYEOL-server** (이 저장소) | 서버 컴퓨터(급식기 Pi이거나 다른 서버) | Flask API, MySQL, 보호자 웹사이트 |

```
보호자 폰·PC ──HTTP──▶ BAPGYEOL-server (Flask + MySQL)
                              ▲
                              │  /api/v1/device/…  (X-Device-Key)
                              │
                       BAPGYEOL (Pi: 통역·카메라 AI) ⇄ USB ⇄ STM32(센서·모터)
```

- 급식기는 서버 주소를 `--server` 옵션(또는 `BAPGYEOL_SERVER` 환경변수)으로 받는다. 서버를 급식기와 다른 컴퓨터에 올리면 그 주소를 `http://<서버 주소>:8080`으로 준다.
- 기기 키는 이 서버에서 `manage.py add-device`로 만들어 급식기 쪽(`BAPGYEOL`)으로 옮긴다. 키는 저장소에 올리지 않는다.
- 급식기가 서버에 닿지 않으면 그동안의 결과를 파일에 쌓아 두었다가 다시 올린다. 서버가 먼저 켜져 있는 것이 좋다.

## 주요 기능 (MVP)

- **급식 요청 판단**: 앉기 인식으로 온 급식 요청을 하루 총량, 최소 간격, 식사 중 여부로 확인하고 허용·거절을 돌려준다.
- **급식 기록**: 배출량·남은 양·먹은 양을 기록하고 "초코가 오전 8:12에 98g 잘 먹었어요" 알림을 만든다.
- **사료통 상태**: 온도·습도·남은 사료를 받아 두고 30°C / 65%를 넘으면 주의로 표시한다.
- **급식기 상태**: 급식기의 현재 상태(대기·배출·식사·오류)와 마지막 접속 시각을 보관한다.
- **보호자 계정**: 기기 코드로 가입하고, 급식량·간격을 설정하고, 웹에서 5초마다 상태를 확인한다.
- **보호자 웹**: `web/`의 정적 파일을 API와 같은 주소(`/`)에서 내려준다. CORS가 필요 없다.

예약 급식, 식습관 그래프, 웹 푸시, 실시간 영상은 MVP 이후에 붙인다. ([docs/01-mvp-scope.md](docs/01-mvp-scope.md))

**기술 스택**: Python, Flask, MySQL(MariaDB), HTML·CSS·JavaScript

## 폴더 구조

```
server/                Flask 서버
  schema.sql             MySQL 테이블 8개
  config.py              설정 (환경변수 / server/.env)
  manage.py              DB 만들기, 급식기 등록, 시연 계정, QR
  run.py                 서버 실행
  bapgyeol/              기능별 코드
    common/                DB, 응답·에러 형식, 한국 시간, 인증
    accounts/              회원가입·로그인, 기기 코드 바꾸기
    settings/              급식 설정
    feedings/              급식 요청·배출·식사 보고, 기록·요약, 거절 규칙
    notifications/         알림
    status/                급식기 상태
    storage/               사료통 온도·습도·무게
    details/               기기 세부정보 (STM32 연결, 모터, 전원)
    admin/                 시연 모드 모터 제어 (/admin 페이지가 쓰는 API)
    web/                   web/ 폴더를 / 에서 보여준다
web/                   보호자 웹: css/style.css, js/api.js(API), js/icons.js(아이콘)
                       js/app.js(주소·메뉴), js/ui.js·util.js(공통), js/views/(화면별)
systemd/               bapgyeol-server.service (켜지면 저절로 시작)
tests/                 pytest (서버·웹)
docs/                  명세서
밥결 로고.png, 밥결 로고 다크.png
```

`server/config.py`의 `WEB_DIR`은 이 저장소 구조(`web/`가 저장소 맨 위에 있음)를 그대로 본다. `web/` 폴더를 옮기면 `BAPGYEOL_WEB_DIR`로 알려 준다.

## 시작하기

Python 3.10 이상, MySQL 8 이상 또는 MariaDB 10.6 이상. 명령은 모두 저장소 폴더(`~/BAPGYEOL-server`)에서 실행한다.

### 1. 설치

```bash
git clone <이 저장소 주소> ~/BAPGYEOL-server && cd ~/BAPGYEOL-server
python3 -m venv .venv
.venv/bin/pip install -r server/requirements.txt
cp server/.env.example server/.env
```

`server/.env`에 DB 비밀번호와 `BAPGYEOL_JWT_SECRET`(아무 긴 임의 문자열)을 채운다. 이 파일은 git에 올리지 않는다.

### 2. DB 만들기

MySQL root로 DB와 계정을 만든다. 비밀번호는 `server/.env`와 같게 한다.

```sql
CREATE DATABASE bapgyeol CHARACTER SET utf8mb4;
CREATE USER 'bapgyeol'@'localhost' IDENTIFIED BY '비밀번호';
CREATE USER 'bapgyeol'@'127.0.0.1' IDENTIFIED BY '비밀번호';
GRANT ALL PRIVILEGES ON bapgyeol.* TO 'bapgyeol'@'localhost';
GRANT ALL PRIVILEGES ON bapgyeol.* TO 'bapgyeol'@'127.0.0.1';
```

```bash
.venv/bin/python server/manage.py init-db     # 테이블 8개
.venv/bin/python server/manage.py migrate     # 이미 만든 DB에 새 테이블·컬럼만 더한다
```

### 3. 급식기 등록

```bash
.venv/bin/python server/manage.py add-device BG-0001 --key-file BG-0001.key
```

- BG-0001은 급식기에 적어 두는 기기 코드다. 등록해야 보호자가 이 코드로 가입할 수 있다.
- 기기 키는 이 파일에 한 번만 저장된다(권한 600). 잃어버리면 새 기기 코드로 다시 등록한다. git에 올리지 않는다.
- 이 키 파일을 급식기가 도는 Pi로 옮긴다. 예: `scp BG-0001.key bapgyeol@bapgyeol.local:~/BAPGYEOL/device/sim/BG-0001.key`

### 4. 서버 실행

```bash
.venv/bin/python server/run.py
```

- 웹: `http://localhost:8080/`, API: `http://localhost:8080/api/v1`
- 포트는 `server/.env`의 `BAPGYEOL_PORT`(기본 8080). 바꾸면 보호자가 들어가는 주소(`http://<서버 주소>:8080/`)와 급식기 프로그램의 서버 주소도 같이 바꾼다.
- 웹에서 가입(급식기에 적힌 기기 코드 입력) → 급식 설정 순서로 준비한다. 설정 전에는 급식이 거절된다.

### 5. 서버로 올리면 자동 실행

서버 컴퓨터가 켜지면 저절로 시작하고, 멈추면 다시 켜진다. 처음 한 번만 한다.

```bash
mkdir -p ~/.config/systemd/user
cp systemd/bapgyeol-server.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now bapgyeol-server
sudo loginctl enable-linger $USER    # 로그인하지 않아도 켜지자마자 시작
```

- 상태: `systemctl --user status bapgyeol-server`, 로그: `journalctl --user -u bapgyeol-server -f`
- `git pull` 뒤에는 `systemctl --user restart bapgyeol-server`
- 서비스 파일은 코드가 `~/BAPGYEOL-server`에 있다고 본다. 다른 곳에 두면 `WorkingDirectory`와 `ExecStart`를 고친다.
- 방화벽을 쓴다면 8080 포트를 연다. 급식기와 보호자 기기가 같은 네트워크에 있으면 이름 주소(`http://<이름>.local:8080/`)로, 아니면 IP나 도메인으로 들어온다.

### 6. 보호자가 찍을 QR

```bash
.venv/bin/python server/manage.py qr
```

`qr/` 폴더에 이름 주소·IP 주소 두 장(SVG)이 생긴다. 주소가 바뀌면 다시 만든다.

## 시연 모드 모터 제어 (/admin)

발표 시연에서 모터를 사람이 직접 움직이는 숨은 페이지다. 보호자 웹 어디에도 링크가 없다.

1. 시연용 계정을 켠다: `python server/manage.py demo 이메일 on`. 그 계정으로 급식 설정(6-4)도 한 번 저장해 둔다. 설정이 비어 있으면 서버가 시연 여부를 급식기에 알려 주지 않는다.
2. 보호자 웹(`/`)에서 그 계정으로 로그인한 뒤 주소창에 `/admin`을 친다.
3. 급식기(BAPGYEOL 통역 프로그램)는 시연 모드가 되면 **저절로는 모터 명령을 하나도 보내지 않는다**(앉음 → 배출, 회수, 시간 초과 멈춤 모두). 이 페이지에서 누른 것(배출 g, 하단 모터 안쪽·앞으로·멈춤, 회수, 전체 멈춤)만 1초 안에 STM32로 간다. 센서(무게·온습도·전압)는 그대로 읽어 서버에 올리고 페이지 위쪽에 보여 준다.
4. 시연용 계정이 아니면 명령을 만들 수 없다. 급식기가 10초 안에 못 가져간 명령은 버려지고, 멈춤을 누르면 대기 중인 명령이 모두 취소된다.

API는 [docs/03-api-spec.md](docs/03-api-spec.md) 6-19, 7-8.

## 테스트

`bapgyeol_test` DB를 같은 방법으로 만들고 돌린다. MySQL이 없으면 돌지 않는다.

```bash
.venv/bin/pytest
```

급식기를 흉내 내 서버와 한 바퀴 도는 시험은 급식기 쪽 저장소(BAPGYEOL)의 `device/sim/sim.py`가 맡는다. 서버를 띄운 뒤 `BAPGYEOL_DEVICE_KEY`와 `--server`를 주고 실행한다.

## 문서

| 파일 | 내용 |
| --- | --- |
| [docs/01-mvp-scope.md](docs/01-mvp-scope.md) | MVP 범위 |
| [docs/02-features.md](docs/02-features.md) | 기능명세서 (F-01~F-18) |
| [docs/03-api-spec.md](docs/03-api-spec.md) | API 명세서 (API 30개, 응답·에러 형식) |
| [docs/04-db-design.md](docs/04-db-design.md) | DB 설계 (테이블 9개, 계산 규칙) |
| [docs/06-screens.md](docs/06-screens.md) | 웹 화면 명세 |
| [docs/기능명세서.md](docs/기능명세서.md) | 기능명세서 원문 |

기준 문서는 팀 Notion(88Ag9)이다.
