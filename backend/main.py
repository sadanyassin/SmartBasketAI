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

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from backend import auth
from backend.ai import cache, demo_only, guard, limits
from backend.ai.fallback import rule_based_explanation
from backend.ai.llm_client import LLMUnavailable, explain, model_name
from backend.ai.payload import build_payload
from backend.schemas import (BasketIn, RankIn, SaveBasketIn, ScenarioIn, SignInIn, SignUpIn,
                             SpoilageEstimateIn, TaxIn, UpdateBasketIn)
from core import advice, storage
from core.advice import SUPPLY_GROUPS, load_suppliers, load_tax_tips, rank_suppliers, rank_tax_tips
from core.calculations import BasketResult, LineTotal, compute, line_totals
from core.catalog import load_catalog
from core.product_profit import product_profit
from core.report import build_report
from core.scenarios import compare, describe_change, make_alternative
from core.spoilage import SpoilageRecord, estimate_spoilage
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
    except storage.NotFoundError as e:
        raise HTTPException(404, str(e)) from e
    except storage.StorageError as e:
        raise HTTPException(503, str(e)) from e


def _auth_config() -> tuple[str, str] | None:
    """(כתובת Neon Auth, ה-Origin שנשלח אליו). ‏None = ההתחברות לא מוגדרת, ואז השמירה כבויה."""
    base = _secret("NEON_AUTH_BASE_URL")
    return (base, _secret("NEON_AUTH_ORIGIN") or "http://localhost:8000") if base else None


def _auth(action):
    """מריץ פעולה מול Neon Auth, עם הכתובת המוגדרת."""
    config = _auth_config()
    if config is None:
        raise HTTPException(503, "ההתחברות לא מוגדרת בשרת.")
    try:
        return action(*config)
    except auth.AuthError as e:
        raise HTTPException(e.status, str(e)) from e


def _token(authorization: str | None = Header(None)) -> str:
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(401, "צריך להתחבר כדי לבצע את הפעולה.")
    return token.strip()


def _current_user(token: str = Depends(_token)) -> dict:
    """רץ בכל בקשה מוגנת: הזהות נקבעת רק לפי מה ש-Neon מחזיר, ולא לפי שום דבר שהלקוח שלח."""
    user = _auth(lambda base, origin: auth.get_user(base, origin, token))
    if user is None:
        raise HTTPException(401, "ההתחברות פגה. צריך להתחבר מחדש.")
    return user


@app.exception_handler(RequestValidationError)
async def _invalid_request(request: Request, error: RequestValidationError):
    if request.url.path.startswith("/auth"):  # ברירת המחדל מחזירה את הקלט, וכאן יש בו סיסמה
        return JSONResponse({"detail": "הבקשה אינה תקינה."}, status_code=422)
    return await request_validation_exception_handler(request, error)


def _result(r: BasketResult | LineTotal) -> dict:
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


@app.post("/lines")
def lines(basket: BasketIn) -> dict:
    """סכום לכל מוצר וסה"כ. לא דורש סל תקין: בשורה שחסר בה נתון הסכום הוא null."""
    items, total = line_totals(basket.to_basket().items)
    return {"lines": [_result(line) for line in items], "total": _result(total)}


@app.post("/product-profit")
def product_profit_endpoint(basket: BasketIn) -> dict:
    """תרומה משוערת של כל מוצר בסל, והעמלה הקבועה בנפרד. לא דורש סל תקין: מה שחסר בו מוחזר כ-null."""
    result = product_profit(basket.to_basket())
    return {"lines": [_result(line) for line in result.lines], "fixed_fee": None if result.fixed_fee is None
            else str(result.fixed_fee), "total": None if result.total is None else str(result.total),
            "complete": result.complete}


@app.post("/report")
def report(basket: BasketIn) -> dict:
    """דוח הרווחיות כטקסט CSV. נוצר בזיכרון ומוחזר, לא נשמר ולא נשלח לשום מקום. סל לא תקין = 422."""
    b = basket.to_basket()
    if not b.items:
        raise HTTPException(422, "אין סל להפקת דוח.")
    try:
        return {"csv": build_report(b)}
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


@app.post("/spoilage/estimate")
def spoilage_estimate(body: SpoilageEstimateIn) -> dict:
    """אומדן שיעור פחת מרישומי נרכש/נזרק שהמשתמש הזין. בלי מצב: לא נשמר, לא פונה למסד ולא ל-AI.
    נתון חסר או שגוי מחזיר errors בעברית ובלי אומדן."""
    try:
        e = estimate_spoilage([SpoilageRecord(**r.model_dump()) for r in body.records])
    except ValueError as error:
        return {"errors": str(error).split("\n"), "estimate": None}
    return {"errors": [], "estimate": {**{k: str(v) if isinstance(v, Decimal) else v for k, v in asdict(e).items()},
                                       "rate_pct": str(e.rate * 100)}}


def _scenario(body: ScenarioIn) -> tuple:
    """(בסיס, חלופה, המידע להסבר). הכול מחושב כאן, מהסל ומפרמטרי התרחיש."""
    base_basket = body.basket.to_basket()
    base = _compute(base_basket)
    alt_basket = make_alternative(base_basket, body.price_change_pct, body.spoilage_overrides,
                                  body.method, body.buy_change_pct)
    alt = _compute(alt_basket)
    change = describe_change(base_basket, body.price_change_pct, body.buy_change_pct, body.spoilage_overrides,
                             body.method)
    return base, alt, build_payload(base_basket, alt_basket, base, alt, change)


@app.post("/scenario")
def scenario(body: ScenarioIn) -> dict:
    base, alt, payload = _scenario(body)
    return {
        "base": _result(base),
        "alternative": _result(alt),
        "delta": {k: str(v) for k, v in compare(base, alt).items()},
        "payload": payload,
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
    return {"enabled": _database_url() is not None and _auth_config() is not None}


def _signed_in(result: tuple[str, dict]) -> dict:
    token, user = result
    return {"token": token, "user": {"email": user["email"], "name": user["name"]}}


@app.post("/auth/sign-up")
def sign_up(body: SignUpIn) -> dict:
    return _signed_in(_auth(lambda base, origin: auth.sign_up(
        base, origin, body.name, body.email, body.password.get_secret_value())))


@app.post("/auth/sign-in")
def sign_in(body: SignInIn) -> dict:
    return _signed_in(_auth(lambda base, origin: auth.sign_in(
        base, origin, body.email, body.password.get_secret_value())))


@app.post("/auth/sign-out")
def sign_out(token: str = Depends(_token)) -> dict:
    _auth(lambda base, origin: auth.sign_out(base, origin, token))
    return {"ok": True}


@app.get("/auth/me")
def me(user: dict = Depends(_current_user)) -> dict:
    return {"email": user["email"], "name": user["name"]}


# כל פעולה על סלים דורשת משתמש מחובר, ומסוננת לפי המזהה שלו
@app.get("/baskets")
def baskets_list(user: dict = Depends(_current_user)) -> list:
    return _storage(lambda: storage.list_baskets(_database_url(), user["id"]))


@app.post("/baskets")
def baskets_save(body: SaveBasketIn, user: dict = Depends(_current_user)) -> dict:
    return {"id": _storage(lambda: storage.save_basket(_database_url(), user["id"], body.name,
                                                       body.data.model_dump(mode="json", exclude_unset=True)))}


@app.get("/baskets/{basket_id}")
def baskets_load(basket_id: int, user: dict = Depends(_current_user)) -> dict:
    return _storage(lambda: storage.load_basket(_database_url(), user["id"], basket_id))


@app.put("/baskets/{basket_id}")
def baskets_update(basket_id: int, body: UpdateBasketIn, user: dict = Depends(_current_user)) -> dict:
    _storage(lambda: storage.update_basket(_database_url(), user["id"], basket_id, body.name,
                                           body.data.model_dump(mode="json", exclude_unset=True)))
    return {"id": basket_id}


@app.delete("/baskets/{basket_id}")
def baskets_delete(basket_id: int, user: dict = Depends(_current_user)) -> dict:
    _storage(lambda: storage.delete_basket(_database_url(), user["id"], basket_id))
    return {"ok": True}


def _ai_text(payload: dict, authorization: str | None,
             not_allowed: str | None) -> tuple[str | None, str | None]:
    """(טקסט של המודל, None) או (None, למה אין). רק למשתמש מחובר, לנתוני הדגמה ובמגבלת בקשות. תשובה שמורה לא נספרת."""
    if not authorization:
        return None, "הסבר AI זמין רק למשתמשים מחוברים."
    try:
        user = _current_user(_token(authorization))
    except HTTPException as e:
        if e.status_code == 401:  # חיבור שפג: ה-Frontend מנתק ומבקש להתחבר שוב
            raise
        return None, str(e.detail)
    if not_allowed:  # שום דבר לא נשלח, ולא נספרת בקשה
        return None, not_allowed
    key = _secret("GEMINI_API_KEY")
    if not key:  # בלי מפתח לא נספרת בקשה
        return None, "לא הוגדר מפתח API לשירות ה-AI."
    cached = cache.get(payload, model_name())
    if cached:  # לא פונים ל-Google, ולא נספרת בקשה
        return cached, None
    blocked = limits.check(user["id"])
    if blocked:
        return None, blocked
    try:
        text = explain(payload, key)
    except LLMUnavailable as e:
        return None, str(e)
    wrong = guard.problem(text, payload)
    if wrong:
        return None, wrong
    cache.put(payload, model_name(), text)
    return text, None


@app.post("/explain")
def explain_result(body: ScenarioIn, authorization: str | None = Header(None)) -> dict:
    # הלקוח שולח סל ופרמטרים, לא תוצאות: המודל מקבל רק מה שחושב כאן
    payload = _scenario(body)[2]
    not_allowed = demo_only.check(body.basket.to_basket(), body.method)
    text, error = _ai_text(payload, authorization, not_allowed)
    if text:
        return {"ai": True, "text": text, "error": None}
    return {"ai": False, "text": rule_based_explanation(payload), "error": error}
