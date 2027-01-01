"""מגבלות בקשות להסבר ה-AI, לפי המכסה החינמית של gemini-helium: ‏5 בדקה ו-20 ביום, לכל הפרויקט.

המכסה משותפת לכל מי שמשתמש באותו פרויקט (אתר הפיתוח ב-Railway והמחשב המקומי), והם לא יודעים זה על זה.
לכן כל שרת מקבל חלק קבוע. ברירת המחדל קטנה (למחשב מקומי), ובאתר מגדילים אותה:
SMARTBASKET_AI_PER_MINUTE=4, SMARTBASKET_AI_PER_DAY=14.

היום נספר כמו אצל Google: מאפס אותו חצות לפי שעון החוף המערבי בארה"ב (Pacific).
המונים נשמרים בזיכרון ומתאפסים בהפעלה מחדש. אז Google דוחה את מה שמעבר למכסה, ובלי חשבון חיוב אין תשלום.
"""
from __future__ import annotations

import os
import threading
import time
from collections import Counter, deque
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

PACIFIC, ISRAEL = ZoneInfo("America/Los_Angeles"), ZoneInfo("Asia/Jerusalem")
QUOTA_PER_MINUTE, QUOTA_PER_DAY = 5, 20      # המכסה של Google. אי אפשר להגדיר מעליה
DEFAULT_PER_MINUTE, DEFAULT_PER_DAY = 1, 4
PER_USER_PER_DAY = 5

MINUTE_LIMIT = "יש יותר מדי בקשות להסבר AI כרגע. אפשר לנסות שוב בעוד דקה."
USER_LIMIT = "ניצלתם את מכסת הסברי ה-AI האישית להיום. היא מתחדשת ב-{reset} לפי שעון ישראל."
TOTAL_LIMIT = "מכסת הסברי ה-AI היומית של האפליקציה נוצלה. היא מתחדשת ב-{reset} לפי שעון ישראל."

_lock = threading.Lock()
_recent: deque = deque()          # זמני הבקשות בדקה האחרונה
_by_user: Counter = Counter()     # בקשות ביום הנוכחי
_day = None


def _now() -> datetime:
    return datetime.now(PACIFIC)


def _clock() -> float:
    return time.monotonic()


def _setting(name: str, default: int, quota: int) -> int:
    try:
        value = int(os.environ.get(name, ""))
    except ValueError:
        return default
    return min(value, quota) if value >= 0 else default


def reset_time(now: datetime) -> str:
    """חצות Pacific הבאה, בשעון ישראל. בדרך כלל 10:00, ובשבועות של הבדלי שעון קיץ 09:00."""
    midnight = datetime.combine(now.date() + timedelta(days=1), datetime.min.time(), PACIFIC)
    return midnight.astimezone(ISRAEL).strftime("%H:%M")


def check(user_id: str) -> str | None:
    """רושם בקשה. None = מותר, אחרת הסיבה. בקשה שנחסמה לא נספרת."""
    global _day
    per_minute = _setting("SMARTBASKET_AI_PER_MINUTE", DEFAULT_PER_MINUTE, QUOTA_PER_MINUTE)
    per_day = _setting("SMARTBASKET_AI_PER_DAY", DEFAULT_PER_DAY, QUOTA_PER_DAY)
    with _lock:
        now, tick = _now(), _clock()
        if now.date() != _day:
            _day = now.date()
            _by_user.clear()
        while _recent and tick - _recent[0] >= 60:
            _recent.popleft()
        if sum(_by_user.values()) >= per_day:
            return TOTAL_LIMIT.format(reset=reset_time(now))
        if _by_user[user_id] >= PER_USER_PER_DAY:
            return USER_LIMIT.format(reset=reset_time(now))
        if len(_recent) >= per_minute:
            return MINUTE_LIMIT
        _recent.append(tick)
        _by_user[user_id] += 1
        return None


def clear() -> None:
    global _day
    with _lock:
        _recent.clear()
        _by_user.clear()
        _day = None
