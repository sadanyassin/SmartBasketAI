"""בדיקות לפירוק הרווח: naive_profit ו-spoilage_loss.

הערכים הצפויים חושבו בנפרד בסקריפט Decimal עצמאי, לפני שנקבעו כאן.
הפירוק אינו נוסחה חדשה: profit = naive_profit - spoilage_loss - fee.
"""
import copy
from decimal import Decimal as Dec

import pytest

from core.calculations import compute, round2
from core.models import CASH, CREDIT, Basket, PaymentTerms
from core.scenarios import make_alternative

from tests.helpers import CREDIT_TERMS, item, stitch_basket
from tests.test_prd_basket import prd_basket

D = Dec


def reference_basket(terms=CREDIT_TERMS):
    return Basket([item("6", "9", 2, "0.20", "טרי")], terms)


def test_01_reference_case():
    r = compute(reference_basket())
    assert round2(r.naive_profit) == D("6.00")  # 18 - 12
    assert round2(r.spoilage_loss) == D("3.00")  # 15 - 12
    assert round2(r.profit) == D("2.23")


def test_02_prd_basket():
    r = compute(prd_basket())
    assert round2(r.naive_profit) == D("8.20")
    assert round2(r.spoilage_loss) == D("2.85")
    assert round2(r.fee) == D("0.96")
    assert round2(r.profit) == D("4.39")


def test_03_stitch_basket_and_alternative():
    base = compute(stitch_basket())
    assert round2(base.naive_profit) == D("10.60")
    assert round2(base.spoilage_loss) == D("3.22")
    assert round2(base.profit) == D("6.32")
    alt = compute(stitch_basket("0.10"))
    assert round2(alt.naive_profit) == D("10.60")  # פחת לא משנה את הרווח הגולמי
    assert round2(alt.spoilage_loss) == D("1.55")
    assert round2(alt.profit) == D("7.99")


def test_04_zero_spoilage_means_no_spoilage_loss():
    b = Basket([item("4", "6", 3, "0", "יבש")], CREDIT_TERMS)
    r = compute(b)
    assert r.spoilage_loss == 0
    assert r.naive_profit == r.revenue - r.cost


def test_05_cash_changes_only_the_fee():
    credit, cash = compute(prd_basket()), compute(prd_basket(PaymentTerms(CASH, D("0.015"), D("0.50"))))
    assert cash.naive_profit == credit.naive_profit
    assert cash.spoilage_loss == credit.spoilage_loss
    assert cash.fee == 0


@pytest.mark.parametrize("make", [reference_basket, prd_basket, stitch_basket])
def test_06_identity_profit_equals_breakdown(make):
    r = compute(make())
    assert round2(r.naive_profit - r.spoilage_loss - r.fee) == round2(r.profit)


@pytest.mark.parametrize("make", [reference_basket, prd_basket, stitch_basket])
def test_07_spoilage_is_not_counted_twice(make):
    # cost כולל את הפחת פעם אחת: cost = Σ C·q + spoilage_loss
    b = make()
    r = compute(b)
    raw = sum((i.buy_price * i.qty for i in b.items), D("0"))
    assert round2(r.cost) == round2(raw + r.spoilage_loss)
    # והרווח הסופי הוא בדיוק R - K - fee, כמו לפני התוספת
    assert round2(r.profit) == round2(r.revenue - r.cost - r.fee)


def test_08_high_spoilage_loss():
    r = compute(Basket([item("10", "30", 1, "0.50", "x")], CREDIT_TERMS))
    assert round2(r.spoilage_loss) == D("10.00")  # 20 - 10


def test_09_invalid_input_still_blocked():
    with pytest.raises(ValueError):
        compute(Basket([item(None, "9", 1, "0.2", "x")], CREDIT_TERMS))


def test_10_compute_does_not_change_the_basket():
    b = prd_basket()
    before = copy.deepcopy(b)
    compute(b)
    assert b.items == before.items and b.terms == before.terms


def test_11_scenario_alternative_has_its_own_breakdown():
    base = prd_basket()
    alt = make_alternative(base, spoilage_overrides={2: D("0.10")})
    rb, ra = compute(base), compute(alt)
    assert ra.spoilage_loss < rb.spoilage_loss
    assert ra.naive_profit == rb.naive_profit
