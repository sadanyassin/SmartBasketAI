"""הצעות לספקים ולתכנון מס, מדורגות מהמתאימה ביותר לפחות.

ספקים: אין מחירים פומביים, ולכן הדירוג ההתחלתי הוא ציון התאמה לפי מה שפורסם (supplier_score).
כשמזינים הנחה מהצעת מחיר אמיתית, הדירוג עובר לחיסכון בסל, ו-compute מחשב אותו.
מס: הציונים הם הערכה של הצוות (data/tax_tips.json), לא חישוב מס אישי.
"""
from __future__ import annotations

import copy
import json
from decimal import Decimal
from pathlib import Path
from typing import Optional

from .calculations import D, compute
from .models import Basket

DATA = Path(__file__).resolve().parent.parent / "data"
SUPPLY_GROUPS = ("יבש", "חלב-מקורר", "ירקות-פירות")

CATEGORY_POINTS = 15                                  # לכל קטגוריה שפורסמה (עד 45)
AUDIENCE_POINTS = {"groceries": 25, "business": 15}
AREA_POINTS = {"national": 15, "regional": 8, "unknown": 0}
ONLINE_POINTS = 10
NO_MINIMUM_POINTS = 5                                 # סך הכול עד 100


def load_suppliers() -> dict:
    return json.loads((DATA / "suppliers.json").read_text(encoding="utf-8"))


def load_tax_tips() -> dict:
    return json.loads((DATA / "tax_tips.json").read_text(encoding="utf-8"))


def supplier_score(s: dict) -> int:
    """ציון התאמה 0-100. מידע שלא פורסם לא מקבל נקודות."""
    return (
        CATEGORY_POINTS * (len(s["categories"]) or int(s["general"]))
        + AUDIENCE_POINTS[s["audience"]]
        + AREA_POINTS[s["area"]]
        + ONLINE_POINTS * s["online"]
        + NO_MINIMUM_POINTS * s["no_minimum"]
    )


def is_covered(name: str, supplier: dict, groups: dict[str, str]) -> bool:
    """האם ההנחה חלה על המוצר. ספק עם מגוון כללי: כל הסל. מוצר שלא בקטלוג: לא נכלל, כי סוגו לא ידוע."""
    return not supplier["categories"] or groups.get(name) in supplier["categories"]


def quote_saving(basket: Basket, supplier: dict, discount_pct, groups: dict[str, str]) -> Decimal:
    """כמה ₪ נוספים לרווח התרומתי של הסל אם הספק נותן הנחה כזו על מחיר הקנייה הנוכחי."""
    pct = D(discount_pct)
    if not 0 <= pct <= 100:
        raise ValueError("ההנחה חייבת להיות בין 0% ל-100%")
    alt = copy.deepcopy(basket)
    for item in alt.items:
        if is_covered(item.name, supplier, groups):
            item.buy_price = item.buy_price * (1 - pct / 100)
    return compute(alt).profit - compute(basket).profit


def _ranked(rows: list[dict], key) -> list[dict]:
    """ממיינת מהגבוה לנמוך. ערכים שווים מקבלים מקום משותף."""
    rows = sorted(rows, key=key, reverse=True)
    for i, row in enumerate(rows):
        same = i > 0 and key(row) == key(rows[i - 1])
        row["rank"] = rows[i - 1]["rank"] if same else i + 1
    ranks = [r["rank"] for r in rows]
    for row in rows:
        row["shared"] = ranks.count(row["rank"]) > 1
    return rows


def rank_suppliers(
    basket: Optional[Basket], groups: dict[str, str], discounts: Optional[dict[str, float]] = None
) -> list[dict]:
    """לפי חיסכון בסל אם הוזנה הצעת מחיר, ואחר כך לפי ציון ההתאמה. basket=None: אין סל תקין."""
    discounts = discounts or {}
    rows = []
    for s in load_suppliers()["suppliers"]:
        pct = discounts.get(s["id"], 0)
        saving = quote_saving(basket, s, pct, groups) if basket and pct else Decimal("0")
        rows.append({**s, "score": supplier_score(s), "saving": saving})
    return _ranked(rows, lambda r: (r["saving"], r["score"]))


def rank_tax_tips() -> list[dict]:
    rows = [{**t, "score": t["fit"] + t["benefit"] + t["ease"]} for t in load_tax_tips()["tips"]]
    return _ranked(rows, lambda r: r["score"])
