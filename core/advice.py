"""הצעות לספקים ולתכנון מס, מדורגות לפי הסל שהלקוח בנה.

ספקים: אין מחירים פומביים, ולכן הדירוג ההתחלתי הוא ציון התאמה לפי מה שפורסם ולפי מוצרי הסל (supplier_score).
כשמזינים הצעת מחיר אמיתית, הדירוג עובר לחיסכון בסל אחרי הובלה, ו-compute מחשב אותו.
מס: הציונים הם הערכה של הצוות (data/tax_tips.json), והסל רק משנה את סדר העדיפויות. זה לא חישוב מס אישי.
"""
from __future__ import annotations

import copy
import json
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Optional

from .calculations import D, basket_cost, compute
from .models import Basket

DATA = Path(__file__).resolve().parent.parent / "data"
SUPPLY_GROUPS = ("יבש", "חלב-מקורר", "ירקות-פירות")

CATEGORY_POINTS = 15                                  # לכל קטגוריה שפורסמה (עד 45)
AUDIENCE_POINTS = {"groceries": 25, "business": 15}
AREA_POINTS = {"national": 15, "regional": 8, "unknown": 0}
ONLINE_POINTS = 10
NO_MINIMUM_POINTS = 5                                 # סך הכול עד 100
MAX_CATEGORY_POINTS = CATEGORY_POINTS * len(SUPPLY_GROUPS)

# תוספת או הפחתה לציון של רעיון מס לפי הסל. הערכה של הצוות, לא נתון רשמי
STOCK_POINTS, NO_STOCK_POINTS = 15, -30
STOCK_THRESHOLD = Decimal("0.05")                     # חלק הפחת בעלות הסל
LOSS_ADVANCES_POINTS = 20
MICRO_DEDUCTION = Decimal("0.30")                     # הניכוי האחיד במסלול עסק זעיר
MICRO_POINTS = 25


@dataclass
class Quote:
    """הצעת מחיר אמיתית שהמשתמש קיבל מספק. ההובלה היא להזמנה שלמה, ולכן צריך גם את סכום ההזמנה."""
    discount_pct: Decimal = Decimal("0")
    delivery_fee: Optional[Decimal] = None            # None = לא ידוע, 0 = הובלה חינם
    order_value: Optional[Decimal] = None             # סכום ההזמנה אחרי ההנחה, לפני הובלה

    @property
    def missing_order(self) -> bool:
        return bool(self.delivery_fee) and not self.order_value

    @property
    def delivery_rate(self) -> Decimal:
        """כמה ₪ הובלה נופלים על כל ₪ סחורה."""
        return self.delivery_fee / self.order_value if self.delivery_fee else Decimal("0")

    @property
    def break_even_order(self) -> Optional[Decimal]:
        """סכום ההזמנה שממנו ההנחה מכסה את ההובלה: (1-p)(1+F/O) = 1. None כשאין מה לכסות או אין הנחה."""
        p = self.discount_pct / 100
        return self.delivery_fee * (1 - p) / p if self.delivery_fee and p else None

    def check(self) -> None:
        if not 0 <= self.discount_pct <= 100:
            raise ValueError("ההנחה חייבת להיות בין 0% ל-100%")
        if (self.delivery_fee or 0) < 0 or (self.order_value or 0) < 0:
            raise ValueError("עלות ההובלה וסכום ההזמנה לא יכולים להיות שליליים")


def load_suppliers() -> dict:
    return json.loads((DATA / "suppliers.json").read_text(encoding="utf-8"))


def load_tax_tips() -> dict:
    return json.loads((DATA / "tax_tips.json").read_text(encoding="utf-8"))


def supplier_score(s: dict, share: Optional[Decimal] = None) -> int:
    """ציון התאמה 0-100. מידע שלא פורסם לא מקבל נקודות.

    share: חלק הסל (לפי עלות) שהספק מוכר. None = אין סל, ואז נספרות כל הקטגוריות שפורסמו.
    ספק עם מגוון כללי מקבל תמיד 15, כי לא פורסם מה בדיוק הוא מוכר."""
    if share is None or not s["categories"]:
        category = CATEGORY_POINTS * (len(s["categories"]) or int(s["general"]))
    else:
        category = int((MAX_CATEGORY_POINTS * share).to_integral_value(ROUND_HALF_UP))
    return (
        category
        + AUDIENCE_POINTS[s["audience"]]
        + AREA_POINTS[s["area"]]
        + ONLINE_POINTS * s["online"]
        + NO_MINIMUM_POINTS * s["no_minimum"]
    )


def is_covered(name: str, supplier: dict, groups: dict[str, str]) -> bool:
    """האם ההנחה חלה על המוצר. ספק עם מגוון כללי: כל הסל. מוצר שלא בקטלוג: לא נכלל, כי סוגו לא ידוע."""
    return not supplier["categories"] or groups.get(name) in supplier["categories"]


def covered_share(basket: Basket, supplier: dict, groups: dict[str, str]) -> Decimal:
    """איזה חלק מעלות הסל הספק יכול לספק (0 עד 1)."""
    total = basket_cost(basket.items)
    covered = [i for i in basket.items if is_covered(i.name, supplier, groups)]
    # סל שכל מחירי הקנייה בו 0: אין עלות לחלק לפיה, ולכן סופרים מוצרים
    return basket_cost(covered) / total if total else D(len(covered)) / len(basket.items)


def quote_saving(basket: Basket, supplier: dict, quote: Quote, groups: dict[str, str]) -> dict[str, Decimal]:
    """כמה ₪ נוספים לרווח התרומתי של הסל לפי ההצעה: goods מההנחה, delivery עלות ההובלה, net ההפרש.

    ההובלה מתחלקת לפי שווי הסחורה: סל שקונה ב-1% מההזמנה נושא 1% מההובלה. היא חלק ממחיר הקנייה,
    ולכן היא חלה גם על סחורה שתיזרק (פחת). מחיר הקנייה של היום נחשב כמחיר שכולל הובלה."""
    quote.check()
    if quote.missing_order:
        raise ValueError("כדי לחשב הובלה צריך את סכום ההזמנה")

    def profit(factor: Decimal) -> Decimal:
        alt = copy.deepcopy(basket)
        for item in alt.items:
            if is_covered(item.name, supplier, groups):
                item.buy_price = item.buy_price * factor
        return compute(alt).profit

    after_discount = 1 - quote.discount_pct / 100
    base, discounted = compute(basket).profit, profit(after_discount)
    net = profit(after_discount * (1 + quote.delivery_rate)) - base
    return {"goods": discounted - base, "delivery": discounted - base - net, "net": net}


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
    basket: Optional[Basket], groups: dict[str, str], quotes: Optional[dict[str, Quote]] = None
) -> list[dict]:
    """לפי החיסכון בסל אחרי הובלה אם הוזנה הצעת מחיר, ואחר כך לפי ציון ההתאמה לסל.

    basket=None: אין סל תקין. הצעה בלי סכום הזמנה לא מחושבת ומסומנת missing_order."""
    if basket:
        compute(basket)  # סל לא תקין נעצר כאן עם הודעה ברורה
    quotes = quotes or {}
    rows = []
    for s in load_suppliers()["suppliers"]:
        quote = quotes.get(s["id"]) or Quote()
        quote.check()
        share = covered_share(basket, s, groups) if basket else None
        given = bool(basket and (quote.discount_pct or quote.delivery_fee))
        rows.append({
            **s,
            "score": supplier_score(s, share),
            "covers": [i.name for i in basket.items if groups.get(i.name) in s["categories"]] if basket else [],
            # לא מתאים רק כשסוג כל המוצרים ידוע, ואף אחד מהם לא נמכר אצל הספק
            "relevant": not basket or share > 0 or any(i.name not in groups for i in basket.items),
            "quoted": given,
            "missing_order": given and quote.missing_order,
            "saving": quote_saving(basket, s, quote, groups) if given and not quote.missing_order else None,
            "break_even_order": quote.break_even_order,
        })
    return _ranked(rows, lambda r: (r["saving"]["net"] if r["saving"] else Decimal("0"), r["relevant"], r["score"]))


def _basket_tax_notes(basket: Basket, groups: dict[str, str]) -> dict[str, tuple[int, str]]:
    """לכל רעיון מס שהסל אומר עליו משהו: (שינוי בציון, הסבר). המספרים הם של הסל הזה בלבד."""
    r = compute(basket)

    def pct(x: Decimal) -> str:
        return f"{(x * 100).to_integral_value(ROUND_HALF_UP)}%"

    vat = "גם הובלה ועמלת אשראי הן הוצאות של העסק. לבקש עליהן חשבונית ולתעד."
    if fresh := [i.name for i in basket.items if groups.get(i.name) == "ירקות-פירות"]:
        vat += (f" ירקות ופירות שלא עברו עיבוד ({', '.join(fresh)}) נמכרים במע\"מ אפס, "
                "ולכן בדרך כלל אין על קנייתם מע\"מ לקזז.")
    notes = {"vat": (0, vat)}

    if r.spoilage_loss == 0:
        notes["stock"] = (NO_STOCK_POINTS, "אין פחת במוצרי הסל, ולכן הרעיון פחות רלוונטי לו.")
    else:
        share = r.spoilage_loss / r.cost
        notes["stock"] = (STOCK_POINTS if share >= STOCK_THRESHOLD else 0,
                          f"הפחת הוא {pct(share)} מעלות הסל, ולכן כדאי לברר איך לתעד אותו.")

    if r.profit < 0:
        notes["advances"] = (LOSS_ADVANCES_POINTS, "הסל הזה מפסיד. אם זה המצב גם בעסק כולו, המקדמות "
                                                   "עלולות להיות גבוהות מדי ביחס לרווח.")
    else:
        notes["advances"] = (0, "הסל הזה לא מפסיד, ולכן אין בו סימן שהמקדמות גבוהות מדי.")

    if r.revenue > 0:
        goods = r.cost / r.revenue
        low = goods < MICRO_DEDUCTION
        notes["micro"] = (MICRO_POINTS if low else 0,
                          f"הסחורה עולה {pct(goods)} מההכנסה בסל הזה, "
                          + ("פחות מהניכוי האחיד של 30%. כדאי לבדוק את המסלול."
                             if low else "לא פחות מהניכוי האחיד של 30%. לכן המסלול כנראה לא משתלם."))
    return notes


def rank_tax_tips(basket: Optional[Basket] = None, groups: Optional[dict[str, str]] = None) -> list[dict]:
    """בלי סל: לפי הציון למכולת טיפוסית. עם סל: הציון מתעדכן לפי הפחת, הרווח והעלות שלו."""
    notes = _basket_tax_notes(basket, groups or {}) if basket else {}
    rows = []
    for t in load_tax_tips()["tips"]:
        points, note = notes.get(t["id"], (0, ""))
        score = max(0, min(100, t["fit"] + t["benefit"] + t["ease"] + points))
        rows.append({**t, "score": score, "basket_points": points, "basket_note": note})
    return _ranked(rows, lambda r: r["score"])
