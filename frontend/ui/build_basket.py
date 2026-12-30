"""לשונית בניית סל: בחירת מוצרים מהקטלוג, עריכת מחירים/כמויות/פחת ותנאי תשלום."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Callable, Optional

import pandas as pd
import streamlit as st

from core.basket_io import (COL_BUY, COL_BUY_TAG, COL_CAT, COL_NAME, COL_QTY, COL_SELL,
                            COL_SELL_TAG, COL_SPOIL, COL_SPOIL_TAG, COL_UNIT, catalog_rows_to_df,
                            convert_changed_units, df_to_items, empty_basket_df, format_qty, normalize_df,
                            units_by_index)
from core.barcode import ean13_svg
from core.calculations import D, round2
from core.models import (ALL_TAGS, ALL_UNITS, CASH, CREDIT, TAG_DEMO, UNIT_PIECE, Basket, BasketItem,
                         PaymentTerms)
from frontend import api_client as api
from frontend.ui import components as ui
from frontend.ui import row_form, saved_baskets, spoilage_estimator
from frontend.ui.art import img
from frontend.ui.navigation import TAB_RESULTS, nav_button
from frontend.ui.quotes import clear as clear_quotes

DEMO_BASKET_NAMES = ["לחם", "חלב", "עגבניות"]
DEMO_QTY = {"לחם": 1, "חלב": 2, "עגבניות": 2}
# סדר התצוגה בטבלה: מוצר, יחידת מידה, כמות, מחירים ופחת קודם, ואחריהם עמודות הוודאות והקטגוריה
TABLE_ORDER = [COL_NAME, COL_UNIT, COL_QTY, COL_BUY, COL_SELL, COL_SPOIL, COL_BUY_TAG, COL_SELL_TAG,
               COL_SPOIL_TAG, COL_CAT]
PENDING_KEY = "basket_action_pending"  # המפתח של הפעולה שממתינה לאישור המשתמש (או None)
UNITS_KEY = "editor_units"             # (גרסת העורך, יחידת המידה של כל שורה) כפי שהוצגו לאחרונה
UNIT_MSG_KEY = "unit_messages"
DONE_KEY = "basket_action_done"        # (מפתח הפעולה, הודעת הצלחה) להצגה פעם אחת


def _ver() -> int:
    return st.session_state.setdefault("editor_ver", 0)


def demo_basket_df(catalog: Optional[pd.DataFrame] = None) -> pd.DataFrame:
    """טבלת סל ההדגמה (לחם, חלב x2, עגבניות x2). המקור היחיד לסל ההדגמה באפליקציה."""
    catalog = api.catalog() if catalog is None else catalog
    demo = catalog_rows_to_df(catalog, DEMO_BASKET_NAMES)
    demo[COL_QTY] = [float(DEMO_QTY[n]) for n in DEMO_BASKET_NAMES]
    return demo


def has_basket_items() -> bool:
    """האם יש כבר מוצרים בסל. העריכה האחרונה של המשתמש נשמרת ב-last_edited_df."""
    df = st.session_state.get("last_edited_df")
    if df is None:
        df = st.session_state.get("basket_df")
    return df is not None and len(df_to_items(df)) > 0


def load_demo_basket() -> None:
    if has_basket_items():
        clear_quotes()  # ההצעות היו של הסל הקודם
    st.session_state["basket_df"] = demo_basket_df()
    st.session_state["editor_ver"] = _ver() + 1  # מאפס את מצב העורך עם הנתונים החדשים


def reset_basket() -> None:
    clear_quotes()
    st.session_state["basket_df"] = empty_basket_df()
    st.session_state["editor_ver"] = _ver() + 1


@dataclass(frozen=True)
class GuardedAction:
    """פעולה שמחליפה את הסל. אם כבר יש בסל מוצרים, מבקשים אישור לפני שמוחקים אותם.

    הלחיצות מטופלות ב-callback, שרץ לפני ציור הדף, כך שההודעות תמיד תואמות את המצב החדש.
    ביטול לא נוגע בנתונים: הסל נשאר כמו שהוא."""
    key: str
    label: str
    apply: Callable[[], None]
    warning: str
    yes_label: str
    done_message: Optional[str] = None
    always: bool = False  # לבקש אישור גם כשהסל שעל המסך ריק

    def button(self, **kwargs) -> None:
        st.button(self.label, key=self.key, on_click=self._request, **kwargs)

    def _request(self) -> None:
        st.session_state.pop(DONE_KEY, None)
        if self.always or has_basket_items():
            st.session_state[PENDING_KEY] = self.key  # מבקשים אישור, ולא משנים כלום עדיין
        else:
            self._run()

    def _run(self) -> None:
        self.apply()
        st.session_state[PENDING_KEY] = None
        if self.done_message:
            st.session_state[DONE_KEY] = (self.key, self.done_message)

    def _cancel(self) -> None:
        st.session_state[PENDING_KEY] = None

    def prompt(self) -> None:
        """האזהרה וכפתורי האישור והביטול, והודעת ההצלחה. קוראים לזה אחרי הכפתור."""
        if st.session_state.get(PENDING_KEY) == self.key:
            st.warning(self.warning)
            yes, no, _ = st.columns([2, 1, 3])
            yes.button(self.yes_label, key=f"{self.key}_yes", on_click=self._run)
            no.button("ביטול", key=f"{self.key}_no", on_click=self._cancel)
        done = st.session_state.get(DONE_KEY)
        if done and done[0] == self.key:
            st.session_state.pop(DONE_KEY)  # ההודעה מוצגת רק בהרצה שאחרי הלחיצה
            st.success(done[1])


# אותו אישור משמש את כפתור ההדגמה בלשונית זו, בדף הבית ובמצבי הריק
LOAD_DEMO_WARNING = "יש כבר מוצרים בסל. טעינת סל ההדגמה תחליף אותם ותמחק את הצעות הספקים שהזנתם, ואי אפשר יהיה לשחזר. להמשיך?"

START_HINT = ("**איך מתחילים?** בוחרים מוצרים מהקטלוג בתיבת הבחירה ולוחצים \"הוספה לסל\", "
              "או לוחצים \"טעינת סל הדגמה\" כדי לראות דוגמה מוכנה. אפשר גם להוסיף שורה ידנית בטבלה.")


def empty_state(key_prefix: str, title: str, text: str) -> None:
    """הודעה ידידותית כשאין סל בכלל, עם כפתור לסל הדגמה.

    כשאין סל אין מה לדרוס, ולכן הכפתור טוען את סל ההדגמה מיד, והמסך מתעדכן באותה לחיצה."""
    st.info(f"**{title}**\n\n{text}")
    GuardedAction(f"{key_prefix}_demo", "נסו עם סל הדגמה", load_demo_basket, LOAD_DEMO_WARNING,
                  "כן, להחליף בסל ההדגמה").button(type="primary")


def _add_rows(new_df: pd.DataFrame) -> None:
    current = st.session_state.get("last_edited_df", st.session_state["basket_df"])
    st.session_state["basket_df"] = normalize_df(pd.concat([current, new_df], ignore_index=True))
    st.session_state["editor_ver"] = _ver() + 1  # מאפס את מצב העורך עם הנתונים החדשים


def _weights_and_barcodes(catalog: pd.DataFrame) -> None:
    """משקל, מחיר לק"ג וברקוד לכל מוצר בקטלוג. משמש גם להמרה כשעוברים מיחידות למשקל."""
    with st.expander("משקל וברקוד של מוצרי ההדגמה"):
        st.caption("המשקלים והברקודים מדומים. הקידומת 20 מיועדת לשימוש פנימי בחנות, "
                   "ולכן אלה לא ברקודים של מוצרים אמיתיים. כשעוברים בסל מיחידה לק\"ג או לגרם, המחיר מומר לפי המשקל שכאן.")
        st.table(pd.DataFrame([{
            "מוצר": r["name"], "משקל (ק\"ג)": f"{r['weight_kg']:g}",
            "מחיר מכירה לק\"ג (₪)": f"{round2(D(r['sell_price']) / D(r['weight_kg']))}",
            "ברקוד": r["barcode"],
        } for _, r in catalog.iterrows()]).set_index("מוצר"))
        name = st.selectbox("הצגת ברקוד של מוצר", list(catalog["name"]), key="barcode_item")
        code = catalog.set_index("name").loc[name, "barcode"]
        st.markdown(img(ean13_svg(code), f"ברקוד מדומה של {name}: {code}", "sb-barcode"), unsafe_allow_html=True)


def _convert_units(edited: pd.DataFrame, catalog: pd.DataFrame) -> None:
    """כשיחידת המידה של שורה משתנה בטבלה, המחיר והכמות שלה מומרים והעורך נבנה מחדש עם הערכים החדשים."""
    version, previous = st.session_state.get(UNITS_KEY, (None, {}))
    if version != _ver():  # סל חדש בעורך: אין עדיין שינוי של המשתמש
        previous = units_by_index(st.session_state["basket_df"])
    converted, messages, changed = convert_changed_units(edited, previous, catalog)
    st.session_state[UNITS_KEY] = (_ver(), units_by_index(edited))
    if messages:
        st.session_state[UNIT_MSG_KEY] = messages
    if changed:
        st.session_state["basket_df"] = normalize_df(converted)
        st.session_state["editor_ver"] = _ver() + 1
        st.rerun()
    for message in st.session_state.pop(UNIT_MSG_KEY, []):
        st.info(message)


def _live_totals(items: list[BasketItem]) -> None:
    """המחיר והעלות של כל מוצר והסה"כ, לפי הכמות שבטבלה עכשיו. את הסכומים מחשב ה-Backend."""
    if not items:
        return
    lines, total = api.lines(Basket(items))

    def money(x: Optional[Decimal]) -> str:
        return "לא מחושב" if x is None else ui.money(x)  # נתון חסר או שגוי; הפירוט בהמשך הדף

    st.markdown("**מחיר ועלות לפי הכמות** - מתעדכן בכל שינוי בטבלה.")
    st.table(pd.DataFrame([{
        "מוצר": it.name or f"שורה {i}",
        "כמות": "חסר נתון" if it.qty is None else format_qty(it.qty, it.unit),
        "מחיר מכירה": "חסר נתון" if it.sell_price is None else f"{ui.money(it.sell_price)} {ui.price_basis(it.unit)}",
        "סה\"כ מחיר המוצר": money(line.revenue),
        "סה\"כ עלות המוצר (כולל פחת)": money(line.cost),
    } for i, (it, line) in enumerate(zip(items, lines), 1)]).set_index("מוצר"))
    a, b = st.columns(2)
    a.markdown(ui.card("סה\"כ מחיר הסל ללקוח", money(total.revenue), "ללא מע\"מ"), unsafe_allow_html=True)
    b.markdown(ui.card("סה\"כ עלות הסל לחנות", money(total.cost), "כולל פחת, לפני עמלת אשראי"),
               unsafe_allow_html=True)
    st.write("")


def render() -> tuple[Basket, list[str]]:
    catalog = api.catalog()
    st.session_state.setdefault("basket_df", empty_basket_df())

    st.header("בניית סל")
    st.caption("סל = קנייה אחת של לקוח בקופה, עם אמצעי תשלום אחד. כל המחירים ללא מע\"מ.")
    start_hint = st.empty()  # ההסבר נקבע אחרי הטבלה, לפי מה שיש בה עכשיו, אבל מוצג כאן בראש המסך

    c1, c2, c3 = st.columns([3, 1, 1])
    with c1:
        picked = st.multiselect("הוספת מוצרים מקטלוג ההדגמה (12 מוצרים מדומים)", list(catalog["name"]),
                                key=f"pick_{_ver()}")
    with c2:
        st.write("")
        if st.button("הוספה לסל", disabled=not picked):
            _add_rows(catalog_rows_to_df(catalog, picked))
            st.rerun()
    demo_action = GuardedAction("build_demo", "טעינת סל הדגמה", load_demo_basket,
                                LOAD_DEMO_WARNING, "כן, להחליף בסל ההדגמה")
    with c3:
        st.write("")
        demo_action.button()
    demo_action.prompt()

    st.markdown("**טבלת הסל** - אפשר לערוך ערכים, להוסיף שורה חדשה בתחתית הטבלה, ולמחוק שורה. "
                "ב\"יחידת מידה\" בוחרים אם המוצר נמכר לפי יחידה, ק\"ג או גרם. בק\"ג ובגרם המחירים הם לק\"ג.")
    edited = st.data_editor(
        st.session_state["basket_df"],
        key=f"editor_{_ver()}",
        num_rows="dynamic",
        width="stretch",
        hide_index=True,
        column_order=TABLE_ORDER,  # תצוגה בלבד: הנתונים נשארים באותו סדר וכל העמודות נשמרות
        column_config={
            COL_NAME: st.column_config.TextColumn(COL_NAME, pinned=True),  # נשארת במקומה בגלילה אופקית
            COL_CAT: st.column_config.TextColumn(COL_CAT),
            COL_BUY: st.column_config.NumberColumn(COL_BUY, format="%.2f",
                                                   help="ליחידה, או לק\"ג במכירה לפי משקל. חסר מחיר קנייה = לא מחושב רווח"),
            COL_SELL: st.column_config.NumberColumn(COL_SELL, format="%.2f", help="ליחידה, או לק\"ג במכירה לפי משקל"),
            COL_UNIT: st.column_config.SelectboxColumn(COL_UNIT, options=list(ALL_UNITS), default=UNIT_PIECE,
                                                       required=True),
            COL_QTY: st.column_config.NumberColumn(COL_QTY, step=0.001, format="%g",
                                                   help="יחידות שלמות, או משקל (למשל 0.5 ק\"ג או 500 גרם)"),
            COL_SPOIL: st.column_config.NumberColumn(COL_SPOIL, format="%.1f",
                                                     help="אומדן תקופתי. ערכי ההדגמה להמחשה בלבד, לא נתוני ענף מאומתים"),
            COL_BUY_TAG: st.column_config.SelectboxColumn(COL_BUY_TAG, options=list(ALL_TAGS)),
            COL_SELL_TAG: st.column_config.SelectboxColumn(COL_SELL_TAG, options=list(ALL_TAGS)),
            COL_SPOIL_TAG: st.column_config.SelectboxColumn(COL_SPOIL_TAG, options=list(ALL_TAGS)),
        },
    )
    st.session_state["last_edited_df"] = edited
    _convert_units(edited, catalog)
    items = df_to_items(edited, catalog)
    with st.container():  # מקום קבוע: בלעדיו הסכומים שמופיעים מזיזים את האזורים שמתחתם, והם נסגרים
        _live_totals(items)
    if not items:
        start_hint.info(START_HINT)
    st.caption("ערכי \"הדגמה\" הם נתונים מדומים ולא מחירי שוק. ערך הדגמה ששיניתם הופך אוטומטית ל\"הוזן\". "
               "פחת בקטלוג (למשל 20% לעגבניות) הוא אומדן להמחשה בלבד.")

    row_form.render(catalog)
    saved_baskets.render()
    _weights_and_barcodes(catalog)

    st.subheader("תנאי תשלום")
    method_label = st.radio("אמצעי תשלום של העסקה", ["מזומן", "אשראי"], horizontal=True, key="pay_method")
    method = CREDIT if method_label == "אשראי" else CASH
    rate_pct, fixed, terms_tag = 1.5, 0.50, TAG_DEMO
    if method == CREDIT:
        # ברירות מחדל דרך session_state, כדי שטעינת סל שמור תוכל לשנות אותן
        for key, default in (("rate_pct", 1.5), ("fixed_fee", 0.50), ("terms_tag", TAG_DEMO)):
            st.session_state.setdefault(key, default)
        a, b, c = st.columns(3)
        rate_pct = a.number_input("עמלה יחסית (% מסכום העסקה)", min_value=0.0, step=0.1, key="rate_pct")
        fixed = b.number_input("עמלה קבועה לעסקה (₪)", min_value=0.0, step=0.05, key="fixed_fee",
                               help="נגבית פעם אחת לסל כולו, לא לכל מוצר")
        terms_tag = c.selectbox("רמת ודאות של נתוני העמלה", list(ALL_TAGS), key="terms_tag")
    terms = PaymentTerms(method, D(rate_pct) / Decimal(100), D(fixed), terms_tag)

    basket = Basket(items, terms)
    errors = api.validate(basket)
    if not basket.items:
        pass  # סל ריק הוא לא שגיאה: ההסבר "איך מתחילים?" כבר מוצג בראש המסך
    elif errors:
        st.warning("יש להשלים או לתקן לפני שאפשר לחשב:")
        for e in errors:
            st.markdown(f"- {e}")
    else:
        st.success("הסל תקין. אפשר לעבור לתוצאות.")
        nav_button("build_go_results", "מעבר לתוצאות", TAB_RESULTS, type="primary")
    spoilage_estimator.render(basket, errors)
    return basket, errors
