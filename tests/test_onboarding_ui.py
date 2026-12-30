"""בדיקות למסלול ההתנסות: כפתור "נסו עם סל הדגמה", הפונקציה המשותפת, והאישור לפני החלפת סל קיים.

ערכי סל ההדגמה (מזומן): הכנסות 37.00, עלות 29.62, רווח 7.38. באשראי 1.5% + 0.50: רווח 6.32.
"""
from pathlib import Path

from streamlit.testing.v1 import AppTest

from frontend.ui import home
from frontend.ui.build_basket import DEMO_BASKET_NAMES, demo_basket_df

APP = str(Path(__file__).resolve().parent.parent / "frontend" / "app.py")
WARN_DEMO = "טעינת סל ההדגמה תחליף אותם"


def _app():
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    return at


def _names(df) -> list[str]:
    return [str(n) for n in df["מוצר"]]


def _with_one_product():
    """סל קיים של מוצר אחד (לחם), שנבנה דרך לשונית בניית הסל."""
    at = _app()
    at.multiselect(key=f"pick_{at.session_state['editor_ver']}").set_value(["לחם"]).run()
    next(b for b in at.button if b.label == "הוספה לסל").click().run()
    assert not at.exception
    assert _names(at.session_state["last_edited_df"]) == ["לחם"]
    return at


def _warnings(at, text=WARN_DEMO):
    return [w.value for w in at.warning if text in w.value]


def test_demo_basket_function_is_the_single_source():
    df = demo_basket_df()
    assert _names(df) == DEMO_BASKET_NAMES
    assert list(df["כמות"]) == [1, 2, 2]
    basket, result = home.demo_example()  # דוגמת דף הבית נבנית מאותו סל
    assert [i.name for i in basket.items] == DEMO_BASKET_NAMES
    assert float(result.revenue) == 37.0


def test_home_example_uses_the_shared_function(monkeypatch):
    one = demo_basket_df().iloc[[0]]  # לחם בלבד
    monkeypatch.setattr(home, "demo_basket_df", lambda catalog=None: one)
    basket, _ = home.demo_example()
    assert [i.name for i in basket.items] == ["לחם"]


def test_home_has_a_prominent_demo_button():
    at = _app()
    button = at.button(key="home_demo")
    assert button.label == "נסו עם סל הדגמה"
    assert button.proto.type == "primary"
    assert at.button(key="home_new_basket").label == "בניית סל חדש"


def test_demo_button_loads_the_demo_basket_when_empty():
    at = _app()
    at.button(key="home_demo").click().run()
    assert not at.exception
    assert not _warnings(at)
    assert _names(at.session_state["basket_df"]) == DEMO_BASKET_NAMES
    assert any("סל ההדגמה נטען" in s.value for s in at.success)


def test_calculations_after_loading_the_demo_are_unchanged():
    at = _app()
    at.button(key="home_demo").click().run()
    base = at.session_state["scenario_payload"]["base"]
    assert (base["revenue"], base["cost"], base["fee"], base["profit"]) == (37.0, 29.62, 0.0, 7.38)


def test_existing_basket_is_kept_until_the_user_confirms_on_home():
    at = _with_one_product()
    at.button(key="home_demo").click().run()
    assert _warnings(at)
    assert _names(at.session_state["last_edited_df"]) == ["לחם"]  # עדיין לא הוחלף
    assert _names(at.session_state["basket_df"]) == ["לחם"]


def test_cancel_on_home_keeps_the_basket():
    at = _with_one_product()
    at.button(key="home_demo").click().run()
    at.button(key="home_demo_no").click().run()
    assert not at.exception
    assert not _warnings(at)
    assert _names(at.session_state["basket_df"]) == ["לחם"]
    assert _names(at.session_state["last_edited_df"]) == ["לחם"]


def test_confirm_on_home_replaces_the_basket_with_the_demo():
    at = _with_one_product()
    at.button(key="home_demo").click().run()
    at.button(key="home_demo_yes").click().run()
    assert not at.exception
    assert not _warnings(at)
    assert _names(at.session_state["basket_df"]) == DEMO_BASKET_NAMES
    assert any("סל ההדגמה נטען" in s.value for s in at.success)


def test_build_tab_demo_button_asks_before_replacing():
    at = _with_one_product()
    at.button(key="build_demo").click().run()
    assert _warnings(at)
    assert _names(at.session_state["last_edited_df"]) == ["לחם"]
    at.button(key="build_demo_no").click().run()
    assert not _warnings(at)
    assert _names(at.session_state["basket_df"]) == ["לחם"]


def test_build_tab_demo_button_confirm_replaces():
    at = _with_one_product()
    at.button(key="build_demo").click().run()
    at.button(key="build_demo_yes").click().run()
    assert not at.exception
    assert _names(at.session_state["basket_df"]) == DEMO_BASKET_NAMES


def test_build_tab_demo_button_loads_immediately_when_empty():
    at = _app()
    next(b for b in at.button if b.label == "טעינת סל הדגמה").click().run()
    assert not at.exception
    assert not _warnings(at)
    assert _names(at.session_state["basket_df"]) == DEMO_BASKET_NAMES


def test_only_one_confirmation_is_shown_at_a_time():
    at = _with_one_product()
    at.button(key="home_demo").click().run()
    at.button(key="home_new_basket").click().run()
    assert not _warnings(at)  # האזהרה של ההדגמה הוחלפה באזהרה של "סל חדש"
    assert _warnings(at, "בניית סל חדש תמחק")
    assert _names(at.session_state["basket_df"]) == ["לחם"]
