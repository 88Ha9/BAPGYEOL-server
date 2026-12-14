# server

서버를 처음 설치할 때 한 번만 하는 일이다. 보호자는 할 필요가 없다. 명령은 저장소 폴더(`~/BAPGYEOL-server`)에서 실행한다. 자세한 순서는 맨 위 [README](../README.md)에 있다.

## DB 만들기

MySQL root로 DB와 계정을 만든다. 비밀번호는 `server/.env`와 같게 한다.

```sql
CREATE DATABASE bapgyeol CHARACTER SET utf8mb4;
CREATE USER 'bapgyeol'@'localhost' IDENTIFIED BY '비밀번호';
CREATE USER 'bapgyeol'@'127.0.0.1' IDENTIFIED BY '비밀번호';
GRANT ALL PRIVILEGES ON bapgyeol.* TO 'bapgyeol'@'localhost';
GRANT ALL PRIVILEGES ON bapgyeol.* TO 'bapgyeol'@'127.0.0.1';
```

```bash
.venv/bin/python server/manage.py init-db
```

이미 만든 DB에는 새 컬럼만 더한다. 기록은 지워지지 않고, 여러 번 실행해도 된다.

```bash
.venv/bin/python server/manage.py migrate
```

테스트를 돌리려면 `bapgyeol_test` DB도 같은 방법으로 만든다.

## 급식기 등록

```bash
.venv/bin/python server/manage.py add-device BG-0001 --key-file BG-0001.key
```

- BG-0001은 급식기에 적어 두는 기기 코드다. 등록해야 보호자가 이 코드로 가입할 수 있다.
- 기기 키는 이 파일에 한 번만 저장된다. 잃어버리면 다시 등록한다. git에 올리지 않는다.
- 만든 키 파일은 급식기가 도는 Pi로 옮긴다(`BAPGYEOL` 저장소의 `device/bridge`, `device/sim`이 이 파일을 읽는다).
