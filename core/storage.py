"""שמירת סלים במסד הנתונים Neon (Postgres), דרך HTTP בפורט 443.

כתובת החיבור (DATABASE_URL) לא נמצאת בקוד ולא ב-Git: היא מגיעה מ-secrets.toml או ממשתנה סביבה.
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
TABLE = "team_baskets"

SCHEMA = f"""
CREATE TABLE IF NOT EXISTS {TABLE} (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    data JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
)
"""


class StorageError(Exception):
    """שגיאה בשמירה או בטעינה. ההודעה בעברית ומוצגת למשתמש, בלי פרטי החיבור."""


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


def save_basket(url: Optional[str], name: Optional[str], data: dict) -> int:
    name = check_name(name)
    _run(url, SCHEMA)
    rows = _run(url, f"INSERT INTO {TABLE} (name, data) VALUES ($1, $2::jsonb) RETURNING id",
                [name, json.dumps(data, ensure_ascii=False)])
    return int(rows[0]["id"])


def list_baskets(url: Optional[str], limit: int = 50) -> list[tuple[int, str]]:
    """(מספר, שם ותאריך) מהחדש לישן."""
    _run(url, SCHEMA)
    rows = _run(url, f"SELECT id, name, to_char(created_at AT TIME ZONE 'Asia/Jerusalem', 'DD.MM.YYYY HH24:MI') AS at "
                     f"FROM {TABLE} ORDER BY created_at DESC, id DESC LIMIT $1", [int(limit)])
    return [(int(r["id"]), f"{r['name']} ({r['at']})") for r in rows]


def load_basket(url: Optional[str], basket_id: int) -> dict:
    rows = _run(url, f"SELECT data FROM {TABLE} WHERE id = $1", [int(basket_id)])
    if not rows:
        raise StorageError("הסל לא נמצא.")
    return rows[0]["data"]
