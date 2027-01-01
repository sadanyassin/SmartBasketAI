"""מודלים של נתונים: מוצר בסל, תנאי תשלום וסל. כל הסכומים ב-Decimal ללא מע"מ."""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import List, Optional

# תוויות רמת ודאות (ליד כל נתון קלט)
TAG_ENTERED = "הוזן"
TAG_ESTIMATE = "הערכה"
TAG_DEMO = "הדגמה"
ALL_TAGS = (TAG_ENTERED, TAG_ESTIMATE, TAG_DEMO)

# יחידת המידה של הכמות. בק"ג ובגרם המחיר הוא תמיד לק"ג, כמו על המדף
UNIT_PIECE = "יחידה"
UNIT_KG = 'ק"ג'
UNIT_GRAM = "גרם"
ALL_UNITS = (UNIT_PIECE, UNIT_KG, UNIT_GRAM)
WEIGHT_UNITS = (UNIT_KG, UNIT_GRAM)
GRAMS_IN_KG = Decimal("1000")

CASH = "cash"
CREDIT = "credit"


@dataclass
class BasketItem:
    name: str
    buy_price: Optional[Decimal]      # None = חסר
    sell_price: Optional[Decimal]     # None = חסר
    qty: Optional[Decimal]            # הכמות שנמכרה, ביחידת המידה unit
    spoilage: Optional[Decimal]       # 0 <= d < 1 (שבר, לא אחוז)
    buy_tag: str = TAG_ENTERED
    sell_tag: str = TAG_ENTERED
    spoilage_tag: str = TAG_ENTERED
    unit: str = UNIT_PIECE

    @property
    def priced_qty(self) -> Decimal:
        """הכמות שמוכפלת במחיר: יחידות, או ק"ג (500 גרם = 0.5)."""
        return self.qty / GRAMS_IN_KG if self.unit == UNIT_GRAM else self.qty


@dataclass
class PaymentTerms:
    method: str = CASH                # cash / credit
    rate: Decimal = Decimal("0")      # r - עמלה יחסית (שבר)
    fixed: Decimal = Decimal("0")     # F - עמלה קבועה לעסקה
    tag: str = TAG_ENTERED


@dataclass
class Basket:
    items: List[BasketItem] = field(default_factory=list)
    terms: PaymentTerms = field(default_factory=PaymentTerms)
