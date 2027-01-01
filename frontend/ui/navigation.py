"""ניווט בין הלשוניות מתוך כפתורים.

שמות הלשוניות מוגדרים כאן פעם אחת, ו-app.py משתמש באותה רשימה. כפתור ניווט רק משנה את הלשונית הפעילה
ב-st.session_state, ולכן הוא לא נוגע בנתוני הסל, לא מחשב כלום ולא קורא ל-AI."""
from __future__ import annotations

import streamlit as st

TAB_HOME = "דף ראשי"
TAB_BUILD = "בניית סל"
TAB_RESULTS = "תוצאות וסימולציה"
TAB_SUPPLIERS = "ספקים"
TAB_TAX = "תכנון מס"
TAB_AI = "הסבר AI"
TAB_ACCESS = "הצהרת נגישות"

# הסדר כאן הוא הסדר בפועל. TAB_ICONS ב-advice_tabs תלוי בו.
TAB_LABELS = [TAB_HOME, TAB_BUILD, TAB_RESULTS, TAB_SUPPLIERS, TAB_TAX, TAB_AI, TAB_ACCESS]
TAB_KEY = "main_tab"


def make_tabs():
    """יוצר את הלשוניות עם מפתח, כדי שאפשר יהיה לקרוא ולשנות את הלשונית הפעילה.

    on_change="rerun" מפעיל מעקב אחרי הלשונית. כל הלשוניות ממשיכות לרוץ בכל ריצה, כמו קודם,
    כי תוצאות ו-AI תלויות בסל שנבנה בלשונית בניית הסל."""
    return st.tabs(TAB_LABELS, key=TAB_KEY, on_change="rerun")


def go_to(label: str) -> None:
    """מעבר ללשונית. נקרא מתוך on_click, לפני שהמסך נבנה מחדש."""
    if label not in TAB_LABELS:
        raise ValueError(f"לשונית לא מוכרת: {label}")
    st.session_state[TAB_KEY] = label


def nav_button(key: str, text: str, target: str, **kwargs) -> bool:
    """כפתור שמעביר ללשונית target. מחזיר True ברגע הלחיצה."""
    return st.button(text, key=key, on_click=go_to, args=(target,), **kwargs)
