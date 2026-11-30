from pathlib import Path

from streamlit.testing.v1 import AppTest

from ui import accessibility

APP = str(Path(__file__).resolve().parent.parent / "app.py")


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
