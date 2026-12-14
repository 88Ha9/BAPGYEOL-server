"""MySQL 연결. 요청마다 연결 하나를 열고, 요청이 끝나면 커밋(또는 롤백) 후 닫는다."""
import pymysql
from flask import current_app, g


def connect(cfg):
    return pymysql.connect(
        host=cfg["DB_HOST"],
        port=cfg["DB_PORT"],
        user=cfg["DB_USER"],
        password=cfg["DB_PASSWORD"],
        database=cfg["DB_NAME"],
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=False,
        # CURRENT_TIMESTAMP 기본값도 한국 시간이 되도록 세션 시간대를 맞춘다
        init_command=f"SET time_zone = '{cfg['DB_TIME_ZONE_OFFSET']}'",
    )


def get_db():
    if "db" not in g:
        g.db = connect(current_app.config)
    return g.db


def query(sql, args=None):
    with get_db().cursor() as cur:
        cur.execute(sql, args)
        return cur.fetchall()


def one(sql, args=None):
    with get_db().cursor() as cur:
        cur.execute(sql, args)
        return cur.fetchone()


def execute(sql, args=None):
    """INSERT/UPDATE 실행. (lastrowid, rowcount)를 돌려준다."""
    with get_db().cursor() as cur:
        cur.execute(sql, args)
        return cur.lastrowid, cur.rowcount


def commit():
    get_db().commit()


def close_db(exc=None):
    conn = g.pop("db", None)
    if conn is None:
        return
    try:
        if exc is None:
            conn.commit()
        else:
            conn.rollback()
    finally:
        conn.close()
