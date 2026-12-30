"""קנייה לפי יחידה, ק"ג או גרם: חישוב, המרה, בדיקות קלט ועדכון הסכומים במסך."""
from decimal import Decimal as Dec
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from core.basket_io import (COL_BUY, COL_BUY_TAG, COL_NAME, COL_QTY, COL_SELL, COL_UNIT, catalog_rows_to_df,
                            convert_changed_units, convert_row, df_to_items, units_by_index)
from core.calculations import compute, line_totals, round2
from core.catalog import load_catalog
from core.models import TAG_DEMO, TAG_ENTERED, TAG_ESTIMATE, UNIT_GRAM, UNIT_KG, UNIT_PIECE, Basket
from core.scenarios import make_alternative
from core.validation import validate_basket
from frontend import api_client as api
from frontend.ui.saved_baskets import data_to_df

from .helpers import CREDIT_TERMS, item

APP = str(Path(__file__).resolve().parent.parent / "frontend" / "app.py")
CATALOG = load_catalog()


def weighed(buy, sell, qty, unit, d="0", name="עגבניות"):
    it = item(buy, sell, qty, d, name)
    it.unit = unit
    return it


def row(name="לחם", **changes):
    return {**catalog_rows_to_df(CATALOG, [name]).iloc[0].to_dict(), **changes}


# חישוב

def test_reference_case_by_weight():
    """מקרה הבדיקה מהאפיון, כש-2 היחידות הן 2 ק"ג או 2000 גרם."""
    for qty, unit in ((2, UNIT_KG), (2000, UNIT_GRAM)):
        r = compute(Basket([weighed(6, 9, qty, unit, "0.2")], CREDIT_TERMS))
        assert [str(round2(v)) for v in (r.revenue, r.cost, r.fee, r.profit, r.break_even)] == \
            ["18.00", "15.00", "0.77", "2.23", "15.74"]


def test_grams_and_kg_are_identical_in_every_result():
    assert compute(Basket([weighed(6, "9.90", 350, UNIT_GRAM, "0.1")], CREDIT_TERMS)) == \
        compute(Basket([weighed(6, "9.90", "0.35", UNIT_KG, "0.1")], CREDIT_TERMS))


@pytest.mark.parametrize("grams, price, shown", [
    (333, "8.99", "2.99"),   # 2.99367
    (250, "9.90", "2.48"),   # 2.475 מתעגל למעלה
    (1, "9.00", "0.01"),     # 0.009
])
def test_rounding_happens_only_in_display(grams, price, shown):
    revenue = compute(Basket([weighed(0, price, grams, UNIT_GRAM)])).revenue
    assert revenue == Dec(price) * grams / 1000 and str(round2(revenue)) == shown


def test_mixed_basket_lines_add_up_to_the_total():
    basket = Basket([item("4.20", "6.00", 1, "0.05"), weighed(6, 9, 500, UNIT_GRAM, "0.2"),
                     weighed(5, 8, "1.25", UNIT_KG)])
    lines, total = line_totals(basket.items)
    result = compute(basket)
    assert [line.revenue for line in lines] == [Dec("6"), Dec("4.5"), Dec("10")]
    assert (total.revenue, total.cost) == (result.revenue, result.cost)
    assert sum(line.cost for line in lines) == total.cost


def test_line_with_missing_data_has_no_sum_and_blocks_only_the_total():
    lines, total = line_totals([item(None, 9), item(1, 2, 3)])
    assert lines[0].revenue is None and lines[1].revenue == 6
    assert total.revenue is None and total.cost is None


def test_scenario_keeps_the_unit():
    alt = make_alternative(Basket([weighed(6, 10, 500, UNIT_GRAM)]), Dec(10))
    assert compute(alt).revenue == Dec("5.5")


# בדיקות קלט

def test_fraction_is_allowed_only_by_weight():
    assert validate_basket(Basket([weighed(6, 9, "0.5", UNIT_KG)])) == []
    assert any("מספר שלם" in e for e in validate_basket(Basket([weighed(6, 9, "0.5", UNIT_PIECE)])))


@pytest.mark.parametrize("unit", [UNIT_KG, UNIT_GRAM])
def test_weight_must_be_positive(unit):
    for qty in (0, -1, None):
        assert any("כמות" in e for e in validate_basket(Basket([weighed(6, 9, qty, unit)])))


def test_unknown_unit_is_rejected_by_core_and_api():
    bad = Basket([weighed(6, 9, 1, "ליטר")])
    assert any("יחידת המידה" in e for e in validate_basket(bad)) and api.validate(bad) == validate_basket(bad)
    with pytest.raises(ValueError):
        compute(bad)


# API

def test_unit_and_lines_pass_through_the_api():
    basket = Basket([weighed(6, 9, 750, UNIT_GRAM, "0.2"), item(1, 2, 3)], CREDIT_TERMS)
    assert api.calculate(basket) == compute(basket)
    assert api.lines(basket) == line_totals(basket.items)
    assert api.lines(Basket([item(None, 9)]))[1].revenue is None


# המרה

def test_kg_and_grams_convert_only_the_quantity():
    out, message = convert_row(row("עגבניות", **{COL_UNIT: UNIT_KG, COL_QTY: 1.5}), UNIT_KG, UNIT_GRAM, CATALOG)
    assert (out[COL_QTY], out[COL_SELL]) == (1500, 9) and "1500 גרם" in message
    back, _ = convert_row(out, UNIT_GRAM, UNIT_KG, CATALOG)
    assert back[COL_QTY] == 1.5


def test_piece_to_weight_uses_the_package_weight_and_back():
    # לחם: 6 ₪ לאריזה של 0.75 ק"ג = 8 ₪ לק"ג. שתי אריזות = 1.5 ק"ג, ואותו סכום
    out, _ = convert_row(row(**{COL_QTY: 2.0}), UNIT_PIECE, UNIT_GRAM, CATALOG)
    assert (out[COL_BUY], out[COL_SELL], out[COL_QTY], out[COL_UNIT]) == (5.6, 8, 1500, UNIT_GRAM)
    it = df_to_items(pd.DataFrame([out]), CATALOG)[0]
    assert it.buy_tag == TAG_DEMO and compute(Basket([it])).revenue == 12
    back, _ = convert_row(out, UNIT_GRAM, UNIT_PIECE, CATALOG)
    assert (back[COL_BUY], back[COL_SELL], back[COL_QTY]) == (4.2, 6, 2)


@pytest.mark.parametrize("name", list(CATALOG["name"]))
def test_every_catalog_price_survives_a_round_trip(name):
    start = row(name)
    there, _ = convert_row(start, UNIT_PIECE, UNIT_KG, CATALOG)
    back, _ = convert_row(there, UNIT_KG, UNIT_PIECE, CATALOG)
    assert [back[c] for c in (COL_BUY, COL_SELL, COL_QTY)] == [start[c] for c in (COL_BUY, COL_SELL, COL_QTY)]


def test_entered_price_converted_by_a_mock_weight_becomes_an_estimate():
    out, _ = convert_row(row(**{COL_BUY: 4.5, COL_BUY_TAG: TAG_ENTERED}), UNIT_PIECE, UNIT_KG, CATALOG)
    assert out[COL_BUY] == 6 and out[COL_BUY_TAG] == TAG_ESTIMATE


def test_product_outside_the_catalog_is_not_guessed():
    start = row(**{COL_NAME: "גבינה", COL_QTY: 2.0})
    out, message = convert_row(start, UNIT_PIECE, UNIT_KG, CATALOG)
    assert out == {**start, COL_UNIT: UNIT_KG} and "בדקו" in message


def test_only_the_changed_row_is_converted_after_a_row_was_deleted():
    df = catalog_rows_to_df(CATALOG, ["חלב", "לחם", "עגבניות"])
    previous = units_by_index(df)
    df = df.drop(index=0)
    df.loc[1, COL_UNIT] = UNIT_KG
    out, messages, changed = convert_changed_units(df, previous, CATALOG)
    assert changed and len(messages) == 1
    assert list(out[COL_SELL]) == [8, 9] and list(out[COL_QTY]) == [0.75, 1]


def test_basket_saved_before_units_existed_loads_as_pieces():
    df = data_to_df({"rows": [{COL_NAME: "לחם", COL_BUY: 4.2, COL_SELL: 6, COL_QTY: 2}], "payment": {}})
    assert list(df[COL_UNIT]) == [UNIT_PIECE] and df_to_items(df)[0].priced_qty == 2


# המסך

def _app():
    return AppTest.from_file(APP, default_timeout=60).run().button(key="build_demo").click().run()


def _field(kind, label):
    return next(w for w in kind if w.label == label and w.key.startswith("row_form_"))


def _totals(at):
    table = next(t.value for t in at.table if 'סה"כ מחיר המוצר' in t.value.columns)
    cards = [m.value for m in at.markdown if 'סה"כ' in m.value.replace("&quot;", '"') and "sb-card" in m.value]
    return table, cards


def test_changing_quantity_updates_line_and_total():
    at = _app()
    table, cards = _totals(at)
    assert table.loc["לחם", 'סה"כ מחיר המוצר'] == "6.00 ₪" and "37.00 ₪" in cards[0] and "29.62 ₪" in cards[1]
    _field(at.number_input, COL_QTY).set_value(3.0).run()
    at.button(key="row_form_save").click().run()
    table, cards = _totals(at)
    assert not at.exception and table.loc["לחם", 'סה"כ מחיר המוצר'] == "18.00 ₪"
    assert table.loc["לחם", 'סה"כ עלות המוצר (כולל פחת)'] == "13.26 ₪"
    assert "49.00 ₪" in cards[0] and "38.46 ₪" in cards[1]


def test_choosing_grams_in_the_form_then_changing_the_weight():
    at = _app()
    _field(at.selectbox, COL_UNIT).set_value(UNIT_GRAM).run()
    assert not at.exception and _field(at.number_input, COL_QTY).value == 750
    assert _field(at.number_input, COL_SELL).value == 8
    _field(at.number_input, COL_QTY).set_value(500.0).run()
    at.button(key="row_form_save").click().run()
    table, cards = _totals(at)
    assert not at.exception and table.loc["לחם", "כמות"] == "500 גרם"
    assert table.loc["לחם", 'סה"כ מחיר המוצר'] == "4.00 ₪" and "35.00 ₪" in cards[0]
