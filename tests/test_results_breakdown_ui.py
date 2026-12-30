"""בדיקות ממשק לאזור "איך מתקבל הרווח?" במסך התוצאות (AppTest).

הערכים הצפויים לסל ההדגמה (Stitch) חושבו קודם בנפרד: אשראי 1.5% + 0.50 -> 10.60 / 3.22 / 1.06 / 6.32,
מזומן -> 10.60 / 3.22 / 0.00 / 7.38.
"""
from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parent.parent / "frontend" / "app.py")


def _run_demo(method="מזומן"):
    at = AppTest.from_file(APP, default_timeout=60).run()
    next(b for b in at.button if b.label == "טעינת סל הדגמה").click().run()
    if method == "אשראי":
        next(r for r in at.radio if r.label == "אמצעי תשלום של העסקה").set_value("אשראי").run()
    assert not at.exception
    return at


def _table(at):
    return next(m.value for m in at.markdown if "פחות: תוספת עלות עקב פחת" in m.value)


def _all_text(at):
    return "\n".join([s.value for s in at.subheader] + [m.value for m in at.markdown]
                     + [c.value for c in at.caption])


def test_section_and_four_rows_are_shown():
    at = _run_demo("אשראי")
    assert "איך מתקבל הרווח?" in [s.value for s in at.subheader]
    table = _table(at)
    for row in ("רווח לפני פחת ועמלות", "תוספת עלות עקב פחת (משוערת)", "עמלת אשראי", "רווח תרומתי משוער"):
        assert row in table


def test_credit_values_match_the_computed_result():
    table = _table(_run_demo("אשראי"))
    assert "| 10.60 ₪ |" in table
    assert "פחות: תוספת עלות עקב פחת (משוערת) | 3.22 ₪ |" in table
    assert "פחות: עמלת אשראי | 1.06 ₪ |" in table
    assert "**6.32 ₪**" in table
    assert "−" not in table  # הכיוון מסומן במילים, לא בסימן שמתהפך ב-RTL


def test_cash_shows_no_fee_and_no_negative_zero():
    table = _table(_run_demo("מזומן"))
    assert "(מזומן: אין עמלה) | 0.00 ₪" in table
    assert "−0.00" not in table
    assert "**7.38 ₪**" in table


def test_text_explains_spoilage_not_deducted_twice_and_not_net_profit():
    text = _all_text(_run_demo("אשראי"))
    assert "ואינו נגרע פעם נוספת" in text
    assert "אינו רווח נקי" in text
    assert "לא כולל שכירות" in text or "אינו כולל שכירות" in text


def test_existing_cards_are_kept():
    text = _all_text(_run_demo("אשראי"))
    assert "עמלת אשראי" in text and "עלות מתואמת לפחת" in text and "נקודת איזון" in text


def test_no_breakdown_when_basket_is_empty_or_invalid():
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    assert "איך מתקבל הרווח?" not in [s.value for s in at.subheader]
