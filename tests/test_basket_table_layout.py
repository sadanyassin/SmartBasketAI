"""סדר העמודות ונעיצת עמודת המוצר בטבלת בניית הסל. תצוגה בלבד: הנתונים והשמות הפנימיים לא משתנים."""
from pathlib import Path

import pandas as pd
import streamlit as st
from streamlit.testing.v1 import AppTest

from core.basket_io import (COL_BUY, COL_BUY_TAG, COL_CAT, COL_NAME, COL_QTY, COL_SELL, COL_SELL_TAG,
                            COL_SPOIL, COL_SPOIL_TAG, COL_UNIT, COLUMNS)
from frontend.ui import build_basket

APP = str(Path(__file__).resolve().parent.parent / "frontend" / "app.py")


def test_column_order_puts_values_before_certainty_and_category():
    order = build_basket.TABLE_ORDER
    assert order[:6] == [COL_NAME, COL_UNIT, COL_QTY, COL_BUY, COL_SELL, COL_SPOIL]
    assert order[6:] == [COL_BUY_TAG, COL_SELL_TAG, COL_SPOIL_TAG, COL_CAT]


def test_column_order_is_display_only_and_loses_no_column():
    assert sorted(build_basket.TABLE_ORDER) == sorted(COLUMNS)  # כל עמודה מוצגת, בלי כפילות
    assert len(set(build_basket.TABLE_ORDER)) == len(COLUMNS)


def test_internal_column_names_and_saved_format_are_unchanged():
    assert (COL_BUY, COL_SELL, COL_QTY, COL_UNIT) == ("מחיר קנייה (₪)", "מחיר מכירה (₪)", "כמות", "יחידת מידה")
    assert COLUMNS[0] == COL_NAME and COLUMNS.index(COL_UNIT) < COLUMNS.index(COL_QTY)


def _editor_args(monkeypatch, tmp=None):
    """מריץ את האפליקציה ותופס את הארגומנטים שנשלחים אל st.data_editor של הסל."""
    captured = {}
    real = st.data_editor

    def spy(*args, **kwargs):
        captured.update(kwargs)
        return real(*args, **kwargs)

    monkeypatch.setattr(st, "data_editor", spy)
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    return at, captured


def test_table_uses_the_column_order_and_pins_the_product_column(monkeypatch):
    at, kwargs = _editor_args(monkeypatch)
    assert kwargs["column_order"] == build_basket.TABLE_ORDER
    name_config = kwargs["column_config"][COL_NAME]
    assert name_config["pinned"] is True
    assert not any(kwargs["column_config"][c].get("pinned") for c in COLUMNS if c != COL_NAME)


def test_price_headers_and_hints_of_the_existing_table_are_kept(monkeypatch):
    at, kwargs = _editor_args(monkeypatch)
    cfg = kwargs["column_config"]
    for col in (COL_BUY, COL_SELL):
        assert cfg[col]["label"] == col  # הכותרות לא שונו
        assert "ליחידה" in cfg[col]["help"]  # הרמזים של הקיימים נשארו


def test_layout_stays_the_same_with_a_weight_product(monkeypatch):
    at, kwargs = _editor_args(monkeypatch)
    at.button(key="build_demo").click().run()
    form = lambda kind, label: next(w for w in kind if w.label == label and w.key.startswith("row_form_"))
    form(at.selectbox, COL_UNIT).set_value("ק\"ג").run()  # מוצר ראשון (לחם) נמכר עכשיו לפי משקל
    at.button(key="row_form_save").click().run()
    df = at.session_state["basket_df"]
    assert not at.exception and df[COL_UNIT].iloc[0] == "ק\"ג" and list(df.columns) == COLUMNS
    assert kwargs["column_order"] == build_basket.TABLE_ORDER and kwargs["column_config"][COL_NAME]["pinned"] is True


def test_basket_with_unit_and_weight_products_still_works():
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.button(key="build_demo").click().run()
    df = at.session_state["basket_df"]
    assert not at.exception and list(df.columns) == COLUMNS  # סדר הנתונים ופורמט הסל השמור לא השתנו
    assert isinstance(df, pd.DataFrame) and len(df) == 3
