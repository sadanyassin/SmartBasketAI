"""שמירה וטעינה של סלים במסד הנתונים. בלי DATABASE_URL האפליקציה עובדת כרגיל, והאזור רק מסביר שאין חיבור."""
from __future__ import annotations

import json
import os

import pandas as pd
import streamlit as st

from core.basket_io import COLUMNS
from core.storage import MAX_NAME, StorageError, list_baskets, load_basket, save_basket

PAYMENT_KEYS = ("pay_method", "rate_pct", "fixed_fee", "terms_tag")


def _url() -> str | None:
    try:
        url = st.secrets.get("DATABASE_URL")
    except Exception:
        url = None
    return (url or os.environ.get("DATABASE_URL") or "").strip() or None


def basket_to_data(df: pd.DataFrame, payment: dict) -> dict:
    return {"rows": json.loads(df[COLUMNS].to_json(orient="records", force_ascii=False)), "payment": payment}


def data_to_df(data: dict) -> pd.DataFrame:
    return pd.DataFrame(data["rows"], columns=COLUMNS)


def _refresh() -> None:
    st.session_state["saved_list"] = list_baskets(_url())


def _attempt(action, success: str) -> None:
    try:
        action()
        st.session_state["storage_msg"] = (True, success)
    except (ValueError, KeyError, StorageError) as e:
        st.session_state["storage_msg"] = (False, str(e))


def _on_save() -> None:
    def action():
        payment = {k: st.session_state[k] for k in PAYMENT_KEYS if k in st.session_state}
        save_basket(_url(), st.session_state["save_name"], basket_to_data(st.session_state["last_edited_df"], payment))
        st.session_state["save_name"] = ""
        _refresh()
    _attempt(action, "הסל נשמר.")


def _on_load() -> None:
    def action():
        data = load_basket(_url(), st.session_state["saved_pick"][0])
        st.session_state["basket_df"] = data_to_df(data)
        st.session_state["editor_ver"] = st.session_state.get("editor_ver", 0) + 1
        for key, value in data["payment"].items():
            if key in PAYMENT_KEYS:
                st.session_state[key] = value
    _attempt(action, "הסל נטען.")


def render() -> None:
    from ui.build_basket import GuardedAction  # כאן ולא למעלה, כי build_basket מייבא את הקובץ הזה

    with st.expander("💾 שמירה וטעינה של סלים"):
        if not _url():
            st.info("השמירה לא מחוברת כרגע. הסל נשמר רק עד סגירת הדף.")
            return
        st.caption("אין חשבונות משתמש: כל מי שנכנס לאפליקציה רואה את הסלים השמורים. לא לשמור פרטים אישיים.")
        a, b = st.columns(2)
        a.text_input("שם הסל לשמירה", key="save_name", max_chars=MAX_NAME)
        a.button("שמירת הסל", on_click=_on_save)
        b.button("הצגת הסלים השמורים", on_click=_attempt, args=(_refresh, "הרשימה עודכנה."))
        saved = st.session_state.get("saved_list")
        if saved:
            picked = b.selectbox("בחירת סל שמור", saved, format_func=lambda s: s[1], key="saved_pick")
            load = GuardedAction("saved_load", "טעינת הסל שנבחר", _on_load,
                                 f"יש כבר מוצרים בסל. טעינת \"{picked[1]}\" תחליף אותם ואת תנאי התשלום. "
                                 "אם הסל הנוכחי לא נשמר, אי אפשר יהיה לשחזר אותו. להמשיך?",
                                 "כן, לטעון את הסל השמור")
            with b:
                load.button()
            load.prompt()
        elif saved is not None:
            b.write("אין עדיין סלים שמורים.")
        ok, text = st.session_state.pop("storage_msg", (True, ""))
        if text:
            (st.success if ok else st.error)(text)
