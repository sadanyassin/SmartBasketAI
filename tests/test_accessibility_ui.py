"""נגישות: עריכת הסל בשדות רגילים, וניגודיות של תגי הוודאות."""
import re
from pathlib import Path

from streamlit.testing.v1 import AppTest

from core.basket_io import COL_BUY, COL_NAME, COL_QTY, COLUMNS
from frontend.ui.components import CSS

APP = str(Path(__file__).resolve().parent.parent / "frontend" / "app.py")


def _app(demo=True):
    at = AppTest.from_file(APP, default_timeout=60).run()
    return at.button(key="build_demo").click().run() if demo else at


def _field(kind, label):
    return next(w for w in kind if w.label == label and w.key.startswith("row_form_"))


def _pick(at):
    return next(w for w in at.selectbox if w.label == "מוצר לעריכה")


def test_form_shows_the_first_product_after_a_basket_is_loaded():
    at = _app(demo=False)
    empty_key = _pick(at).key
    at.button(key="build_demo").click().run()
    # מפתח חדש = הדפדפן בונה את השדה מחדש, ולא משאיר בו את הכיתוב הישן "מוצר חדש"
    assert _pick(at).key != empty_key and _pick(at).value == 0
    assert _field(at.text_input, COL_NAME).value == "לחם"


def test_every_table_column_has_a_labelled_field():
    at = _app()
    labels = {w.label for kind in (at.text_input, at.number_input, at.selectbox) for w in kind
              if w.key and w.key.startswith("row_form_")}
    assert set(COLUMNS) <= labels


def test_edit_a_product_without_the_table():
    at = _app()
    _pick(at).set_value(1).run()
    _field(at.number_input, COL_QTY).set_value(5.0).run()
    at.button(key="row_form_save").click().run()
    df = at.session_state["basket_df"]
    assert not at.exception and list(df[COL_NAME]) == ["לחם", "חלב", "עגבניות"] and list(df[COL_QTY]) == [1, 5, 2]
    assert any("השינויים נשמרו" in s.value for s in at.success)


def test_add_and_delete_a_product_without_the_table():
    at = _app(demo=False)
    _field(at.text_input, COL_NAME).set_value("גבינה").run()
    at.button(key="row_form_save").click().run()
    df = at.session_state["basket_df"]
    assert not at.exception and list(df[COL_NAME]) == ["גבינה"] and df[COL_BUY].isna().all()  # מחיר חסר נשאר חסר
    at.button(key="row_form_delete").click().run()
    assert not at.exception and len(at.session_state["basket_df"]) == 0


def test_product_without_a_name_is_not_saved():
    at = _app()
    before = at.session_state["basket_df"].copy()
    _field(at.text_input, COL_NAME).set_value("  ").run()
    at.button(key="row_form_save").click().run()
    assert any("שם" in e.value for e in at.error) and at.session_state["basket_df"].equals(before)


def _luminance(color):
    parts = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (p / 12.92 if p <= 0.03928 else ((p + 0.055) / 1.055) ** 2.4 for p in parts)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def test_certainty_chips_have_enough_contrast():
    for name in ("chip-estimate", "chip-demo"):
        color = re.search(rf"\.{name} {{ color:(#\w{{6}})", CSS).group(1)
        assert 1.05 / (_luminance(color) + 0.05) >= 4.5
