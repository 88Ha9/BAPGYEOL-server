"""시각 처리. DB에는 한국 시간(naive DATETIME)으로 넣고, API에서는 +09:00 ISO로 준다."""
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

_tz = ZoneInfo("Asia/Seoul")


def configure(tz_name: str) -> None:
    global _tz
    _tz = ZoneInfo(tz_name)


def tz() -> ZoneInfo:
    return _tz


def now() -> datetime:
    """지금 한국 시각 (naive, 초 단위). 테스트에서 바꿔 끼울 수 있게 함수로 둔다."""
    return datetime.now(_tz).replace(tzinfo=None, microsecond=0)


def today() -> date:
    return now().date()


def parse_iso(value: str) -> datetime:
    """ISO 문자열 → 한국 시간 naive datetime. 시간대가 없으면 한국 시간으로 본다."""
    if not isinstance(value, str):
        raise ValueError("not a string")
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is not None:
        dt = dt.astimezone(_tz).replace(tzinfo=None)
    return dt.replace(microsecond=0)


def parse_date(value: str) -> date:
    if not isinstance(value, str) or len(value) != 10:
        raise ValueError("bad date")
    return date.fromisoformat(value)


def to_iso(dt):
    if dt is None:
        return None
    return dt.replace(tzinfo=_tz).isoformat()


def day_range(d: date):
    """하루 기준: 한국 시간 0시부터 다음날 0시 전까지."""
    start = datetime.combine(d, time.min)
    return start, start + timedelta(days=1)


def korean_clock(dt: datetime) -> str:
    """'오전 8:12' 형식."""
    ampm = "오전" if dt.hour < 12 else "오후"
    hour = dt.hour % 12 or 12
    return f"{ampm} {hour}:{dt.minute:02d}"
