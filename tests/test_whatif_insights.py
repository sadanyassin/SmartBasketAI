"""בדיקות לשלב 4 (מה-אם) ולשלב 5 (תובנות) ולגרף המפל."""
import pytest

from smartbasket import defaults
from smartbasket.charts import waterfall_steps
from smartbasket.engine import Item, PaymentSettings, calculate_basket
from smartbasket.insights import rule_insights
from smartbasket.whatif import apply_whatif

CARD = PaymentSettings("card", 0.015, 0.50)


def _bread(buy=None):
    return Item("לחם", "יבש", 1, 10.0, buy_price=buy)


def _prd_basket():
    return [
        Item("לחם אחיד כהה", "יבש", 1, 10.0, buy_price=5.00),
        Item("חלב 3% קרטון", "חלב-מקורר", 2, 6.0, buy_price=5.40),
        Item('עגבניות חממה 1 ק"ג', "ירקות-פירות", 1, 10.0, buy_price=6.40),
    ]


# ---------- מה-אם ----------

def test_whatif_sell_increase_changes_price_only():
    out = apply_whatif([_bread(buy=4.0)], sell_pct=10)
    assert out[0].sell_price == pytest.approx(11.0)
    assert out[0].buy_price == 4.0


def test_whatif_estimated_buy_price_stays_on_original_sell_price():
    # מחיר קנייה לא הוזן: העלאת מחיר המכירה לא אמורה להעלות את העלות
    base = calculate_basket([_bread()], CARD)
    alt = calculate_basket(apply_whatif([_bread()], sell_pct=20), CARD)
    assert alt.items[0].buy_price == pytest.approx(base.items[0].buy_price)
    assert alt.items[0].buy_price == pytest.approx(7.5)


def test_whatif_spoilage_points_clamped():
    out = apply_whatif([_bread(buy=4.0)], spoilage_pp=-50)
    assert out[0].spoilage_rate == 0.0
    out = apply_whatif([_bread(buy=4.0)], spoilage_pp=500)
    assert out[0].spoilage_rate == pytest.approx(0.99)


def test_whatif_spoilage_shift_from_category_default():
    out = apply_whatif([Item("ירק", "ירקות-פירות", 1, 10.0, buy_price=4.0)], spoilage_pp=5)
    assert out[0].spoilage_rate == pytest.approx(defaults.CATEGORY_SPOILAGE["ירקות-פירות"] + 0.05)


def test_whatif_supplier_increase_on_buy_price():
    out = apply_whatif([_bread(buy=4.0)], supplier_pct=5)
    assert out[0].buy_price == pytest.approx(4.2)


def test_whatif_does_not_change_original():
    items = [_bread(buy=4.0)]
    apply_whatif(items, sell_pct=10, spoilage_pp=5, supplier_pct=5)
    assert items[0].sell_price == 10.0
    assert items[0].buy_price == 4.0
    assert items[0].spoilage_rate is None


def test_whatif_sell_cannot_go_below_minus_100():
    with pytest.raises(ValueError):
        apply_whatif([_bread(buy=4.0)], sell_pct=-100)


def test_whatif_zero_changes_keep_results():
    base = calculate_basket(_prd_basket(), CARD)
    same = calculate_basket(apply_whatif(_prd_basket()), CARD)
    assert same.contribution == pytest.approx(base.contribution)


def test_higher_sell_price_raises_contribution():
    base = calculate_basket(_prd_basket(), CARD)
    up = calculate_basket(apply_whatif(_prd_basket(), sell_pct=10), CARD)
    assert up.contribution > base.contribution


# ---------- תובנות ----------

def test_insights_on_prd_basket_mention_spoilage_leader_and_fee():
    res = calculate_basket(_prd_basket(), CARD)
    msgs = rule_insights(res)
    assert any('עגבניות חממה 1 ק"ג' in m and "פחת" in m for m in msgs)
    assert any("עמלת האשראי" in m for m in msgs)
    assert len(msgs) <= 3


def test_insights_warn_on_losing_basket():
    res = calculate_basket([Item("מוצר", "יבש", 1, 10.0, buy_price=20.0)], CARD)
    msgs = rule_insights(res)
    assert msgs and "מפסיד" in msgs[0]


def test_insights_empty_for_healthy_cash_basket():
    res = calculate_basket([Item("מוצר", "יבש", 1, 10.0, buy_price=5.0, spoilage_rate=0.0)],
                           PaymentSettings("cash"))
    assert rule_insights(res) == []


# ---------- גרף המפל ----------

def test_waterfall_steps_sum_to_contribution():
    res = calculate_basket(_prd_basket(), CARD)
    steps = waterfall_steps(res)
    assert steps[0][1] - res.spoilage_loss - res.card_fee == pytest.approx(res.contribution)
    assert steps[-1][1] == pytest.approx(res.contribution)
