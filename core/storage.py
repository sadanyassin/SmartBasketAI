"""שמירת סלים במסד נתונים Postgres: ב-Neon דרך HTTP (פורט 443), ובכל שרת אחר, כמו Railway, בחיבור רגיל.

כתובת החיבור (DATABASE_URL) לא נמצאת בקוד ולא ב-Git: היא מגיעה מ-secrets.toml או ממשתנה סביבה.
כל סל שייך למשתמש (owner_id), וכל שאילתה מסוננת לפיו. הסלים האישיים נמצאים בטבלה נפרדת, user_baskets:
גרסאות ישנות של האפליקציה, שמציגות את כל הטבלה team_baskets לכל אחד, לא מכירות אותה ולכן לא חושפות אותם.
team_baskets עצמה לא נקראת ולא משתנה.
המודול לא מחשב כלום. הוא שומר ומחזיר את הסל כפי שהוא, והחישוב נשאר ב-core/calculations.py.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Optional

MAX_NAME = 80
TIMEOUT_SECONDS = 10
TABLE = "user_baskets"  # לא team_baskets: אותה קוראות הגרסאות בלי התחברות

SCHEMA = f"""
CREATE TABLE IF NOT EXISTS {TABLE} (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    data JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    owner_id TEXT NOT NULL
)
"""


class StorageError(Exception):
    """שגיאה בשמירה או בטעינה. ההודעה בעברית ומוצגת למשתמש, בלי פרטי החיבור."""


class NotFoundError(StorageError):
    """אין סל כזה אצל המשתמש הזה. אותה תשובה לסל שלא קיים ולסל של מישהו אחר."""


NOT_FOUND = "הסל לא נמצא."


def _check_owner(owner: Optional[str]) -> str:
    if not owner:
        raise StorageError("צריך להתחבר כדי לגשת לסלים.")
    return owner


def check_name(name: Optional[str]) -> str:
    name = (name or "").strip()
    if not name:
        raise ValueError("יש להזין שם לסל לפני השמירה.")
    if len(name) > MAX_NAME:
        raise ValueError(f"שם הסל ארוך מדי (עד {MAX_NAME} תווים).")
    return name


def _run(url: Optional[str], sql: str, params: Optional[list] = None) -> list[dict]:
    host = urllib.parse.urlsplit(url or "").hostname
    if not host:
        raise StorageError("אין חיבור תקין למסד הנתונים.")
    if not host.endswith(".neon.tech"):
        return _run_postgres(url, sql, params or [])
    request = urllib.request.Request(
        f"https://{host}/sql",
        data=json.dumps({"query": sql, "params": params or []}).encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/json", "Neon-Connection-String": url},
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            return json.loads(response.read().decode("utf-8")).get("rows", [])
    except urllib.error.HTTPError as e:
        raise StorageError(f"מסד הנתונים דחה את הבקשה (קוד {e.code}).") from None
    except OSError:
        raise StorageError("אין תקשורת עם מסד הנתונים כרגע. נסו שוב.") from None


def _run_postgres(url: str, sql: str, params: list) -> list[dict]:
    """חיבור Postgres רגיל, למשל למסד של Railway."""
    import psycopg  # כאן ולא למעלה, כי Neon לא צריך את החבילה
    from psycopg.rows import dict_row

    try:
        with psycopg.connect(url, connect_timeout=TIMEOUT_SECONDS, row_factory=dict_row,
                             cursor_factory=psycopg.RawCursor) as connection:
            cursor = connection.execute(sql, params)
            return cursor.fetchall() if cursor.description else []
    except psycopg.OperationalError:
        raise StorageError("אין תקשורת עם מסד הנתונים כרגע. נסו שוב.") from None
    except psycopg.Error:
        raise StorageError("מסד הנתונים דחה את הבקשה.") from None


def save_basket(url: Optional[str], owner: str, name: Optional[str], data: dict) -> int:
    owner, name = _check_owner(owner), check_name(name)
    _run(url, SCHEMA)
    rows = _run(url, f"INSERT INTO {TABLE} (name, data, owner_id) VALUES ($1, $2::jsonb, $3) RETURNING id",
                [name, json.dumps(data, ensure_ascii=False), owner])
    return int(rows[0]["id"])


def list_baskets(url: Optional[str], owner: str, limit: int = 50) -> list[tuple[int, str]]:
    """(מספר, שם ותאריך) של הסלים של המשתמש, מהחדש לישן."""
    owner = _check_owner(owner)
    _run(url, SCHEMA)
    rows = _run(url, f"SELECT id, name, to_char(created_at AT TIME ZONE 'Asia/Jerusalem', 'DD.MM.YYYY HH24:MI') AS at "
                     f"FROM {TABLE} WHERE owner_id = $1 ORDER BY created_at DESC, id DESC LIMIT $2",
                [owner, int(limit)])
    return [(int(r["id"]), f"{r['name']} ({r['at']})") for r in rows]


def load_basket(url: Optional[str], owner: str, basket_id: int) -> dict:
    rows = _run(url, f"SELECT data FROM {TABLE} WHERE id = $1 AND owner_id = $2",
                [int(basket_id), _check_owner(owner)])
    if not rows:
        raise NotFoundError(NOT_FOUND)
    return rows[0]["data"]


def update_basket(url: Optional[str], owner: str, basket_id: int, name: Optional[str], data: dict) -> None:
    """מחליף את תוכן הסל. שם ריק משאיר את השם הקיים."""
    owner = _check_owner(owner)
    name = check_name(name) if (name or "").strip() else None
    rows = _run(url, f"UPDATE {TABLE} SET name = COALESCE($1, name), data = $2::jsonb "
                     f"WHERE id = $3 AND owner_id = $4 RETURNING id",
                [name, json.dumps(data, ensure_ascii=False), int(basket_id), owner])
    if not rows:
        raise NotFoundError(NOT_FOUND)


def delete_basket(url: Optional[str], owner: str, basket_id: int) -> None:
    rows = _run(url, f"DELETE FROM {TABLE} WHERE id = $1 AND owner_id = $2 RETURNING id",
                [int(basket_id), _check_owner(owner)])
    if not rows:
        raise NotFoundError(NOT_FOUND)
