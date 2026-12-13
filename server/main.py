"""
Exetragram local economy API.
Telegram handles chats; this server stores premium/stars only for Exetragram.
"""
import os
import sqlite3
import time
from typing import Optional

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel

DB_PATH = os.environ.get("EXETRAGRAM_DB", "exetragram.db")
ADMIN_SECRET = os.environ.get("EXETRAGRAM_ADMIN_SECRET", "change-me-admin")
API_SECRET = os.environ.get("EXETRAGRAM_API_SECRET", "change-me-api")

app = FastAPI(title="Exetragram Local API", version="1.0.0")


def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = db()
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            telegram_user_id INTEGER PRIMARY KEY,
            username TEXT,
            first_name TEXT,
            is_premium INTEGER NOT NULL DEFAULT 0,
            premium_until INTEGER NOT NULL DEFAULT 0,
            stars INTEGER NOT NULL DEFAULT 0,
            created_at INTEGER NOT NULL,
            updated_at INTEGER NOT NULL
        )
        """
    )
    conn.commit()
    conn.close()


init_db()


class SyncBody(BaseModel):
    telegram_user_id: int
    username: Optional[str] = None
    first_name: Optional[str] = None


class GrantPremiumBody(BaseModel):
    telegram_user_id: int
    days: int = 30  # 0 = forever
    premium: bool = True


class GrantStarsBody(BaseModel):
    telegram_user_id: int
    stars: int
    set_absolute: bool = False


def check_api(secret: Optional[str]):
    if secret != API_SECRET:
        raise HTTPException(status_code=401, detail="bad api secret")


def check_admin(secret: Optional[str]):
    if secret != ADMIN_SECRET:
        raise HTTPException(status_code=401, detail="bad admin secret")


def row_to_user(row) -> dict:
    now = int(time.time())
    premium_until = int(row["premium_until"] or 0)
    is_premium = bool(row["is_premium"]) and (premium_until == 0 or premium_until > now)
    return {
        "telegram_user_id": row["telegram_user_id"],
        "username": row["username"],
        "first_name": row["first_name"],
        "is_premium": is_premium,
        "premium_until": premium_until,
        "stars": int(row["stars"] or 0),
    }


@app.get("/health")
def health():
    return {"ok": True, "service": "exetragram-local"}


@app.post("/api/sync")
def sync_user(body: SyncBody, x_api_secret: Optional[str] = Header(None)):
    check_api(x_api_secret)
    now = int(time.time())
    conn = db()
    cur = conn.execute(
        "SELECT * FROM users WHERE telegram_user_id = ?", (body.telegram_user_id,)
    )
    row = cur.fetchone()
    if row is None:
        conn.execute(
            """
            INSERT INTO users (telegram_user_id, username, first_name, is_premium, premium_until, stars, created_at, updated_at)
            VALUES (?, ?, ?, 0, 0, 0, ?, ?)
            """,
            (body.telegram_user_id, body.username, body.first_name, now, now),
        )
    else:
        conn.execute(
            """
            UPDATE users SET username = COALESCE(?, username), first_name = COALESCE(?, first_name), updated_at = ?
            WHERE telegram_user_id = ?
            """,
            (body.username, body.first_name, now, body.telegram_user_id),
        )
    conn.commit()
    row = conn.execute(
        "SELECT * FROM users WHERE telegram_user_id = ?", (body.telegram_user_id,)
    ).fetchone()
    conn.close()
    return row_to_user(row)


@app.get("/api/user/{telegram_user_id}")
def get_user(telegram_user_id: int, x_api_secret: Optional[str] = Header(None)):
    check_api(x_api_secret)
    conn = db()
    row = conn.execute(
        "SELECT * FROM users WHERE telegram_user_id = ?", (telegram_user_id,)
    ).fetchone()
    conn.close()
    if row is None:
        return {
            "telegram_user_id": telegram_user_id,
            "username": None,
            "first_name": None,
            "is_premium": False,
            "premium_until": 0,
            "stars": 0,
        }
    return row_to_user(row)


@app.post("/admin/premium")
def grant_premium(body: GrantPremiumBody, x_admin_secret: Optional[str] = Header(None)):
    check_admin(x_admin_secret)
    now = int(time.time())
    until = 0 if body.days <= 0 else now + body.days * 86400
    conn = db()
    row = conn.execute(
        "SELECT telegram_user_id FROM users WHERE telegram_user_id = ?",
        (body.telegram_user_id,),
    ).fetchone()
    if row is None:
        conn.execute(
            """
            INSERT INTO users (telegram_user_id, username, first_name, is_premium, premium_until, stars, created_at, updated_at)
            VALUES (?, NULL, NULL, ?, ?, 0, ?, ?)
            """,
            (body.telegram_user_id, 1 if body.premium else 0, until if body.premium else 0, now, now),
        )
    else:
        conn.execute(
            """
            UPDATE users SET is_premium = ?, premium_until = ?, updated_at = ?
            WHERE telegram_user_id = ?
            """,
            (1 if body.premium else 0, until if body.premium else 0, now, body.telegram_user_id),
        )
    conn.commit()
    row = conn.execute(
        "SELECT * FROM users WHERE telegram_user_id = ?", (body.telegram_user_id,)
    ).fetchone()
    conn.close()
    return row_to_user(row)


@app.post("/admin/stars")
def grant_stars(body: GrantStarsBody, x_admin_secret: Optional[str] = Header(None)):
    check_admin(x_admin_secret)
    now = int(time.time())
    conn = db()
    row = conn.execute(
        "SELECT * FROM users WHERE telegram_user_id = ?", (body.telegram_user_id,)
    ).fetchone()
    if row is None:
        stars = body.stars if body.set_absolute else max(0, body.stars)
        conn.execute(
            """
            INSERT INTO users (telegram_user_id, username, first_name, is_premium, premium_until, stars, created_at, updated_at)
            VALUES (?, NULL, NULL, 0, 0, ?, ?, ?)
            """,
            (body.telegram_user_id, stars, now, now),
        )
    else:
        if body.set_absolute:
            stars = max(0, body.stars)
        else:
            stars = max(0, int(row["stars"]) + body.stars)
        conn.execute(
            "UPDATE users SET stars = ?, updated_at = ? WHERE telegram_user_id = ?",
            (stars, now, body.telegram_user_id),
        )
    conn.commit()
    row = conn.execute(
        "SELECT * FROM users WHERE telegram_user_id = ?", (body.telegram_user_id,)
    ).fetchone()
    conn.close()
    return row_to_user(row)
