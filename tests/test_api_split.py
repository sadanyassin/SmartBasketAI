"""בדיקות לפיצול Frontend / Backend: ה-API מחזיר את אותם מספרים, וה-Frontend לא מחשב בעצמו."""
import ast
from decimal import Decimal as Dec
from pathlib import Path

import httpx
import pytest
from streamlit.testing.v1 import AppTest

from backend import auth
from core import storage
from core.advice import Quote, rank_suppliers
from core.calculations import compute, round2
from core.catalog import load_catalog
from core.models import CASH, Basket, PaymentTerms
from core.scenarios import make_alternative
from frontend import api_client as api
from tests import fakes
from tests.helpers import CREDIT_TERMS, item, stitch_basket

ROOT = Path(__file__).resolve().parent.parent
APP = str(ROOT / "frontend" / "app.py")


def test_reference_case_through_the_api():
    r = api.calculate(Basket([item("6", "9", 2, "0.20")], CREDIT_TERMS))
    assert [str(round2(v)) for v in (r.revenue, r.cost, r.fee, r.profit, r.break_even)] == \
        ["18.00", "15.00", "0.77", "2.23", "15.74"]


@pytest.mark.parametrize("basket", [stitch_basket(), stitch_basket(terms=PaymentTerms(CASH)),
                                    Basket([item("3", "0")])])
def test_api_result_is_identical_to_direct_calculation(basket):
    assert api.calculate(basket) == compute(basket)  # כולל דיוק מלא ו-margin=None


def test_scenario_matches_direct_calculation():
    basket = stitch_basket()
    base, alt, delta, payload = api.scenario(basket, -30, 0, {2: Dec("0.10")}, "cash", "בדיקה")
    expected = compute(make_alternative(basket, Dec(-30), {2: Dec("0.10")}, "cash"))
    assert base == compute(basket) and alt == expected
    assert delta["profit"] == expected.profit - base.profit
    assert payload["change_tested"] == "בדיקה"


def test_validation_errors_pass_through_and_invalid_basket_is_never_computed():
    bad = Basket([item(None, "9")])
    assert any("חסר מחיר קנייה" in e for e in api.validate(bad))
    with pytest.raises(api.BackendError):
        api.calculate(bad)


def test_supplier_ranking_matches_core():
    basket = stitch_basket()
    catalog = load_catalog()
    groups = dict(zip(catalog["name"], catalog["supply_group"]))
    first = api.suppliers()["suppliers"][0]["id"]
    quote = {"discount_pct": Dec(10), "delivery_fee": Dec(50), "order_value": Dec(1000)}
    assert api.rank_suppliers(basket, {first: quote}) == rank_suppliers(basket, groups, {first: Quote(**quote)})


def test_catalog_is_the_same_table():
    assert api.catalog().equals(load_catalog())


def test_explain_without_key_is_labelled_not_ai():
    *_, payload = api.scenario(stitch_basket(), 0, 0, None, None, "ללא שינוי")
    res = api.explain(payload)
    assert res["ai"] is False and res["error"] and res["text"]


def test_explain_rejects_extra_fields(backend_in_process):
    *_, payload = api.scenario(stitch_basket(), 0, 0, None, None, "")
    bad = {**payload, "customer": "x"}
    assert backend_in_process.post("/explain", json={"payload": bad}).status_code == 422


def test_api_docs_are_not_exposed(backend_in_process):
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert backend_in_process.get(path).status_code == 404


def test_clear_message_when_backend_is_down(monkeypatch):
    def refuse(request):
        raise httpx.ConnectError("refused")

    client = httpx.Client(base_url="http://backend.test", transport=httpx.MockTransport(refuse))
    monkeypatch.setattr(api, "_http_client", lambda: client)
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    assert [e.value for e in at.error] == [api.UNAVAILABLE]
    assert not at.tabs


def test_frontend_does_not_calculate():
    """ה-Frontend מייבא מ-core רק טיפוסים, עיגול להצגה והמרת טבלה - לא חישוב, בדיקות קלט או AI."""
    forbidden_modules = ("backend", "core.storage", "core.scenarios", "core.advice", "core.catalog", "core.validation", "anthropic")
    forbidden_names = {"compute"}
    for path in (ROOT / "frontend").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8-sig"))):
            if isinstance(node, ast.ImportFrom):
                assert not (node.module or "").startswith(forbidden_modules), f"{path.name}: {node.module}"
                assert not forbidden_names & {a.name for a in node.names}, path.name
            elif isinstance(node, ast.Import):
                assert not any(a.name.startswith(forbidden_modules) for a in node.names), path.name


def test_long_product_name_is_accepted_like_before_the_split():
    basket = Basket([item("1", "2", name="א" * 1000)])
    assert api.validate(basket) == [] and api.calculate(basket) == compute(basket)


def test_failure_after_startup_shows_a_message_not_a_traceback(monkeypatch):
    def broken():
        raise api.BackendError(api.UNAVAILABLE)

    monkeypatch.setattr(api, "catalog", broken)
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    assert [e.value for e in at.error] == [api.UNAVAILABLE]


def test_basket_name_limit_matches_the_storage_layer():
    assert api.MAX_BASKET_NAME == storage.MAX_NAME


def test_database_address_stays_in_the_backend(monkeypatch, backend_in_process):
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:secret-value@127.0.0.1:1/db")
    monkeypatch.setenv("NEON_AUTH_BASE_URL", fakes.BASE_URL)
    neon = fakes.FakeNeon()
    monkeypatch.setattr(auth, "_http", neon.client)
    token = api.sign_up("בודקת", "a@example.com", "password-a-1")["token"]
    assert api.storage_enabled() is True
    response = backend_in_process.get("/baskets", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 503 and "secret-value" not in response.text
    with pytest.raises(api.BackendError, match="אין תקשורת"):
        api.list_baskets(token)


def test_storage_is_off_without_an_address():
    assert api.storage_enabled() is False
    with pytest.raises(api.BackendError, match="לא מוגדרת"):
        api.list_baskets("x" * 32)


def test_saving_stays_off_when_only_the_database_is_configured(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:p@127.0.0.1:1/db")
    assert api.storage_enabled() is False  # בלי התחברות אין שמירה, כדי שסלים לא ייחשפו


def test_saved_basket_without_rows_is_rejected(backend_in_process, accounts):
    token = api.sign_up("בודקת", "a@example.com", "password-a-1")["token"]
    response = backend_in_process.post("/baskets", json={"name": "x", "data": {"payment": {}}},
                                       headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 422
