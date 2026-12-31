"""ניתוח רווחיות לפי מוצר: חישוב (core/product_profit.py), ה-endpoint ותצוגת התוצאות.

סל ההדגמה (Stitch): לחם 4.20->6.00 x1 פחת 5%, חלב 5.10->6.50 x2 פחת 0%, עגבניות 6.00->9.00 x2 פחת 20%;
אשראי 1.5% + 0.50. R=37.00, K=29.62, עמלה 1.06, P=6.32. תרומות לפני עמלה: 1.58 / 2.80 / 3.00.
"""
from decimal import Decimal as D
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from core.calculations import compute, round2
from core.models import CASH, CREDIT, BasketItem, Basket, PaymentTerms
from core.product_profit import NEGATIVE, POSITIVE, ZERO_CONTRIBUTION, product_profit, verdict
from frontend import api_client as api

APP = str(Path(__file__).resolve().parent.parent / "frontend" / "app.py")


def item(name, buy, sell, qty, spoilage, unit="יחידה"):
    return BasketItem(name, D(buy), D(sell), D(qty), D(spoilage), unit=unit)


def demo(method=CREDIT):
    return Basket([item("לחם", "4.20", "6.00", 1, "0.05"), item("חלב", "5.10", "6.50", 2, "0"),
                   item("עגבניות", "6.00", "9.00", 2, "0.20")],
                  PaymentTerms(method, D("0.015"), D("0.50")))


# ---------- החישוב ----------

def test_demo_basket_credit_values():
    r = product_profit(demo())
    assert r.complete
    assert [round2(x.contribution) for x in r.lines] == [D("1.49"), D("2.61"), D("2.73")]
    assert [round2(x.variable_fee) for x in r.lines] == [D("0.09"), D("0.20"), D("0.27")]
    assert [round2(x.revenue) for x in r.lines] == [D("6.00"), D("13.00"), D("18.00")]
    assert round2(r.lines[0].cost) == D("4.42")
    assert r.fixed_fee == D("0.50")
    assert round2(r.total) == D("6.32")


def test_contributions_minus_fixed_fee_equal_basket_profit_exactly():
    for method in (CREDIT, CASH):
        b = demo(method)
        r = product_profit(b)
        assert abs(r.total - compute(b).profit) < D("1e-20")
        assert round2(r.total) == round2(compute(b).profit)


def test_cash_has_no_fee_at_all():
    r = product_profit(demo(CASH))
    assert r.fixed_fee == 0
    assert all(x.variable_fee == 0 for x in r.lines)
    assert [round2(x.contribution) for x in r.lines] == [D("1.58"), D("2.80"), D("3.00")]
    assert round2(r.total) == D("7.38")


def test_fixed_fee_is_charged_once_not_per_product():
    one = product_profit(Basket([item("א", "1", "2", 1, "0")], PaymentTerms(CREDIT, D("0"), D("0.50"))))
    three = product_profit(Basket([item(n, "1", "2", 1, "0") for n in "אבג"], PaymentTerms(CREDIT, D("0"), D("0.50"))))
    assert one.fixed_fee == three.fixed_fee == D("0.50")
    assert three.total == D("3") - D("0.50")


def test_spoilage_is_in_the_cost_and_not_charged_again():
    r = product_profit(Basket([item("עגבניות", "6", "9", 2, "0.20")], PaymentTerms(CASH)))
    assert r.lines[0].cost == D("15")  # 6/0.8 x 2
    assert r.lines[0].contribution == D("3")


def test_product_with_negative_contribution_is_labelled_in_words():
    b = Basket([item("עגבניות", "6", "9", 2, "0.40"), item("חלב", "5", "6.5", 1, "0")], PaymentTerms(CASH))
    r = product_profit(b)
    assert r.lines[0].contribution == D("18") - D("20")
    assert r.lines[0].verdict == NEGATIVE
    assert r.lines[1].verdict == POSITIVE
    assert r.total == compute(b).profit


def test_verdict_follows_the_displayed_rounding():
    assert verdict(D("0.004")) == ZERO_CONTRIBUTION
    assert verdict(D("-0.004")) == ZERO_CONTRIBUTION
    assert verdict(D("0.005")) == POSITIVE
    assert verdict(D("-0.005")) == NEGATIVE


@pytest.mark.parametrize("unit,qty,price_unit", [("ק\"ג", "1.5", "10"), ("גרם", "1500", "10")])
def test_weight_units_use_priced_quantity(unit, qty, price_unit):
    b = Basket([item("עגבניות", "6", price_unit, qty, "0", unit)], PaymentTerms(CASH))
    r = product_profit(b)
    assert r.lines[0].revenue == D("15")  # 1.5 ק"ג x 10 לק"ג
    assert r.lines[0].cost == D("9")
    assert r.total == compute(b).profit


def test_piece_and_weight_units_in_one_basket_reconcile():
    b = Basket([item("לחם", "4", "6", 3, "0.05"), item("גבינה", "40", "60", 250, "0.02", "גרם"),
                item("עגבניות", "6", "9", D("1.2"), "0.1", "ק\"ג")], PaymentTerms(CREDIT, D("0.02"), D("0.7")))
    r = product_profit(b)
    assert abs(r.total - compute(b).profit) < D("1e-20")


def test_missing_buy_price_shows_the_gap_and_no_total():
    b = demo()
    b.items[1].buy_price = None
    r = product_profit(b)
    assert not r.complete
    assert r.lines[1].contribution is None and r.lines[1].verdict is None
    assert r.lines[1].cost is None and r.lines[1].revenue is None
    assert r.total is None and r.fixed_fee is None  # אין סכום חלקי שנראה כמו הרווח הכולל
    assert r.lines[0].contribution is not None  # שאר השורות עדיין מוצגות


def test_missing_sell_price_or_bad_quantity_or_spoilage_is_not_computed():
    for field, value in (("sell_price", None), ("qty", D("0")), ("spoilage", D("1")), ("spoilage", None)):
        b = demo()
        setattr(b.items[0], field, value)
        r = product_profit(b)
        assert r.lines[0].contribution is None and r.total is None


def test_invalid_credit_terms_give_no_product_contribution():
    for rate, fixed in ((D("1"), D("0.5")), (D("-0.1"), D("0.5")), (D("0.015"), D("-1")), (None, D("0.5"))):
        b = demo()
        b.terms = PaymentTerms(CREDIT, rate, fixed)
        r = product_profit(b)
        assert not r.complete and r.total is None
        assert all(x.contribution is None for x in r.lines)


def test_invalid_credit_terms_are_ignored_for_cash():
    b = demo(CASH)
    b.terms = PaymentTerms(CASH, D("5"), D("-9"))
    assert product_profit(b).complete


def test_empty_basket():
    r = product_profit(Basket([], PaymentTerms(CASH)))
    assert r.lines == [] and not r.complete and r.total is None


# ---------- ה-Backend והלקוח ----------

def test_endpoint_returns_exact_strings_and_the_same_numbers():
    data = api.product_profit(demo())
    assert data["complete"] and data["fixed_fee"] == D("0.50")
    assert data["total"] == product_profit(demo()).total
    assert [x["verdict"] for x in data["lines"]] == [POSITIVE] * 3


def test_endpoint_does_not_need_a_valid_basket():
    b = demo()
    b.items[0].buy_price = None
    data = api.product_profit(b)
    assert data["total"] is None and data["lines"][0]["contribution"] is None


def test_endpoint_empty_basket():
    data = api.product_profit(Basket([], PaymentTerms(CASH)))
    assert data == {"lines": [], "fixed_fee": None, "total": None, "complete": False}


# ---------- התצוגה ----------

def _run_demo(method="אשראי"):
    at = AppTest.from_file(APP, default_timeout=60).run()
    next(b for b in at.button if b.label == "טעינת סל הדגמה").click().run()
    if method == "אשראי":
        next(r for r in at.radio if r.label == "אמצעי תשלום של העסקה").set_value("אשראי").run()
    assert not at.exception
    return at


def _text(at):
    return "\n".join([s.value for s in at.subheader] + [m.value for m in at.markdown] + [c.value for c in at.caption]
                     + [w.value for w in at.warning])


def test_section_shows_table_summary_chart_description_and_notes():
    at = _run_demo()
    assert "ניתוח רווחיות לפי מוצר" in [s.value for s in at.subheader]
    text = _text(at)
    assert "**6.32 ₪**" in text and "0.50 ₪" in text and "נגבית פעם אחת לסל" in text
    assert "חלופה טקסטואלית לגרף התרומות:** תרומת כל מוצר" in text
    assert "לחם: 1.49 ₪ (תרומה חיובית)" in text
    assert "ולא רווח נקי" in text and "לא המלצה להסיר מוצר" in text
    table = next(d for d in at.dataframe if "סוג התרומה" in d.value.columns)
    assert list(table.value["רווח תרומתי משוער"]) == ["1.49 ₪", "2.61 ₪", "2.73 ₪"]
    assert all("תרומה חיובית" in v for v in table.value["סוג התרומה"])


def test_cash_shows_no_credit_fee():
    at = _run_demo("מזומן")
    text = _text(at)
    assert "אין עמלה (מזומן)" in text and "**7.38 ₪**" in text
    table = next(d for d in at.dataframe if "סוג התרומה" in d.value.columns)
    assert set(table.value["עמלת אשראי משתנה"]) == {"אין (מזומן)"}


def _section_with_penny_rounding():
    from decimal import Decimal as D

    from core.models import CASH, Basket, BasketItem, PaymentTerms
    from frontend.ui import product_profit

    # שלושה מוצרים, כל אחד 0.004 ₪: כל שורה מוצגת 0.00, והסיכום 0.012 מוצג 0.01
    product_profit.render(Basket([BasketItem(n, D("1"), D("1.004"), D("1"), D("0")) for n in ("א", "ב", "ג")],
                                 PaymentTerms(CASH)))


def test_penny_difference_between_rows_and_total_comes_from_unrounded_values_and_is_explained():
    at = AppTest.from_function(_section_with_penny_rounding, default_timeout=60).run()
    assert not at.exception
    table = at.dataframe[0].value
    assert list(table["רווח תרומתי משוער"]) == ["0.00 ₪"] * 3  # כל שורה מוצגת מעוגלת
    assert list(table["סוג התרומה"]) == ["● תרומה אפס"] * 3
    text = _text(at)
    assert "**0.01 ₪**" in text  # הסיכום מחושב מהערכים הלא מעוגלים: 0.012
    assert "החישוב נעשה בערכים לא מעוגלים" in text and "הפרש של אגורה אחת" in text


def _section_with_loss():
    from decimal import Decimal as D

    from core.models import CASH, Basket, BasketItem, PaymentTerms
    from frontend.ui import product_profit

    product_profit.render(Basket([BasketItem("לחם", D("4.2"), D("3"), D("2"), D("0.1")),
                                  BasketItem("חלב", D("5"), D("6.5"), D("2"), D("0"))], PaymentTerms(CASH)))


def test_negative_contribution_is_described_in_words_and_not_as_a_must_remove():
    at = AppTest.from_function(_section_with_loss, default_timeout=60).run()
    assert not at.exception
    text = _text(at)
    assert "לחם: הפסד של 3.33 ₪ (תרומה שלילית)" in text
    assert "-3.33" not in text.replace("|", "")  # בטקסט רץ: מילים ולא מינוס שמתהפך ב-RTL
    assert "לא המלצה להסיר מוצר" in text and "מוצר עם תרומה נמוכה או שלילית" in text
    assert list(at.dataframe[0].value["סוג התרומה"]) == ["▼ תרומה שלילית", "▲ תרומה חיובית"]


def _section_with_missing_buy_price():
    from decimal import Decimal as D

    from core.models import CREDIT, Basket, BasketItem, PaymentTerms
    from frontend.ui import product_profit

    basket = Basket([BasketItem("לחם", None, D("6"), D("1"), D("0.05")),
                     BasketItem("חלב", D("5.1"), D("6.5"), D("2"), D("0"))], PaymentTerms(CREDIT, D("0.015"), D("0.5")))
    product_profit.render(basket)


def test_missing_buy_price_shows_the_gap_and_no_total_or_chart():
    at = AppTest.from_function(_section_with_missing_buy_price, default_timeout=60).run()
    assert not at.exception
    text = _text(at)
    table = at.dataframe[0].value
    assert table.loc[0, "רווח תרומתי משוער"] == "חסר נתון" and table.loc[0, "עלות כולל פחת"] == "חסר נתון"
    assert table.loc[1, "רווח תרומתי משוער"] != "חסר נתון"
    assert "אי אפשר לחשב את הרווח המלא של הסל" in text and "לחם" in text
    assert "חלופה טקסטואלית לגרף התרומות" not in text and "שווה: רווח תרומתי משוער של הסל" not in text
    assert not at.get("plotly_chart")
