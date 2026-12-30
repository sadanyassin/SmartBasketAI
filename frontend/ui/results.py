"""לשונית תוצאות וסימולציה: מדדים, תרחיש חלופי, טבלת השוואה וגרף לפני/אחרי."""
from __future__ import annotations

from decimal import Decimal
from typing import Optional

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core.basket_io import format_qty
from core.calculations import D, round2
from core.models import CASH, CREDIT, Basket
from frontend import api_client as api
from frontend.ui import components as ui
from frontend.ui.build_basket import empty_state
from frontend.ui.gauge import gauge_html
from frontend.ui.navigation import TAB_BUILD, nav_button


def _pct(x: Optional[Decimal]) -> str:
    return "אין הכנסות" if x is None else f"{round2(x * 100):.2f}%"


def _profit_breakdown(base) -> None:
    """אזור "איך מתקבל הרווח?": תצוגה בלבד של ערכים שכבר חושבו ב-BasketResult, בלי חישוב חדש."""
    st.subheader("איך מתקבל הרווח?")
    # הכיוון מסומן במילים ("פחות"/"שווה") ולא בסימן מינוס, שמוצג הפוך בתא RTL
    fee_label = "פחות: עמלת אשראי" if base.fee > 0 else "פחות: עמלת אשראי (מזומן: אין עמלה)"
    fee_row = f"| {fee_label} | {ui.money(base.fee)} |\n"
    st.markdown(
        "| שלב | סכום |\n"
        "|---|---|\n"
        f"| רווח לפני פחת ועמלות (אינו רווח נקי) | {ui.money(base.naive_profit)} |\n"
        f"| פחות: תוספת עלות עקב פחת (משוערת) | {ui.money(base.spoilage_loss)} |\n"
        + fee_row
        + f"| **שווה: רווח תרומתי משוער** | **{ui.money(base.profit)}** |"
    )
    st.caption(
        "הפחת כבר כלול ב\"עלות מתואמת לפחת\" שלמעלה ואינו נגרע פעם נוספת. "
        "השורה \"תוספת עלות עקב פחת\" רק מראה כמה מהעלות נובע מהפחת. "
        "הסכומים מעוגלים להצגה, ולכן ייתכן הפרש של אגורה בסיכום. "
        "הרווח התרומתי אינו כולל שכירות, שכר ומסים."
    )


REPORT_NOTE = ("קובץ CSV שנפתח באקסל, עם הסל והסכומים שמופיעים כאן. הרווח התרומתי המשוער אינו רווח נקי. "
               "הקובץ יורד למחשב שלכם בלבד ואינו נשמר באפליקציה.")


def _report_download(basket: Basket) -> None:
    """כפתור הורדת הדוח. הטקסט נבנה ב-Backend; כאן רק מקודדים אותו ל-UTF-8 עם BOM, כדי שאקסל יציג עברית."""
    try:
        data = api.report(basket).encode("utf-8-sig")
    except api.BackendError as e:
        st.warning(f"אי אפשר להפיק דוח כרגע: {e}")
        return
    st.download_button("הורדת דוח רווחיות", data, file_name="smartbasket-profitability-report.csv",
                       mime="text/csv", key="download_report")
    st.caption(REPORT_NOTE)


def _profit_words(x: Decimal) -> str:
    """רווח או הפסד במילים; סימן מינוס מוצג הפוך בטקסט מימין לשמאל."""
    return f"{'הפסד' if round2(x) < 0 else 'רווח'} של {ui.money(abs(x))}"


def chart_summary(base, alt) -> str:
    """חלופה טקסטואלית לגרף "לפני ואחרי": אותם ערכים שהגרף מציג."""
    parts = [f"{label}: בבסיס {ui.money(b)}, בחלופה {ui.money(a)}"
             for label, b, a in (("הכנסות", base.revenue, alt.revenue),
                                 ("עלות מתואמת לפחת", base.cost, alt.cost),
                                 ("עמלה", base.fee, alt.fee))]
    parts.append(f"תוצאה תרומתית משוערת: בבסיס {_profit_words(base.profit)}, בחלופה {_profit_words(alt.profit)}")
    return "**תיאור הגרף במילים:** " + ". ".join(parts) + "."


def render(basket: Basket, errors: list[str]) -> None:
    st.header("תוצאות וסימולציה")
    nav_button("results_go_build", "חזרה לבניית סל", TAB_BUILD)
    if not basket.items:  # סל ריק: מכוונים להתחלה. סל עם נתונים שגויים מקבל את הפירוט שלמטה
        st.session_state.pop("scenario_payload", None)
        empty_state("results", "עדיין אין סל להציג",
                    "כדי לראות תוצאות צריך קודם סל. אפשר לבנות סל בלשונית \"בניית סל\" "
                    "(בוחרים מוצרים מהקטלוג), או לראות דוגמה מוכנה בלחיצה על הכפתור.")
        return
    if errors:
        st.warning("אי אפשר להציג תוצאות עד שהסל תקין. הפרטים בלשונית \"בניית סל\":")
        for e in errors:
            st.markdown(f"- {e}")
        st.session_state.pop("scenario_payload", None)
        return

    base = api.calculate(basket)

    st.subheader("תרחיש בסיס")
    st.markdown(gauge_html(base, "תרחיש בסיס"), unsafe_allow_html=True)
    st.write("")
    c = st.columns(3)
    c[0].markdown(ui.card("רווח תרומתי משוער", ui.money(base.profit), "אינו רווח נקי"), unsafe_allow_html=True)
    c[1].markdown(ui.card("שיעור רווחיות", _pct(base.margin), "רווח תרומתי חלקי הכנסות"), unsafe_allow_html=True)
    c[2].markdown(ui.card("נקודת איזון להכנסות הסל", ui.money(base.break_even), "באותו הרכב וכמויות"),
                  unsafe_allow_html=True)
    c = st.columns(3)
    c[0].markdown(ui.card("הכנסות הסל", ui.money(base.revenue)), unsafe_allow_html=True)
    c[1].markdown(ui.card("עלות מתואמת לפחת", ui.money(base.cost), "הפחת כלול בעלות, לא נספר פעמיים"),
                  unsafe_allow_html=True)
    fee_sub = "אשראי: אחוז מההכנסות + עמלה קבועה פעם אחת" if basket.terms.method == CREDIT else "מזומן: אין עמלה"
    c[2].markdown(ui.card("עמלת אשראי", ui.money(base.fee), fee_sub), unsafe_allow_html=True)

    _profit_breakdown(base)
    _report_download(basket)

    with st.expander("פירוט המוצרים ורמת הוודאות של כל נתון"):
        rows = []
        for it in basket.items:
            rows.append({
                "מוצר": it.name,
                "מחיר קנייה": f"{round2(it.buy_price)} {ui.price_basis(it.unit)} ({it.buy_tag})",
                "מחיר מכירה": f"{round2(it.sell_price)} {ui.price_basis(it.unit)} ({it.sell_tag})",
                "כמות": format_qty(it.qty, it.unit),
                "פחת": f"{round2(it.spoilage * 100)}% ({it.spoilage_tag})",
            })
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")

    st.subheader("סימולציה: תרחיש חלופי")
    st.caption("שנו מחיר, פחת או אמצעי תשלום וראו מה קורה. זו השוואה סטטית: לא נבדקת השפעה על הביקוש.")
    s1, s2 = st.columns(2)
    price_change = s1.slider("שינוי במחירי המכירה (%)", -30, 30, 0, 1, key="sim_price")
    buy_change = s1.slider("שינוי במחירי הספקים (%)", -30, 30, 0, 1, key="sim_buy")
    names = [f"{i + 1}. {it.name}" for i, it in enumerate(basket.items)]
    idx = s2.selectbox("מוצר לשינוי פחת", range(len(names)), format_func=lambda i: names[i], key="sim_item")
    item = basket.items[idx]
    cur_pct = float(round2(item.spoilage * 100))
    new_pct = s2.slider(f"פחת חלופי ל{item.name} (%)", 0.0, 95.0, cur_pct, 1.0,
                        key=f"sim_sp_{idx}_{item.name}_{cur_pct}")
    method_default = 1 if basket.terms.method == CREDIT else 0
    alt_label = st.radio("אמצעי תשלום בתרחיש החלופי", ["מזומן", "אשראי"], index=method_default,
                         horizontal=True, key=f"sim_method_{basket.terms.method}")
    alt_method = CREDIT if alt_label == "אשראי" else CASH

    overrides = {idx: D(new_pct) / Decimal(100)} if abs(new_pct - cur_pct) > 1e-9 else None
    changes = []
    if price_change:
        changes.append(f"שינוי מחירי מכירה ב-{price_change:+d}%")
    if buy_change:
        changes.append(f"שינוי מחירי הקנייה מהספקים ב-{buy_change:+d}%")
    if overrides:
        changes.append(f"פחת {item.name} מ-{cur_pct:g}% ל-{new_pct:g}% (הנחת סימולציה)")
    if alt_method != basket.terms.method:
        changes.append(f"אמצעי תשלום: {'אשראי' if alt_method == CREDIT else 'מזומן'} במקום "
                       f"{'אשראי' if basket.terms.method == CREDIT else 'מזומן'}")
    change_text = "; ".join(changes) if changes else "לא נבדק שינוי (התרחיש החלופי זהה לבסיס)"
    _, alt, d, payload = api.scenario(basket, price_change, buy_change, overrides, alt_method, change_text)
    st.write(f"**מה נבדק:** {change_text}")
    st.markdown(gauge_html(alt, "תרחיש חלופי"), unsafe_allow_html=True)

    table = pd.DataFrame({
        "מדד": ["הכנסות", "עלות מתואמת לפחת", "עמלה", "רווח תרומתי משוער", "נקודת איזון להכנסות"],
        "בסיס": [ui.money(x) for x in (base.revenue, base.cost, base.fee, base.profit, base.break_even)],
        "חלופה": [ui.money(x) for x in (alt.revenue, alt.cost, alt.fee, alt.profit, alt.break_even)],
        "הפרש": [ui.signed_money(d[k]) for k in ("revenue", "cost", "fee", "profit", "break_even")],
    })
    st.dataframe(table, hide_index=True, width="stretch")

    labels = ["הכנסות", "עלות מתואמת לפחת", "עמלה", "רווח תרומתי משוער"]
    fig = go.Figure()
    for name, res, color in (("בסיס", base, ui.OUTLINE), ("חלופה", alt, ui.PRIMARY)):
        vals = [float(round2(v)) for v in (res.revenue, res.cost, res.fee, res.profit)]
        fig.add_bar(name=name, x=labels, y=vals, marker_color=color, text=[f"{v:.2f}" for v in vals],
                    textposition="outside")
    fig.update_layout(barmode="group", title="לפני ואחרי (₪)", font=dict(family="Rubik, sans-serif", size=14),
                      plot_bgcolor="#ffffff", paper_bgcolor="rgba(0,0,0,0)", legend=dict(orientation="h"),
                      margin=dict(t=60, b=20))
    st.plotly_chart(fig, width="stretch")
    st.markdown(chart_summary(base, alt))

    st.session_state["scenario_payload"] = payload
