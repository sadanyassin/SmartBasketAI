"""עריכת הסל בשדות רגילים: חלופה לטבלה, למי שמשתמש במקלדת בלבד או בקורא מסך.

הטבלה של Streamlit מצוירת כתמונה, ולכן קורא מסך לא תמיד יודע להקריא אותה.
כאן יש לכל ערך שדה עם תווית, והתוצאה נשמרת לאותו סל בדיוק."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from core.basket_io import (COL_BUY, COL_BUY_TAG, COL_CAT, COL_NAME, COL_QTY, COL_SELL, COL_SELL_TAG,
                            COL_SPOIL, COL_SPOIL_TAG, COL_UNIT, COLUMNS, convert_row, empty_basket_df, normalize_df)
from core.models import ALL_TAGS, ALL_UNITS, TAG_ENTERED, UNIT_PIECE

NUMBERS = {COL_BUY: 0.1, COL_SELL: 0.1, COL_QTY: 1.0, COL_SPOIL: 1.0}  # העמודה והקפיצה בחצים
TAGS = (COL_BUY_TAG, COL_SELL_TAG, COL_SPOIL_TAG)
INDEX_KEY, MSG_KEY = "row_form_index", "row_form_msg"


def _text(value) -> str:
    return "" if value is None or pd.isna(value) else str(value)


def _rows() -> list[dict]:
    return st.session_state["last_edited_df"][COLUMNS].to_dict("records")


def _store(rows: list[dict], pick: int, message: str) -> None:
    df = normalize_df(pd.DataFrame(rows, columns=COLUMNS)) if rows else empty_basket_df()
    st.session_state["basket_df"] = df
    st.session_state["editor_ver"] = st.session_state.get("editor_ver", 0) + 1
    st.session_state[INDEX_KEY] = pick
    st.session_state[MSG_KEY] = (True, message)


def _change_unit(keys: dict[str, str], shown: str, catalog: pd.DataFrame) -> None:
    """ממיר מיד את השדות שעל המסך, כדי שמה שנשמר יהיה בדיוק מה שהמשתמש רואה."""
    row = {col: st.session_state[key] for col, key in keys.items()}
    row, message = convert_row(row, st.session_state[shown], row[COL_UNIT], catalog)
    for col in (COL_BUY, COL_SELL, COL_QTY, COL_BUY_TAG, COL_SELL_TAG):
        st.session_state[keys[col]] = row[col]
    st.session_state[shown] = row[COL_UNIT]
    if message:
        st.session_state[MSG_KEY] = (True, f"{message} כדי לעדכן את הסל לוחצים על שמירת המוצר.")


def _save(index: int, keys: dict[str, str]) -> None:
    row = {col: st.session_state[key] for col, key in keys.items()}
    row[COL_NAME] = row[COL_NAME].strip()
    if not row[COL_NAME]:
        st.session_state[MSG_KEY] = (False, "לא נשמר: יש להזין שם בשדה \"מוצר\".")
        return
    rows = _rows()
    new = index >= len(rows)
    rows[index:index + 1] = [row]
    _store(rows, index, f"{row[COL_NAME]}: {'נוסף לסל' if new else 'השינויים נשמרו'}.")


def _delete(index: int) -> None:
    rows = _rows()
    name = _text(rows.pop(index)[COL_NAME]) or f"שורה {index + 1}"
    _store(rows, 0, f"{name}: נמחק מהסל.")


def render(catalog: pd.DataFrame) -> None:
    with st.expander("עריכת הסל בשדות רגילים (מתאים למקלדת ולקורא מסך)"):
        st.caption("אותו סל כמו בטבלה. בוחרים מוצר, משנים את הערכים ולוחצים על שמירת המוצר.")
        rows = _rows()
        labels = [f"{i}. {_text(r[COL_NAME]) or 'ללא שם'}" for i, r in enumerate(rows, 1)] + ["מוצר חדש"]
        # המפתחות כוללים את תוכן הסל, כדי ששינוי בטבלה או טעינת סל יעדכנו מיד גם את השדות כאן
        index = st.selectbox("מוצר לעריכה", range(len(labels)), min(st.session_state.get(INDEX_KEY, 0), len(rows)),
                             format_func=lambda i: labels[i], key=f"row_form_pick_{labels}")
        st.session_state[INDEX_KEY] = index
        row = rows[index] if index < len(rows) else {}

        version = f"{st.session_state.get('editor_ver', 0)}_{index}_{list(row.values())}"
        keys = {c: f"row_form_{version}_{c}" for c in COLUMNS}
        a, b = st.columns(2)
        a.text_input(COL_NAME, _text(row.get(COL_NAME)), key=keys[COL_NAME])
        b.text_input(COL_CAT, _text(row.get(COL_CAT)), key=keys[COL_CAT])
        # הערכים ההתחלתיים עוברים דרך session_state, כי החלפת יחידת המידה משנה אותם
        for col in NUMBERS:
            value = row.get(col)
            st.session_state.setdefault(keys[col], None if value is None or pd.isna(value) else float(value))
        for col in TAGS:
            tag = row.get(col)
            st.session_state.setdefault(keys[col], tag if tag in ALL_TAGS else TAG_ENTERED)
        unit = row.get(COL_UNIT)
        unit = unit if unit in ALL_UNITS else UNIT_PIECE
        shown = f"{keys[COL_UNIT]}_shown"
        st.session_state.setdefault(shown, unit)

        buy, sell, unit_box, qty, spoil = st.columns(5)
        unit_box.selectbox(COL_UNIT, ALL_UNITS, ALL_UNITS.index(unit), key=keys[COL_UNIT], on_change=_change_unit,
                           args=(keys, shown, catalog), help="בק\"ג ובגרם, מחירי הקנייה והמכירה הם לק\"ג")
        for box, (col, step) in zip((buy, sell, qty, spoil), NUMBERS.items()):
            box.number_input(col, value=None, step=step, format="%.2f" if step == 0.1 else "%g", key=keys[col])
        for box, col in zip(st.columns(3), TAGS):
            box.selectbox(col, ALL_TAGS, key=keys[col])

        save, delete, _ = st.columns([1, 1, 2])
        save.button("שמירת המוצר", key="row_form_save", on_click=_save, args=(index, keys))
        delete.button("מחיקת המוצר מהסל", key="row_form_delete", on_click=_delete, args=(index,),
                      disabled=index >= len(rows))
        ok, message = st.session_state.pop(MSG_KEY, (True, ""))
        if message:
            (st.success if ok else st.error)(message)
