"""הצעות ספקים ותכנון מס לפי הסל של המשתמש, כולל עלות הובלה."""
from decimal import Decimal as Dec
from pathlib import Path
from typing import get_args

import pytest
from streamlit.testing.v1 import AppTest

from backend.schemas import SupplyGroup
from core.advice import SUPPLY_GROUPS, Quote, load_suppliers, quote_saving, rank_suppliers, rank_tax_tips
from core.calculations import round2
from core.catalog import load_catalog
from core.models import UNIT_GRAM, UNIT_KG, Basket
from frontend import api_client as api
from tests.helpers import CREDIT_TERMS, item, stitch_basket

APP = str(Path(__file__).resolve().parent.parent / "frontend" / "app.py")
CATALOG = load_catalog()
GROUPS = dict(zip(CATALOG["name"], CATALOG["supply_group"]))
SUPPLIERS = {s["id"]: s for s in load_suppliers()["suppliers"]}
VEGETABLES = Basket([item(6, 9, 2, "0.2", "עגבניות"), item(5, 8, 1, "0.1", "בננות")], CREDIT_TERMS)
DRY = Basket([item("6.50", "9.50", 1, "0", "אורז"), item(12, 17, 1, "0", "קפה")])


def ranked(basket, quotes=None, groups=GROUPS):
    return {r["id"]: r for r in rank_suppliers(basket, groups, quotes)}


# התאמה לסל

def test_two_baskets_get_different_supplier_rankings():
    vegetables, dry = ranked(VEGETABLES), ranked(DRY)
    assert list(vegetables) != list(dry)
    assert list(vegetables)[1] == "rami-levy" and list(dry)[1] == "y-shabi"
    assert vegetables["bikurey-hasade"]["relevant"] and not dry["bikurey-hasade"]["relevant"]
    assert dry["y-shabi"]["relevant"] and not vegetables["y-shabi"]["relevant"]
    assert dry["y-shabi"]["covers"] == ["אורז", "קפה"]


def test_score_follows_the_share_of_the_basket_cost():
    # עגבניות 15.00 מתוך 29.62 = 50.6%, ולכן 45 × 0.506 = 23, ועוד 15 על הקהל
    assert ranked(stitch_basket())["bikurey-hasade"]["score"] == 38
    assert ranked(VEGETABLES)["bikurey-hasade"]["score"] == 60


def test_irrelevant_suppliers_are_ranked_last():
    flags = [r["relevant"] for r in rank_suppliers(DRY, GROUPS)]
    assert flags == sorted(flags, reverse=True) and not all(flags)


def test_product_outside_the_catalog_never_hides_a_supplier_until_its_type_is_chosen():
    basket = Basket([item(10, 15, name="פסטה")])
    assert all(r["relevant"] for r in rank_suppliers(basket, GROUPS))
    rows = ranked(basket, groups={**GROUPS, "פסטה": "יבש"})
    assert rows["y-shabi"]["covers"] == ["פסטה"] and not rows["bikurey-hasade"]["relevant"]


def test_free_products_do_not_break_the_ranking():
    assert ranked(Basket([item(0, 5, name="אורז")]))["y-shabi"]["score"] == 75


# הובלה

def test_delivery_is_shared_by_the_value_of_the_order():
    # עגבניות 15.00, הנחה 10% = 1.50. הובלה 100 להזמנה של 2000 = 5% על 13.50 = 0.675
    saving = quote_saving(stitch_basket(), SUPPLIERS["bikurey-hasade"], Quote(Dec(10), Dec(100), Dec(2000)), GROUPS)
    assert saving == {"goods": Dec("1.50"), "delivery": Dec("0.675"), "net": Dec("0.825")}


def test_delivery_can_turn_a_discount_into_a_loss_and_change_the_ranking():
    quotes = {"bikurey-hasade": Quote(Dec(10), Dec(300), Dec(1000)), "shufersal": Quote(Dec(1), Dec(0))}
    rows = rank_suppliers(stitch_basket(), GROUPS, quotes)
    assert rows[0]["id"] == "shufersal" and rows[-1]["id"] == "bikurey-hasade"
    assert rows[-1]["saving"]["net"] < 0


def test_break_even_order_is_where_the_saving_is_zero():
    order = Quote(Dec(10), Dec(100)).break_even_order
    assert order == 900
    assert quote_saving(DRY, SUPPLIERS["y-shabi"], Quote(Dec(10), Dec(100), order), GROUPS)["net"] == pytest.approx(0)
    assert Quote(Dec(0), Dec(100)).break_even_order is None and Quote(Dec(10), Dec(0)).break_even_order is None


def test_delivery_without_an_order_value_is_never_computed_silently():
    quote = Quote(Dec(10), Dec(100))
    with pytest.raises(ValueError):
        quote_saving(DRY, SUPPLIERS["y-shabi"], quote, GROUPS)
    row = ranked(DRY, {"y-shabi": quote})["y-shabi"]
    assert row["missing_order"] and row["saving"] is None


@pytest.mark.parametrize("quote", [Quote(Dec(-1)), Quote(Dec(5), Dec(-1), Dec(10)), Quote(Dec(5), Dec(1), Dec(-10))])
def test_invalid_quotes_are_rejected(quote):
    with pytest.raises(ValueError):
        rank_suppliers(DRY, GROUPS, {"y-shabi": quote})


def test_invalid_basket_is_rejected_by_the_api(backend_in_process):
    body = {"basket": {"items": [{"name": "אורז", "qty": "1"}]}}
    for path in ("/suppliers/rank", "/tax-tips/rank"):
        assert backend_in_process.post(path, json=body).status_code == 422


def test_api_accepts_exactly_the_known_supply_groups():
    assert get_args(SupplyGroup) == SUPPLY_GROUPS


# תכנון מס

def test_tax_ranking_depends_on_the_basket():
    fresh, dry = ({t["id"]: t for t in rank_tax_tips(b, GROUPS)} for b in (VEGETABLES, DRY))
    assert fresh["stock"]["score"] == 85 and dry["stock"]["score"] == 40
    assert list(fresh)[1] == "stock" and list(dry)[1] == "pension"
    assert "עגבניות" in fresh["vat"]["basket_note"] and "מע\"מ אפס" not in dry["vat"]["basket_note"]
    assert fresh["pension"]["basket_note"] == ""  # תלוי בהכנסה השנתית ולא בסל


def test_losing_and_high_margin_baskets_change_the_matching_tips():
    losing = {t["id"]: t for t in rank_tax_tips(Basket([item(10, 8, name="אורז")]), GROUPS)}
    assert losing["advances"]["score"] == 80
    cheap = {t["id"]: t for t in rank_tax_tips(Basket([item(2, 10, name="אורז")]), GROUPS)}
    assert cheap["micro"]["score"] == 65 and "20%" in cheap["micro"]["basket_note"]
    assert cheap["advances"]["score"] == 60


def test_tax_through_the_api_matches_core():
    assert api.tax_tips(VEGETABLES)["tips"] == rank_tax_tips(VEGETABLES, GROUPS)
    assert api.tax_tips()["tips"] == rank_tax_tips()


# במסך

def _demo():
    at = AppTest.from_file(APP, default_timeout=60).run()
    next(b for b in at.button if b.label == "טעינת סל הדגמה").click().run()
    return at


def _submit(at, name):
    next(b for b in at.button if b.label == f"חישוב ההצעה של {name}").click().run()


def _card(at, name):
    return next(m.value for m in at.markdown if "sb-tip-name" in m.value and name in m.value)


def test_delivery_fields_update_the_card():
    at = _demo()
    at.number_input(key="disc_bikurey-hasade").set_value(10.0)
    at.number_input(key="deliv_bikurey-hasade").set_value(100.0)
    _submit(at, "ביכורי השדה")
    assert "חסר סכום הזמנה" in _card(at, "ביכורי השדה")
    at.number_input(key="order_bikurey-hasade").set_value(2000.0)
    _submit(at, "ביכורי השדה")
    card = _card(at, "ביכורי השדה")
    assert not at.exception and "מקום 1" in card and "-0.68 ₪" in card and "900.00 ₪" in card


def test_replacing_the_basket_removes_its_quotes():
    at = _demo()
    at.number_input(key="disc_shufersal").set_value(10.0)
    _submit(at, SUPPLIERS["shufersal"]["name"])
    assert at.number_input(key="disc_shufersal").value == 10
    at.button(key="build_demo").click().run()
    at.button(key="build_demo_yes").click().run()
    assert not at.exception and at.number_input(key="disc_shufersal").value == 0


def test_quotes_are_saved_updated_and_loaded_with_their_basket(accounts):
    result = api.sign_up("בודקת", "a@example.com", "password-a-1")
    at = AppTest.from_file(APP, default_timeout=60)
    at.session_state["auth_token"], at.session_state["auth_user"] = result["token"], result["user"]
    at.run()
    shufersal = SUPPLIERS["shufersal"]["name"]

    def click(label):
        next(b for b in at.button if b.label == label).click().run()

    def enter(discount):
        at.number_input(key="disc_shufersal").set_value(discount)
        _submit(at, shufersal)

    click("טעינת סל הדגמה")
    at.number_input(key="deliv_shufersal").set_value(80.0)
    at.number_input(key="order_shufersal").set_value(1000.0)
    enter(10.0)
    at.text_input(key="save_name").input("בדיקה")
    click("שמירת הסל")
    for saved, change in ((10, None), (7, 7.0)):
        if change:
            enter(change)
            at.button(key="saved_update").click().run()
            at.button(key="saved_update_yes").click().run()
        enter(3.0)
        at.button(key="saved_load").click().run()
        at.button(key="saved_load_yes").click().run()
        assert not at.exception
        assert at.number_input(key="disc_shufersal").value == saved
        assert at.number_input(key="deliv_shufersal").value == 80


def test_grams_and_kg_get_the_same_saving():
    def saving(qty, unit):
        tomatoes = item(6, 9, qty, "0.2", "עגבניות")
        tomatoes.unit = unit
        return ranked(Basket([tomatoes]), {"bikurey-hasade": Quote(Dec(10), Dec(100), Dec(2000))})["bikurey-hasade"]

    assert saving(500, UNIT_GRAM)["saving"] == saving("0.5", UNIT_KG)["saving"]
    assert saving(500, UNIT_GRAM)["saving"]["goods"] == Dec("0.375")  # 6/0.8 × 0.5 × 10%
