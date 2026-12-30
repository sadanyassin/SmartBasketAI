"""מבנה הבקשות ל-API. סכומים עוברים כמחרוזות ונקראים כ-Decimal, כדי לא לאבד דיוק."""
from __future__ import annotations

from decimal import Decimal
from typing import Literal, Optional

from pydantic import BaseModel, Field, SecretStr

from core.models import CASH, CREDIT, TAG_ENTERED, UNIT_PIECE, Basket, BasketItem, PaymentTerms
from core.spoilage import MAX_RECORDS

Method = Literal["cash", "credit"]
assert (CASH, CREDIT) == ("cash", "credit")


class ItemIn(BaseModel):
    name: str = ""
    buy_price: Optional[Decimal] = None
    sell_price: Optional[Decimal] = None
    qty: Optional[Decimal] = None
    spoilage: Optional[Decimal] = None
    buy_tag: str = TAG_ENTERED
    sell_tag: str = TAG_ENTERED
    spoilage_tag: str = TAG_ENTERED
    unit: str = UNIT_PIECE  # יחידה לא מוכרת נתפסת ב-validate_basket, עם הודעה בעברית


class TermsIn(BaseModel):
    method: Method = CASH
    rate: Decimal = Decimal("0")
    fixed: Decimal = Decimal("0")
    tag: str = TAG_ENTERED


class BasketIn(BaseModel):
    items: list[ItemIn] = Field(default_factory=list)
    terms: TermsIn = Field(default_factory=TermsIn)

    def to_basket(self) -> Basket:
        return Basket([BasketItem(**i.model_dump()) for i in self.items], PaymentTerms(**self.terms.model_dump()))


class SpoilageRecordIn(BaseModel):
    purchased: Optional[Decimal] = None
    discarded: Optional[Decimal] = None
    unit: str = UNIT_PIECE  # יחידה לא מוכרת נתפסת ב-validate_records, עם הודעה בעברית


class SpoilageEstimateIn(BaseModel):
    records: list[SpoilageRecordIn] = Field(default_factory=list, max_length=MAX_RECORDS)


class ScenarioIn(BaseModel):
    basket: BasketIn
    price_change_pct: Decimal = Decimal("0")
    buy_change_pct: Decimal = Decimal("0")
    spoilage_overrides: Optional[dict[int, Decimal]] = None
    method: Optional[Method] = None
    change_tested: str = ""


class QuoteIn(BaseModel):
    discount_pct: Decimal = Decimal("0")
    delivery_fee: Optional[Decimal] = None
    order_value: Optional[Decimal] = None


SupplyGroup = Literal["יבש", "חלב-מקורר", "ירקות-פירות"]  # כמו SUPPLY_GROUPS, ובדיקה שומרת שלא ייפרדו


class TaxIn(BaseModel):
    basket: Optional[BasketIn] = None  # None = אין סל תקין
    groups: dict[str, SupplyGroup] = Field(default_factory=dict)  # סוג של מוצרים שלא בקטלוג


class RankIn(TaxIn):
    quotes: dict[str, QuoteIn] = Field(default_factory=dict)


class SavedData(BaseModel):
    rows: list[dict]
    payment: dict
    quotes: dict[str, QuoteIn] = Field(default_factory=dict)  # הצעות הספקים של הסל


class SaveBasketIn(BaseModel):
    name: str = ""
    data: SavedData


class UpdateBasketIn(BaseModel):
    name: str = ""  # ריק = השם הקיים נשאר
    data: SavedData


class SignInIn(BaseModel):
    email: str = ""
    password: SecretStr = SecretStr("")  # SecretStr לא מודפס ביומן או בשגיאות


class SignUpIn(SignInIn):
    name: str = ""


class ExplainIn(BaseModel):
    payload: dict
