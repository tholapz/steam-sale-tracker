import sqlite3
from dataclasses import dataclass
from pathlib import Path


@dataclass
class NotificationRecord:
    app_id: int
    last_notified_price: float | None
    historical_low: float | None


_CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS game_notifications (
    app_id               INTEGER PRIMARY KEY,
    last_notified_price  REAL,
    historical_low       REAL
);
"""


def init_db(db_path: str) -> sqlite3.Connection:
    """Create (or open) the SQLite database and ensure the schema exists."""
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.execute(_CREATE_TABLE)
    conn.commit()
    return conn


def get_notification_record(conn: sqlite3.Connection, app_id: int) -> NotificationRecord | None:
    """Return the stored record for an app, or None if not yet tracked."""
    row = conn.execute(
        "SELECT app_id, last_notified_price, historical_low FROM game_notifications WHERE app_id = ?",
        (app_id,),
    ).fetchone()
    if row is None:
        return None
    return NotificationRecord(app_id=row[0], last_notified_price=row[1], historical_low=row[2])


def upsert_notification_record(conn: sqlite3.Connection, record: NotificationRecord) -> None:
    """Insert or replace a notification record."""
    conn.execute(
        "INSERT OR REPLACE INTO game_notifications (app_id, last_notified_price, historical_low) VALUES (?, ?, ?)",
        (record.app_id, record.last_notified_price, record.historical_low),
    )
    conn.commit()
