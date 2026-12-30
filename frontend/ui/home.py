"""דף הבית: מסביר למי האפליקציה מיועדת, איזו בעיה היא פותרת, איך משתמשים בה ומה מקבלים.

הדף מציג בלבד. דוגמת ההמחשה מחושבת ב-Backend (בקוד החישוב של core) על סל ההדגמה,
ולכן אין בו מספרים שהוקלדו ידנית ואין בו חישוב משלו."""
from __future__ import annotations

from decimal import Decimal

import streamlit as st

from core.basket_io import catalog_rows_to_df, df_to_items, empty_basket_df
from core.calculations import BasketResult
from core.models import CREDIT, TAG_DEMO, Basket, PaymentTerms
from frontend import api_client as api
from frontend.ui import art
from frontend.ui.advice_tabs import hero
from frontend.ui.build_basket import DEMO_BASKET_NAMES, DEMO_QTY
from frontend.ui.components import money, tag_chip

CONFIRM_KEY = "home_confirm_reset"
DONE_KEY = "home_reset_done"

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
    df = catalog_rows_to_df(catalog, DEMO_BASKET_NAMES)
    df["כמות"] = [DEMO_QTY[n] for n in DEMO_BASKET_NAMES]
    basket = Basket(df_to_items(df, catalog),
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


def _has_basket() -> bool:
    """האם יש כבר מוצרים בסל. העריכה האחרונה של המשתמש נשמרת ב-last_edited_df."""
    df = st.session_state.get("last_edited_df")
    if df is None:
        df = st.session_state.get("basket_df")
    return df is not None and len(df_to_items(df)) > 0


def _reset_basket() -> None:
    st.session_state["basket_df"] = empty_basket_df()
    st.session_state["editor_ver"] = st.session_state.get("editor_ver", 0) + 1
    st.session_state[CONFIRM_KEY] = False
    st.session_state[DONE_KEY] = True


# הכפתורים מטפלים בלחיצה ב-callback, שרץ לפני ציור הדף: כך ההודעות תמיד תואמות את המצב החדש
def _on_new_basket() -> None:
    st.session_state[DONE_KEY] = False
    if _has_basket():
        st.session_state[CONFIRM_KEY] = True  # מבקשים אישור, ולא מוחקים כלום עדיין
    else:
        _reset_basket()


def _on_confirm_yes() -> None:
    _reset_basket()


def _on_cancel() -> None:
    st.session_state[CONFIRM_KEY] = False


def _new_basket_button() -> None:
    st.markdown(_h2("מתחילים?"), unsafe_allow_html=True)
    st.write("לחצו על הכפתור ואז עברו ללשונית \"בניית סל\". שם אפשר גם לטעון סל הדגמה ולראות איך זה עובד.")
    st.button("בניית סל חדש", type="primary", key="home_new_basket", on_click=_on_new_basket)
    if st.session_state.get(CONFIRM_KEY):
        st.warning("יש כבר מוצרים בסל. בניית סל חדש תמחק אותם, ואי אפשר יהיה לשחזר. להמשיך?")
        yes, no, _ = st.columns([2, 1, 3])
        yes.button("כן, למחוק ולבנות סל חדש", key="home_confirm_yes", on_click=_on_confirm_yes)
        no.button("ביטול", key="home_confirm_no", on_click=_on_cancel)
    if st.session_state.pop(DONE_KEY, False):  # ההודעה מוצגת רק בהרצה שאחרי הלחיצה
        st.success("הסל החדש מוכן. עברו ללשונית \"בניית סל\" כדי להוסיף מוצרים.")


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
    _new_basket_button()
