"""דרכים לצמצם את העלות של סל מסוים, מדורגות לפי החיסכון. בלי AI ובלי נתונים מבחוץ.

אין כאן נוסחאות חדשות: כל הצעה היא שינוי קלט אחד ("מה אם"), ו-compute מחשב כמה הוא חוסך.
שיעורי השינוי הם הנחות לבדיקה, לא הבטחה ולא הנחה שספק כלשהו הציע.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass
from decimal import Decimal

from .calculations import basket_cost, compute, effective_unit_cost, revenue, round2
from .models import CASH, CREDIT, Basket

SPOILAGE_CUT = Decimal("0.5")      # בדיקה: חצי מהפחת הנוכחי
BUY_CUT = Decimal("0.05")          # בדיקה: מחיר קנייה נמוך ב-5%
MAX_TIPS = 5

KIND_SPOILAGE = "spoilage"
KIND_BUY = "buy_price"
KIND_BELOW_COST = "below_cost"
KIND_FEE = "fee"


@dataclass
class SavingTip:
    kind: str
    product: str       # ריק = נוגע לכל הסל
    action: str        # מה לבדוק, כולל המספרים
    saving: Decimal    # כמה ₪ נוספים לרווח התרומתי של הסל


def _num(x: Decimal) -> str:
    return f"{round2(x):f}".rstrip("0").rstrip(".")


def saving_tips(basket: Basket) -> list[SavingTip]:
    """עד MAX_TIPS הצעות, מהחיסכון הגדול לקטן. סל לא תקין: ValueError, כמו ב-compute."""
    base = compute(basket)
    tips = []

    def add(kind: str, product: str, action: str, change) -> None:
        alt = copy.deepcopy(basket)
        change(alt)
        saving = compute(alt).profit - base.profit
        if round2(saving) > 0:
            tips.append(SavingTip(kind, product, action, saving))

    for i, it in enumerate(basket.items):
        name = it.name or f"שורה {i + 1}"
        if it.spoilage > 0:
            lower = it.spoilage * SPOILAGE_CUT
            add(KIND_SPOILAGE, name,
                f"להוריד את הפחת מ-{_num(it.spoilage * 100)}% ל-{_num(lower * 100)}%",
                lambda b, i=i, d=lower: setattr(b.items[i], "spoilage", d))
        if basket_cost([it]) > revenue([it]):
            target = it.sell_price * (1 - it.spoilage)
            add(KIND_BELOW_COST, name,
                f"המוצר נמכר מתחת לעלות שלו ({_num(effective_unit_cost(it.buy_price, it.spoilage))} ₪ כולל פחת). "
                f"כדי לא להפסיד עליו, לפני עמלה, מחיר הקנייה צריך לרדת מ-{_num(it.buy_price)} ₪ ל-{_num(target)} ₪",
                lambda b, i=i, c=target: setattr(b.items[i], "buy_price", c))
        else:
            target = it.buy_price * (1 - BUY_CUT)
            add(KIND_BUY, name,
                f"לבקש הצעת מחיר נמוכה ב-{_num(BUY_CUT * 100)}% "
                f"(מחיר קנייה של {_num(target)} ₪ במקום {_num(it.buy_price)} ₪)",
                lambda b, i=i, c=target: setattr(b.items[i], "buy_price", c))
    if basket.terms.method == CREDIT:
        add(KIND_FEE, "", f"תשלום במזומן במקום באשראי, כשזה מתאים ללקוח (העמלה בסל היא {_num(base.fee)} ₪)",
            lambda b: setattr(b.terms, "method", CASH))
    return sorted(tips, key=lambda t: t.saving, reverse=True)[:MAX_TIPS]
