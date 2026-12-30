"""אומדן שיעור פחת מנתוני עבר שהמשתמש הזין: כמה נרכש וכמה נזרק.

שיעור הפחת d הוא היחס נזרק / נרכש. זה בדיוק ה-d שבנוסחה הקיימת של עלות יחידה יעילה C / (1 - d):
אם קונים P יחידות וזורקים W, נמכרות P - W, ועלות כל יחידה שנמכרה היא C * P / (P - W) = C / (1 - W / P).
לכן הערך שמתקבל כאן מחליף את שדה הפחת של המוצר, ואינו מתווסף אליו (אין ספירה כפולה).

אין כאן נוסחאות רווחיות חדשות, אין נתוני הדגמה ואין AI: רק חיבור וחילוק של מה שהמשתמש הזין.
פחת של 100% (הכול נזרק) הוא נתון היסטורי תקין, אבל הנוסחה הקיימת אינה מוגדרת בו, ולכן אי אפשר להחיל אותו."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Optional

from core.models import ALL_UNITS, GRAMS_IN_KG, UNIT_GRAM, UNIT_KG, UNIT_PIECE, WEIGHT_UNITS

ZERO = Decimal("0")
ONE = Decimal("1")
RATE_STEP = Decimal("0.0001")  # 0.01% - אותו ערך שמוצג ושמוחל, כדי שלא יהיה פער בין השניים
MAX_RECORDS = 200

BLOCKED_100 = ("אי אפשר להחיל פחת של 100% על הסל: הנוסחה הקיימת (עלות קנייה ÷ (1 − פחת)) אינה מוגדרת כשהפחת 100%, "
               "כי לא נשארת סחורה שנמכרה. התוצאה ההיסטורית נשארת תקינה.")


@dataclass
class SpoilageRecord:
    """תקופה אחת. שתי הכמויות באותה יחידת מידה."""
    purchased: Optional[Decimal]
    discarded: Optional[Decimal]
    unit: str = UNIT_PIECE


@dataclass
class SpoilageEstimate:
    rate: Decimal                  # שבר מעוגל ל-0.01%: הערך שמוחל על הסל
    purchased: Decimal             # סה"כ שנרכש, ביחידת המידה unit
    discarded: Decimal
    unit: str                      # יחידה או ק"ג (גרם מומר לק"ג)
    count: int
    applicable: bool               # False כשהשיעור 100%
    blocked_reason: Optional[str]


def _label(index: int) -> str:
    return f"רישום {index}"


def validate_records(records: list[SpoilageRecord]) -> list[str]:
    """הודעות שגיאה בעברית (רשימה ריקה = תקין). נתון חסר או שגוי לעולם לא נכנס לאומדן."""
    errors: list[str] = []
    if not records:
        return ["הוסיפו לפחות רישום אחד של כמות שנרכשה וכמות שנזרקה."]
    if len(records) > MAX_RECORDS:
        return [f"אפשר להזין עד {MAX_RECORDS} רישומים."]
    for i, r in enumerate(records, 1):
        name = _label(i)
        if any(v is not None and not v.is_finite() for v in (r.purchased, r.discarded)):
            errors.append(f"{name}: הכמויות חייבות להיות מספרים.")
            continue
        if r.unit not in ALL_UNITS:
            errors.append(f"{name}: יחידת המידה חייבת להיות יחידה, ק\"ג או גרם.")
        if r.purchased is None:
            errors.append(f"{name}: חסרה הכמות שנרכשה.")
        elif r.purchased <= ZERO:
            errors.append(f"{name}: הכמות שנרכשה חייבת להיות גדולה מאפס.")
        if r.discarded is None:
            errors.append(f"{name}: חסרה הכמות שנזרקה (0 אם לא נזרק דבר).")
        elif r.discarded < ZERO:
            errors.append(f"{name}: הכמות שנזרקה לא יכולה להיות שלילית.")
        if r.purchased is not None and r.discarded is not None and r.discarded > r.purchased:
            errors.append(f"{name}: הכמות שנזרקה גדולה מהכמות שנרכשה.")
        if r.unit == UNIT_PIECE:
            for what, value in (("שנרכשה", r.purchased), ("שנזרקה", r.discarded)):
                if value is not None and value != value.to_integral_value():
                    errors.append(f"{name}: ביחידות הכמות {what} חייבת להיות מספר שלם. למוצר שנמדד במשקל בחרו ק\"ג או גרם.")
    families = {r.unit in WEIGHT_UNITS for r in records if r.unit in ALL_UNITS}
    if len(families) > 1:
        errors.append("אי אפשר לשלב באותו אומדן רישומים ביחידות וברישומים במשקל (ק\"ג או גרם): "
                      "אין דרך לדעת את המשקל של יחידה. הזינו הכול ביחידות או הכול במשקל.")
    return errors


def _in_common_unit(value: Decimal, unit: str) -> Decimal:
    return value / GRAMS_IN_KG if unit == UNIT_GRAM else value


def estimate_spoilage(records: list[SpoilageRecord]) -> SpoilageEstimate:
    """שיעור הפחת = סך הנזרק חלקי סך הנרכש בכל התקופות (ממוצע משוקלל, לא ממוצע של אחוזים).
    גרם מומר לק"ג. זורק ValueError עם ההודעות בעברית כשהקלט אינו תקין."""
    errors = validate_records(records)
    if errors:
        raise ValueError("\n".join(errors))
    purchased = sum((_in_common_unit(r.purchased, r.unit) for r in records), ZERO)
    discarded = sum((_in_common_unit(r.discarded, r.unit) for r in records), ZERO)
    rate = (discarded / purchased).quantize(RATE_STEP, rounding=ROUND_HALF_UP)
    unit = UNIT_KG if any(r.unit in WEIGHT_UNITS for r in records) else UNIT_PIECE
    applicable = rate < ONE
    return SpoilageEstimate(rate, purchased, discarded, unit, len(records), applicable,
                            None if applicable else BLOCKED_100)
