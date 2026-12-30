from pathlib import Path

from streamlit.testing.v1 import AppTest

from frontend.ui import accessibility, components

APP = str(Path(__file__).resolve().parent.parent / "frontend" / "app.py")


def _page_text():
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    parts = [h.value for h in at.header] + [s.value for s in at.subheader]
    parts += [m.value for m in at.markdown] + [i.value for i in at.info]
    return "\n".join(parts), at


def test_accessibility_tab_exists_and_has_required_sections():
    text, at = _page_text()
    assert "הצהרת נגישות" in [t.label for t in at.tabs]
    for section in ("מאמצי הנגישות שלנו", "אפשרויות שימוש נגישות", "מגבלות ידועות", "יצירת קשר בנושאי נגישות"):
        assert section in text


def test_no_unverified_compliance_claims():
    text, _ = _page_text()
    assert "עומדת בתקן" not in text.replace("איננו טוענים שהאפליקציה עומדת בתקן", "")
    assert "לא נבדקה נגישות באופן מקצועי" in text


def test_no_invented_contact_details():
    assert accessibility.CONTACT_DETAILS is None
    _, at = _page_text()
    tab = next(t for t in at.tabs if t.label == "הצהרת נגישות")  # ה-CSS הכללי מכיל כתובות, לכן בודקים רק את הלשונית
    contact = "\n".join([m.value for m in tab.markdown] + [i.value for i in tab.info])
    assert "@" not in contact and "mailto" not in contact and "http" not in contact


def _demo():
    at = AppTest.from_file(APP, default_timeout=60).run()
    next(b for b in at.button if b.label == "טעינת סל הדגמה").click().run()
    assert not at.exception
    return at


def _summary(at):
    return next(m.value for m in at.markdown if "תיאור הגרף במילים" in m.value)


def test_page_language_is_set_to_hebrew():
    assert "document.documentElement.lang = 'he'" in components.LANG_SCRIPT
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert any(components.LANG_SCRIPT in h.proto.body for h in at.get("html"))


def test_captions_use_dark_grey():
    assert '[data-testid="stCaptionContainer"] p { color:#57615c !important' in components.CSS


def test_chart_has_text_summary_with_the_same_values():
    text = _summary(_demo())
    assert "הכנסות: בבסיס 37.00 ₪, בחלופה 37.00 ₪" in text
    assert "בבסיס רווח של 7.38 ₪, בחלופה רווח של 7.38 ₪" in text


def test_chart_summary_follows_the_simulation_and_says_loss_in_words():
    at = _demo()
    at.slider(key="sim_price").set_value(-30).run()
    text = _summary(at)
    assert "בחלופה הפסד של 3.72 ₪" in text
    assert "-3.72" not in text


def test_statement_lists_alternatives():
    text, _ = _page_text()
    assert "מה לא הונגש ומה אפשר לעשות במקום" in text
    assert "עריכת הסל בשדות רגילים" in text  # החלופה לטבלה
