"""תרחיש חלופי והשוואה לבסיס. אין כאן נוסחאות חדשות - רק שינוי קלט וחישוב מחדש."""
from __future__ import annotations

import copy
from decimal import Decimal
from typing import Optional

from .calculations import D, BasketResult, compute, round2
from .models import CASH, CREDIT, TAG_ESTIMATE, Basket


def make_alternative(
    base: Basket,
    price_change_pct: Decimal = Decimal("0"),
    spoilage_overrides: Optional[dict[int, Decimal]] = None,
    method: Optional[str] = None,
    buy_change_pct: Decimal = Decimal("0"),
) -> Basket:
    """בונה תרחיש חלופי: שינוי באחוזים בכל מחירי המכירה, פחת חדש למוצרים נבחרים
    (לפי אינדקס בסל), אמצעי תשלום אחר ושינוי באחוזים במחירי הקנייה. הבסיס לא משתנה."""
    alt = copy.deepcopy(base)
    factor = Decimal("1") + D(price_change_pct) / Decimal("100")
    buy_factor = Decimal("1") + D(buy_change_pct) / Decimal("100")
    for i, item in enumerate(alt.items):
        if buy_change_pct and item.buy_price is not None:
            item.buy_price = item.buy_price * buy_factor
        if price_change_pct and item.sell_price is not None:
            item.sell_price = item.sell_price * factor
        if spoilage_overrides and i in spoilage_overrides:
            item.spoilage = D(spoilage_overrides[i])
            item.spoilage_tag = TAG_ESTIMATE  # הנחת סימולציה בלבד
    if method:
        alt.terms.method = method
    return alt


def describe_change(basket: Basket, price_change_pct=Decimal("0"), buy_change_pct=Decimal("0"),
                    spoilage_overrides: dict | None = None, method: str | None = None) -> str:
    """מה נבדק בתרחיש החלופי, במילים. נבנה מהפרמטרים, ולא מטקסט שהלקוח שולח."""
    changes = []
    if price_change_pct:
        changes.append(f"שינוי מחירי מכירה ב-{float(price_change_pct):+g}%")
    if buy_change_pct:
        changes.append(f"שינוי מחירי הקנייה מהספקים ב-{float(buy_change_pct):+g}%")
    for index, spoilage in (spoilage_overrides or {}).items():
        if not 0 <= index < len(basket.items):
            continue
        item = basket.items[index]
        before, after = float(round2(item.spoilage * 100)), float(round2(spoilage * 100))
        if before != after:
            changes.append(f"פחת {item.name[:40]} מ-{before:g}% ל-{after:g}% (הנחת סימולציה)")
    if method and method != basket.terms.method:
        names = {CREDIT: "אשראי", CASH: "מזומן"}
        changes.append(f"אמצעי תשלום: {names[method]} במקום {names[basket.terms.method]}")
    return "; ".join(changes) or "לא נבדק שינוי (התרחיש החלופי זהה לבסיס)"


def compare(base: BasketResult, alt: BasketResult) -> dict[str, Decimal]:
    """הפרשים (חלופה פחות בסיס) לכל מדד."""
    return {
        "revenue": alt.revenue - base.revenue,
        "cost": alt.cost - base.cost,
        "fee": alt.fee - base.fee,
        "profit": alt.profit - base.profit,
        "break_even": alt.break_even - base.break_even,
    }


def compute_pair(base: Basket, alt: Basket) -> tuple[BasketResult, BasketResult]:
    return compute(base), compute(alt)
