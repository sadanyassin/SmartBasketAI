"""לשונית הסבר AI: הסבר קצר שנוצר על סמך תוצאות ש-Python כבר חישב."""
from __future__ import annotations

import html
import json

import streamlit as st

from frontend import api_client as api
from frontend.ui import account
from frontend.ui.build_basket import empty_state, has_basket_items

FALLBACK_LABEL = "הסבר מבוסס כללים - לא AI"


def _box(text: str, ai: bool) -> None:
    tag = "✨ הסבר שנוצר על ידי AI" if ai else f"⚙ {FALLBACK_LABEL}"
    cls = "sb-ai" if ai else "sb-ai nonai"
    st.markdown(f'<div class="{cls}"><span class="tag">{tag}</span>{html.escape(text)}</div>',
                unsafe_allow_html=True)


def render() -> None:
    st.header("הסבר AI")
    payload = st.session_state.get("scenario_payload")
    if not payload:
        if has_basket_items():  # יש בסל נתונים, אבל חסרים או שגויים: הפירוט בלשונית התוצאות
            st.warning("יש בסל נתונים שחסרים או שגויים, ולכן אין עדיין תוצאות שאפשר להסביר. "
                       "הפירוט מופיע בלשונית \"תוצאות וסימולציה\".")
        else:
            empty_state("ai", "ההסבר מחכה לסל",
                        "הסבר ה-AI מבוסס על תוצאות החישוב של הסל. לכן צריך קודם להזין מוצרים בלשונית "
                        "\"בניית סל\", או לטעון סל הדגמה.")
        return

    st.write("ההסבר מבוסס רק על המספרים שכבר חושבו בלשונית התוצאות. המודל לא מחשב מחדש ולא מוסיף נתונים.")
    st.caption("הסבר של מודל AI (Google Gemini, במסלול חינמי) פועל רק על נתוני ההדגמה. Google רשאית להשתמש "
               "במה שנשלח לשיפור מוצריה, ובודקים אנושיים עשויים לקרוא אותו.")
    with st.expander("מה נשלח לשירות ה-AI?"):
        st.caption("רק ערכים מחושבים ורשימת נתונים מסומנים כהערכה או הדגמה, כולל שמות המוצרים. "
                   "אין פרטי לקוחות או פרטים אישיים. בסל שאינו נתוני הדגמה שום דבר לא נשלח.")
        st.code(json.dumps(payload, ensure_ascii=False, indent=2), language=None)  # בלי צבעי קוד: הם בהירים מדי לקריאה

    if not account.token() and api.storage_enabled():
        st.info("הסבר של מודל AI זמין למשתמשים מחוברים. מתחברים בלשונית \"בניית סל\", באזור \"שמירה וטעינה "
                "של סלים\". בלי חשבון מוצג הסבר מבוסס כללים, שמסומן כ\"לא AI\".")

    key = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    if st.button("הסבר את התוצאה", type="primary"):
        with st.spinner("מכין הסבר..."):
            try:
                st.session_state["ai_result"] = {
                    "key": key, **api.explain(st.session_state["scenario_request"], account.token())}
            except api.AuthRequired as e:  # החיבור פג: מנתקים, והסל שעל המסך נשאר
                account.forget()
                st.error(str(e))
            except api.BackendError as e:
                st.error(str(e))

    res = st.session_state.get("ai_result")
    if res and res["key"] != key:
        st.info("התוצאות השתנו מאז ההסבר האחרון. לחצו שוב על \"הסבר את התוצאה\".")
    elif res:
        if not res["ai"]:
            st.warning(f"אין כרגע הסבר של מודל AI: {res['error']} "
                       "מוצג במקומו הסבר מבוסס כללים, שמסומן כ\"לא AI\".")
        _box(res["text"], res["ai"])

    st.caption("זהו אומדן בלבד. ההסבר אינו הבטחת רווח ואינו מתחשב בשינויי ביקוש.")
