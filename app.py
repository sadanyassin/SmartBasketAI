"""SmartBasket AI - נקודת כניסה. הרצה: streamlit run app.py"""
import streamlit as st

from ui import accessibility, advice_tabs, ai_tab, build_basket, components, home, results

st.set_page_config(page_title="SmartBasket AI", page_icon="🧺", layout="wide")
components.inject_css()
components.set_page_language()

advice_tabs.inject_css()

tab_home, tab_build, tab_results, tab_suppliers, tab_tax, tab_ai, tab_access = st.tabs(
    ["דף ראשי", "בניית סל", "תוצאות וסימולציה", "ספקים", "תכנון מס", "הסבר AI", "הצהרת נגישות"]
)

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
