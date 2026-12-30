"""בדיקות לשמירת סלים. הבדיקות הרגילות לא ניגשות לרשת.
בדיקה מול מסד אמיתי רצה רק אם TEST_DATABASE_URL מוגדר (ענף testing ב-Neon)."""
import os
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from core import storage
from core.basket_io import COL_QTY, catalog_rows_to_df
from core.catalog import load_catalog
from frontend.ui.saved_baskets import basket_to_data, data_to_df

APP = str(Path(__file__).resolve().parent.parent / "frontend" / "app.py")


def _button(at, label):
    return next(b for b in at.button if b.label == label)


@pytest.fixture
def fake_db(monkeypatch):
    db = {}

    def save(url, name, data):
        db[len(db) + 1] = (storage.check_name(name), data)
        return len(db)

    monkeypatch.setattr("backend.main._database_url", lambda: "postgresql://example")
    monkeypatch.setattr("core.storage.save_basket", save)
    monkeypatch.setattr("core.storage.list_baskets", lambda url: [(i, v[0]) for i, v in db.items()])
    monkeypatch.setattr("core.storage.load_basket", lambda url, i: db[i][1])
    return db


def test_name_is_checked_before_the_network():
    for bad in ("", "   ", None, "א" * (storage.MAX_NAME + 1)):
        with pytest.raises(ValueError):
            storage.save_basket("postgresql://example", bad, {})


def test_missing_connection_gives_clear_error():
    with pytest.raises(storage.StorageError, match="חיבור"):
        storage.list_baskets(None)


def test_neon_uses_http_and_other_servers_use_a_regular_connection(monkeypatch):
    called = []
    monkeypatch.setattr(storage, "_run_postgres", lambda url, sql, params: called.append("postgres") or [])

    def fake_http(request, timeout):
        called.append(request.host)
        raise OSError
    monkeypatch.setattr(storage.urllib.request, "urlopen", fake_http)
    assert storage.list_baskets("postgresql://u@postgres.railway.internal:5432/railway") == []
    with pytest.raises(storage.StorageError):
        storage.list_baskets("postgresql://u@ep-x.neon.tech/neondb")
    assert called == ["postgres", "postgres", "ep-x.neon.tech"]


def test_unreachable_server_gives_clear_error_without_the_address():
    with pytest.raises(storage.StorageError, match="אין תקשורת") as error:
        storage.list_baskets("postgresql://user:hidden@127.0.0.1:1/db")
    assert "hidden" not in str(error.value)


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
    at.button(key="home_new_basket_yes").click().run()
    assert len(at.session_state["basket_df"]) == 0  # הסל ריק, ולכן הטעינה לא צריכה אישור
    at.radio(key="pay_method").set_value("מזומן").run()
    _button(at, "טעינת הסל שנבחר").click().run()
    assert not at.exception
    assert list(at.session_state["basket_df"][COL_QTY]) == [1, 2, 2]
    assert at.radio(key="pay_method").value == "אשראי" and at.number_input(key="rate_pct").value == 2.0


def _saved_then_changed(at):
    """שומרים את סל ההדגמה, ואז משנים את תנאי התשלום. מחזיר את טבלת הסל לפני הטעינה."""
    _button(at, "טעינת סל הדגמה").click().run()
    at.text_input(key="save_name").input("בדיקה")
    _button(at, "שמירת הסל").click().run()
    at.radio(key="pay_method").set_value("אשראי").run()
    return at.session_state["basket_df"].copy()


def test_load_asks_before_replacing_and_cancel_keeps_everything(fake_db):
    at = AppTest.from_file(APP, default_timeout=60).run()
    before = _saved_then_changed(at)
    _button(at, "טעינת הסל שנבחר").click().run()
    assert any("בדיקה" in w.value and "תחליף" in w.value for w in at.warning)
    assert at.radio(key="pay_method").value == "אשראי"  # עוד לא נטען כלום
    at.button(key="saved_load_no").click().run()
    assert not at.exception and not any("תחליף" in w.value for w in at.warning)
    assert at.session_state["basket_df"].equals(before) and at.radio(key="pay_method").value == "אשראי"


def test_confirm_loads_the_saved_basket(fake_db):
    at = AppTest.from_file(APP, default_timeout=60).run()
    _saved_then_changed(at)
    _button(at, "טעינת הסל שנבחר").click().run()
    at.button(key="saved_load_yes").click().run()
    assert not at.exception and not any("תחליף" in w.value for w in at.warning)
    assert at.radio(key="pay_method").value == "מזומן" and any("הסל נטען" in s.value for s in at.success)


def test_failed_load_keeps_the_current_basket(fake_db, monkeypatch):
    at = AppTest.from_file(APP, default_timeout=60).run()
    before = _saved_then_changed(at)

    def fail(url, basket_id):
        raise storage.StorageError("אין תקשורת")
    monkeypatch.setattr("core.storage.load_basket", fail)
    _button(at, "טעינת הסל שנבחר").click().run()
    at.button(key="saved_load_yes").click().run()
    assert any("אין תקשורת" in e.value for e in at.error)
    assert at.session_state["basket_df"].equals(before)


def test_empty_name_shows_error(fake_db):
    at = AppTest.from_file(APP, default_timeout=60).run()
    _button(at, "שמירת הסל").click().run()
    assert any("שם לסל" in e.value for e in at.error) and not fake_db


def test_app_works_without_connection(monkeypatch):
    monkeypatch.setattr("backend.main._database_url", lambda: None)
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
