"""לשוניות "ספקים" ו"תכנון מס" לפי הסל של המשתמש, והכותרת המאוירת. הדירוג והחישוב נעשים ב-Backend."""
from __future__ import annotations

from html import escape
from urllib.parse import quote

import streamlit as st

from core.models import Basket
from frontend import api_client as api
from frontend.ui import art, quotes
from frontend.ui.components import money, signed_money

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


def _unknown_groups(basket: Basket, known: set[str], options: list[str]) -> dict[str, str]:
    """מוצר שלא בקטלוג: המשתמש בוחר את סוגו, כדי שההתאמה לספקים תכלול גם אותו."""
    unknown = list(dict.fromkeys(i.name for i in basket.items if i.name not in known))
    if not unknown:
        return {}
    st.markdown("**לאיזה סוג שייכים המוצרים שלא מהקטלוג?** בלי סוג, הם נכללים רק אצל ספקים עם מגוון כללי.")
    chosen = {}
    for column, name in zip(st.columns(3) * len(unknown), unknown):
        chosen[name] = column.selectbox(f"סוג המוצר: {name}", options, index=None, placeholder="לא נבחר",
                                        key=f"group_{name}")
    return {name: group for name, group in chosen.items() if group}


def _quote_lines(row: dict, quote: dict) -> list[str]:
    """מה ההצעה שהוזנה אומרת על הסל הזה, כולל הובלה."""
    if row["missing_order"]:
        return ["⚠️ <b>חסר סכום הזמנה.</b> ההובלה היא להזמנה שלמה, ובלי הסכום אי אפשר לחשב כמה ממנה נופל על הסל."]
    saving, lines = row["saving"], []
    if quote["delivery_fee"] is None:
        lines.append(f"🧮 הנחה: {signed_money(saving['goods'])}. <b>הובלה לא הוזנה ולכן לא נכללת בחישוב.</b>")
    else:
        lines.append(f"🧮 הנחה: {signed_money(saving['goods'])} · הובלה: {signed_money(-saving['delivery'])}")
    if row["break_even_order"] is not None:
        lines.append(f"🚚 ההנחה מכסה את ההובלה רק בהזמנה של יותר מ-{money(row['break_even_order'])}.")
    elif quote["delivery_fee"]:
        lines.append("🚚 בלי הנחה, ההובלה רק מייקרת את הסל.")
    return lines


def _request_text(row: dict, basket: Basket) -> str:
    """פנייה מוכנה לספק עם מוצרי הסל. בלי מחירים ובלי פרטים על העסק."""
    names = row["covers"] or [i.name for i in basket.items]
    products = "\n".join(f"- {name}" for name in dict.fromkeys(names))
    return (f"שלום, אשמח לקבל הצעת מחיר ללא מע\"מ עבור:\n{products}\n\n"
            "נא לציין: מחיר לכל מוצר, עלות הובלה להזמנה, מינימום הזמנה, "
            "סכום שממנו ההובלה חינם, ותנאי תשלום.")


def _supplier(row: dict, basket: Basket | None, quote: dict | None, all_groups: list[str]) -> None:
    label = "ציון התאמה לסל" if basket else "ציון התאמה"
    pills = f'<span class="sb-pill good">{label} {row["score"]}/100</span>'
    if row["saving"]:
        net = row["saving"]["net"]
        pills += (f'<span class="sb-pill good">💰 חיסכון משוער בסל: {money(net)}</span>' if net >= 0 else
                  f'<span class="sb-pill">⚠️ ההצעה מייקרת את הסל ב-{money(-net)}</span>')
    pills += "".join(f'<span class="sb-pill">{c}</span>' for c in row["categories"] or ["מזון כללי, בלי פירוט"])
    lines = []
    if basket:
        lines.append("🧺 <b>מהסל שלך:</b> " + (
            escape(", ".join(dict.fromkeys(row["covers"]))) if row["covers"] else
            "לא פורסם פירוט מוצרים. לשאול על כל מוצרי הסל" if row["general"] else "לא נמצא מוצר מתאים"))
    if row["quoted"]:
        lines += _quote_lines(row, quote)
    _card(row, row["name"], pills, [*lines, f'👍 {escape(row["why"])}', f'📍 {escape(row["area_text"])}',
                                    f'🔎 <b>לבדוק:</b> {escape(row["check"])}'])
    # טופס: שלושת השדות נשלחים יחד, כדי שהדירוג לא יזיז את הכרטיס באמצע ההקלדה
    with st.form(f"quote_{row['id']}"):
        a, b, c = st.columns(3)
        a.number_input(f"הנחה שקיבלתי מ{row['name']} (%)", min_value=0.0, max_value=quotes.MAX_DISCOUNT, step=1.0,
                       key=quotes.key("discount_pct", row["id"]),
                       help="ביחס למחיר הקנייה היום. חל על: " + ", ".join(row["categories"] or all_groups))
        b.number_input(f"הובלה להזמנה מ{row['name']} (₪)", min_value=0.0, value=None, step=10.0,
                       key=quotes.key("delivery_fee", row["id"]), help="ללא מע\"מ. 0 אם ההובלה חינם, ריק אם לא ידוע")
        c.number_input(f"סכום ההזמנה מ{row['name']} (₪)", min_value=0.0, value=None, step=100.0,
                       key=quotes.key("order_value", row["id"]),
                       help="כל ההזמנה מהספק, לא רק הסל הזה. אחרי ההנחה, לפני הובלה וללא מע\"מ")
        st.form_submit_button(f"חישוב ההצעה של {row['name']}")
    if basket and row["relevant"]:
        with st.expander(f"נוסח לבקשת הצעת מחיר מ{row['name']}"):
            st.code(_request_text(row, basket), language=None, wrap_lines=True)


def render_suppliers(basket: Basket, errors: list[str]) -> None:
    hero("ספקים שמתאימים לסל שלך",
         "הדירוג נקבע לפי המוצרים שבסל. הזינו הצעה שקיבלתם, והוא יתעדכן לפי החיסכון בסל אחרי הובלה.",
         art.truck(), "איור: משאית אספקה עם פירות וירקות טריים")
    data = api.suppliers()
    st.info(f"המידע נאסף ממקורות פומביים ונבדק ב-{data['checked']}. הספקים לא מפרסמים מחירים, ולכן "
            "הציון מראה התאמה ולא מחיר זול. רק הצעת מחיר אמיתית תראה אם יש חיסכון.")
    valid = None if errors or not basket.items else basket
    groups = {}
    if valid is None:
        st.warning("אין עדיין סל תקין, ולכן הדירוג כללי ולא מותאם לסל, ואי אפשר לחשב חיסכון.")
    else:
        groups = _unknown_groups(valid, set(api.catalog()["name"]), data["supply_groups"])
    entered = quotes.read([s["id"] for s in data["suppliers"]])
    rows = api.rank_suppliers(valid, entered, groups)
    st.markdown("**הדירוג עכשיו:** " + (
        "לפי החיסכון בסל אחרי הובלה, מההצעות שהזנתם." if any(r["saving"] for r in rows)
        else "לפי ההתאמה למוצרי הסל." if valid else "לפי ציון התאמה כללי."))
    for r in rows:
        if r["relevant"]:
            _supplier(r, valid, entered.get(r["id"]), data["supply_groups"])
    if others := [r for r in rows if not r["relevant"]]:
        with st.expander(f"ספקים שלא מוכרים את מוצרי הסל הזה ({len(others)})"):
            for r in others:
                _supplier(r, valid, entered.get(r["id"]), data["supply_groups"])
    with st.expander("איך מחושבים הציון וההובלה?"):
        st.markdown(
            "- **מוצרי הסל:** עד 45 נקודות, לפי החלק של הסל (בעלות) שהספק מוכר. מגוון כללי בלי פירוט: 15. "
            "בלי סל: 15 לכל קטגוריה שפורסמה\n"
            "- **קהל:** 25 אם פורסם שמוכרים למכולות, 15 אם לעסקים באופן כללי\n"
            "- **אזור:** 15 לכל הארץ, 8 לאזור אחד\n"
            "- **הזמנה באינטרנט:** 10. **בלי התניית כמות:** 5\n"
            "- **הובלה:** מתחלקת לפי שווי הסחורה. למשל, הובלה של 100 ₪ בהזמנה של 2,000 ₪ מוסיפה 5% למחיר הקנייה\n"
            "- **מחיר הקנייה היום** נחשב כמחיר שכבר כולל הובלה\n\n"
            "מידע שלא פורסם לא מקבל נקודות, ולכן ספק עם ציון נמוך יכול להיות טוב. "
            "ההצעות שהזנתם שייכות לסל הזה בלבד ולא מוצגות למשתמשים אחרים. שמירת הסל שומרת גם אותן בחשבון שלכם.")


def render_tax(basket: Basket, errors: list[str]) -> None:
    valid = None if errors or not basket.items else basket
    groups = {}
    if valid:
        chosen = {i.name: st.session_state.get(f"group_{i.name}") for i in valid.items}
        groups = {name: group for name, group in chosen.items() if group}
    data = api.tax_tips(valid, groups)
    hero("רעיונות לתכנון מס",
         ("מדורגים לפי הסל שלך." if valid else "מדורגים מהמתאים ביותר למכולת טיפוסית לפחות מתאים.")
         + f" נכון לשנת המס {data['tax_year']}.",
         art.savings(), "איור: צמח צומח ממטבעות ליד מסמך מאושר")
    st.warning("זה מידע כללי ולא ייעוץ מס. לפני כל החלטה כדאי להתייעץ עם רואה חשבון או יועץ מס.")
    if valid:
        st.caption("סל אחד הוא דוגמה ולא הדוח השנתי. המס נקבע לפי כל ההכנסות וההוצאות בשנה.")
    for r in data["tips"]:
        note = [f'🧺 <b>בסל שלך:</b> {escape(r["basket_note"])}'] if r["basket_note"] else []
        _card(r, r["title"],
              f'<span class="sb-pill good">ציון {r["score"]}/100</span><span class="sb-pill">📅 {escape(r["deadline"])}</span>',
              [*note, f'👍 {escape(r["what"])}', f'🔢 {escape(r["numbers"])}', f'🔎 <b>לבדוק:</b> {escape(r["check"])}'])
    with st.expander("איך נקבע הציון?"):
        st.markdown("הציון הוא **הערכה של הצוות**, לא דירוג רשמי: התאמה למכולת (עד 40), גודל ההטבה (עד 30) "
                    "וקלות הביצוע (עד 30). הסל משנה אותו כך: פחת של 5% ומעלה מהעלות מוסיף 15 לתיעוד מלאי, "
                    "ובלי פחת יורדות 30. סל מפסיד מוסיף 20 למקדמות. סחורה שעולה פחות מ-30% מההכנסה מוסיפה 25 "
                    "לעסק זעיר. פנסיה וקרן השתלמות תלויות בהכנסה השנתית, ולכן הסל לא משנה אותן.")
