"""בדיקות למשקל בק"ג ולברקודים של מאגר המוצרים."""
import pytest

from smartbasket.barcode import ean13_modules, is_valid_ean13
from smartbasket.catalog import find_product, load_products


def test_every_product_has_unique_valid_internal_barcode():
    codes = [p.barcode for p in load_products()]
    assert len(set(codes)) == 12
    assert all(is_valid_ean13(c) and c.startswith("20") for c in codes)


@pytest.mark.parametrize("code", ["4006381333932", "400638133393", "40063813339ab", ""])
def test_invalid_barcode_rejected(code):
    assert not is_valid_ean13(code)
    with pytest.raises(ValueError):
        ean13_modules(code)


def test_known_ean13_is_valid():
    assert is_valid_ean13("4006381333931")  # דוגמה מוכרת לספרת ביקורת
    assert len(ean13_modules("4006381333931")) == 95


def test_weight_and_price_per_kg():
    assert all(p.weight_kg > 0 for p in load_products())
    pasta = find_product("פסטה 0.5 ק\"ג")
    assert pasta.weight_kg == 0.5
    assert pasta.price_per_kg == pytest.approx(11.80)
