"""דוח רווחיות של סל כקובץ CSV שנפתח באקסל.

אין כאן נוסחאות עסקיות: כל הסכומים מגיעים מ-compute ומ-line_totals ב-core/calculations.py, בדיוק כמו
במסכי האפליקציה, והמודול רק מסדר אותם בשורות. סל לא תקין לעולם לא נכנס לדוח (compute זורק ValueError).
הדוח נוצר בזיכרון בלבד ואינו נשמר בשום מקום."""
from __future__ import annotations

import csv
import io
from decimal import Decimal
from typing import Optional

from core.basket_io import format_qty
from core.calculations import BasketResult, LineTotal, compute, line_totals, round2
from core.models import CREDIT, WEIGHT_UNITS, Basket

TITLE = "דוח רווחיות של סל קנייה - SmartBasket AI"
NOT_NET_PROFIT = ('הרווח התרומתי המשוער אינו רווח נקי: הוא אינו כולל שכירות, שכר, מסים והוצאות אחרות, '
                  "והפחת הוא אומדן שכבר כלול בעלות.")
NOTES = (
    "כל המחירים והסכומים ללא מע\"מ, בשקלים.",
    "הסכומים מעוגלים לאגורה להצגה, ולכן ייתכן הפרש של אגורה בין סכום השורות לסה\"כ.",
    "ערכי \"הדגמה\" הם נתונים מדומים, וערכי \"הערכה\" הם אומדן. הם אינם נתוני שוק מאומתים.",
)
ITEM_HEADER = ["מוצר", "כמות", "יחידת מידה", "מחיר קנייה", "מחיר מכירה", "בסיס המחיר", "פחת (%)",
               "ודאות מחיר קנייה", "ודאות מחיר מכירה", "ודאות פחת",
               "סה\"כ מחיר המוצר (₪)", "סה\"כ עלות המוצר כולל פחת (₪)"]
FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r")


def safe_text(value: object) -> str:
    """טקסט שהמשתמש הזין, בטוח לאקסל: לא יתפרש כנוסחה (הזרקת CSV) ולא יפצל שורה."""
    text = " ".join(str(value).replace("\r", " ").replace("\n", " ").replace("\t", " ").split())
    return "'" + text if text.startswith(FORMULA_STARTS) else text


def _num(x: Optional[Decimal]) -> str:
    """מספר אמיתי באקסל (נקודה עשרונית, בלי סמל מטבע ובלי פסיק אלפים). חסר נתון = תא ריק."""
    return "" if x is None else f"{round2(x):.2f}"


def price_basis(unit: str) -> str:
    return 'לק"ג' if unit in WEIGHT_UNITS else "ליחידה"


def _qty(item) -> str:
    return f"{item.qty.normalize():f}"


def _unit_label(item) -> str:
    return item.unit


def build_rows(basket: Basket, result: BasketResult, lines: list[LineTotal]) -> list[list[str]]:
    credit = basket.terms.method == CREDIT
    rows: list[list[str]] = [[TITLE], [NOT_NET_PROFIT], [], ITEM_HEADER]
    for item, line in zip(basket.items, lines):
        rows.append([
            safe_text(item.name), _qty(item), _unit_label(item), _num(item.buy_price), _num(item.sell_price),
            price_basis(item.unit), f"{round2(item.spoilage * 100):.2f}",
            item.buy_tag, item.sell_tag, item.spoilage_tag, _num(line.revenue), _num(line.cost),
        ])
    rows += [[], ["סיכום הסל", "סכום (₪)"],
             ["הכנסות הסל", _num(result.revenue)],
             ["עלות מתואמת לפחת", _num(result.cost)],
             ["עמלת אשראי", _num(result.fee)],
             ["רווח תרומתי משוער (אינו רווח נקי)", _num(result.profit)],
             ["נקודת איזון להכנסות הסל", _num(result.break_even)],
             [],
             ["אמצעי תשלום", "אשראי" if credit else "מזומן"]]
    if credit:
        rows += [["עמלה יחסית (%)", f"{round2(basket.terms.rate * 100):.2f}"],
                 ["עמלה קבועה לעסקה, פעם אחת (₪)", _num(basket.terms.fixed)]]
    rows.append([])
    rows += [[note] for note in NOTES]
    return rows


def build_report(basket: Basket) -> str:
    """טקסט ה-CSV. זורק ValueError (עם ההודעות בעברית) כשהסל אינו תקין."""
    result = compute(basket)
    lines, _ = line_totals(basket.items)
    out = io.StringIO()
    csv.writer(out, lineterminator="\r\n").writerows(build_rows(basket, result, lines))
    return out.getvalue()
