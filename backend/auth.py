"""הרשמה, התחברות ובדיקת זהות מול Neon Auth (‏Managed Better Auth), דרך ה-REST API.

- הסיסמה עוברת דרך השרת אל Neon Auth בלבד. היא לא נשמרת אצלנו ולא נכתבת ביומן.
- ה"אסימון" שה-Frontend מקבל הוא עוגיית החיבור של Neon. בכל בקשה מוגנת שואלים את Neon של מי היא.
- כל קריאה נעשית בלקוח HTTP חדש, כדי שעוגייה של משתמש אחד לעולם לא תעבור לבקשה של אחר.
- כותרת Origin נשלחת כי Neon דורש אותה, אבל היא לא מנגנון הגנה: כל תוכנה יכולה לכתוב בה מה שתרצה.
  ההגנה היא בדיקת החיבור מול Neon, סינון הסלים לפי הבעלים והגבלת ניסיונות.
"""
from __future__ import annotations

import re
import threading
import time
from collections import deque

import httpx

SESSION_COOKIE = "__Secure-neon-auth.session_token"
TIMEOUT_SECONDS = 15.0
MIN_PASSWORD = 8
MAX_PASSWORD = 128
MAX_NAME = 80
MAX_EMAIL = 254
_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
_TOKEN = re.compile(r"[A-Za-z0-9._~%+/=-]{16,1024}")  # בלי ; ורווחים, כדי שלא יוזרקו עוגיות נוספות

UNAVAILABLE = "שירות ההתחברות לא זמין כרגע. נסו שוב."
BAD_CREDENTIALS = "המייל או הסיסמה שגויים."
TOO_MANY = "יותר מדי ניסיונות. נסו שוב בעוד כמה דקות."


class AuthError(Exception):
    """ההודעה בעברית ומוצגת למשתמש, בלי פרטים טכניים."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


class Limiter:
    """עד limit אירועים לכל מפתח בחלון זמן. בזיכרון השרת, ומתאפס בהפעלה מחדש."""

    def __init__(self, limit: int, window_seconds: float):
        self.limit, self.window = limit, window_seconds
        self._events: dict[str, deque] = {}
        self._lock = threading.Lock()

    def take(self, key: str) -> bool:
        """רושם ניסיון. מחזיר False אם המכסה כבר מלאה."""
        now = time.monotonic()
        with self._lock:
            for old in [k for k, q in self._events.items() if not q or now - q[-1] > self.window]:
                del self._events[old]
            events = self._events.setdefault(key, deque())
            while events and now - events[0] > self.window:
                events.popleft()
            if len(events) >= self.limit:
                return False
            events.append(now)
            return True

    def reset(self, key: str) -> None:
        with self._lock:
            self._events.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._events.clear()


sign_in_attempts = Limiter(5, 15 * 60)      # לכל מייל, מתאפס בהתחברות מוצלחת
sign_up_attempts = Limiter(30, 15 * 60)     # לכל השרת יחד


def _http() -> httpx.Client:
    return httpx.Client(timeout=TIMEOUT_SECONDS)


def _send(method: str, base_url: str, path: str, origin: str, token: str | None = None,
          json: dict | None = None) -> tuple[httpx.Response, object]:
    headers = {"Origin": origin}
    if token:
        headers["Cookie"] = f"{SESSION_COOKIE}={token}"
    try:
        with _http() as client:
            response = client.request(method, f"{base_url.rstrip('/')}/{path}", headers=headers, json=json)
        body = response.json() if response.content else None
    except (httpx.HTTPError, ValueError):
        raise AuthError(503, UNAVAILABLE) from None
    if response.status_code >= 500:
        raise AuthError(503, UNAVAILABLE)
    return response, body


def _user(body) -> dict | None:
    user = body.get("user") if isinstance(body, dict) else None
    if not isinstance(user, dict) or not isinstance(user.get("id"), str) or not user["id"]:
        return None
    return {"id": user["id"], "email": str(user.get("email", "")), "name": str(user.get("name", ""))}


def _failure(response: httpx.Response, body) -> AuthError:
    code = str(body.get("code", "")) if isinstance(body, dict) else ""
    if response.status_code == 429:
        return AuthError(429, TOO_MANY)
    if "ORIGIN" in code:  # תקלת הגדרה שלנו, לא של המשתמש
        return AuthError(503, UNAVAILABLE)
    if code == "INVALID_EMAIL_OR_PASSWORD":
        return AuthError(401, BAD_CREDENTIALS)
    if code.startswith("USER_ALREADY_EXISTS"):
        return AuthError(400, "לא ניתן ליצור חשבון עם המייל הזה. אם כבר נרשמתם, התחברו.")
    if code == "PASSWORD_TOO_SHORT":
        return AuthError(400, f"הסיסמה קצרה מדי (לפחות {MIN_PASSWORD} תווים).")
    return AuthError(400, "הפרטים לא התקבלו. בדקו אותם ונסו שוב.")


def _session(response: httpx.Response, body) -> tuple[str, dict]:
    if response.status_code != 200:
        raise _failure(response, body)
    token, user = response.cookies.get(SESSION_COOKIE), _user(body)
    if not token or not user:
        raise AuthError(503, UNAVAILABLE)
    return token, user


def sign_up(base_url: str, origin: str, name: str, email: str, password: str) -> tuple[str, dict]:
    name, email = name.strip(), email.strip().lower()
    if not name or len(name) > MAX_NAME:
        raise AuthError(400, f"יש להזין שם (עד {MAX_NAME} תווים).")
    if len(email) > MAX_EMAIL or not _EMAIL.fullmatch(email):
        raise AuthError(400, "כתובת המייל אינה תקינה.")
    if not MIN_PASSWORD <= len(password) <= MAX_PASSWORD:
        raise AuthError(400, f"הסיסמה צריכה להיות באורך {MIN_PASSWORD} עד {MAX_PASSWORD} תווים.")
    if not sign_up_attempts.take("all"):
        raise AuthError(429, TOO_MANY)
    return _session(*_send("POST", base_url, "sign-up/email", origin,
                           json={"name": name, "email": email, "password": password}))


def sign_in(base_url: str, origin: str, email: str, password: str) -> tuple[str, dict]:
    email = email.strip().lower()
    if not email or not password:
        raise AuthError(400, "יש להזין מייל וסיסמה.")
    if len(email) > MAX_EMAIL or len(password) > MAX_PASSWORD:
        raise AuthError(401, BAD_CREDENTIALS)
    if not sign_in_attempts.take(email):
        raise AuthError(429, TOO_MANY)
    result = _session(*_send("POST", base_url, "sign-in/email", origin,
                             json={"email": email, "password": password}))
    sign_in_attempts.reset(email)
    return result


def get_user(base_url: str, origin: str, token: str) -> dict | None:
    """של מי החיבור, לפי Neon. ‏None אם אינו תקף (שגוי, פג או לאחר יציאה)."""
    if not _TOKEN.fullmatch(token or ""):
        return None
    response, body = _send("GET", base_url, "get-session", origin, token=token)
    if response.status_code == 429:
        raise AuthError(429, TOO_MANY)
    return _user(body) if response.status_code == 200 else None


def sign_out(base_url: str, origin: str, token: str) -> None:
    if not _TOKEN.fullmatch(token or ""):
        return
    response, body = _send("POST", base_url, "sign-out", origin, token=token, json={})
    if response.status_code not in (200, 401):
        raise _failure(response, body)
