"""SmartBasket AI - נקודת הכניסה של ה-Frontend. הרצה מתיקיית הפרויקט: streamlit run frontend/app.py

החישובים נעשים ב-Backend (backend/main.py), שצריך לרוץ במקביל."""
import sys
from pathlib import Path

import streamlit as st

ROOT = str(Path(__file__).resolve().parent.parent)
if ROOT not in sys.path:  # כדי ש-core ו-frontend ייטענו גם כש-streamlit מריץ מתוך frontend/
    sys.path.insert(0, ROOT)

from frontend import api_client as api  # noqa: E402
from frontend.ui import accessibility, advice_tabs, ai_tab, build_basket, components, home, results  # noqa: E402

st.set_page_config(page_title="SmartBasket AI", page_icon="🧺", layout="wide")
components.inject_css()
components.set_page_language()

advice_tabs.inject_css()

try:
    api.health()
except api.BackendError as e:
    st.error(str(e))
    st.stop()

tab_home, tab_build, tab_results, tab_suppliers, tab_tax, tab_ai, tab_access = st.tabs(
    ["דף ראשי", "בניית סל", "תוצאות וסימולציה", "ספקים", "תכנון מס", "הסבר AI", "הצהרת נגישות"]
)

try:
    with tab_home:
        home.render()
    with tab_build:
        basket, errors = build_basket.render()
    with tab_results:
        results.render(basket, errors)
    with tab_suppliers:
        advice_tabs.render_suppliers(basket, errors)
    with tab_tax:
        advice_tabs.render_tax()
    with tab_ai:
        ai_tab.render()
    with tab_access:
        accessibility.render()
except api.BackendError as e:  # תקלה באמצע: הודעה ברורה ולא פירוט טכני
    st.error(str(e))
