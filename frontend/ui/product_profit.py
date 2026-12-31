"""אזור "ניתוח רווחיות לפי מוצר" בלשונית התוצאות. תצוגה בלבד: כל הסכומים מחושבים ב-Backend."""
from __future__ import annotations

from decimal import Decimal
from typing import Optional

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core.calculations import round2
from core.models import CREDIT, Basket
from frontend import api_client as api
from frontend.ui import components as ui

MISSING = "חסר נתון"
SYMBOLS = {"תרומה חיובית": "▲", "תרומה שלילית": "▼", "תרומה אפס": "●"}  # המילה היא העיקר, הסמל רק מחזק
NOTE = ("רווח תרומתי משוער, ולא רווח נקי: הוא אינו כולל שכירות, שכר, מסים והוצאות אחרות, והפחת הוא אומדן שכבר "
        "כלול בעלות. זו תצוגה תיאורית של חלק כל מוצר בסל הזה. היא לא המלצה להסיר מוצר: מוצר עם תרומה נמוכה "
        "או שלילית עשוי להיות חלק מהסל שהלקוח קונה, והחישוב לא בודק ביקוש.")


def _name(line: dict, index: int) -> str:
    return line["name"] or f"שורה {index}"


def _money(x: Optional[Decimal]) -> str:
    return MISSING if x is None else ui.money(x)


def _words(x: Decimal) -> str:
    """סכום בטקסט רץ: סכום שלילי במילים, כי סימן מינוס מוצג הפוך בטקסט מימין לשמאל."""
    return f"הפסד של {ui.money(abs(x))}" if round2(x) < 0 else ui.money(x)


def _verdict(line: dict) -> str:
    v = line["verdict"]
    return MISSING if v is None else f"{SYMBOLS[v]} {v}"


def chart_summary(data: dict) -> str:
    """חלופה טקסטואלית לגרף: אותם ערכים שהוא מציג, כל מוצר עם סכום ומילה."""
    parts = [f"{_name(x, i)}: {_words(x['contribution'])} ({x['verdict']})"
             for i, x in enumerate(data["lines"], 1)]
    return "**חלופה טקסטואלית לגרף התרומות:** תרומת כל מוצר, ברווח תרומתי משוער. " + "; ".join(parts) + "."


def _chart(data: dict) -> None:
    names = [f"{i}. {_name(x, i)}" for i, x in enumerate(data["lines"], 1)]
    values = [float(round2(x["contribution"])) for x in data["lines"]]
    colors = [ui.PRIMARY if v > 0 else ui.LOSS if v < 0 else ui.OUTLINE for v in values]
    fig = go.Figure(go.Bar(x=values, y=names, orientation="h", marker_color=colors,
                           text=[f"{v:.2f}" for v in values], textposition="outside", cliponaxis=False))
    fig.update_layout(title="תרומת כל מוצר, רווח תרומתי משוער (₪)", font=dict(family="Rubik, sans-serif", size=14),
                      plot_bgcolor="#ffffff", paper_bgcolor="rgba(0,0,0,0)", showlegend=False,
                      height=140 + 48 * len(names), margin=dict(t=60, b=20, l=10, r=40),
                      yaxis=dict(autorange="reversed"))
    st.plotly_chart(fig, width="stretch")
    st.markdown(chart_summary(data))


def render(basket: Basket) -> None:
    st.subheader("ניתוח רווחיות לפי מוצר")
    st.caption(NOTE)
    try:
        data = api.product_profit(basket)
    except api.BackendError as e:
        st.warning(f"אי אפשר להציג את הניתוח כרגע: {e}")
        return
    credit = basket.terms.method == CREDIT

    table = pd.DataFrame([{
        "מוצר": f"{i}. {_name(x, i)}",
        "הכנסה": _money(x["revenue"]),
        "עלות כולל פחת": _money(x["cost"]),
        "עמלת אשראי משתנה": _money(x["variable_fee"]) if credit or x["variable_fee"] is None else "אין (מזומן)",
        "רווח תרומתי משוער": _money(x["contribution"]),
        "סוג התרומה": _verdict(x),
    } for i, x in enumerate(data["lines"], 1)])
    st.dataframe(table, hide_index=True, width="stretch")

    if not data["complete"]:
        missing = [_name(x, i) for i, x in enumerate(data["lines"], 1) if x["contribution"] is None]
        st.warning("אי אפשר לחשב את הרווח המלא של הסל, ולכן אין סכום ואין גרף. חסר או שגוי נתון ב: "
                   + ", ".join(missing) + ". אפשר להשלים אותם בלשונית \"בניית סל\".")
        return

    contributions = sum((x["contribution"] for x in data["lines"]), Decimal(0))
    fee_text = (f"{ui.money(data['fixed_fee'])} (נגבית פעם אחת לסל, ולא לכל מוצר)" if credit
                else "אין עמלה (מזומן)")
    st.markdown(
        "| שלב | סכום |\n|---|---|\n"
        f"| סכום התרומות של המוצרים | {_words(contributions)} |\n"
        f"| פחות: עמלה קבועה לעסקה | {fee_text} |\n"
        f"| **שווה: רווח תרומתי משוער של הסל (אינו רווח נקי)** | **{_words(data['total'])}** |"
    )
    st.caption("החישוב נעשה בערכים לא מעוגלים, והעיגול לאגורה הוא רק בתצוגה. לכן ייתכן הפרש של אגורה אחת "
               "בין סכום השורות המוצגות לבין הסיכום: הסיכום מדויק יותר מסכום המספרים המעוגלים.")
    _chart(data)
