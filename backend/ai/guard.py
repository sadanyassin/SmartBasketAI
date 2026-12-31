"""בדיקה שהתשובה של המודל נשענת רק על מה שחושב: כל מספר בה צריך להופיע בנתונים שנשלחו."""
from __future__ import annotations

import json
import re

MAX_LENGTH = 700  # 2-3 משפטים. תשובה ארוכה בהרבה לא עונה על ההנחיה
_THOUSANDS = re.compile(r"(?<=\d),(?=\d{3}(?!\d))")
_FOREIGN = re.compile("[\\u0400-\\u04ff\\u0600-\\u06ff]")  # קירילית וערבית
_NUMBER = re.compile(r"\d+(?:\.\d+)?")


def _numbers(text: str) -> set[float]:
    return {round(float(n), 2) for n in _NUMBER.findall(_THOUSANDS.sub("", text))}


def problem(text: str, payload: dict) -> str | None:
    """None = התשובה תקינה. אחרת, הסיבה בעברית."""
    if len(text) > MAX_LENGTH:
        return "התשובה של המודל ארוכה מדי, ולכן לא מוצגת."
    if _FOREIGN.search(text):  # קרה בניסוי: אות ערבית באמצע מילה בעברית
        return "התשובה של המודל כללה טקסט משובש, ולכן לא מוצגת."
    if _numbers(text) - _numbers(json.dumps(payload, ensure_ascii=False)):
        return "התשובה של המודל כללה מספרים שלא חושבו, ולכן לא מוצגת."
    return None
