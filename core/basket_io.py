"""המרה בין טבלת העריכה (DataFrame, פחת באחוזים) לבין אובייקט Basket (פחת כשבר)."""
from __future__ import annotations

import math
from decimal import ROUND_HALF_UP, Decimal
from typing import Optional

import pandas as pd

from .calculations import D, round2
from .models import (ALL_TAGS, ALL_UNITS, GRAMS_IN_KG, TAG_DEMO, TAG_ENTERED, TAG_ESTIMATE, UNIT_GRAM,
                     UNIT_KG, UNIT_PIECE, WEIGHT_UNITS, Basket, BasketItem)

COL_NAME = "מוצר"
COL_CAT = "קטגוריה"
COL_BUY = "מחיר קנייה (₪)"
COL_SELL = "מחיר מכירה (₪)"
COL_UNIT = "יחידת מידה"
COL_QTY = "כמות"
COL_SPOIL = "פחת (%)"
COL_BUY_TAG = "ודאות מחיר קנייה"
COL_SELL_TAG = "ודאות מחיר מכירה"
COL_SPOIL_TAG = "ודאות פחת"

COLUMNS = [COL_NAME, COL_CAT, COL_BUY, COL_SELL, COL_UNIT, COL_QTY, COL_SPOIL,
           COL_BUY_TAG, COL_SELL_TAG, COL_SPOIL_TAG]


def empty_basket_df() -> pd.DataFrame:
    return pd.DataFrame({c: pd.Series(dtype="object") for c in COLUMNS})


def normalize_df(df: pd.DataFrame) -> pd.DataFrame:
    """טבלת סל תקינה לעריכה. סלים שנשמרו לפני שהייתה יחידת מידה מקבלים "יחידה".

    המספרים הופכים ל-float, כדי שאפשר יהיה להקליד 0.5 גם בעמודה שהיו בה רק מספרים שלמים."""
    df = df.reindex(columns=COLUMNS).reset_index(drop=True)
    for col in (COL_BUY, COL_SELL, COL_QTY, COL_SPOIL):
        df[col] = pd.to_numeric(df[col], errors="coerce").astype(float)
    df[COL_UNIT] = [_unit(u) for u in df[COL_UNIT]]
    return df


def catalog_rows_to_df(catalog: pd.DataFrame, names: list[str]) -> pd.DataFrame:
    """שורות קטלוג -> טבלת סל. כל הערכים מסומנים 'הדגמה'."""
    rows = []
    for name in names:
        r = catalog[catalog["name"] == name].iloc[0]
        rows.append({
            COL_NAME: r["name"], COL_CAT: r["category"],
            COL_BUY: float(r["buy_price"]), COL_SELL: float(r["sell_price"]),
            COL_UNIT: UNIT_PIECE, COL_QTY: 1.0, COL_SPOIL: float(r["default_spoilage"]) * 100,
            COL_BUY_TAG: TAG_DEMO, COL_SELL_TAG: TAG_DEMO, COL_SPOIL_TAG: TAG_DEMO,
        })
    return pd.DataFrame(rows, columns=COLUMNS)


def _num(v) -> Optional[Decimal]:
    if v is None:
        return None
    try:
        if isinstance(v, float) and math.isnan(v):
            return None
        if pd.isna(v):
            return None
    except (TypeError, ValueError):
        pass
    try:
        return D(v)
    except Exception:
        return None


def _tag(v, default: str = TAG_ENTERED) -> str:
    return v if v in ALL_TAGS else default


def _unit(v) -> str:
    return UNIT_PIECE if v is None or pd.isna(v) else str(v)


def format_qty(qty: Decimal, unit: str) -> str:
    label = "יחידות" if unit == UNIT_PIECE and qty != 1 else unit
    return f"{qty.normalize():f} {label}"


def _catalog_price(entry, field: str, unit: str) -> Decimal:
    """מחיר הקטלוג (לאריזה), או המחיר לק"ג לפי משקל האריזה, מעוגל לאגורה כמו מחיר על המדף."""
    price = D(entry[field])
    return round2(price / D(entry["weight_kg"])) if unit in WEIGHT_UNITS else price


def _catalog_entry(name, catalog: Optional[pd.DataFrame]):
    if catalog is None or name is None or pd.isna(name):
        return None
    match = catalog[catalog["name"] == str(name).strip()]
    return None if match.empty else match.iloc[0]


def convert_row(row: dict, old: str, new: str, catalog: Optional[pd.DataFrame]) -> tuple[dict, str]:
    """השורה אחרי החלפת יחידת המידה, והודעה למשתמש. הכמות והמחיר משתנים יחד, כדי שהסל יישאר אותו סל.

    ק"ג <-> גרם: רק הכמות משתנה. יחידה <-> משקל: לפי משקל האריזה בקטלוג. במוצר שאינו בקטלוג
    המשקל לא ידוע, ולכן שום מספר לא משתנה והמשתמש מתבקש לבדוק אותו."""
    row = {**row, COL_UNIT: new}
    if old == new or old not in ALL_UNITS or new not in ALL_UNITS:
        return row, ""
    name, qty = row.get(COL_NAME), _num(row.get(COL_QTY))
    label = "המוצר" if name is None or pd.isna(name) or not str(name).strip() else str(name).strip()

    if old in WEIGHT_UNITS and new in WEIGHT_UNITS:
        if qty is None:
            return row, ""
        qty = qty * GRAMS_IN_KG if new == UNIT_GRAM else qty / GRAMS_IN_KG
        row[COL_QTY] = float(qty)
        return row, f"{label}: הכמות הומרה ל-{format_qty(qty, new)}. המחיר נשאר לק\"ג."

    basis = 'לק"ג' if new in WEIGHT_UNITS else "ליחידה"
    entry = _catalog_entry(name, catalog)
    if entry is None:
        return row, f"{label}: בדקו שהכמות נכונה ושמחירי הקנייה והמכירה הם {basis}."

    weight = D(entry["weight_kg"])
    for col, tag_col, field in ((COL_BUY, COL_BUY_TAG, "buy_price"), (COL_SELL, COL_SELL_TAG, "sell_price")):
        price = _num(row.get(col))
        if price is None:
            continue
        if price == _catalog_price(entry, field, old):
            row[col] = float(_catalog_price(entry, field, new))
        else:  # מחיר שהמשתמש הזין, חלקי משקל מדומה: אומדן ולא נתון שהוזן
            row[col] = float(round2(price / weight if new in WEIGHT_UNITS else price * weight))
            row[tag_col] = TAG_ESTIMATE
    if qty is not None:
        if new == UNIT_PIECE:
            kg = qty / GRAMS_IN_KG if old == UNIT_GRAM else qty
            pieces = (kg / weight).to_integral_value(ROUND_HALF_UP)
            qty = max(pieces, Decimal(1)) if qty > 0 else qty
        else:
            qty = qty * weight * (GRAMS_IN_KG if new == UNIT_GRAM else 1)
        row[COL_QTY] = float(qty)
    amount = "" if qty is None else f" והכמות ל-{format_qty(qty, new)}"
    return row, (f"{label}: המחירים הומרו למחיר {basis}{amount}, לפי משקל אריזה מדומה של "
                 f"{format_qty(weight, UNIT_KG)}.")


def convert_changed_units(df: pd.DataFrame, previous: dict, catalog: Optional[pd.DataFrame]
                          ) -> tuple[pd.DataFrame, list[str], bool]:
    """ממירה כל שורה שיחידת המידה שלה שונה מזו שב-previous (אינדקס -> יחידה).

    מחזירה את הטבלה, הודעות, והאם מספר כלשהו השתנה."""
    out, messages, changed = df.copy(), [], False
    for index, row in df.iterrows():
        old, new = previous.get(index), _unit(row[COL_UNIT])
        if old is None or old == new:
            continue
        before = row.to_dict()
        after, message = convert_row(before, old, new, catalog)
        if message:
            messages.append(message)
        for col in (COL_BUY, COL_SELL, COL_QTY):
            if _num(after[col]) != _num(before[col]):
                changed = True
                out[col] = pd.to_numeric(out[col], errors="coerce").astype(float)
                out.loc[index, col] = after[col]
        for col in (COL_BUY_TAG, COL_SELL_TAG):
            if after[col] != before[col] and not pd.isna(after[col]):
                out.loc[index, col] = after[col]
    return out, messages, changed


def units_by_index(df: pd.DataFrame) -> dict:
    return {index: _unit(u) for index, u in df[COL_UNIT].items()}


def effective_tag(tag: str, value, catalog_value) -> str:
    """ערך הדגמה שהמשתמש שינה כבר אינו 'הדגמה' - הופך ל'הוזן'."""
    if tag == TAG_DEMO and catalog_value is not None and value is not None:
        if abs(D(value) - D(catalog_value)) > Decimal("0.000001"):
            return TAG_ENTERED
    return tag


def df_to_items(df: pd.DataFrame, catalog: Optional[pd.DataFrame] = None) -> list[BasketItem]:
    items: list[BasketItem] = []
    cat = catalog.set_index("name") if catalog is not None else None
    for _, row in df.iterrows():
        name = row.get(COL_NAME)
        values = [row.get(c) for c in (COL_BUY, COL_SELL, COL_QTY, COL_SPOIL)]
        if (name is None or pd.isna(name) or str(name).strip() == "") and all(_num(v) is None for v in values):
            continue  # שורה ריקה לגמרי
        buy, sell, qty, sp = (_num(v) for v in values)
        spoilage = sp / Decimal(100) if sp is not None else None
        buy_t = _tag(row.get(COL_BUY_TAG))
        sell_t = _tag(row.get(COL_SELL_TAG))
        sp_t = _tag(row.get(COL_SPOIL_TAG))
        unit = _unit(row.get(COL_UNIT))
        if cat is not None and name in cat.index:
            c = cat.loc[name]
            buy_t = effective_tag(buy_t, buy, _catalog_price(c, "buy_price", unit))
            sell_t = effective_tag(sell_t, sell, _catalog_price(c, "sell_price", unit))
            sp_t = effective_tag(sp_t, spoilage, c["default_spoilage"])
        items.append(BasketItem("" if name is None or pd.isna(name) else str(name).strip(),
                                buy, sell, qty, spoilage, buy_t, sell_t, sp_t, unit))
    return items
