"""בדיקות להודעות כשאין סל: בניית סל, תוצאות ולשונית AI, וההבחנה בין סל ריק לסל עם נתונים שגויים."""
from pathlib import Path

from streamlit.testing.v1 import AppTest

from frontend.ui.build_basket import demo_basket_df

APP = str(Path(__file__).resolve().parent.parent / "frontend" / "app.py")
COL_BUY = "מחיר קנייה (₪)"


def _app():
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    return at


def _invalid_basket():
    """סל עם מוצר אחד ללא מחיר קנייה: יש בו נתונים, אבל הם לא תקינים."""
    at = _app()
    df = demo_basket_df().iloc[[0]].copy()
    df[COL_BUY] = None
    at.session_state["basket_df"] = df
    at.run()
    assert not at.exception
    return at


def _infos(at):
    return [i.value for i in at.info]


def _warnings(at):
    return [w.value for w in at.warning]


def _button(at, key):
    return next((b for b in at.button if b.key == key), None)


# ---------- בניית סל ----------

def test_build_tab_explains_how_to_start_when_basket_is_empty():
    hint = next(i for i in _infos(_app()) if "איך מתחילים?" in i)
    assert "הוספה לסל" in hint and "טעינת סל הדגמה" in hint


def test_build_tab_hint_disappears_when_the_basket_has_products():
    at = _app()
    next(b for b in at.button if b.label == "טעינת סל הדגמה").click().run()
    assert not any("איך מתחילים?" in i for i in _infos(at))


def test_build_tab_hint_is_hidden_when_a_row_exists_even_if_invalid():
    assert not any("איך מתחילים?" in i for i in _infos(_invalid_basket()))


# ---------- תוצאות ----------

def test_results_tab_gives_friendly_guidance_for_an_empty_basket():
    at = _app()
    guidance = next(i for i in _infos(at) if "עדיין אין סל להציג" in i)
    assert "בניית סל" in guidance and "דוגמה מוכנה" in guidance
    assert not any("אי אפשר להציג תוצאות" in w for w in _warnings(at))  # לא הודעת שגיאה
    assert not any("הסל ריק" in m.value for m in at.markdown)
    assert not any("יש להשלים או לתקן" in w for w in _warnings(at))  # גם לא בלשונית בניית הסל
    assert _button(at, "results_demo").label == "נסו עם סל הדגמה"


def test_results_demo_button_shows_results_immediately():
    at = _app()
    _button(at, "results_demo").click().run()
    assert not at.exception
    assert not any("עדיין אין סל להציג" in i for i in _infos(at))
    assert "תרחיש בסיס" in [s.value for s in at.subheader]
    assert at.session_state["scenario_payload"]["base"]["profit"] == 7.38  # החישוב לא השתנה


def test_invalid_basket_keeps_the_detailed_errors():
    at = _invalid_basket()
    assert any("אי אפשר להציג תוצאות" in w for w in _warnings(at))
    assert any("חסר מחיר קנייה" in m.value for m in at.markdown)
    assert not any("עדיין אין סל להציג" in i for i in _infos(at))
    assert _button(at, "results_demo") is None


# ---------- לשונית AI ----------

def test_ai_tab_explains_it_needs_a_basket_first():
    at = _app()
    text = next(i for i in _infos(at) if "ההסבר מחכה לסל" in i)
    assert "תוצאות החישוב של הסל" in text and "להזין מוצרים" in text
    assert _button(at, "ai_demo").label == "נסו עם סל הדגמה"


def test_ai_tab_distinguishes_invalid_basket_from_empty():
    at = _invalid_basket()
    assert any("נתונים שחסרים או שגויים" in w for w in _warnings(at))
    assert not any("ההסבר מחכה לסל" in i for i in _infos(at))
    assert _button(at, "ai_demo") is None


def test_ai_demo_button_enables_the_explanation_button():
    at = _app()
    _button(at, "ai_demo").click().run()
    assert not at.exception
    assert any(b.label == "הסבר את התוצאה" for b in at.button)  # רק מוצג: לא לוחצים, אין קריאה ל-AI
    assert not any("ההסבר מחכה לסל" in i for i in _infos(at))


# ---------- שיפורי ענף 1 ממשיכים לעבוד ----------

def test_onboarding_from_branch_1_still_works_from_the_empty_state():
    at = _app()
    _button(at, "results_demo").click().run()
    at.button(key="home_demo").click().run()  # כבר יש סל, ולכן נדרש אישור ולא דורסים בשקט
    assert any("טעינת סל ההדגמה תחליף אותם" in w for w in _warnings(at))
    at.button(key="home_demo_no").click().run()
    assert at.session_state["scenario_payload"]["base"]["profit"] == 7.38
