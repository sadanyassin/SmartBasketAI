"""בדיקות לשמירת סלים. הבדיקות הרגילות לא ניגשות לרשת.
בדיקה מול מסד אמיתי רצה רק אם TEST_DATABASE_URL מוגדר (ענף testing ב-Neon)."""
import os
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from core import storage
from core.basket_io import COL_QTY, catalog_rows_to_df
from core.catalog import load_catalog
from ui.saved_baskets import basket_to_data, data_to_df

APP = str(Path(__file__).resolve().parent.parent / "app.py")


def _button(at, label):
    return next(b for b in at.button if b.label == label)


@pytest.fixture
def fake_db(monkeypatch):
    db = {}

    def save(url, name, data):
        db[len(db) + 1] = (storage.check_name(name), data)
        return len(db)

    monkeypatch.setattr("ui.saved_baskets._url", lambda: "postgresql://example")
    monkeypatch.setattr("ui.saved_baskets.save_basket", save)
    monkeypatch.setattr("ui.saved_baskets.list_baskets", lambda url: [(i, v[0]) for i, v in db.items()])
    monkeypatch.setattr("ui.saved_baskets.load_basket", lambda url, i: db[i][1])
    return db


def test_name_is_checked_before_the_network():
    for bad in ("", "   ", None, "א" * (storage.MAX_NAME + 1)):
        with pytest.raises(ValueError):
            storage.save_basket("postgresql://example", bad, {})


def test_missing_connection_gives_clear_error():
    with pytest.raises(storage.StorageError, match="חיבור"):
        storage.list_baskets(None)


def test_table_round_trip_keeps_values_and_missing_price():
    df = catalog_rows_to_df(load_catalog(), ["לחם", "חלב"])
    df["מחיר קנייה (₪)"] = [4.2, None]
    back = data_to_df(basket_to_data(df, {}))
    assert list(back["מוצר"]) == ["לחם", "חלב"] and back["מחיר קנייה (₪)"].isna().tolist() == [False, True]


def test_save_change_and_load_in_the_app(fake_db):
    at = AppTest.from_file(APP, default_timeout=60).run()
    _button(at, "טעינת סל הדגמה").click().run()
    at.radio(key="pay_method").set_value("אשראי").run()
    at.number_input(key="rate_pct").set_value(2.0).run()
    at.text_input(key="save_name").input("בדיקה")
    _button(at, "שמירת הסל").click().run()
    assert fake_db[1][1]["payment"]["rate_pct"] == 2.0
    _button(at, "בניית סל חדש").click().run()
    at.radio(key="pay_method").set_value("מזומן").run()
    _button(at, "טעינת הסל שנבחר").click().run()
    assert not at.exception
    assert list(at.session_state["basket_df"][COL_QTY]) == [1, 2, 2]
    assert at.radio(key="pay_method").value == "אשראי" and at.number_input(key="rate_pct").value == 2.0


def test_empty_name_shows_error(fake_db):
    at = AppTest.from_file(APP, default_timeout=60).run()
    _button(at, "שמירת הסל").click().run()
    assert any("שם לסל" in e.value for e in at.error) and not fake_db


def test_app_works_without_connection(monkeypatch):
    monkeypatch.setattr("ui.saved_baskets._url", lambda: None)
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception and any("לא מחוברת" in i.value for i in at.info)


@pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="TEST_DATABASE_URL לא מוגדר")
def test_real_round_trip():
    url = os.environ["TEST_DATABASE_URL"]
    data = basket_to_data(catalog_rows_to_df(load_catalog(), ["לחם"]), {"pay_method": "מזומן"})
    new_id = storage.save_basket(url, "בדיקה אוטומטית", data)
    try:
        assert storage.load_basket(url, new_id) == data
        assert new_id in [i for i, _ in storage.list_baskets(url)]
    finally:
        storage._run(url, f"DELETE FROM {storage.TABLE} WHERE id = $1", [new_id])
