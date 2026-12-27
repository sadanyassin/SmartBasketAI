"""לשוניות "ספקים" ו"תכנון מס", והכותרת המאוירת. הדירוג והחישוב נמצאים ב-core/advice.py."""
from __future__ import annotations

from html import escape
from urllib.parse import quote

import streamlit as st

from core.advice import SUPPLY_GROUPS, load_suppliers, load_tax_tips, rank_suppliers, rank_tax_tips
from core.catalog import load_catalog
from core.models import Basket
from ui import art
from ui.components import money

MEDALS = {1: "🥇", 2: "🥈", 3: "🥉"}
TAB_ICONS = ["🏠", "🛒", "📈", "🤝", "🌱", "💡", "♿"]  # לפי סדר הלשוניות ב-app.py

CSS = """
<style>
.sb-hero {display:flex; align-items:center; justify-content:space-between; gap:1.5rem; flex-wrap:wrap;
  background:linear-gradient(120deg,#1c5c46,#2c6a53); color:#fff; border-radius:16px; padding:1.2rem 1.6rem; margin-bottom:1rem;}
.sb-hero.light {background:#fff; color:#2b3530; border:1px solid #dbe5de;}
.sb-hero > div {flex:1 1 260px;}
.sb-hero > div, .sb-hero-title {text-align:right;}
.sb-hero-title {font-size:2.2rem; font-weight:700; line-height:1.25; margin-bottom:.4rem;}
.sb-hero.light .sb-hero-title {font-size:1.6rem; color:#2c6a53;}
.sb-hero p {font-size:1.1rem; margin:0;}
.sb-hero img {flex:0 0 auto; width:300px !important; max-width:100% !important; height:auto;}
.sb-hero.light img {width:200px !important;}
.sb-barcode {width:234px; max-width:100%; background:#fff;}
.sb-tip {background:#fff; border:1px solid #dbe5de; border-inline-start:6px solid #2c6a53; border-radius:8px; padding:14px 16px; margin-bottom:.4rem;}
.sb-tip.first {background:#e5f4ec; border-color:#2c6a53;}
.sb-tip p {margin:.45rem 0; font-size:1rem;}
.sb-tip a {color:#1c5c46; text-decoration:underline;}
.sb-tip-head {display:flex; justify-content:space-between; align-items:center; gap:.8rem; flex-wrap:wrap;}
.sb-tip-name {color:#1c5c46; font-size:1.2rem; font-weight:700;}
.sb-pill {display:inline-block; border-radius:999px; padding:.1rem .7rem; margin:.15rem 0 .15rem .35rem;
  background:#eef2ef; color:#2b3530; font-weight:500; font-size:1rem;}
.sb-pill.good {background:#d5ebdf; color:#1c5c46;}
""" + "".join(
    # הסמל הוא קישוט בלבד: הטקסט החלופי הריק (/ "") מונע הקראה כפולה בקורא מסך
    f'.stTabs [role="tablist"] [role="tab"]:nth-of-type({i}) p::before {{content:"{icon} " / "";}}\n'
    for i, icon in enumerate(TAB_ICONS, start=1)
) + "</style>"


def inject_css() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def hero(title: str, text: str, picture: str, alt: str, level: int = 2) -> None:
    st.markdown(
        f'<div class="sb-hero{"" if level == 1 else " light"}"><div><div class="sb-hero-title" role="heading" '
        f'aria-level="{level}">{title}</div><p>{text}</p></div>{art.img(picture, alt)}</div>',
        unsafe_allow_html=True,
    )


def _card(row: dict, title: str, pills: str, lines: list[str]) -> None:
    rank = f'{MEDALS.get(row["rank"], "⭐")} מקום {row["rank"]}' + (" (משותף)" if row["shared"] else "")
    links = " · ".join(
        f'<a href="{escape(quote(url, safe=":/?=&,.()_-%"))}" target="_blank" rel="noopener">{escape(name)}</a>'
        for name, url in row["sources"]
    )
    body = "".join(f"<p>{line}</p>" for line in lines)
    st.markdown(
        f'<div class="sb-tip{" first" if row["rank"] == 1 else ""}"><div class="sb-tip-head">'
        f'<div class="sb-tip-name" role="heading" aria-level="3">{row["icon"]} {escape(title)}</div>'
        f'<span class="sb-pill good">{rank}</span></div><p>{pills}</p>{body}<p>🔗 מקור: {links}</p></div>',
        unsafe_allow_html=True,
    )


def render_suppliers(basket: Basket, errors: list[str]) -> None:
    hero("ספקים שכדאי לבקש מהם הצעת מחיר",
         "מדורגים מהמתאים ביותר לפחות. הזינו הנחה שקיבלתם, והדירוג יתעדכן לפי החיסכון בסל.",
         art.truck(), "איור: משאית אספקה עם פירות וירקות טריים")
    data = load_suppliers()
    st.info(f"המידע נאסף ממקורות פומביים ונבדק ב-{data['checked']}. הספקים לא מפרסמים מחירים, ולכן "
            "הציון מראה התאמה ולא מחיר זול. רק הצעת מחיר אמיתית תראה אם יש חיסכון.")
    valid = None if errors else basket
    catalog = load_catalog()
    groups = dict(zip(catalog["name"], catalog["supply_group"]))
    discounts = {s["id"]: st.session_state.get("disc_" + s["id"], 0.0) for s in data["suppliers"]}
    rows = rank_suppliers(valid, groups, discounts)
    if valid is None:
        st.warning("אין עדיין סל תקין, ולכן אי אפשר לחשב חיסכון. הדירוג הוא לפי התאמה בלבד.")
    elif unknown := [i.name for i in valid.items if i.name not in groups]:
        st.caption("מוצרים שלא מהקטלוג נכללים רק אצל ספקים עם מגוון כללי, כי סוגם לא ידוע: " + escape(", ".join(unknown)))
    st.markdown("**הדירוג עכשיו:** " + ("לפי החיסכון בסל, מההצעות שהזנתם." if any(r["saving"] for r in rows)
                                         else "לפי ציון ההתאמה."))
    for r in rows:
        pills = f'<span class="sb-pill good">ציון התאמה {r["score"]}/100</span>'
        if valid and discounts[r["id"]]:
            pills += f'<span class="sb-pill good">💰 חיסכון משוער בסל: {money(r["saving"])}</span>'
        pills += "".join(f'<span class="sb-pill">{c}</span>' for c in r["categories"] or ["מזון כללי, בלי פירוט"])
        _card(r, r["name"], pills, [f'👍 {escape(r["why"])}', f'📍 {escape(r["area_text"])}',
                                    f'🔎 <b>לבדוק:</b> {escape(r["check"])}'])
        st.columns([2, 3])[0].number_input(
            f"הנחה שקיבלתי מ{r['name']} (%)", min_value=0.0, max_value=50.0, step=1.0, key="disc_" + r["id"],
            help="ביחס למחיר הקנייה היום. חל על: " + ", ".join(r["categories"] or SUPPLY_GROUPS))
    with st.expander("איך מחושב ציון ההתאמה?"):
        st.markdown(
            "- **קטגוריות:** 15 נקודות לכל קטגוריה שפורסמה (מזון כללי בלי פירוט: 15)\n"
            "- **קהל:** 25 אם פורסם שמוכרים למכולות, 15 אם לעסקים באופן כללי\n"
            "- **אזור:** 15 לכל הארץ, 8 לאזור אחד\n"
            "- **הזמנה באינטרנט:** 10. **בלי התניית כמות:** 5\n\n"
            "מידע שלא פורסם לא מקבל נקודות, ולכן ספק עם ציון נמוך יכול להיות טוב.")


def render_tax() -> None:
    data = load_tax_tips()
    hero("רעיונות לתכנון מס",
         f"מדורגים מהמתאים ביותר למכולת טיפוסית לפחות מתאים. נכון לשנת המס {data['tax_year']}.",
         art.savings(), "איור: צמח צומח ממטבעות ליד מסמך מאושר")
    st.warning("זה מידע כללי ולא ייעוץ מס. לפני כל החלטה כדאי להתייעץ עם רואה חשבון או יועץ מס.")
    for r in rank_tax_tips():
        _card(r, r["title"],
              f'<span class="sb-pill good">ציון {r["score"]}/100</span><span class="sb-pill">📅 {escape(r["deadline"])}</span>',
              [f'👍 {escape(r["what"])}', f'🔢 {escape(r["numbers"])}', f'🔎 <b>לבדוק:</b> {escape(r["check"])}'])
    with st.expander("איך נקבע הציון?"):
        st.markdown("הציון הוא **הערכה של הצוות**, לא דירוג רשמי: התאמה למכולת (עד 40), גודל ההטבה (עד 30) "
                    "וקלות הביצוע (עד 30). אפשר לשנות אותו בקובץ `data/tax_tips.json`.")
