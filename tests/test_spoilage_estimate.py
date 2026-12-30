"""אומדן שיעור פחת מנתוני עבר: החישוב, ה-API, ההחלה על הסל רק אחרי אישור, ושהנוסחאות והספירה לא השתנו."""
import ast
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

from backend import main
from core.basket_io import COL_NAME, COL_QTY, COL_SPOIL, COL_SPOIL_TAG, COLUMNS, df_to_items
from core.calculations import compute, round2
from core.models import CASH, CREDIT, UNIT_GRAM, UNIT_KG, UNIT_PIECE, Basket, BasketItem, PaymentTerms
from core.spoilage import BLOCKED_100, SpoilageRecord, estimate_spoilage, validate_records
from frontend import api_client as api
from frontend.ui import saved_baskets

APP = str(Path(__file__).resolve().parent.parent / "frontend" / "app.py")
ROOT = Path(__file__).resolve().parent.parent
D = Decimal


def rec(purchased, discarded, unit=UNIT_PIECE):
    f = lambda x: None if x is None else D(str(x))
    return SpoilageRecord(f(purchased), f(discarded), unit)


# ----- החישוב -----

def test_rate_is_discarded_divided_by_purchased():
    e = estimate_spoilage([rec(40, 5)])
    assert e.rate == D("0.1250") and e.applicable and e.blocked_reason is None
    assert (e.purchased, e.discarded, e.unit, e.count) == (D(40), D(5), UNIT_PIECE, 1)


def test_rate_matches_the_existing_cost_formula_per_sold_unit():
    """קונים 40 וזורקים 5: נמכרות 35, ועלות יחידה שנמכרה C*40/35 = C/(1-d) כפי שהנוסחה הקיימת מחשבת."""
    d = estimate_spoilage([rec(40, 5)]).rate
    cost = D("6")
    assert cost * 40 / 35 == cost / (1 - d)


def test_periods_are_weighted_not_averaged():
    e = estimate_spoilage([rec(10, 5), rec(90, 0)])  # ממוצע של אחוזים היה 25%, והאמיתי 5 מתוך 100
    assert e.rate == D("0.0500") and e.count == 2


def test_kg_and_grams_are_combined_in_kg():
    e = estimate_spoilage([rec(5, 0.5, UNIT_KG), rec(500, 50, UNIT_GRAM)])
    assert (e.purchased, e.discarded, e.unit, e.rate) == (D("5.5"), D("0.55"), UNIT_KG, D("0.1000"))
    assert estimate_spoilage([rec(500, 50, UNIT_GRAM)]).rate == estimate_spoilage([rec(0.5, 0.05, UNIT_KG)]).rate


def test_fractions_are_allowed_by_weight_only():
    assert estimate_spoilage([rec(2.5, 0.25, UNIT_KG)]).rate == D("0.1000")
    errors = validate_records([rec(2.5, 1, UNIT_PIECE)])
    assert len(errors) == 1 and "מספר שלם" in errors[0]


def test_nothing_discarded_is_a_valid_zero_rate():
    e = estimate_spoilage([rec(30, 0)])
    assert e.rate == D("0.0000") and e.applicable


# ----- נתונים חסרים ושגויים -----

@pytest.mark.parametrize("records, message", [
    ([], "לפחות רישום אחד"),
    ([rec(None, 1)], "חסרה הכמות שנרכשה"),
    ([rec(10, None)], "חסרה הכמות שנזרקה"),
    ([rec(0, 0)], "גדולה מאפס"),                      # כמות אפס: אין חלוקה באפס
    ([rec(-5, 0)], "גדולה מאפס"),
    ([rec(10, -1)], "לא יכולה להיות שלילית"),
    ([rec(10, 11)], "גדולה מהכמות שנרכשה"),
    ([rec(10, 1, "ליטר")], "יחידת המידה"),
    ([rec(10, 1, UNIT_PIECE), rec(2, 1, UNIT_KG)], "אי אפשר לשלב"),
])
def test_missing_or_invalid_records_never_produce_an_estimate(records, message):
    errors = validate_records(records)
    assert errors and any(message in e for e in errors)
    with pytest.raises(ValueError):
        estimate_spoilage(records)


def test_not_a_number_is_rejected():
    for bad in (D("NaN"), D("Infinity")):
        assert validate_records([SpoilageRecord(bad, D(1))])
        assert validate_records([SpoilageRecord(D(10), bad)])


# ----- פחת של 100% -----

def test_full_loss_is_a_valid_history_but_cannot_be_applied():
    e = estimate_spoilage([rec(10, 10)])
    assert e.rate == D("1.0000") and not e.applicable and e.blocked_reason == BLOCKED_100
    assert "100%" in BLOCKED_100 and "אינה מוגדרת" in BLOCKED_100


def test_a_rate_that_rounds_up_to_100_percent_is_blocked_like_what_is_shown():
    assert not estimate_spoilage([rec(10000, 9999.97, UNIT_KG)]).applicable  # 99.9997% מוצג ומוחל כ-100.00%
    assert estimate_spoilage([rec(10000, 9999)]).applicable                  # 99.99% עדיין מוגדר בנוסחה


def test_the_existing_formula_really_is_undefined_at_100_percent():
    item = BasketItem("מוצר", D("5"), D("8"), D(1), D(1))
    with pytest.raises(ValueError):
        compute(Basket([item]))


# ----- ה-API: בלי מצב, בלי מסד -----

def post(records):
    return TestClient(main.app).post("/spoilage/estimate", json={"records": records})


def test_api_returns_the_estimate_with_exact_strings():
    body = post([{"purchased": "40", "discarded": "5", "unit": "יחידה"}]).json()
    e = body["estimate"]
    assert body["errors"] == [] and (e["rate"], e["rate_pct"], e["applicable"], e["count"]) == ("0.1250", "12.5000", True, 1)
    assert api.spoilage_estimate([{"purchased": D(40), "discarded": D(5), "unit": UNIT_PIECE}])["estimate"]["rate"] == "0.1250"


def test_api_returns_hebrew_errors_for_bad_data():
    body = post([{"purchased": "10", "discarded": "20", "unit": UNIT_KG}]).json()
    assert body["estimate"] is None and "גדולה מהכמות שנרכשה" in body["errors"][0]
    assert post([{"discarded": "1"}]).json()["errors"]
    assert post([]).json()["errors"]


@pytest.mark.parametrize("value", ["NaN", "Infinity", "abc"])
def test_api_rejects_non_numbers(value):
    response = post([{"purchased": value, "discarded": "1", "unit": UNIT_KG}])
    assert response.status_code == 422 or response.json()["estimate"] is None


def test_api_caps_the_number_of_records():
    assert post([{"purchased": "1", "discarded": "0", "unit": UNIT_PIECE}] * 201).status_code == 422


def test_estimate_never_touches_storage_or_the_ai(monkeypatch):
    def forbidden(*a, **k):
        raise AssertionError("אומדן הפחת אסור שיפנה למסד נתונים או ל-AI")
    monkeypatch.setattr(main, "_storage", forbidden)
    monkeypatch.setattr(main, "explain", forbidden)
    assert post([{"purchased": "40", "discarded": "5", "unit": UNIT_PIECE}]).json()["estimate"]["rate"] == "0.1250"


def test_frontend_module_does_not_calculate_the_estimate():
    tree = ast.parse((ROOT / "frontend" / "ui" / "spoilage_estimator.py").read_text(encoding="utf-8"))
    imported = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert "core.spoilage" not in imported and not any((m or "").startswith("backend") for m in imported)


# ----- אין ספירה כפולה ואין שינוי בנוסחאות -----

def test_applying_the_estimate_replaces_the_spoilage_and_gives_the_existing_result():
    base = Basket([BasketItem("עגבניות", D("6"), D("9"), D(2), D("0.2"))], PaymentTerms(CREDIT, D("0.015"), D("0.5")))
    assert round2(compute(base).profit) == D("2.23")  # מקרה הייחוס בנוסחאות, ללא שינוי
    base.items[0].spoilage = estimate_spoilage([rec(40, 5)]).rate  # 12.5% במקום 20%, לא ועוד 12.5%
    result = compute(base)
    assert round2(result.cost) == round2(D("6") / D("0.875") * 2)
    assert result.profit == result.revenue - result.cost - result.fee
    assert result.spoilage_loss == result.cost - D("6") * 2  # הפירוק בלבד, לא קנס נוסף


# ----- המסך: אישור, החלה ושמירת הסל -----

def _app():
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    return at.button(key="build_demo").click().run()


def _field(at, kind, label):
    return next(w for w in getattr(at, kind) if w.label == label)


def _button(at, label):
    return next(b for b in at.button if b.label == label)


def _add(at, purchased, discarded, unit=UNIT_PIECE, pick=2):
    next(w for w in at.selectbox if w.label == "מוצר לאומדן פחת").set_value(pick).run()
    _field(at, "number_input", "כמות שנרכשה").set_value(purchased)
    _field(at, "number_input", "כמות שנזרקה").set_value(discarded)
    _field(at, "selectbox", "יחידת מידה של שתי הכמויות").set_value(unit)
    _button(at, "הוספת רישום").click().run()
    assert not at.exception


def _metric(at):
    return next((m.value for m in at.metric if "אומדן שיעור פחת" in m.label), None)


def test_estimate_is_shown_and_nothing_changes_until_the_user_confirms():
    at = _app()
    before = at.session_state["basket_df"].copy()
    _add(at, 40, 5)
    assert _metric(at) == "12.50%"
    assert at.session_state["basket_df"].equals(before)  # רק הצגה
    _button(at, "החלת האומדן על עגבניות").click().run()
    assert any("ישתנה מ-20%" in w.value and "12.5%" in w.value for w in at.warning)
    assert at.session_state["basket_df"].equals(before)  # עדיין מחכה לאישור
    _button(at, "ביטול").click().run()
    assert at.session_state["basket_df"].equals(before) and not any("ישתנה" in w.value for w in at.warning)


def test_confirmed_estimate_changes_only_the_chosen_row_and_marks_it_estimate():
    at = _app()
    before = at.session_state["basket_df"].copy()
    _add(at, 40, 5)
    _button(at, "החלת האומדן על עגבניות").click().run()
    _button(at, "כן, להחיל את האומדן").click().run()
    df = at.session_state["basket_df"]
    assert not at.exception and df[COL_SPOIL].tolist() == [before[COL_SPOIL][0], before[COL_SPOIL][1], 12.5]
    assert df[COL_SPOIL_TAG].tolist() == [before[COL_SPOIL_TAG][0], before[COL_SPOIL_TAG][1], "הערכה"]
    assert df.drop(columns=[COL_SPOIL, COL_SPOIL_TAG]).equals(before.drop(columns=[COL_SPOIL, COL_SPOIL_TAG]))
    assert any("עודכן ל-12.5%" in s.value for s in at.success)


def test_the_applied_basket_gives_the_existing_results_and_is_saved_in_the_same_format():
    at = _app()
    _add(at, 40, 5)
    _button(at, "החלת האומדן על עגבניות").click().run()
    _button(at, "כן, להחיל את האומדן").click().run()
    df = at.session_state["basket_df"]
    items = df_to_items(df)
    assert items[2].spoilage == D("0.125") and items[2].spoilage_tag == "הערכה"
    expected = Basket([*df_to_items(_app().session_state["basket_df"])[:2], items[2]], PaymentTerms())
    assert api.calculate(expected) == compute(expected)        # אותה תוצאה מהנוסחאות הקיימות
    saved = saved_baskets.basket_to_data(df, {})
    assert list(saved["rows"][0]) == COLUMNS                    # פורמט הסל השמור לא השתנה
    assert "spoilage_records" not in str(saved)                 # הרישומים לא נשמרים עם הסל


def test_applying_twice_does_not_add_the_spoilage_twice():
    at = _app()
    _add(at, 40, 5)
    for _ in range(2):
        _button(at, "החלת האומדן על עגבניות").click().run()
        _button(at, "כן, להחיל את האומדן").click().run()
    assert at.session_state["basket_df"][COL_SPOIL].tolist()[2] == 12.5


def test_full_loss_is_shown_but_the_apply_button_is_blocked():
    at = _app()
    _add(at, 10, 10)
    assert _metric(at) == "100.00%"
    assert any("אינה מוגדרת" in w.value for w in at.warning)
    assert not [b for b in at.button if b.label.startswith("החלת האומדן")]


def test_invalid_record_is_rejected_with_a_message_and_not_added():
    at = _app()
    _add(at, 10, 12)
    assert any("גדולה מהכמות שנרכשה" in e.value for e in at.error)
    assert _metric(at) is None and not at.session_state["spoilage_records"].get("עגבניות")


def test_grams_and_kg_records_are_shown_in_kg_and_units_for_pieces():
    at = _app()
    _add(at, 500, 50, UNIT_GRAM)
    assert _metric(at) == "10.00%" and any('0.5 ק"ג' in c.value for c in at.caption)
    at2 = _app()
    _add(at2, 40, 5, UNIT_PIECE)
    assert any("40 יחידה" in c.value for c in at2.caption)


def test_explanations_are_shown_and_it_is_not_presented_as_ai():
    at = _app()
    text = " ".join(m.value for m in at.markdown)
    assert "לא תחזית ולא תוצאה של AI" in text and "תקופות סגורות" in text and "מלאי" in text
    assert "יצא נמוך מהפחת האמיתי" in text


# ----- תיאור התקופה: טקסט רגיל בלבד -----

def test_hostile_note_is_rendered_as_plain_text_not_markdown():
    at = _app()
    next(w for w in at.selectbox if w.label == "מוצר לאומדן פחת").set_value(2).run()
    _field(at, "number_input", "כמות שנרכשה").set_value(40)
    _field(at, "number_input", "כמות שנזרקה").set_value(5)
    short = "**ב** [ק](http://e.x) <script> $$x$$"  # עד 40 תווים, מגבלת השדה
    next(w for w in at.text_input if w.label.startswith("תיאור התקופה")).set_value(short)
    _button(at, "הוספת רישום").click().run()
    assert not at.exception
    assert any(short in t.value for t in at.text)              # מוצג כמו שהוקלד, בלי פרשנות
    assert not any(short in m.value for m in at.markdown)      # ולא עובר דרך רכיב Markdown


def test_note_text_is_never_sent_to_a_markdown_or_html_component():
    source = (ROOT / "frontend" / "ui" / "spoilage_estimator.py").read_text(encoding="utf-8")
    assert "unsafe_allow_html" not in source
    assert "{r['note']" in source and ".text(f\"{i + 1}. {r['note']" in source
