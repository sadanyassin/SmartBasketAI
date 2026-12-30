"""חשבון משתמש: טפסי התחברות והרשמה, ויציאה.

האסימון נשמר ב-st.session_state, כלומר בזיכרון השרת של אותו דפדפן בלבד, ולכן רענון הדף מנתק.
הסיסמה לא נשמרת: היא נמחקת מהשדה מיד אחרי השליחה."""
from __future__ import annotations

from typing import Optional

import streamlit as st

from frontend import api_client as api

TOKEN_KEY = "auth_token"
USER_KEY = "auth_user"
MESSAGE_KEY = "storage_msg"  # אותה הודעה שמשמשת את אזור השמירה
SIGN_IN = "התחברות"
SIGN_UP = "הרשמה"


def token() -> Optional[str]:
    return st.session_state.get(TOKEN_KEY)


def forget() -> None:
    """מוחק את החיבור ואת כל מה ששייך לחשבון, כדי שלא יופיע אצל המשתמש הבא באותו דפדפן."""
    for key in (TOKEN_KEY, USER_KEY, "saved_list", "saved_pick", "save_name", "auth_email", "auth_name"):
        st.session_state.pop(key, None)


def _submit(mode: str) -> None:
    email = st.session_state.get("auth_email", "")
    password = st.session_state.get("auth_password", "")
    name = st.session_state.get("auth_name", "")
    st.session_state["auth_password"] = ""
    try:
        result = (api.sign_up(name, email, password) if mode == SIGN_UP else api.sign_in(email, password))
    except api.BackendError as e:
        st.session_state[MESSAGE_KEY] = (False, str(e))
        return
    forget()
    st.session_state[TOKEN_KEY] = result["token"]
    st.session_state[USER_KEY] = result["user"]
    st.session_state[MESSAGE_KEY] = (True, "התחברתם.")


def render_forms() -> None:
    st.markdown("**כדי לשמור ולטעון סלים צריך להתחבר.** שאר האפליקציה פתוחה גם בלי חשבון.")
    mode = st.radio("מה תרצו לעשות?", [SIGN_IN, SIGN_UP], horizontal=True, key="auth_mode")
    with st.form("auth_form"):
        if mode == SIGN_UP:
            st.text_input("שם", key="auth_name", max_chars=80, autocomplete="name")
        st.text_input("מייל", key="auth_email", max_chars=254, autocomplete="email")
        st.text_input("סיסמה", key="auth_password", type="password", max_chars=128,
                      autocomplete="new-password" if mode == SIGN_UP else "current-password",
                      help="לפחות 8 תווים" if mode == SIGN_UP else None)
        st.form_submit_button("יצירת חשבון" if mode == SIGN_UP else SIGN_IN, type="primary",
                              on_click=_submit, args=(mode,))
    st.caption("זו אפליקציה לימודית: אל תשתמשו בסיסמה שמשמשת אתכם במקום אחר. רענון הדף מנתק.")


def sign_out() -> None:
    current = token()
    message = (True, "יצאתם מהחשבון.")
    if current:
        try:
            api.sign_out(current)
        except api.BackendError:
            message = (False, "היציאה מהדף בוצעה, אבל לא הצלחנו לסגור את החיבור בשרת.")
    forget()
    st.session_state[MESSAGE_KEY] = message
