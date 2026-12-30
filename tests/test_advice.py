"""בדיקות לספקים, לתכנון מס, לשינוי מחירי ספקים, למשקלים ולברקודים."""
from decimal import Decimal as Dec
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from core.advice import (SUPPLY_GROUPS, Quote, load_suppliers, quote_saving, rank_suppliers, rank_tax_tips)
from core.barcode import is_valid_ean13
from core.calculations import compute, round2
from core.catalog import load_catalog
from core.scenarios import make_alternative
from tests.helpers import item, stitch_basket

APP = str(Path(__file__).resolve().parent.parent / "frontend" / "app.py")
CATALOG = load_catalog()
GROUPS = dict(zip(CATALOG["name"], CATALOG["supply_group"]))
SUPPLIERS = {s["id"]: s for s in load_suppliers()["suppliers"]}


def test_catalog_has_weight_group_and_unique_valid_barcodes():
    assert len(CATALOG) == 12 and CATALOG["barcode"].is_unique
    assert all(is_valid_ean13(c) and c.startswith("20") for c in CATALOG["barcode"])
    assert (CATALOG["weight_kg"] > 0).all() and set(CATALOG["supply_group"]) <= set(SUPPLY_GROUPS)


def test_default_ranking_is_by_fit_score_with_shared_places():
    rows = rank_suppliers(None, GROUPS)
    assert [(r["id"], r["score"], r["rank"]) for r in rows[:2]] == [("shufersal", 80, 1), ("rami-levy", 63, 2)]
    assert [r["rank"] for r in rows] == [1, 2, 3, 3, 3, 6, 7]


def test_quote_saving_counts_only_covered_products():
    basket = stitch_basket()
    # עגבניות: עלות מתואמת 6/0.8 × 2 = 15.00, הנחה 10% = 1.50. כל הסל: K = 29.62, 10% = 2.96
    assert round2(quote_saving(basket, SUPPLIERS["bikurey-hasade"], Quote(Dec(10)), GROUPS)["net"]) == Dec("1.50")
    assert round2(quote_saving(basket, SUPPLIERS["shufersal"], Quote(Dec(10)), GROUPS)["net"]) == Dec("2.96")
    assert basket.items[2].buy_price == Dec("6.00")  # הסל המקורי לא משתנה
    with pytest.raises(ValueError):
        quote_saving(basket, SUPPLIERS["shufersal"], Quote(Dec(101)), GROUPS)


def test_unknown_product_counts_only_for_general_supplier():
    basket = stitch_basket()
    basket.items = [item("10", "15", 1, "0", "מוצר חדש")]
    assert quote_saving(basket, SUPPLIERS["shufersal"], Quote(Dec(10)), GROUPS)["net"] == 0
    assert quote_saving(basket, SUPPLIERS["rami-levy"], Quote(Dec(10)), GROUPS)["net"] == 1


def test_real_quote_moves_supplier_to_first_place():
    rows = rank_suppliers(stitch_basket(), GROUPS, {"bikurey-hasade": Quote(Dec(10)), "shufersal": Quote(Dec(1))})
    assert [r["id"] for r in rows[:2]] == ["bikurey-hasade", "shufersal"]


def test_every_suggestion_has_a_source_and_tax_is_ranked():
    tips = rank_tax_tips()
    assert [t["id"] for t in tips] == ["vat", "pension", "study-fund", "stock", "advances", "micro"]
    for row in [*SUPPLIERS.values(), *tips]:
        assert row["check"] and all(url.startswith("https://") for _, url in row["sources"])


def test_supplier_price_change_in_scenario():
    base = stitch_basket()
    alt = make_alternative(base, buy_change_pct=Dec("5"))
    # 29.6210... × 1.05 = 31.10, ולכן הרווח יורד מ-6.32 ל-4.84
    assert round2(compute(alt).cost) == Dec("31.10") and round2(compute(alt).profit) == Dec("4.84")
    assert round2(compute(base).profit) == Dec("6.32")


def _cards(at, label):
    tab = next(t for t in at.tabs if t.label == label)
    return [m.value for m in tab.markdown if "sb-tip-name" in m.value]


def test_tabs_work_without_a_basket():
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    assert len(_cards(at, "ספקים")) == 7 and len(_cards(at, "תכנון מס")) == 6


def test_quote_and_supplier_slider_update_the_screen():
    at = AppTest.from_file(APP, default_timeout=60).run()
    next(b for b in at.button if b.label == "טעינת סל הדגמה").click().run()
    at.number_input(key="disc_bikurey-hasade").set_value(10.0)
    at.slider(key="sim_buy").set_value(5)
    next(b for b in at.button if b.label == "חישוב ההצעה של ביכורי השדה").click().run()
    assert not at.exception
    first = _cards(at, "ספקים")[0]
    assert "ביכורי השדה" in first and "1.50 ₪" in first
    assert any("שינוי מחירי הקנייה מהספקים ב-+5%" in m.value for m in at.markdown)
