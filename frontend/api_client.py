"""הדרך היחידה של ה-Frontend לקבל חישובים ונתונים: קריאות ל-Backend.

כתובת השרת במשתנה הסביבה BACKEND_URL (ברירת מחדל: מקומית). אין כאן שום חישוב עסקי.
"""
from __future__ import annotations

import os
from dataclasses import asdict
from decimal import Decimal
from typing import Optional

import httpx
import pandas as pd

from core.calculations import BasketResult, LineTotal
from core.models import Basket

DEFAULT_URL = "http://127.0.0.1:8000"
TIMEOUT_SECONDS = 15.0
EXPLAIN_TIMEOUT_SECONDS = 90.0  # שירות ה-AI עשוי לקחת זמן (ה-Backend ממתין לו עד 60 שניות)
STORAGE_TIMEOUT_SECONDS = 40.0  # שמירה פונה למסד כמה פעמים
MAX_BASKET_NAME = 80  # כמו ב-core/storage.py, ובדיקה שומרת שלא ייפרדו
UNAVAILABLE = "השרת של האפליקציה לא זמין כרגע. נסו לרענן את הדף בעוד רגע."

_client: Optional[httpx.Client] = None


class BackendError(Exception):
    """ה-Backend לא זמין או דחה את הבקשה. ההודעה בעברית ומוצגת למשתמש."""


class AuthRequired(BackendError):
    """אין חיבור תקף: צריך להתחבר (מחדש)."""


def _http_client() -> httpx.Client:
    global _client
    if _client is None:
        url = os.environ.get("BACKEND_URL") or DEFAULT_URL
        _client = httpx.Client(base_url=url, timeout=TIMEOUT_SECONDS, trust_env=False)
    return _client


def _call(method: str, path: str, token: Optional[str] = None, **kwargs):
    # האסימון נשלח בכל בקשה בנפרד: הלקוח משותף לכל המשתמשים, ולכן אסור לשמור אותו עליו
    if token:
        kwargs["headers"] = {"Authorization": f"Bearer {token}"}
    try:
        response = _http_client().request(method, path, **kwargs)
        if path.startswith(("/baskets", "/auth", "/explain")) and response.status_code in (400, 401, 404, 429, 503):
            error = AuthRequired if response.status_code == 401 and token else BackendError
            raise error(response.json()["detail"])  # הודעה בעברית מה-Backend
        if response.status_code >= 400:
            raise BackendError(UNAVAILABLE)
        return response.json()
    except (httpx.HTTPError, ValueError) as e:
        raise BackendError(UNAVAILABLE) from e


def _plain(value):
    """Decimal -> מחרוזת, כדי שהדיוק יישמר בדרך."""
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_plain(v) for v in value]
    return value


def _basket(basket: Basket) -> dict:
    return _plain(asdict(basket))


def _result(data: dict) -> BasketResult:
    return BasketResult(**{k: v if k == "status" or v is None else Decimal(v) for k, v in data.items()})


def health() -> None:
    _call("GET", "/health")


def catalog() -> pd.DataFrame:
    return pd.DataFrame(_call("GET", "/catalog"))


def validate(basket: Basket) -> list[str]:
    return _call("POST", "/validate", json=_basket(basket))["errors"]


def calculate(basket: Basket) -> BasketResult:
    return _result(_call("POST", "/calculate", json=_basket(basket)))


def lines(basket: Basket) -> tuple[list[LineTotal], LineTotal]:
    """הסכום של כל מוצר והסה"כ. None = חסר נתון בשורה."""
    def line(data: dict) -> LineTotal:
        return LineTotal(**{k: None if v is None else Decimal(v) for k, v in data.items()})

    data = _call("POST", "/lines", json=_basket(basket))
    return [line(x) for x in data["lines"]], line(data["total"])


def product_profit(basket: Basket) -> dict:
    """תרומה משוערת לכל מוצר: {"lines": [...], "fixed_fee", "total", "complete"}. הסכומים כ-Decimal, None = חסר.
    כל החישוב ב-Backend."""
    def num(v):
        return None if v is None else Decimal(v)

    data = _call("POST", "/product-profit", json=_basket(basket))
    lines = [{**x, **{k: num(x[k]) for k in ("revenue", "cost", "variable_fee", "contribution")}}
             for x in data["lines"]]
    return {"lines": lines, "fixed_fee": num(data["fixed_fee"]), "total": num(data["total"]),
            "complete": data["complete"]}


def spoilage_estimate(records: list[dict]) -> dict:
    """אומדן שיעור פחת מרישומים {purchased, discarded, unit}. מחזיר {"errors": [...], "estimate": {...} או None}.
    כל החישוב וההמרות ב-Backend; הערכים בתשובה הם מחרוזות כדי לשמור על הדיוק."""
    return _call("POST", "/spoilage/estimate", json={"records": _plain(records)})


def report(basket: Basket) -> str:
    """טקסט ה-CSV של דוח הרווחיות, כפי שה-Backend בנה אותו מאותם חישובים. סל לא תקין = BackendError."""
    return _call("POST", "/report", json=_basket(basket))["csv"]


def scenario_request(basket: Basket, price_change_pct, buy_change_pct, spoilage_overrides: Optional[dict],
                     method: Optional[str]) -> dict:
    """מה שה-Backend צריך כדי לחשב תרחיש, וגם כדי להסביר אותו."""
    return _plain({
        "basket": asdict(basket),
        "price_change_pct": Decimal(price_change_pct),
        "buy_change_pct": Decimal(buy_change_pct),
        "spoilage_overrides": spoilage_overrides,
        "method": method,
    })


def scenario(request: dict):
    """מחזיר (בסיס, חלופה, הפרשים, המידע להסבר ה-AI)."""
    data = _call("POST", "/scenario", json=request)
    delta = {k: Decimal(v) for k, v in data["delta"].items()}
    return _result(data["base"]), _result(data["alternative"]), delta, data["payload"]


def suppliers() -> dict:
    return _call("GET", "/suppliers")


def rank_suppliers(basket: Optional[Basket], quotes: dict[str, dict], groups: Optional[dict] = None) -> list[dict]:
    """quotes: לכל ספק discount_pct, delivery_fee ו-order_value. groups: סוג של מוצרים שלא בקטלוג."""
    rows = _call("POST", "/suppliers/rank", json={
        "basket": _basket(basket) if basket else None, "quotes": _plain(quotes), "groups": groups or {}})
    return [{**r, "saving": r["saving"] and {k: Decimal(v) for k, v in r["saving"].items()},
             "break_even_order": None if r["break_even_order"] is None else Decimal(r["break_even_order"])}
            for r in rows]


def tax_tips(basket: Optional[Basket] = None, groups: Optional[dict] = None) -> dict:
    return _call("POST", "/tax-tips/rank", json={"basket": _basket(basket) if basket else None, "groups": groups or {}})


def storage_enabled() -> bool:
    return _call("GET", "/storage")["enabled"]


def sign_up(name: str, email: str, password: str) -> dict:
    return _call("POST", "/auth/sign-up", json={"name": name, "email": email, "password": password},
                 timeout=STORAGE_TIMEOUT_SECONDS)


def sign_in(email: str, password: str) -> dict:
    return _call("POST", "/auth/sign-in", json={"email": email, "password": password},
                 timeout=STORAGE_TIMEOUT_SECONDS)


def sign_out(token: str) -> None:
    _call("POST", "/auth/sign-out", token=token, timeout=STORAGE_TIMEOUT_SECONDS)


def save_basket(token: str, name: str, data: dict) -> int:
    return _call("POST", "/baskets", token=token, json={"name": name, "data": data},
                 timeout=STORAGE_TIMEOUT_SECONDS)["id"]


def list_baskets(token: str) -> list[tuple[int, str]]:
    return [tuple(row) for row in _call("GET", "/baskets", token=token, timeout=STORAGE_TIMEOUT_SECONDS)]


def load_basket(token: str, basket_id: int) -> dict:
    return _call("GET", f"/baskets/{int(basket_id)}", token=token, timeout=STORAGE_TIMEOUT_SECONDS)


def update_basket(token: str, basket_id: int, name: str, data: dict) -> None:
    _call("PUT", f"/baskets/{int(basket_id)}", token=token, json={"name": name, "data": data},
          timeout=STORAGE_TIMEOUT_SECONDS)


def delete_basket(token: str, basket_id: int) -> None:
    _call("DELETE", f"/baskets/{int(basket_id)}", token=token, timeout=STORAGE_TIMEOUT_SECONDS)


def explain(request: dict, token: Optional[str] = None) -> dict:
    return _call("POST", "/explain", token, json=request, timeout=EXPLAIN_TIMEOUT_SECONDS)
