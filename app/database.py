import sqlite3
from pathlib import Path
from typing import Any

DB_PATH = Path("data/app.db")


def get_connection() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS targets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                type TEXT NOT NULL CHECK(type IN ('user', 'subreddit')),
                name TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(type, name)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                level TEXT NOT NULL,
                message TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.commit()

    ensure_default_setting("download_dir", str(Path("downloads").resolve()))
    ensure_default_setting("allow_nsfw", "true")
    ensure_default_setting("save_metadata", "false")
    ensure_default_setting("browser_scroll_rounds", "30")
    ensure_default_setting("browser_scroll_pause_ms", "1200")
    ensure_default_setting("target_limit_per_run", "5")
    ensure_default_setting("delay_between_targets_ms", "2500")
    ensure_default_setting("reddit_sort", "best")
    ensure_default_setting("reddit_time", "all")


def ensure_default_setting(key: str, value: str) -> None:
    with get_connection() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)",
            (key, value),
        )
        conn.commit()


def get_setting(key: str, default: str = "") -> str:
    with get_connection() as conn:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else default


def set_setting(key: str, value: str) -> None:
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO settings (key, value)
            VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
            """,
            (key, value),
        )
        conn.commit()


def normalize_target_name(raw_name: str) -> str:
    cleaned = raw_name.strip()

    if not cleaned or cleaned.startswith("#"):
        return ""

    cleaned = (
        cleaned.replace("https://www.reddit.com/", "")
        .replace("https://reddit.com/", "")
        .replace("http://www.reddit.com/", "")
        .replace("http://reddit.com/", "")
        .replace("www.reddit.com/", "")
        .replace("reddit.com/", "")
        .replace("user/", "")
        .replace("u/", "")
        .replace("r/", "")
        .replace("/u/", "")
        .replace("/r/", "")
        .strip()
        .strip("/")
    )

    if "/" in cleaned:
        cleaned = cleaned.split("/")[0]

    return cleaned.strip()


def list_targets(target_type: str) -> list[dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT id, type, name, created_at FROM targets WHERE type = ? ORDER BY name ASC",
            (target_type,),
        ).fetchall()
        return [dict(row) for row in rows]


def add_target(target_type: str, name: str) -> bool:
    cleaned = normalize_target_name(name)

    if not cleaned:
        return False

    with get_connection() as conn:
        cursor = conn.execute(
            "INSERT OR IGNORE INTO targets (type, name) VALUES (?, ?)",
            (target_type, cleaned),
        )
        conn.commit()
        return cursor.rowcount > 0


def bulk_add_targets(target_type: str, names: list[str]) -> tuple[int, int]:
    added = 0
    skipped = 0

    for name in names:
        if add_target(target_type, name):
            added += 1
        else:
            skipped += 1

    return added, skipped


def delete_target(target_id: int) -> None:
    with get_connection() as conn:
        conn.execute("DELETE FROM targets WHERE id = ?", (target_id,))
        conn.commit()


def add_log(level: str, message: str) -> None:
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO logs (level, message) VALUES (?, ?)",
            (level.upper(), message),
        )
        conn.commit()


def list_logs(limit: int = 250) -> list[dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT id, level, message, created_at FROM logs ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(row) for row in rows]


def clear_logs() -> None:
    with get_connection() as conn:
        conn.execute("DELETE FROM logs")
        conn.commit()


def clear_targets(target_type: str) -> None:
    with get_connection() as conn:
        conn.execute("DELETE FROM targets WHERE type = ?", (target_type,))
        conn.commit()


def export_targets(target_type: str) -> str:
    items = list_targets(target_type)
    return "\n".join(item["name"] for item in items)
