"""מה מותר לשלוח לשירות ה-AI: רק סל שכולו נתוני הדגמה.

במסלול החינמי הספק רשאי להשתמש במה שנשלח אליו, ולכן מחירים אמיתיים של עסק לא נשלחים.
לא סומכים על התווית "הדגמה" שמגיעה מהלקוח: כל ערך מושווה לקטלוג ההדגמה. כמויות ואחוזי
שינוי בתרחיש מותרים. גם תוויות הוודאות נבדקות, כי הן נכנסות לטקסט שנשלח למודל.
"""
from __future__ import annotations

from decimal import Decimal

from core.basket_io import _catalog_entry, _catalog_price
from core.calculations import D
from core.catalog import load_catalog
from core.models import ALL_UNITS, CREDIT, TAG_DEMO, TAG_ENTERED, TAG_ESTIMATE, Basket

DEMO_RATE, DEMO_FIXED = Decimal("0.015"), Decimal("0.50")  # ברירת המחדל במסך בניית הסל
TAGS = {TAG_ENTERED, TAG_ESTIMATE, TAG_DEMO}
TOLERANCE = Decimal("0.000001")  # אחוז פחת עובר בדרך מהטבלה דרך float

NOT_DEMO = ("הסבר AI זמין רק לנתוני ההדגמה: מוצרים מהקטלוג עם מחירי הקנייה, המכירה והפחת שלהם, "
            "ועמלת האשראי שמוצעת כברירת מחדל. הנתונים בסל הזה שונים, ולכן לא נשלחו.")


def _same(a, b) -> bool:
    return a is not None and abs(D(a) - D(b)) < TOLERANCE


def check(basket: Basket, alt_method: str | None) -> str | None:
    """None = מותר לשלוח, אחרת הסיבה."""
    terms = basket.terms
    if terms.tag not in TAGS:
        return NOT_DEMO
    if CREDIT in (terms.method, alt_method) and not (_same(terms.rate, DEMO_RATE) and _same(terms.fixed, DEMO_FIXED)):
        return NOT_DEMO
    catalog = load_catalog()
    for item in basket.items:
        entry = _catalog_entry(item.name, catalog)
        if (entry is None or item.name != entry["name"] or item.unit not in ALL_UNITS
                or not {item.buy_tag, item.sell_tag, item.spoilage_tag} <= TAGS
                or not _same(item.buy_price, _catalog_price(entry, "buy_price", item.unit))
                or not _same(item.sell_price, _catalog_price(entry, "sell_price", item.unit))
                or not _same(item.spoilage, entry["default_spoilage"])):
            return NOT_DEMO
    return None
