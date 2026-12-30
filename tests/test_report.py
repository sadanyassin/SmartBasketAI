"""דוח רווחיות (CSV): הסכומים זהים לחישובי האפליקציה, סל לא תקין נדחה, וטקסט של משתמש בטוח לאקסל."""
import csv
import io
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

from backend import main
from core.calculations import compute, line_totals, round2
from core.models import CASH, CREDIT, UNIT_GRAM, UNIT_KG, Basket, BasketItem, PaymentTerms
from core.report import NOT_NET_PROFIT, build_report, safe_text
from frontend import api_client as api

APP = str(Path(__file__).resolve().parent.parent / "frontend" / "app.py")
D = Decimal


def item(name, buy, sell, qty, spoil, unit="יחידה", **kw):
    return BasketItem(name, D(buy), D(sell), D(qty), D(spoil), unit=unit, **kw)


def demo(method=CASH):
    terms = PaymentTerms(CREDIT, D("0.015"), D("0.5")) if method == CREDIT else PaymentTerms()
    return Basket([item("לחם", "4.2", "6", 1, "0.05"), item("חלב", "5.1", "6.5", 2, "0"),
                   item("עגבניות", "6", "9", 2, "0.2")], terms)


def parse(text):
    return list(csv.reader(io.StringIO(text)))


def summary(text):
    """סעיף הסיכום כמילון: שם השורה -> הערך."""
    rows = parse(text)
    start = next(i for i, r in enumerate(rows) if r[:1] == ["סיכום הסל"])
    return {r[0]: r[1] for r in rows[start + 1:] if len(r) == 2}


def items_table(text):
    rows = parse(text)
    start = next(i for i, r in enumerate(rows) if r[:1] == ["מוצר"])
    end = next(i for i in range(start, len(rows)) if not rows[i])
    return rows[start], rows[start + 1:end]


# ----- התאמה לחישובי האפליקציה -----

@pytest.mark.parametrize("method", [CASH, CREDIT])
def test_summary_matches_the_app_results_exactly(method):
    basket = demo(method)
    result = api.calculate(basket)  # אותה קריאה שמציגה את התוצאות במסך
    s = summary(api.report(basket))
    assert s["הכנסות הסל"] == f"{round2(result.revenue):.2f}"
    assert s["עלות מתואמת לפחת"] == f"{round2(result.cost):.2f}"
    assert s["עמלת אשראי"] == f"{round2(result.fee):.2f}"
    assert s["רווח תרומתי משוער (אינו רווח נקי)"] == f"{round2(result.profit):.2f}"
    assert s["נקודת איזון להכנסות הסל"] == f"{round2(result.break_even):.2f}"


def test_reference_numbers_of_the_demo_basket():
    cash = summary(build_report(demo(CASH)))
    assert (cash["הכנסות הסל"], cash["עלות מתואמת לפחת"], cash["עמלת אשראי"]) == ("37.00", "29.62", "0.00")
    assert cash["רווח תרומתי משוער (אינו רווח נקי)"] == "7.38"
    credit = summary(build_report(demo(CREDIT)))
    assert credit["עמלת אשראי"] == "1.06" and credit["רווח תרומתי משוער (אינו רווח נקי)"] == "6.32"
    assert credit["נקודת איזון להכנסות הסל"] == "30.58"
    assert credit["עמלה יחסית (%)"] == "1.50" and credit["עמלה קבועה לעסקה, פעם אחת (₪)"] == "0.50"


def test_item_rows_match_the_line_totals_and_have_every_requested_column():
    basket = demo(CREDIT)
    header, rows = items_table(build_report(basket))
    for col in ("מוצר", "כמות", "יחידת מידה", "מחיר קנייה", "מחיר מכירה", "בסיס המחיר", "פחת (%)"):
        assert col in header
    lines, _ = line_totals(basket.items)
    assert [r[0] for r in rows] == ["לחם", "חלב", "עגבניות"]
    for r, line in zip(rows, lines):
        assert r[header.index('סה"כ מחיר המוצר (₪)')] == f"{round2(line.revenue):.2f}"
        assert r[header.index('סה"כ עלות המוצר כולל פחת (₪)')] == f"{round2(line.cost):.2f}"
    tomatoes = rows[2]
    assert tomatoes[header.index("פחת (%)")] == "20.00" and tomatoes[header.index("מחיר קנייה")] == "6.00"


def test_the_report_says_the_margin_is_not_net_profit():
    text = build_report(demo())
    assert "אינו רווח נקי" in NOT_NET_PROFIT and NOT_NET_PROFIT in text
    assert any("אינו רווח נקי" in k for k in summary(text))


# ----- יחידות מידה -----

def test_weight_products_show_the_right_price_basis_and_totals():
    basket = Basket([item("עגבניות", "6", "9", "0.5", "0.2", UNIT_KG), item("אורז", "10", "16", "250", "0", UNIT_GRAM),
                     item("לחם", "4.2", "6", 1, "0.05")])
    header, rows = items_table(build_report(basket))
    bases = {r[0]: (r[header.index("כמות")], r[header.index("יחידת מידה")], r[header.index("בסיס המחיר")]) for r in rows}
    assert bases == {"עגבניות": ("0.5", UNIT_KG, 'לק"ג'), "אורז": ("250", UNIT_GRAM, 'לק"ג'),
                     "לחם": ("1", "יחידה", "ליחידה")}
    result = compute(basket)  # 250 גרם = 0.25 ק"ג: ההכנסה 4.5 + 4 + 6
    assert summary(build_report(basket))["הכנסות הסל"] == f"{round2(result.revenue):.2f}" == "14.50"


# ----- סל לא תקין -----

@pytest.mark.parametrize("bad", [
    Basket([item("לחם", "4", "6", 0, "0")]),                       # כמות 0
    Basket([item("לחם", "4", "6", 1, "1")]),                       # פחת 100%
    Basket([BasketItem("לחם", D("4"), None, D("1"), D("0"))]),     # חסר מחיר מכירה
    Basket([BasketItem("לחם", None, D("6"), D("1"), D("0"))]),     # חסר מחיר קנייה
    Basket([]),                                                    # סל ריק
])
def test_invalid_basket_is_rejected_by_the_backend_and_no_report_is_built(bad):
    response = TestClient(main.app).post("/report", json=api._basket(bad))
    assert response.status_code == 422 and "csv" not in response.text
    with pytest.raises(api.BackendError):
        api.report(bad)


# ----- אקסל: קידוד ואבטחה -----

def test_hebrew_survives_utf8_with_bom():
    data = api.report(demo()).encode("utf-8-sig")
    assert data.startswith(b"\xef\xbb\xbf")  # BOM: אקסל מזהה UTF-8 ומציג עברית
    assert "עגבניות" in data.decode("utf-8-sig") and b"\r\n" in data


@pytest.mark.parametrize("name", ["=HYPERLINK(\"http://evil\",\"x\")", "+1+1", "-2+3", "@SUM(A1)", "\t=1+1", "\r=1+1"])
def test_user_text_cannot_become_a_spreadsheet_formula(name):
    basket = demo()
    basket.items[0].name = name
    text = build_report(basket)
    for row in parse(text):
        for cell in row:
            assert not cell.startswith(("=", "+", "@", "\t", "\r")), cell
    first = items_table(text)[1][0][0]
    assert first.startswith("'") and "\n" not in first


def test_safe_text_keeps_normal_names_and_flattens_line_breaks():
    assert safe_text("לחם מלא") == "לחם מלא" and safe_text("גבינה\nצהובה") == "גבינה צהובה"
    assert safe_text("5% הנחה") == "5% הנחה"


def test_negative_numbers_stay_real_numbers():
    loss = Basket([item("יקר", "10", "8", 1, "0")])
    assert summary(build_report(loss))["רווח תרומתי משוער (אינו רווח נקי)"] == "-2.00"


def test_report_has_no_account_data_and_is_never_stored(monkeypatch):
    stored = []
    monkeypatch.setattr(main, "_storage", lambda action: stored.append(action))
    text = build_report(demo(CREDIT)).lower()
    for word in ("password", "token", "email", "סיסמה", "database", "@"):
        assert word not in text
    api.report(demo())
    assert stored == []  # ההפקה לא פונה למסד הנתונים


# ----- המסך -----

def _results_app(demo_basket=True):
    at = AppTest.from_file(APP, default_timeout=60).run()
    return at.button(key="build_demo").click().run() if demo_basket else at


def test_results_screen_offers_the_download_for_a_valid_basket():
    at = _results_app()
    assert not at.exception
    buttons = at.get("download_button")
    assert len(buttons) == 1 and buttons[0].proto.label == "הורדת דוח רווחיות"
    assert any("אינו רווח נקי" in c.value and "אינו נשמר" in c.value for c in at.caption)


def test_results_screen_has_no_download_for_an_empty_or_invalid_basket():
    assert not _results_app(demo_basket=False).get("download_button")
    at = _results_app()
    at.session_state["basket_df"].loc[0, "כמות"] = 0
    at.session_state["last_edited_df"] = at.session_state["basket_df"]
    at.session_state["editor_ver"] = at.session_state.get("editor_ver", 0) + 1
    at.run()
    assert not at.exception and not at.get("download_button")
