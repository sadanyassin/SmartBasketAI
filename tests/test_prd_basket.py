"""בדיקות נוספות לפי דוגמת ה-PRD (לחם, חלב, עגבניות), בהשראת המאגר של שהד.

הערכים הצפויים חושבו בנפרד, ידנית ובסקריפט Decimal עצמאי, לפני שנקבעו כאן.
כל הבדיקות רק קוראות לקוד הקיים. אין שינוי בנוסחאות.
"""
import copy
from decimal import Decimal as Dec

import pytest

from core.calculations import compute, round2
from core.models import CASH, CREDIT, Basket, PaymentTerms
from core.scenarios import compare, make_alternative

from tests.helpers import CREDIT_TERMS, item

D = Dec


def prd_basket(terms=CREDIT_TERMS):
    """לחם 5.00->7.00 x1 פחת 1%, חלב 5.40->7.20 x2 פחת 10%, עגבניות 6.40->9.00 x1 פחת 20%."""
    return Basket(
        [
            item("5.00", "7.00", 1, "0.01", "לחם"),
            item("5.40", "7.20", 2, "0.10", "חלב"),
            item("6.40", "9.00", 1, "0.20", "עגבניות"),
        ],
        terms,
    )


def with_buy_prices(basket, factor_by_index):
    """עותק של הסל עם מחירי קנייה מוכפלים (הערכים עצמם הם קלט, לא נוסחה חדשה)."""
    out = copy.deepcopy(basket)
    for i, f in factor_by_index.items():
        out.items[i].buy_price = out.items[i].buy_price * D(f)
    return out


def test_14_prd_basket_credit_totals():
    r = compute(prd_basket())
    assert round2(r.revenue) == D("30.40")
    assert round2(r.cost) == D("25.05")
    assert round2(r.fee) == D("0.96")  # 0.456 + 0.50
    assert round2(r.profit) == D("4.39")
    assert round2(r.break_even) == D("25.94")


def test_15_prd_basket_margin_is_computed_from_unrounded_values():
    # 4.3935 / 30.40 = 14.452...%. עיגול רק בהצגה, ולכן 14.45 ולא 14.44.
    r = compute(prd_basket())
    assert round(r.margin * 100, 2) == D("14.45")


def test_16_prd_basket_cash_has_no_fee():
    cash_terms = PaymentTerms(CASH, D("0.015"), D("0.50"))
    r = compute(prd_basket(cash_terms))
    assert r.fee == 0
    assert round2(r.profit) == D("5.35")  # 30.40 - 25.0505
    assert round2(r.break_even) == round2(r.cost) == D("25.05")


def test_17_prd_basket_per_item_effective_costs():
    # פחת כלול בעלות היחידה ולא נגבה פעם נוספת
    r = compute(prd_basket())
    b = prd_basket()
    per_item = [
        round2(i.buy_price / (1 - i.spoilage) * i.qty) for i in b.items
    ]
    assert per_item == [D("5.05"), D("12.00"), D("8.00")]
    assert sum(i.buy_price / (1 - i.spoilage) * i.qty for i in b.items) == r.cost


def test_18_lower_tomato_spoilage_raises_profit():
    base = prd_basket()
    alt = make_alternative(base, spoilage_overrides={2: D("0.10")})
    diff = compare(compute(base), compute(alt))
    # 6.40/0.8 - 6.40/0.9 = 8.00 - 7.111 = 0.889
    assert round2(diff["profit"]) == D("0.89")
    assert diff["revenue"] == 0


def test_19_switch_to_cash_saves_exactly_the_fee():
    base = prd_basket()
    alt = make_alternative(base, method=CASH)
    diff = compare(compute(base), compute(alt))
    assert round2(diff["profit"]) == D("0.96")
    assert round2(diff["fee"]) == D("-0.96")


def test_20_scenario_does_not_change_the_base_basket():
    base = prd_basket()
    before = copy.deepcopy(base)
    make_alternative(base, price_change_pct=D("10"), spoilage_overrides={0: D("0.5")}, method=CASH)
    assert base.items == before.items
    assert base.terms == before.terms


def test_21_supplier_increase_5pct_matches_the_design_numbers():
    # עליית מחירי הקנייה היא קלט חדש לאותו חישוב. מספרי עיצוב שהד: 4.39 -> 3.14, נקודת איזון 25.94 -> 27.21
    base = prd_basket()
    alt = with_buy_prices(base, {0: "1.05", 1: "1.05", 2: "1.05"})
    rb, ra = compute(base), compute(alt)
    assert round2(ra.profit) == D("3.14")
    assert round2(ra.break_even) == D("27.21")
    assert round2(ra.profit - rb.profit) == D("-1.25")


def test_22_dairy_increase_10pct_only_changes_milk():
    base = prd_basket()
    alt = with_buy_prices(base, {1: "1.10"})
    # חלב: 5.40 -> 5.94, עלות אפקטיבית ליחידה 6.00 -> 6.60, כפול 2 = 1.20
    assert round2(compute(alt).profit) == D("3.19")
    assert round2(compute(alt).profit - compute(base).profit) == D("-1.20")


def test_23_lower_credit_rate_scenario():
    base = prd_basket()
    low = PaymentTerms(CREDIT, D("0.01"), D("0.50"))
    r = compute(prd_basket(low))
    assert round2(r.fee) == D("0.80")  # 0.50 + 1% * 30.40
    assert r.profit > compute(base).profit


def test_24_spoilage_of_one_percent_is_not_charged_twice():
    # אם הפחת היה נגבה פעמיים, העלות הייתה גדולה מ-C/(1-d). כאן מוודאים שווה בדיוק.
    b = Basket([item("5.00", "7.00", 1, "0.01", "לחם")], CREDIT_TERMS)
    assert compute(b).cost == D("5.00") / (D("1") - D("0.01"))


@pytest.mark.parametrize("bad_spoilage", ["1", "1.5", "-0.1"])
def test_25_invalid_spoilage_blocks_the_calculation(bad_spoilage):
    b = Basket([item("5.00", "7.00", 1, bad_spoilage, "לחם")], CREDIT_TERMS)
    with pytest.raises(ValueError):
        compute(b)
