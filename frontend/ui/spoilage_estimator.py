"""אומדן שיעור פחת מנתוני עבר שהמשתמש הזין, והחלתו על שורת מוצר אחת רק אחרי אישור מפורש.

ה-Frontend רק מציג: האומדן, ההמרות והבדיקות נעשים ב-Backend (api.spoilage_estimate), וההשפעה על הרווחיות
מגיעה מהתרחיש הקיים (api.scenario). הרישומים נשמרים בזיכרון ההפעלה בלבד: לא ב-Neon ולא בסל השמור.
כל השדות רגילים ועם תוויות (אין כאן טבלת עריכה), כדי שיתאימו למקלדת ולקורא מסך."""
from __future__ import annotations

from decimal import Decimal
from typing import Optional

import pandas as pd
import streamlit as st

from core.basket_io import COL_NAME, COL_SPOIL, COL_SPOIL_TAG, df_to_items, normalize_df
from core.models import ALL_UNITS, TAG_ESTIMATE, UNIT_PIECE, Basket
from frontend import api_client as api
from frontend.ui import components as ui

RECORDS_KEY = "spoilage_records"        # {שם מוצר: [רישומים]} בזיכרון ההפעלה בלבד
PENDING_KEY = "spoilage_apply_pending"  # ההחלה שממתינה לאישור: {"row", "name", "rate", "old"}
DONE_KEY = "spoilage_applied_msg"

INTRO = ("**אומדן לפי הנתונים שהזנתם, לא תחזית ולא תוצאה של AI.** מזינים כמה נרכש וכמה נזרק בתקופות שעברו, "
         "ושיעור הפחת הוא סך הנזרק חלקי סך הנרכש. הפחת בעבר אינו מבטיח פחת בעתיד.")
CLOSED_PERIODS = ("**הזינו רק תקופות סגורות:** תקופה שבה כל מה שנרכש כבר נמכר או נזרק. "
                  "אם נשאר מלאי שעדיין לא נמכר ולא נזרק, הוא נספר בטעות כאילו נמכר, והאומדן יצא נמוך מהפחת האמיתי. "
                  "ככל שיש יותר תקופות סגורות וכמויות גדולות יותר, האומדן אמין יותר.")
NO_DOUBLE_COUNT = ("ההחלה **מחליפה** את שיעור הפחת בשורת המוצר ואינה מתווספת אליו. הפחת כבר כלול בעלות המתואמת, "
                   "ולכן הוא לא נספר פעמיים.")


def _kept_rows(df: pd.DataFrame) -> list[int]:
    """המקום בטבלה של כל מוצר בסל, באותו סדר של basket.items (שורות ריקות לגמרי לא נספרות)."""
    return [i for i in range(len(df)) if df_to_items(df.iloc[[i]])]


def _fmt(value: str) -> str:
    return f"{Decimal(value).normalize():f}"


def _records(name: str) -> list[dict]:
    return st.session_state.setdefault(RECORDS_KEY, {}).setdefault(name, [])


def _delete_record(name: str, index: int) -> None:
    _records(name).pop(index)


def _ask_apply(row: int, name: str, rate: str, old: Optional[float]) -> None:
    st.session_state.pop(DONE_KEY, None)
    st.session_state[PENDING_KEY] = {"row": row, "name": name, "rate": rate, "old": old}


def _cancel_apply() -> None:
    st.session_state[PENDING_KEY] = None


def _confirm_apply() -> None:
    """מחליף את הפחת בשורה שנבחרה ורק בה, ומסמן אותו "הערכה". לא נוגע בשום עמודה אחרת."""
    pending = st.session_state.get(PENDING_KEY)
    st.session_state[PENDING_KEY] = None
    df = st.session_state.get("last_edited_df")
    if not pending or df is None or pending["row"] >= len(df) or df.iat[pending["row"], df.columns.get_loc(COL_NAME)] != pending["name"]:
        st.session_state[DONE_KEY] = (False, "הסל השתנה בינתיים, ולכן האומדן לא הוחל. בחרו את המוצר ונסו שוב.")
        return
    df = df.copy()
    percent = float(Decimal(pending["rate"]) * 100)  # שבר -> אחוזים, כמו שהשדה בטבלה מוצג
    df.iat[pending["row"], df.columns.get_loc(COL_SPOIL)] = percent
    df.iat[pending["row"], df.columns.get_loc(COL_SPOIL_TAG)] = TAG_ESTIMATE
    st.session_state["basket_df"] = normalize_df(df)
    st.session_state["editor_ver"] = st.session_state.get("editor_ver", 0) + 1  # הטבלה והטופס נטענים מחדש
    st.session_state[DONE_KEY] = (True, f"הפחת של {pending['name']} עודכן ל-{percent:g}% וסומן \"הערכה\".")


def _add_form(name: str) -> None:
    with st.form("spoilage_add_form", clear_on_submit=True):
        st.markdown("**הוספת רישום של תקופה סגורה**")
        a, b, c = st.columns(3)
        purchased = a.number_input("כמות שנרכשה", min_value=0.0, value=None, step=0.001, format="%g")
        discarded = b.number_input("כמות שנזרקה", min_value=0.0, value=None, step=0.001, format="%g")
        unit = c.selectbox("יחידת מידה של שתי הכמויות", ALL_UNITS, index=ALL_UNITS.index(UNIT_PIECE))
        note = st.text_input("תיאור התקופה (לא חובה, למשל \"שבוע 1\")", max_chars=40)
        submitted = st.form_submit_button("הוספת רישום")
    if not submitted:
        return
    new = {"purchased": None if purchased is None else Decimal(str(purchased)),
           "discarded": None if discarded is None else Decimal(str(discarded)), "unit": unit}
    errors = api.spoilage_estimate([*_records(name), new])["errors"]  # הבדיקה כולה ב-Backend
    if errors:
        for e in errors:
            st.error(e)
        return
    _records(name).append({**new, "note": " ".join(note.split())})
    st.rerun()


def _record_list(name: str) -> None:
    records = _records(name)
    if not records:
        return
    for i, r in enumerate(records):
        text, button = st.columns([5, 1])
        # st.text: טקסט רגיל בלבד. התיאור חופשי, ולכן לא עובר דרך Markdown (שהיה הופך כתובת לקישור)
        text.text(f"{i + 1}. {r['note'] or 'ללא תיאור'}: נרכש {_fmt(str(r['purchased']))}, "
                  f"נזרק {_fmt(str(r['discarded']))} ({r['unit']})")
        button.button(f"מחיקת רישום {i + 1}", key=f"spoilage_del_{i}", on_click=_delete_record, args=(name, i))


def _impact(basket: Basket, errors: list[str], item_index: int, rate: str) -> None:
    """רווח עכשיו מול רווח עם האומדן, מהתרחיש הקיים. לא משנה את הסל."""
    if not basket.items or errors:
        st.info("כדי לראות את ההשפעה על הרווחיות צריך סל תקין. השלימו או תקנו את הסל למעלה.")
        return
    try:
        request = api.scenario_request(basket, Decimal(0), Decimal(0), {item_index: Decimal(rate)}, None)
        base, alt, _, _ = api.scenario(request)
    except api.BackendError as e:
        st.warning(f"אי אפשר להציג את ההשפעה כרגע: {e}")
        return
    st.markdown("**ההשפעה על הרווחיות** (השוואה בלבד, הסל עדיין לא השתנה):")
    st.table(pd.DataFrame({
        "מדד": ["רווח תרומתי משוער (אינו רווח נקי)", "עלות מתואמת לפחת", "נקודת איזון להכנסות הסל"],
        "עכשיו": [ui.money(x) for x in (base.profit, base.cost, base.break_even)],
        "עם האומדן": [ui.money(x) for x in (alt.profit, alt.cost, alt.break_even)],
    }).set_index("מדד"))


def render(basket: Basket, errors: list[str]) -> None:
    with st.expander("אומדן פחת מנתוני עבר"):
        done = st.session_state.pop(DONE_KEY, None)
        if done:
            (st.success if done[0] else st.error)(done[1])
        st.markdown(INTRO)
        st.markdown(CLOSED_PERIODS)
        df = st.session_state.get("last_edited_df")
        rows = [] if df is None else _kept_rows(df)
        if not rows:
            st.info("הוסיפו מוצר לסל כדי לאמוד לו פחת.")
            return
        names = [str(df.iloc[i][COL_NAME]) if pd.notna(df.iloc[i][COL_NAME]) else "" for i in rows]
        labels = [f"{k}. {n or 'ללא שם'}" for k, n in enumerate(names, 1)]
        pick = st.selectbox("מוצר לאומדן פחת", range(len(rows)), format_func=lambda k: labels[k],
                            key="spoilage_pick")
        row, name = rows[pick], names[pick]

        _add_form(name)
        _record_list(name)
        records = _records(name)
        if not records:
            st.caption("עדיין אין רישומים למוצר הזה.")
            return

        result = api.spoilage_estimate(records)
        if result["errors"]:
            for e in result["errors"]:
                st.error(e)
            return
        e = result["estimate"]
        st.metric("אומדן שיעור פחת (נזרק חלקי נרכש)", f"{Decimal(e['rate_pct']):.2f}%")
        st.caption(f"מבוסס על {e['count']} רישומים: סה\"כ נרכש {_fmt(e['purchased'])} {e['unit']}, "
                   f"נזרק {_fmt(e['discarded'])} {e['unit']}.")
        old = df.iloc[row][COL_SPOIL]
        old = None if pd.isna(old) else float(old)
        st.caption(f"בסל כעת: {'חסר' if old is None else f'{old:g}%'} ({df.iloc[row][COL_SPOIL_TAG]}).")

        if not e["applicable"]:
            st.warning(e["blocked_reason"])
            return
        _impact(basket, errors, pick, e["rate"])
        st.caption(NO_DOUBLE_COUNT)
        st.button(f"החלת האומדן על {name or 'המוצר'}", key="spoilage_apply", on_click=_ask_apply,
                  args=(row, name, e["rate"], old))
        pending = st.session_state.get(PENDING_KEY)
        if pending and pending["row"] == row and pending["name"] == name:
            new_pct = f"{Decimal(pending['rate']) * 100:.2f}".rstrip("0").rstrip(".")
            st.warning(f"הפחת של {name or 'המוצר'} ישתנה מ-{'חסר' if pending['old'] is None else f'{pending['old']:g}%'} "
                       f"ל-{new_pct}% ויסומן \"הערכה\". הערך הקיים יוחלף. להמשיך?")
            yes, no, _ = st.columns([2, 1, 3])
            yes.button("כן, להחיל את האומדן", key="spoilage_apply_yes", on_click=_confirm_apply)
            no.button("ביטול", key="spoilage_apply_no", on_click=_cancel_apply)
