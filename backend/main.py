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
from backend.schemas import BasketIn, ExplainIn, RankIn, ScenarioIn
from core.advice import SUPPLY_GROUPS, load_suppliers, load_tax_tips, rank_suppliers, rank_tax_tips
from core.calculations import BasketResult, compute
from core.catalog import load_catalog
from core.scenarios import compare, make_alternative
from core.validation import validate_basket

SECRETS_PATH = Path(__file__).resolve().parent.parent / ".streamlit" / "secrets.toml"

# בלי /docs ציבורי: ה-API פנימי ומשמש רק את ה-Frontend
app = FastAPI(title="SmartBasket AI API", docs_url=None, redoc_url=None, openapi_url=None)


def _api_key() -> str | None:
    """משתנה סביבה (בענן), ואם אין - .streamlit/secrets.toml (פיתוח מקומי, לא עולה ל-Git)."""
    key = os.environ.get("ANTHROPIC_API_KEY")
    if key:
        return key
    try:
        return tomllib.loads(SECRETS_PATH.read_text(encoding="utf-8-sig")).get("ANTHROPIC_API_KEY")
    except (OSError, tomllib.TOMLDecodeError):
        return None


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


@app.post("/suppliers/rank")
def suppliers_rank(body: RankIn) -> list[dict]:
    table = load_catalog()
    groups = dict(zip(table["name"], table["supply_group"]))
    basket = body.basket.to_basket() if body.basket else None
    try:
        rows = rank_suppliers(basket, groups, body.discounts)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    return [{**r, "saving": str(r["saving"])} for r in rows]


@app.get("/tax-tips")
def tax_tips() -> dict:
    return {"tax_year": load_tax_tips()["tax_year"], "tips": rank_tax_tips()}


@app.post("/explain")
def explain_result(body: ExplainIn) -> dict:
    payload = body.payload
    if set(payload) != ALLOWED_KEYS:  # רק ערכים מחושבים, בלי שדות נוספים
        raise HTTPException(422, "מבנה הנתונים להסבר אינו תקין.")
    try:
        return {"ai": True, "text": explain(payload, _api_key()), "error": None}
    except LLMUnavailable as e:
        try:
            text = rule_based_explanation(payload)
        except (KeyError, TypeError, ValueError) as bad:
            raise HTTPException(422, "מבנה הנתונים להסבר אינו תקין.") from bad
        return {"ai": False, "text": text, "error": str(e)}
