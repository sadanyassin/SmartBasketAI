"""בדיקות לניווט בין לשוניות מתוך כפתורים: המעבר, שמירת נתוני הסל, ושלא מופעלת קריאת AI."""
import sys
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from frontend.ui import navigation
from frontend.ui.navigation import TAB_AI, TAB_BUILD, TAB_HOME, TAB_KEY, TAB_LABELS, TAB_RESULTS

APP = str(Path(__file__).resolve().parent.parent / "frontend" / "app.py")
sys.path.insert(0, str(Path(__file__).resolve().parent))


def _app():
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    return at


def _click(at, key):
    at.button(key=key).click().run()
    assert not at.exception
    return at


def _load_demo(at):
    return _click(at, "results_demo")  # מכוון לסל ריק, וטוען את סל ההדגמה


def _warnings(at):
    return [w.value for w in at.warning]


# ---------- הגדרת הלשוניות ----------

def test_the_seven_tabs_keep_their_names_and_order():
    assert TAB_LABELS == ["דף ראשי", "בניית סל", "תוצאות וסימולציה", "ספקים", "תכנון מס", "הסבר AI",
                          "הצהרת נגישות"]


def test_tab_icons_match_the_number_of_tabs():
    from frontend.ui.advice_tabs import TAB_ICONS
    assert len(TAB_ICONS) == len(TAB_LABELS)


def test_default_tab_is_home():
    assert _app().session_state[TAB_KEY] == TAB_HOME


def test_go_to_rejects_an_unknown_tab():
    with pytest.raises(ValueError):
        navigation.go_to("לא קיימת")


# ---------- כפתורי מעבר ----------

def test_home_buttons_switch_tabs():
    assert _click(_app(), "home_go_build").session_state[TAB_KEY] == TAB_BUILD
    assert _click(_app(), "home_go_results").session_state[TAB_KEY] == TAB_RESULTS


def test_results_back_button_returns_to_build():
    assert _click(_app(), "results_go_build").session_state[TAB_KEY] == TAB_BUILD


def test_build_tab_offers_results_only_for_a_valid_basket():
    at = _app()
    assert not any(b.key == "build_go_results" for b in at.button)  # סל ריק
    _load_demo(at)
    assert any(b.key == "build_go_results" for b in at.button)       # סל תקין


def test_build_tab_hides_results_button_for_an_invalid_basket():
    from test_empty_state_ui import _invalid_basket
    assert not any(b.key == "build_go_results" for b in _invalid_basket().button)


def test_build_to_results_and_back_keeps_the_basket():
    at = _app()
    _load_demo(at)
    before = at.session_state["scenario_payload"]["base"]
    rows_before = len(at.session_state["last_edited_df"])

    _click(at, "build_go_results")
    assert at.session_state[TAB_KEY] == TAB_RESULTS
    _click(at, "results_go_build")
    assert at.session_state[TAB_KEY] == TAB_BUILD

    assert len(at.session_state["last_edited_df"]) == rows_before == 3
    assert at.session_state["scenario_payload"]["base"] == before
    assert before["profit"] == 7.38  # החישוב לא השתנה


def test_navigation_does_not_call_the_ai(monkeypatch):
    """ניווט לא קורא ל-AI: הפונקציה שפונה למודל נחסמת, ואם תיקרא הבדיקה נכשלת."""
    from frontend import api_client

    def _forbidden(*args, **kwargs):
        raise AssertionError("הניווט קרא ל-AI")

    monkeypatch.setattr(api_client, "explain", _forbidden)
    at = _app()
    _load_demo(at)
    _click(at, "build_go_results")
    _click(at, "results_go_build")
    _click(at, "home_go_results")
    assert "ai_result" not in at.session_state  # נשמר רק אחרי לחיצה על "הסבר את התוצאה"


def test_navigation_keeps_a_pending_replace_confirmation():
    """אישור ממתין לפני החלפת סל לא מתבצע ולא נמחק בגלל מעבר לשונית."""
    at = _app()
    _load_demo(at)
    _click(at, "home_demo")  # כבר יש סל, ולכן מופיעה אזהרה
    assert any("טעינת סל ההדגמה תחליף" in w for w in _warnings(at))
    _click(at, "home_go_build")
    assert at.session_state[TAB_KEY] == TAB_BUILD
    assert at.session_state["scenario_payload"]["base"]["profit"] == 7.38


# ---------- שיפורי ענפים 1 ו-2 ----------

def test_branch_1_and_2_features_still_work():
    at = _app()
    assert any("עדיין אין סל להציג" in i.value for i in at.info)       # ענף 2
    _load_demo(at)
    _click(at, "home_demo")                                             # ענף 1: אישור לפני החלפה
    assert any("טעינת סל ההדגמה תחליף" in w for w in _warnings(at))
    _click(at, "home_demo_no")
    assert at.session_state["scenario_payload"]["base"]["profit"] == 7.38
    assert TAB_AI in TAB_LABELS
