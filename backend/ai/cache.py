"""זיכרון תשובות: אותו סל ואותו תרחיש מקבלים את ההסבר הקודם, בלי קריאה נוספת ל-Google.

נשמרות רק תשובות שעברו את הבדיקה (guard). המפתח הוא טביעת אצבע של מה שנשלח למודל, שכולל רק
ערכים מחושבים של נתוני הדגמה, בלי שום פרט על המשתמש. פונים לזיכרון רק אחרי בדיקת ההתחברות
ובדיקת נתוני ההדגמה. בזיכרון השרת בלבד: לא נכתב לדיסק או למסד, ומתאפס בהפעלה מחדש.
"""
from __future__ import annotations

import hashlib
import json
import threading
from collections import OrderedDict

MAX_ENTRIES = 100

_lock = threading.Lock()
_answers: OrderedDict[str, str] = OrderedDict()


def _key(payload: dict, model: str) -> str:
    text = json.dumps([model, payload], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def get(payload: dict, model: str) -> str | None:
    key = _key(payload, model)
    with _lock:
        if key in _answers:
            _answers.move_to_end(key)
        return _answers.get(key)


def put(payload: dict, model: str, text: str) -> None:
    with _lock:
        _answers[_key(payload, model)] = text
        while len(_answers) > MAX_ENTRIES:
            _answers.popitem(last=False)


def clear() -> None:
    with _lock:
        _answers.clear()
