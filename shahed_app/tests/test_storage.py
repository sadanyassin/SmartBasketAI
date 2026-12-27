"""בדיקות לשכבת השמירה ב-Neon.

רוב הבדיקות לא פותחות חיבור לרשת. בדיקת הסיבוב המלא (שמירה, טעינה, מחיקה)
רצה רק אם DATABASE_URL מוגדר בסביבה, כדי שהבדיקות יעברו גם בלי חיבור.
"""
import os

import pytest

from smartbasket import storage

ROWS = [
    {"מוצר": "לחם", "קטגוריה": "יבש", "כמות": 1.0, "מחיר מכירה": 7.0, "מחיר קנייה": 5.0, "פחת %": 1.0},
    {"מוצר": "חלב", "קטגוריה": "חלב-מקורר", "כמות": 2.0, "מחיר מכירה": 7.2, "מחיר קנייה": None, "פחת %": 10.0},
]


def test_empty_name_rejected_before_any_network_call():
    with pytest.raises(ValueError, match="שם"):
        storage.save_basket("postgresql://example", "   ", "card", 0.5, 0.015, ROWS)


def test_too_long_name_rejected():
    with pytest.raises(ValueError):
        storage.save_basket("postgresql://example", "א" * (storage.MAX_BASKET_NAME + 1), "card", 0.5, 0.015, ROWS)


def test_missing_url_gives_hebrew_error():
    with pytest.raises(storage.StorageError, match="DATABASE_URL"):
        storage.list_baskets(None)


def test_clean_rows_replaces_nan_with_none():
    rows = [{"a": float("nan"), "b": 1.0, "c": "x"}]
    assert storage.clean_rows(rows) == [{"a": None, "b": 1.0, "c": "x"}]


@pytest.mark.skipif(not os.environ.get("DATABASE_URL"), reason="אין DATABASE_URL בסביבה")
def test_save_load_delete_round_trip_on_neon():
    url = os.environ["DATABASE_URL"]
    new_id = storage.save_basket(url, "בדיקה אוטומטית", "cash", 0.5, 0.015, ROWS)
    try:
        got = storage.load_basket(url, new_id)
        assert got["name"] == "בדיקה אוטומטית"
        assert got["payment_method"] == "cash"
        assert got["rows"] == ROWS
    finally:
        storage.delete_basket(url, new_id)
