"""בדיקות לדף הבית (AppTest): תוכן, דוגמת ההמחשה והכפתור "בניית סל חדש".

הערכים של סל ההדגמה (אשראי 1.5% + 0.50 ₪) חושבו קודם בנפרד: 37.00 / 29.62 / 1.06 / 6.32, איזון 30.58.
"""
from pathlib import Path

from streamlit.testing.v1 import AppTest

from frontend.ui.components import money
from frontend.ui.home import demo_example

APP = str(Path(__file__).resolve().parent.parent / "frontend" / "app.py")
CONFIRM_TEXT = "בניית סל חדש תמחק"


def _app():
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    return at


def _with_demo_basket():
    at = _app()
    next(b for b in at.button if b.label == "טעינת סל הדגמה").click().run()
    assert not at.exception
    assert len(at.session_state["last_edited_df"]) == 3
    return at


def _home_text(at) -> str:
    return "\n".join([m.value for m in at.markdown] + [i.value for i in at.info])


def _confirm_warning(at):
    return [w.value for w in at.warning if CONFIRM_TEXT in w.value]


def test_demo_example_matches_existing_calculation():
    basket, r = demo_example()
    assert [money(v) for v in (r.revenue, r.cost, r.fee, r.profit, r.break_even)] == \
        ["37.00 ₪", "29.62 ₪", "1.06 ₪", "6.32 ₪", "30.58 ₪"]
    assert len(basket.items) == 3


def test_page_shows_title_audience_problem_and_outcomes():
    text = _home_text(_app())
    assert "כמה באמת נשאר לכם מסל קנייה אחד?" in text
    assert "בעלי מכולות" in text and "עסקים קמעונאיים קטנים" in text
    assert "איזו בעיה היא פותרת" in text
    for word in ("מחיר הקנייה", "מחיר המכירה", "הפחת", "עמלת האשראי"):
        assert word in text
    for section in ("מה מקבלים מהאפליקציה", "רווח תרומתי משוער", "נקודת איזון", "הגורמים שמשפיעים על הרווח"):
        assert section in text


def test_three_steps_are_shown_in_order():
    text = _home_text(_app())
    positions = [text.index(s) for s in ("שלב 1: בונים סל", "שלב 2: משנים תרחיש", "שלב 3: רואים תוצאות")]
    assert positions == sorted(positions)


def test_example_numbers_come_from_the_calculation_and_are_marked_demo():
    text = _home_text(_app())
    _, r = demo_example()
    for value in (r.revenue, r.cost, r.fee, r.profit, r.break_even):
        assert money(value) in text
    assert "הדגמה" in text


def test_contribution_is_never_presented_as_net_profit():
    text = _home_text(_app())
    assert "אינה רווח נקי" in text
    assert "שכירות, שכר ומסים" in text
    start = 0
    while (i := text.find("רווח נקי", start)) != -1:  # כל אזכור חייב להיות בשלילה
        assert "לא " in text[max(0, i - 8):i] or "אינה " in text[max(0, i - 8):i], text[max(0, i - 30):i + 10]
        start = i + 1


def test_empty_basket_is_replaced_without_asking():
    at = _app()
    at.button(key="home_new_basket").click().run()
    assert not at.exception
    assert not _confirm_warning(at)
    assert len(at.session_state["basket_df"]) == 0
    assert any("הסל החדש מוכן" in s.value for s in at.success)


def test_existing_basket_is_not_deleted_without_confirmation():
    at = _with_demo_basket()
    at.button(key="home_new_basket").click().run()
    assert not at.exception
    assert _confirm_warning(at)
    assert len(at.session_state["last_edited_df"]) == 3  # הסל עדיין שלם
    assert len(at.session_state["basket_df"]) == 3
    assert at.button(key="home_new_basket_yes") is not None and at.button(key="home_new_basket_no") is not None


def test_confirm_deletes_the_basket():
    at = _with_demo_basket()
    at.button(key="home_new_basket").click().run()
    at.button(key="home_new_basket_yes").click().run()
    assert not at.exception
    assert len(at.session_state["basket_df"]) == 0
    assert not _confirm_warning(at)
    assert any("הסל החדש מוכן" in s.value for s in at.success)
    at.run()  # הודעת ההצלחה מוצגת פעם אחת בלבד, ולא נשארת בהרצות הבאות
    assert not any("הסל החדש מוכן" in s.value for s in at.success)


def test_cancel_keeps_the_basket():
    at = _with_demo_basket()
    at.button(key="home_new_basket").click().run()
    at.button(key="home_new_basket_no").click().run()
    assert not at.exception
    assert not _confirm_warning(at)
    assert len(at.session_state["basket_df"]) == 3
    assert len(at.session_state["last_edited_df"]) == 3


def test_other_tabs_are_unchanged():
    at = _app()
    assert [t.label for t in at.tabs] == ["דף ראשי", "בניית סל", "תוצאות וסימולציה", "ספקים", "תכנון מס",
                                          "הסבר AI", "הצהרת נגישות"]
