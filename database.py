# ═══════════════════════════════════════════════════════════════
#  database.py  —  SQLite Database with Button Styles (API 9.4)
# ═══════════════════════════════════════════════════════════════

import sqlite3
import logging
from datetime import datetime
import config

logger = logging.getLogger(__name__)
DB_PATH = "bot_data.db"

# Mapping for old color names to new style names (API 9.4)
LEGACY_COLOR_TO_STYLE = {
    "blue": "primary",
    "green": "success",
    "red": "danger",
    "orange": "primary",
    "purple": "primary",
    # Also handle possible None or empty
    None: "primary",
    "": "primary"
}

def _migrate_buttons_style(conn):
    """Convert old 'color' column to 'style' column and migrate values."""
    cursor = conn.cursor()
    # Check if 'buttons' table has 'color' column (old schema)
    cursor.execute("PRAGMA table_info(buttons)")
    columns = [col[1] for col in cursor.fetchall()]
    if 'color' in columns and 'style' not in columns:
        # Add new 'style' column
        cursor.execute("ALTER TABLE buttons ADD COLUMN style TEXT DEFAULT 'primary'")
        # Copy data from 'color' to 'style' with conversion
        cursor.execute("SELECT id, color FROM buttons")
        rows = cursor.fetchall()
        for btn_id, old_color in rows:
            new_style = LEGACY_COLOR_TO_STYLE.get(old_color, "primary")
            cursor.execute("UPDATE buttons SET style = ? WHERE id = ?", (new_style, btn_id))
        # Optionally drop 'color' column? Better to keep for rollback, but we can ignore it.
        logger.info("✅ Migrated buttons.color -> buttons.style")
    # Similarly for media_buttons
    cursor.execute("PRAGMA table_info(media_buttons)")
    columns = [col[1] for col in cursor.fetchall()]
    if 'color' in columns and 'style' not in columns:
        cursor.execute("ALTER TABLE media_buttons ADD COLUMN style TEXT DEFAULT 'primary'")
        cursor.execute("SELECT id, color FROM media_buttons")
        rows = cursor.fetchall()
        for btn_id, old_color in rows:
            new_style = LEGACY_COLOR_TO_STYLE.get(old_color, "primary")
            cursor.execute("UPDATE media_buttons SET style = ? WHERE id = ?", (new_style, btn_id))
        logger.info("✅ Migrated media_buttons.color -> media_buttons.style")
    conn.commit()

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    # Users table
    c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id    INTEGER PRIMARY KEY,
            username   TEXT,
            first_name TEXT,
            joined_at  TEXT
        )
    """)
    # Pending requests table
    c.execute("""
        CREATE TABLE IF NOT EXISTS pending_requests (
            user_id      INTEGER PRIMARY KEY,
            username     TEXT,
            first_name   TEXT,
            requested_at TEXT
        )
    """)
    # Settings table
    c.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            key   TEXT PRIMARY KEY,
            value TEXT
        )
    """)
    # Global buttons – now using 'style' instead of 'color'
    c.execute("""
        CREATE TABLE IF NOT EXISTS buttons (
            id       INTEGER PRIMARY KEY AUTOINCREMENT,
            label    TEXT NOT NULL,
            url      TEXT NOT NULL,
            style    TEXT NOT NULL DEFAULT 'primary',
            position INTEGER NOT NULL DEFAULT 0,
            row_num  INTEGER NOT NULL DEFAULT 0
        )
    """)
    # Media-specific buttons – using 'style'
    c.execute("""
        CREATE TABLE IF NOT EXISTS media_buttons (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            media_type TEXT NOT NULL,
            label      TEXT NOT NULL,
            url        TEXT NOT NULL,
            style      TEXT NOT NULL DEFAULT 'primary',
            row_num    INTEGER NOT NULL DEFAULT 0
        )
    """)

    # Apply migration from old 'color' column to new 'style' if needed
    _migrate_buttons_style(conn)

    # Insert default settings if missing
    defaults = {
        "auto_accept":    str(config.AUTO_ACCEPT_DEFAULT),
        "video_file_id":  "",
        "apk_file_id":    "",
        "voice_file_id":  "",
        "video_caption":  "",
        "apk_caption":    "",
        "voice_caption":  "",
        "custom_message": "",
        "bot_name":       "🔥 VIP Panel Bot",
    }
    for key, value in defaults.items():
        c.execute(
            "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)",
            (key, value)
        )

    conn.commit()
    conn.close()
    logger.info("✅ Database initialized with button styles (primary/success/danger).")


# ── Users ─────────────────────────────────────────────────────

def add_user(user_id, username, first_name):
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        "INSERT OR IGNORE INTO users (user_id, username, first_name, joined_at) VALUES (?, ?, ?, ?)",
        (user_id, username, first_name, datetime.now().isoformat())
    )
    conn.commit()
    conn.close()

def user_exists(user_id) -> bool:
    conn = sqlite3.connect(DB_PATH)
    row = conn.execute("SELECT 1 FROM users WHERE user_id = ?", (user_id,)).fetchone()
    conn.close()
    return row is not None

def get_all_users():
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute("SELECT user_id FROM users").fetchall()
    conn.close()
    return [r[0] for r in rows]

def get_user_count():
    conn = sqlite3.connect(DB_PATH)
    count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    conn.close()
    return count


# ── Pending Requests ──────────────────────────────────────────

def add_pending_request(user_id, username, first_name):
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        "INSERT OR REPLACE INTO pending_requests (user_id, username, first_name, requested_at) VALUES (?, ?, ?, ?)",
        (user_id, username, first_name, datetime.now().isoformat())
    )
    conn.commit()
    conn.close()

def remove_pending_request(user_id):
    conn = sqlite3.connect(DB_PATH)
    conn.execute("DELETE FROM pending_requests WHERE user_id = ?", (user_id,))
    conn.commit()
    conn.close()

def get_pending_requests():
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute(
        "SELECT user_id, username, first_name, requested_at FROM pending_requests ORDER BY requested_at"
    ).fetchall()
    conn.close()
    return rows

def get_pending_count():
    conn = sqlite3.connect(DB_PATH)
    count = conn.execute("SELECT COUNT(*) FROM pending_requests").fetchone()[0]
    conn.close()
    return count


# ── Settings ──────────────────────────────────────────────────

def get_setting(key):
    conn = sqlite3.connect(DB_PATH)
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    conn.close()
    return row[0] if row else None

def set_setting(key, value):
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
        (key, str(value))
    )
    conn.commit()
    conn.close()

def is_auto_accept():
    return get_setting("auto_accept") == "True"

def toggle_auto_accept():
    new = not is_auto_accept()
    set_setting("auto_accept", new)
    return new


# ── Global Welcome Buttons (with style) ───────────────────────

def get_all_buttons():
    conn = sqlite3.connect(DB_PATH)
    # Return: id, label, url, style, position, row_num
    rows = conn.execute(
        "SELECT id, label, url, style, position, row_num FROM buttons ORDER BY row_num ASC, position ASC"
    ).fetchall()
    conn.close()
    return rows

def add_button(label, url, style="primary", row_num=0):
    conn = sqlite3.connect(DB_PATH)
    max_pos = conn.execute(
        "SELECT COALESCE(MAX(position), -1) FROM buttons WHERE row_num = ?", (row_num,)
    ).fetchone()[0]
    conn.execute(
        "INSERT INTO buttons (label, url, style, position, row_num) VALUES (?, ?, ?, ?, ?)",
        (label, url, style, max_pos + 1, row_num)
    )
    conn.commit()
    conn.close()

def update_button(btn_id, label, url, style, row_num=None):
    conn = sqlite3.connect(DB_PATH)
    if row_num is not None:
        conn.execute(
            "UPDATE buttons SET label=?, url=?, style=?, row_num=? WHERE id=?",
            (label, url, style, row_num, btn_id)
        )
    else:
        conn.execute(
            "UPDATE buttons SET label=?, url=?, style=? WHERE id=?",
            (label, url, style, btn_id)
        )
    conn.commit()
    conn.close()

def delete_button(btn_id):
    conn = sqlite3.connect(DB_PATH)
    conn.execute("DELETE FROM buttons WHERE id = ?", (btn_id,))
    conn.commit()
    conn.close()

def get_button_by_id(btn_id):
    conn = sqlite3.connect(DB_PATH)
    row = conn.execute(
        "SELECT id, label, url, style, position, row_num FROM buttons WHERE id = ?", (btn_id,)
    ).fetchone()
    conn.close()
    return row


# ── Media-Specific Buttons (with style) ───────────────────────

def get_media_buttons(media_type: str):
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute(
        "SELECT id, label, url, style, row_num FROM media_buttons "
        "WHERE media_type=? ORDER BY row_num ASC, id ASC",
        (media_type,)
    ).fetchall()
    conn.close()
    return rows

def add_media_button(media_type: str, label: str, url: str, style: str = "primary", row_num: int = 0):
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        "INSERT INTO media_buttons (media_type, label, url, style, row_num) VALUES (?, ?, ?, ?, ?)",
        (media_type, label, url, style, row_num)
    )
    conn.commit()
    conn.close()

def get_media_button_by_id(btn_id: int):
    conn = sqlite3.connect(DB_PATH)
    row = conn.execute(
        "SELECT id, media_type, label, url, style, row_num FROM media_buttons WHERE id=?", (btn_id,)
    ).fetchone()
    conn.close()
    return row

def delete_media_button(btn_id: int):
    conn = sqlite3.connect(DB_PATH)
    conn.execute("DELETE FROM media_buttons WHERE id=?", (btn_id,))
    conn.commit()
    conn.close()

def delete_all_media_buttons(media_type: str):
    conn = sqlite3.connect(DB_PATH)
    conn.execute("DELETE FROM media_buttons WHERE media_type=?", (media_type,))
    conn.commit()
    conn.close()