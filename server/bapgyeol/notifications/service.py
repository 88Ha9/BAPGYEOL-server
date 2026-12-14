"""알림 만들기와 응답 모양."""
from ..common import db, timeutil
from ..common.korean import call_name


def create_notification(user_id, ntype, title, message, feeding_id):
    if user_id is None:  # 보호자와 연결되기 전 급식기
        return None
    nid, _ = db.execute(
        "INSERT INTO notifications (user_id, type, title, message, feeding_id, created_at) "
        "VALUES (%s, %s, %s, %s, %s, %s)",
        (user_id, ntype, title, message, feeding_id, timeutil.now()),
    )
    return nid


def meal_message(eat_ended_at, eaten_g, pet_name=None):
    """반려견 이름을 모르는 계정(이름을 받기 전에 가입)은 이름 없이 쓴다."""
    clock = timeutil.korean_clock(eat_ended_at)
    if pet_name:
        clock = f"{call_name(pet_name)}가 {clock}"
    if eaten_g == 0:
        return f"{clock}까지 먹지 않아 남은 사료를 회수했어요."
    return f"{clock}에 {eaten_g}g 잘 먹었어요."


def notification_out(row):
    if row["type"] == "MEAL_DONE":
        data = {
            "feeding_id": row["feeding_id"],
            "eat_ended_at": timeutil.to_iso(row["f_eat_ended_at"]),
            "eaten_g": row["f_eaten_g"],
        }
    else:
        data = {"feeding_id": row["feeding_id"]}
    return {
        "id": row["id"],
        "type": row["type"],
        "title": row["title"],
        "message": row["message"],
        "data": data,
        "created_at": timeutil.to_iso(row["created_at"]),
        "is_read": bool(row["is_read"]),
    }
