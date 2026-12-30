"""דף הבית: מסביר למי האפליקציה מיועדת, איזו בעיה היא פותרת, איך משתמשים בה ומה מקבלים.

הדף מציג בלבד. דוגמת ההמחשה מחושבת ב-Backend (בקוד החישוב של core) על סל ההדגמה,
ולכן אין בו מספרים שהוקלדו ידנית ואין בו חישוב משלו."""
from __future__ import annotations

from decimal import Decimal

import streamlit as st

from core.basket_io import df_to_items
from core.calculations import BasketResult
from core.models import CREDIT, TAG_DEMO, Basket, PaymentTerms
from frontend import api_client as api
from frontend.ui import art
from frontend.ui.advice_tabs import hero
from frontend.ui.build_basket import (DEMO_BASKET_NAMES, LOAD_DEMO_WARNING, GuardedAction, demo_basket_df,
                                     load_demo_basket, reset_basket)
from frontend.ui.components import money, tag_chip
from frontend.ui.navigation import TAB_BUILD, TAB_RESULTS, nav_button

DEMO_DONE = "סל ההדגמה נטען. עברו ללשונית \"תוצאות וסימולציה\" כדי לראות את התוצאות."
NEW_BASKET_DONE = "הסל החדש מוכן. עברו ללשונית \"בניית סל\" כדי להוסיף מוצרים."

CSS = """
<style>
.sb-home-h2 {font-size:1.5rem; font-weight:700; color:#2c6a53; margin:1.6rem 0 .6rem; text-align:right;}
.sb-home-grid {display:grid; grid-template-columns:repeat(auto-fit,minmax(250px,1fr)); gap:14px; margin-bottom:1rem;}
.sb-home-card {background:#fff; border:1px solid #dbe5de; border-radius:8px; padding:16px 18px; text-align:right;}
.sb-home-card .t {font-size:1.15rem; font-weight:700; color:#1c5c46; margin-bottom:.35rem;}
.sb-home-card p {margin:.2rem 0; font-size:1rem; line-height:1.6; color:#2b3530;}
.sb-home-card .where {color:#57615c; font-size:.9rem; margin-top:.5rem;}
.sb-home-num {display:inline-flex; align-items:center; justify-content:center; width:2rem; height:2rem; border-radius:50%;
  background:#2c6a53; color:#fff; font-weight:700; margin-inline-end:.5rem;}
.sb-home-flow {display:grid; grid-template-columns:repeat(auto-fit,minmax(170px,1fr)); gap:10px; margin:.6rem 0;}
.sb-home-flow .box {background:#fff; border:1px solid #dbe5de; border-radius:8px; padding:12px 14px; text-align:right;}
.sb-home-flow .box.result {background:#e5f4ec; border-color:#2c6a53;}
.sb-home-flow .op {font-size:.9rem; color:#57615c;}
.sb-home-flow .lbl {font-size:.95rem; color:#2b3530;}
.sb-home-flow .val {font-size:1.5rem; font-weight:700; color:#2b3530;}
.sb-home-flow .result .val {color:#1c5c46;}
.sb-home-bar {display:flex; height:26px; border-radius:6px; overflow:hidden; border:1px solid #dbe5de; margin:.8rem 0 .5rem;}
.sb-home-legend {display:flex; flex-wrap:wrap; gap:6px 18px; font-size:.95rem; color:#2b3530; text-align:right;}
.sb-home-legend .sw {display:inline-block; width:12px; height:12px; border-radius:3px; margin-inline-end:6px; vertical-align:middle;}
</style>
"""


def demo_example() -> tuple[Basket, BasketResult]:
    """סל ההדגמה (לחם, חלב x2, עגבניות x2) בתשלום אשראי 1.5% + 0.50 ₪, מחושב בקוד הקיים."""
    catalog = api.catalog()
    basket = Basket(df_to_items(demo_basket_df(catalog), catalog),
                    PaymentTerms(CREDIT, Decimal("0.015"), Decimal("0.50"), TAG_DEMO))
    return basket, api.calculate(basket)


def _h2(text: str) -> str:
    return f'<div class="sb-home-h2" role="heading" aria-level="2">{text}</div>'


def _card(icon: str, title: str, lines: list[str], where: str = "") -> str:
    body = "".join(f"<p>{line}</p>" for line in lines)
    where_html = f'<p class="where">{where}</p>' if where else ""
    return (f'<div class="sb-home-card"><div class="t" role="heading" aria-level="3">'
            f'<span aria-hidden="true">{icon}</span> {title}</div>{body}{where_html}</div>')


def _step(number: int, title: str, text: str, where: str) -> str:
    return (f'<div class="sb-home-card"><div class="t" role="heading" aria-level="3">'
            f'<span class="sb-home-num" aria-hidden="true">{number}</span>שלב {number}: {title}</div>'
            f'<p>{text}</p><p class="where">{where}</p></div>')


def _audience_and_problem() -> str:
    return (_h2("למי זה מתאים ואיזו בעיה זה פותר")
            + '<div class="sb-home-grid">'
            + _card("🏪", "למי האפליקציה מיועדת",
                    ["לבעלי מכולות שכונתיות ולעסקים קמעונאיים קטנים, שרוצים להבין מה קורה בכל קנייה של לקוח."])
            + _card("🧮", "איזו בעיה היא פותרת",
                    ["קשה לדעת כמה באמת נשאר מסל קניות, כי הרווח תלוי בכמה דברים יחד: מחיר הקנייה, "
                     "מחיר המכירה, הפחת (סחורה שלא נמכרת) ועמלת האשראי."])
            + "</div>")


def _steps() -> str:
    return (_h2("איך זה עובד: שלושה שלבים")
            + '<div class="sb-home-grid">'
            + _step(1, "בונים סל", "בוחרים מוצרים מהקטלוג או מזינים מחיר קנייה, מחיר מכירה, כמות ופחת, "
                    "ובוחרים תשלום במזומן או באשראי.", "בלשונית \"בניית סל\"")
            + _step(2, "משנים תרחיש", "בודקים מה קורה אם מחיר המכירה, הפחת או אמצעי התשלום משתנים, "
                    "ומשווים לסל המקורי.", "בלשונית \"תוצאות וסימולציה\"")
            + _step(3, "רואים תוצאות", "מקבלים רווח תרומתי משוער, נקודת איזון והסבר קצר על מה שמשפיע על התוצאה.",
                    "בלשוניות \"תוצאות וסימולציה\" ו\"הסבר AI\"")
            + "</div>")


def _example(basket: Basket, r: BasketResult) -> str:
    """המחשה: הכנסות פחות עלות (כולל פחת) פחות עמלה שווה רווח תרומתי. הכול מתוך BasketResult."""
    parts = [("עלות הסחורה כולל פחת", r.cost, "#737d77"), ("עמלת אשראי", r.fee, "#b26a00"),
             ("רווח תרומתי משוער", r.profit, "#1c5c46")]
    bar = ""
    if r.revenue > 0 and r.profit >= 0:
        bar = '<div class="sb-home-bar" aria-hidden="true">' + "".join(
            f'<div style="width:{(v / r.revenue * 100):.2f}%;background:{c}"></div>' for _, v, c in parts) + "</div>"
    legend = '<div class="sb-home-legend">' + "".join(
        f'<span><span class="sw" style="background:{c}" aria-hidden="true"></span>{label}: {money(v)}</span>'
        for label, v, c in parts) + "</div>"
    flow = (
        '<div class="sb-home-flow">'
        f'<div class="box"><div class="lbl">הכנסות מהסל</div><div class="val">{money(r.revenue)}</div></div>'
        f'<div class="box"><div class="op">פחות</div><div class="lbl">עלות הסחורה כולל פחת</div>'
        f'<div class="val">{money(r.cost)}</div></div>'
        f'<div class="box"><div class="op">פחות</div><div class="lbl">עמלת אשראי</div>'
        f'<div class="val">{money(r.fee)}</div></div>'
        f'<div class="box result"><div class="op">שווה</div><div class="lbl">רווח תרומתי משוער</div>'
        f'<div class="val">{money(r.profit)}</div></div></div>'
    )
    names = ", ".join(DEMO_BASKET_NAMES)
    return (_h2("דוגמה: איך סל אחד הופך לרווח תרומתי")
            + f'<p>סל הדגמה: {names}, בתשלום באשראי. {tag_chip(TAG_DEMO)} נתונים מדומים, מחושבים בקוד של האפליקציה.</p>'
            + flow + bar + legend
            + f'<p style="margin-top:.6rem">נקודת האיזון של הסל היא {money(r.break_even)}: '
              f'זה סכום המכירה שהסל הזה צריך כדי לא להפסיד.</p>')


def _outcomes() -> str:
    return (_h2("מה מקבלים מהאפליקציה")
            + '<div class="sb-home-grid">'
            + _card("💰", "רווח תרומתי משוער",
                    ["מה שנשאר מהסל אחרי עלות הסחורה, הפחת ועמלת האשראי. זה לא רווח נקי."])
            + _card("⚖️", "נקודת איזון", ["סכום המכירה שהסל צריך כדי לא להפסיד."])
            + _card("🔎", "הגורמים שמשפיעים על הרווח",
                    ["פירוט של כמה לקחו הפחת והעמלה, והסבר קצר במילים פשוטות."])
            + "</div>")


def _start_buttons() -> None:
    st.markdown(_h2("מתחילים?"), unsafe_allow_html=True)
    st.write("הדרך המהירה: לחצו על \"נסו עם סל הדגמה\" ועברו ללשונית \"תוצאות וסימולציה\". "
             "רוצים להזין סל משלכם? לחצו על \"בניית סל חדש\" ועברו ללשונית \"בניית סל\".")
    demo = GuardedAction("home_demo", "נסו עם סל הדגמה", load_demo_basket, LOAD_DEMO_WARNING,
                         "כן, להחליף בסל ההדגמה", DEMO_DONE)
    new = GuardedAction("home_new_basket", "בניית סל חדש", reset_basket,
                        "יש כבר מוצרים בסל. בניית סל חדש תמחק אותם ואת הצעות הספקים שהזנתם, ואי אפשר יהיה לשחזר. להמשיך?",
                        "כן, למחוק ולבנות סל חדש", NEW_BASKET_DONE)
    first, second, _ = st.columns([1, 1, 2])
    with first:
        demo.button(type="primary")
    with second:
        new.button()
    demo.prompt()
    new.prompt()
    st.caption("אפשר גם לעבור ישר ללשונית:")
    go_build, go_results, _ = st.columns([1, 1, 2])
    with go_build:
        nav_button("home_go_build", "מעבר לבניית סל", TAB_BUILD)
    with go_results:
        nav_button("home_go_results", "מעבר לתוצאות", TAB_RESULTS)


def render() -> None:
    st.markdown(CSS, unsafe_allow_html=True)
    hero("כמה באמת נשאר לכם מסל קנייה אחד?",
         "SmartBasket AI מיועדת לבעלי מכולות ועסקים קמעונאיים קטנים. היא מראה כמה נשאר מכל קנייה של לקוח, "
         "אחרי עלות הסחורה, הפחת ועמלות האשראי.",
         art.shop(), "איור: חנות שכונתית מלאה בתוצרת, עם גרף עולה", level=1)
    basket, result = demo_example()
    st.markdown(_audience_and_problem() + _steps() + _example(basket, result) + _outcomes(),
                unsafe_allow_html=True)
    st.info(
        "חשוב לדעת: זה אומדן לצורך סימולציה בלבד, והתוצאה אינה רווח נקי. היא לא כוללת שכירות, שכר ומסים. "
        "כל המחירים ללא מע\"מ. נתונים שאינם מדויקים מסומנים כ\"הערכה\" או \"הדגמה\"."
    )
    _start_buttons()
