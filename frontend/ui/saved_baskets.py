"""שמירה וטעינה של הסלים של המשתמש המחובר. בלי חיבור למסד ולשירות ההתחברות האפליקציה עובדת כרגיל,
והאזור רק מסביר שאין חיבור."""
from __future__ import annotations

import json

import pandas as pd
import streamlit as st

from core.basket_io import COLUMNS, normalize_df
from frontend import api_client as api
from frontend.ui import account, quotes

PAYMENT_KEYS = ("pay_method", "rate_pct", "fixed_fee", "terms_tag")


def basket_to_data(df: pd.DataFrame, payment: dict) -> dict:
    return {"rows": json.loads(df[COLUMNS].to_json(orient="records", force_ascii=False)), "payment": payment}


def data_to_df(data: dict) -> pd.DataFrame:
    return normalize_df(pd.DataFrame(data["rows"], columns=COLUMNS))


def _current_data() -> dict:
    payment = {k: st.session_state[k] for k in PAYMENT_KEYS if k in st.session_state}
    return {**basket_to_data(st.session_state["last_edited_df"], payment), "quotes": quotes.stored()}


def _refresh() -> None:
    st.session_state["saved_list"] = api.list_baskets(account.token())


def _attempt(action, success: str) -> None:
    try:
        action()
        st.session_state["storage_msg"] = (True, success)
    except api.AuthRequired as e:  # החיבור פג: מנתקים, והסל שעל המסך נשאר
        account.forget()
        st.session_state["storage_msg"] = (False, str(e))
    except (KeyError, api.BackendError) as e:
        st.session_state["storage_msg"] = (False, str(e))


def _on_save() -> None:
    def action():
        api.save_basket(account.token(), st.session_state["save_name"], _current_data())
        st.session_state["save_name"] = ""
        _refresh()
    _attempt(action, "הסל נשמר.")


def _on_load() -> None:
    def action():
        data = api.load_basket(account.token(), st.session_state["saved_pick"][0])
        st.session_state["basket_df"] = data_to_df(data)
        st.session_state["editor_ver"] = st.session_state.get("editor_ver", 0) + 1
        for key, value in data["payment"].items():
            if key in PAYMENT_KEYS:
                st.session_state[key] = value
        quotes.replace(data.get("quotes"))
    _attempt(action, "הסל נטען.")


def _on_update() -> None:
    def action():
        api.update_basket(account.token(), st.session_state["saved_pick"][0],
                          st.session_state.get("save_name", ""), _current_data())
        st.session_state["save_name"] = ""
        _refresh()
    _attempt(action, "הסל השמור עודכן.")


def _on_delete() -> None:
    def action():
        api.delete_basket(account.token(), st.session_state["saved_pick"][0])
        _refresh()
    _attempt(action, "הסל השמור נמחק.")


def _on_sign_out() -> None:
    from frontend.ui.build_basket import reset_basket
    account.sign_out()
    reset_basket()


def _baskets() -> None:
    from frontend.ui.build_basket import GuardedAction  # כאן ולא למעלה, כי build_basket מייבא את הקובץ הזה

    user = st.session_state.get(account.USER_KEY, {})
    st.caption("הסלים נשמרים בחשבון שלכם, ומשתמשים אחרים לא רואים אותם. לא לשמור פרטים אישיים.")
    who, out = st.columns([3, 1])
    who.text(f"מחוברים: {user.get('name', '')} ({user.get('email', '')})")  # text, בלי פירוש Markdown
    sign_out = GuardedAction("auth_sign_out", "יציאה", _on_sign_out,
                             "היציאה תנקה את הסל שעל המסך. אם הוא לא נשמר, אי אפשר יהיה לשחזר אותו. להמשיך?",
                             "כן, לצאת")
    with out:
        sign_out.button()
    sign_out.prompt()

    a, b = st.columns(2)
    a.text_input("שם הסל לשמירה", key="save_name", max_chars=api.MAX_BASKET_NAME)
    a.button("שמירת הסל", on_click=_on_save)
    b.button("הצגת הסלים השמורים", on_click=_attempt, args=(_refresh, "הרשימה עודכנה."))
    saved = st.session_state.get("saved_list")
    if saved:
        picked = b.selectbox("בחירת סל שמור", saved, format_func=lambda s: s[1], key="saved_pick")
        load = GuardedAction("saved_load", "טעינת הסל שנבחר", _on_load,
                             f"יש כבר מוצרים בסל. טעינת \"{_plain(picked[1])}\" תחליף אותם, את תנאי התשלום ואת הצעות הספקים. "
                             "אם הסל הנוכחי לא נשמר, אי אפשר יהיה לשחזר אותו. להמשיך?",
                             "כן, לטעון את הסל השמור")
        update = GuardedAction("saved_update", "עדכון הסל שנבחר", _on_update,
                               f"הסל השמור \"{_plain(picked[1])}\" יוחלף בסל שעל המסך. אם כתבתם שם בשדה השם, "
                               "גם השם יוחלף. להמשיך?", "כן, לעדכן", always=True)
        delete = GuardedAction("saved_delete", "מחיקת הסל שנבחר", _on_delete,
                               f"למחוק את \"{_plain(picked[1])}\"? אי אפשר יהיה לשחזר אותו.",
                               "כן, למחוק", always=True)
        with b:
            load.button()
            update.button()
            delete.button()
        load.prompt()
        update.prompt()
        delete.prompt()
    elif saved is not None:
        b.write("אין עדיין סלים שמורים.")


def _plain(text: str) -> str:
    """שם סל הוא טקסט של משתמש: בתוך אזהרה (Markdown) הוא לא אמור להפוך לקישור או לתמונה."""
    return "".join(f"\\{c}" if c in "\\`*_[]()<>!#:~$|" else c for c in text)


def render() -> None:
    with st.expander("💾 שמירה וטעינה של סלים"):
        if not api.storage_enabled():
            st.info("השמירה לא מחוברת כרגע. הסל נשמר רק עד סגירת הדף.")
            return
        if account.token():
            _baskets()
        else:
            account.render_forms()
        ok, text = st.session_state.pop("storage_msg", (True, ""))
        if text:
            (st.success if ok else st.error)(text)
