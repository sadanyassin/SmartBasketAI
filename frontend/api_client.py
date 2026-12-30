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

from core.calculations import BasketResult
from core.models import Basket

DEFAULT_URL = "http://127.0.0.1:8000"
TIMEOUT_SECONDS = 15.0
EXPLAIN_TIMEOUT_SECONDS = 200.0  # שירות ה-AI עשוי לקחת זמן
STORAGE_TIMEOUT_SECONDS = 40.0  # שמירה פונה למסד כמה פעמים
MAX_BASKET_NAME = 80  # כמו ב-core/storage.py, ובדיקה שומרת שלא ייפרדו
UNAVAILABLE = "השרת של האפליקציה לא זמין כרגע. נסו לרענן את הדף בעוד רגע."

_client: Optional[httpx.Client] = None


class BackendError(Exception):
    """ה-Backend לא זמין או דחה את הבקשה. ההודעה בעברית ומוצגת למשתמש."""


def _http_client() -> httpx.Client:
    global _client
    if _client is None:
        url = os.environ.get("BACKEND_URL") or DEFAULT_URL
        _client = httpx.Client(base_url=url, timeout=TIMEOUT_SECONDS, trust_env=False)
    return _client


def _call(method: str, path: str, **kwargs):
    try:
        response = _http_client().request(method, path, **kwargs)
        if response.status_code in (400, 503) and path.startswith("/baskets"):
            raise BackendError(response.json()["detail"])  # הודעה בעברית משכבת השמירה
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


def scenario(basket: Basket, price_change_pct, buy_change_pct, spoilage_overrides: Optional[dict],
             method: Optional[str], change_tested: str):
    """מחזיר (בסיס, חלופה, הפרשים, המידע להסבר ה-AI)."""
    data = _call("POST", "/scenario", json=_plain({
        "basket": asdict(basket),
        "price_change_pct": Decimal(price_change_pct),
        "buy_change_pct": Decimal(buy_change_pct),
        "spoilage_overrides": spoilage_overrides,
        "method": method,
        "change_tested": change_tested,
    }))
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


def save_basket(name: str, data: dict) -> int:
    return _call("POST", "/baskets", json={"name": name, "data": data}, timeout=STORAGE_TIMEOUT_SECONDS)["id"]


def list_baskets() -> list[tuple[int, str]]:
    return [tuple(row) for row in _call("GET", "/baskets", timeout=STORAGE_TIMEOUT_SECONDS)]


def load_basket(basket_id: int) -> dict:
    return _call("GET", f"/baskets/{int(basket_id)}", timeout=STORAGE_TIMEOUT_SECONDS)


def explain(payload: dict) -> dict:
    return _call("POST", "/explain", json={"payload": payload}, timeout=EXPLAIN_TIMEOUT_SECONDS)
