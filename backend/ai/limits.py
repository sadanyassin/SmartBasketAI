"""מגבלות בקשות להסבר ה-AI, כדי שעלות השירות לא תגדל בלי שליטה.
נשמרות בזיכרון השרת ומתאפסות בהפעלה מחדש. התקרה הסופית לכסף מוגדרת אצל הספק."""
from backend.auth import Limiter

per_user = Limiter(10, 60 * 60)        # לכל משתמש, בשעה
total = Limiter(100, 24 * 60 * 60)     # לכל השרת, ביממה

USER_LIMIT = "הגעתם למגבלת הסברי ה-AI לשעה. אפשר לנסות שוב מאוחר יותר."
TOTAL_LIMIT = "מגבלת הסברי ה-AI היומית של האפליקציה נוצלה."


def check(user_id: str) -> str | None:
    """רושם בקשה. None = מותר, אחרת הסיבה."""
    if not per_user.take(user_id):
        return USER_LIMIT
    return None if total.take("all") else TOTAL_LIMIT


def clear() -> None:
    per_user.clear()
    total.clear()
