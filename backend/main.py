"""SmartBasket AI - שרת ה-Backend (FastAPI): כל החישובים, נתוני ההדגמה והסבר ה-AI.

הרצה מתיקיית הפרויקט:  uvicorn backend.main:app --port 8000
ה-Frontend (Streamlit) פונה לשרת הזה. בענן השרת לא חשוף לאינטרנט, רק לרשת הפנימית.
"""
from __future__ import annotations

import os
import tomllib
from dataclasses import asdict
from decimal import Decimal
from pathlib import Path

from fastapi import FastAPI, HTTPException

from backend.ai.fallback import rule_based_explanation
from backend.ai.llm_client import LLMUnavailable, explain
from backend.ai.payload import ALLOWED_KEYS, build_payload
from backend.schemas import BasketIn, ExplainIn, RankIn, SaveBasketIn, ScenarioIn, TaxIn
from core import advice, storage
from core.advice import SUPPLY_GROUPS, load_suppliers, load_tax_tips, rank_suppliers, rank_tax_tips
from core.calculations import BasketResult, compute
from core.catalog import load_catalog
from core.scenarios import compare, make_alternative
from core.validation import validate_basket

SECRETS_PATH = Path(__file__).resolve().parent.parent / ".streamlit" / "secrets.toml"

# בלי /docs ציבורי: ה-API פנימי ומשמש רק את ה-Frontend
app = FastAPI(title="SmartBasket AI API", docs_url=None, redoc_url=None, openapi_url=None)


def _secret(name: str) -> str | None:
    """משתנה סביבה (בענן), ואם אין - .streamlit/secrets.toml (פיתוח מקומי, לא עולה ל-Git)."""
    value = os.environ.get(name)
    if not value:
        try:
            value = tomllib.loads(SECRETS_PATH.read_text(encoding="utf-8-sig")).get(name)
        except (OSError, tomllib.TOMLDecodeError):
            return None
    return str(value or "").strip() or None


def _database_url() -> str | None:
    """כתובת המסד (יש בה סיסמה) נקראת רק כאן, ולא נשלחת ל-Frontend."""
    return _secret("DATABASE_URL")


def _storage(action):
    """מריץ פעולת שמירה. ההודעות של core.storage בעברית ובלי פרטי החיבור, ולכן מותר להחזיר אותן."""
    try:
        return action()
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    except storage.StorageError as e:
        raise HTTPException(503, str(e)) from e


def _result(r: BasketResult) -> dict:
    return {k: str(v) if isinstance(v, Decimal) else v for k, v in asdict(r).items()}


def _compute(basket) -> BasketResult:
    try:
        return compute(basket)
    except ValueError as e:  # קלט לא תקין לעולם לא עובר בשקט
        raise HTTPException(422, str(e)) from e


@app.get("/health")
def health() -> dict:
    return {"ok": True}


@app.get("/catalog")
def catalog() -> list[dict]:
    return load_catalog().to_dict("records")


@app.post("/validate")
def validate(basket: BasketIn) -> dict:
    return {"errors": validate_basket(basket.to_basket())}


@app.post("/calculate")
def calculate(basket: BasketIn) -> dict:
    return _result(_compute(basket.to_basket()))


@app.post("/scenario")
def scenario(body: ScenarioIn) -> dict:
    base_basket = body.basket.to_basket()
    base = _compute(base_basket)
    alt_basket = make_alternative(base_basket, body.price_change_pct, body.spoilage_overrides,
                                  body.method, body.buy_change_pct)
    alt = _compute(alt_basket)
    return {
        "base": _result(base),
        "alternative": _result(alt),
        "delta": {k: str(v) for k, v in compare(base, alt).items()},
        "payload": build_payload(base_basket, alt_basket, base, alt, body.change_tested),
    }


@app.get("/suppliers")
def suppliers() -> dict:
    return {**load_suppliers(), "supply_groups": list(SUPPLY_GROUPS)}


def _basket_and_groups(body: TaxIn) -> tuple:
    """הסל (או None) והסוג של כל מוצר: מהקטלוג, ולמוצרים אחרים לפי מה שהמשתמש בחר."""
    table = load_catalog()
    groups = {**body.groups, **dict(zip(table["name"], table["supply_group"]))}
    return (body.basket.to_basket() if body.basket else None), groups


@app.post("/suppliers/rank")
def suppliers_rank(body: RankIn) -> list[dict]:
    quotes = {supplier: advice.Quote(**q.model_dump()) for supplier, q in body.quotes.items()}
    try:
        rows = rank_suppliers(*_basket_and_groups(body), quotes)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    return [{**r, "saving": r["saving"] and {k: str(v) for k, v in r["saving"].items()},
             "break_even_order": None if r["break_even_order"] is None else str(r["break_even_order"])} for r in rows]


@app.post("/tax-tips/rank")
def tax_tips(body: TaxIn) -> dict:
    try:
        tips = rank_tax_tips(*_basket_and_groups(body))
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    return {"tax_year": load_tax_tips()["tax_year"], "tips": tips}


@app.get("/storage")
def storage_status() -> dict:
    return {"enabled": _database_url() is not None}


@app.get("/baskets")
def baskets_list() -> list:
    return _storage(lambda: storage.list_baskets(_database_url()))


@app.post("/baskets")
def baskets_save(body: SaveBasketIn) -> dict:
    return {"id": _storage(lambda: storage.save_basket(_database_url(), body.name, body.data.model_dump(mode="json")))}


@app.get("/baskets/{basket_id}")
def baskets_load(basket_id: int) -> dict:
    return _storage(lambda: storage.load_basket(_database_url(), basket_id))


@app.post("/explain")
def explain_result(body: ExplainIn) -> dict:
    payload = body.payload
    if set(payload) != ALLOWED_KEYS:  # רק ערכים מחושבים, בלי שדות נוספים
        raise HTTPException(422, "מבנה הנתונים להסבר אינו תקין.")
    try:
        return {"ai": True, "text": explain(payload, _secret("ANTHROPIC_API_KEY")), "error": None}
    except LLMUnavailable as e:
        try:
            text = rule_based_explanation(payload)
        except (KeyError, TypeError, ValueError) as bad:
            raise HTTPException(422, "מבנה הנתונים להסבר אינו תקין.") from bad
        return {"ai": False, "text": text, "error": str(e)}
