"""ניתוח רווחיות לפי מוצר: כמה כל מוצר בסל תורם לרווח התרומתי המשוער של הסל.

אין כאן נוסחאות רווחיות חדשות. כל מוצר מקבל את ההכנסה והעלות (כולל פחת) מ-line_totals, ואת חלקו בעמלה
המשתנה, r × ההכנסה שלו. העמלה הקבועה F נגבית פעם אחת לסל ולכן אינה מחולקת בין המוצרים: היא שורה נפרדת.
לכן  Σ תרומות המוצרים − F  שווה לרווח התרומתי של הסל (compute). בעסקת מזומן אין עמלה.

החישוב בערכים לא מעוגלים. העיגול הוא לתצוגה בלבד (ולקביעת "חיובית / שלילית / אפס", כפי שהסכום מוצג).
שורה שחסר בה נתון, או סל שתנאי העמלה שלו שגויים, לא מקבלים תרומה, ואין סכום חלקי שנראה כמו הרווח הכולל.
התרומה של מוצר בודד היא אומדן תיאורי: אין בה המלצה להסיר מוצר. הרווח הוא תרומתי משוער, לא רווח נקי."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Optional

from .calculations import ONE, ZERO, line_totals, round2
from .models import CREDIT, Basket

POSITIVE = "תרומה חיובית"
NEGATIVE = "תרומה שלילית"
ZERO_CONTRIBUTION = "תרומה אפס"


@dataclass
class ProductLine:
    """מוצר אחד. None = חסר או שגוי נתון, ולכן אין סכום."""
    name: str
    revenue: Optional[Decimal]
    cost: Optional[Decimal]  # כולל פחת, כמו ב-K
    variable_fee: Optional[Decimal]  # r × הכנסה. 0 במזומן
    contribution: Optional[Decimal]
    verdict: Optional[str]


@dataclass
class ProductProfit:
    lines: list[ProductLine]
    fixed_fee: Optional[Decimal]  # פעם אחת לסל. None = לא ניתן לחשב
    total: Optional[Decimal]  # Σ תרומות − F. None אם אי אפשר לחשב רווח מלא לסל
    complete: bool


def verdict(contribution: Decimal) -> str:
    """במילים, לפי הסכום כפי שמוצג (מעוגל לאגורה)."""
    c = round2(contribution)
    if c > ZERO:
        return POSITIVE
    if c < ZERO:
        return NEGATIVE
    return ZERO_CONTRIBUTION


def _terms_ok(basket: Basket) -> bool:
    """אותם כללים כמו ב-validate_basket לתנאי העמלה (שורות המוצרים נבדקות ב-line_totals)."""
    t = basket.terms
    if t.method != CREDIT:
        return True
    return (t.rate is not None and ZERO <= t.rate < ONE) and (t.fixed is not None and t.fixed >= ZERO)


def product_profit(basket: Basket) -> ProductProfit:
    totals, _ = line_totals(basket.items)
    terms_ok = _terms_ok(basket)
    credit = basket.terms.method == CREDIT
    lines: list[ProductLine] = []
    for item, line in zip(basket.items, totals):
        if line.revenue is None or line.cost is None or not terms_ok:
            lines.append(ProductLine(item.name, line.revenue, line.cost, None, None, None))
            continue
        var_fee = line.revenue * basket.terms.rate if credit else ZERO
        contribution = line.revenue - line.cost - var_fee
        lines.append(ProductLine(item.name, line.revenue, line.cost, var_fee, contribution, verdict(contribution)))
    complete = bool(lines) and all(x.contribution is not None for x in lines)
    if not complete:
        return ProductProfit(lines, None, None, False)
    fixed = basket.terms.fixed if credit else ZERO
    return ProductProfit(lines, fixed, sum((x.contribution for x in lines), ZERO) - fixed, True)
