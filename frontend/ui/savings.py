"""אזור "איך לצמצם עלויות בסל הזה?" בלשונית ה-AI. ההצעות וההסבר מגיעים מה-Backend."""
from __future__ import annotations

import html
import json

import streamlit as st

from core.models import Basket
from frontend import api_client as api
from frontend.ui.components import money


def render(basket: Basket, errors: list[str]) -> None:
    if errors:  # ההודעה על סל ריק או שגוי כבר מוצגת בהמשך הלשונית
        return
    st.header("איך לצמצם עלויות בסל הזה?")
    data = api.savings(basket)
    if not data["tips"]:
        st.info("לא נמצא בסל הזה שינוי עלות שאפשר לחשב לו חיסכון.")
        return
    st.write("ההצעות חושבו לסל שבניתם, מהחיסכון הגדול לקטן. כל סכום הוא לשינוי אחד לבדו, ולכן אין לחבר ביניהם.")
    for tip in data["tips"]:
        st.markdown(
            f'<div class="sb-tip"><div class="sb-tip-head"><div class="sb-tip-name" role="heading" aria-level="3">'
            f'{html.escape(tip["product"] or "כל הסל")}</div>'
            f'<span class="sb-pill good">חיסכון משוער בסל: {money(tip["saving"])}</span></div>'
            f'<p>{html.escape(tip["action"])}</p></div>', unsafe_allow_html=True)
    st.caption("אלה הנחות לבדיקה (חצי מהפחת, מחיר קנייה נמוך ב-5%), ולא הצעה של ספק או הבטחה לחיסכון.")

    with st.expander("מה נשלח לשירות ה-AI החינמי?"):
        st.caption("רק ההצעות שמוצגות כאן, שמות המוצרים שבהן וסכומי הסל. השירות הוא Google Gemini במסלול החינמי, "
                   "ו-Google רשאית להשתמש במידע לשיפור מוצריה. אל תכתבו פרטים אישיים בשמות מוצרים.")
        st.code(json.dumps(data["payload"], ensure_ascii=False, indent=2), language=None)

    key = json.dumps(data["payload"], sort_keys=True, ensure_ascii=False)
    if st.button("הסבר לי איך לחסוך", type="primary", key="savings_explain"):
        with st.spinner("מכין הסבר..."):
            st.session_state["savings_result"] = {"key": key, **api.explain_savings(basket)}
    res = st.session_state.get("savings_result")
    if res and res["key"] != key:
        st.info("הסל השתנה מאז ההסבר האחרון. לחצו שוב על \"הסבר לי איך לחסוך\".")
    elif res:
        if not res["ai"]:
            st.warning(f"אין כרגע הסבר של מודל AI: {res['error']} מוצג במקומו הסבר מבוסס כללים.")
        tag = "✨ הסבר שנוצר על ידי AI" if res["ai"] else "⚙ הסבר מבוסס כללים - לא AI"
        st.markdown(f'<div class="sb-ai{"" if res["ai"] else " nonai"}"><span class="tag">{tag}</span>'
                    f'{html.escape(res["text"])}</div>', unsafe_allow_html=True)
    st.divider()
