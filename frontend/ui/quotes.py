"""הצעות המחיר שהמשתמש הזין לסל שלו. הן שייכות לסל אחד: כשמחליפים סל, הן מתחלפות או נמחקות איתו.

הערכים נמצאים ב-st.session_state, כלומר רק אצל המשתמש הנוכחי. אין כאן שום חישוב."""
from __future__ import annotations

import sys
from typing import Optional

import streamlit as st

# שדה בהצעה -> תחילית המפתח של תיבת הקלט
KEYS = {"discount_pct": "disc_", "delivery_fee": "deliv_", "order_value": "order_"}
MAX_DISCOUNT = 50.0


def key(field: str, supplier_id: str) -> str:
    return KEYS[field] + supplier_id


def read(supplier_ids: list[str]) -> dict[str, dict]:
    """רק הצעות שהוזן בהן משהו. שדה ריק נשאר None, כדי שהובלה לא ידועה לא תיחשב כחינם."""
    out = {}
    for sid in supplier_ids:
        quote = {f: st.session_state.get(key(f, sid)) for f in KEYS}
        if any(v is not None for v in (quote["delivery_fee"], quote["order_value"])) or quote["discount_pct"]:
            out[sid] = {**quote, "discount_pct": quote["discount_pct"] or 0.0}
    return out


def stored() -> dict[str, dict]:
    """כל ההצעות שהוזנו, לשמירה עם הסל."""
    prefix = KEYS["discount_pct"]
    return read([k.removeprefix(prefix) for k in st.session_state if str(k).startswith(prefix)])


def clear() -> None:
    for k in [k for k in st.session_state if str(k).startswith(tuple(KEYS.values()))]:
        del st.session_state[k]


def replace(saved: Optional[dict]) -> None:
    """ההצעות של הסל שנטען במקום ההצעות של הסל הקודם. ערך לא תקין מדולג."""
    clear()
    for sid, quote in (saved or {}).items():
        for field in KEYS:
            try:
                value = float(quote.get(field))  # נשמר כמחרוזת, כמו כל סכום ב-API
            except (TypeError, ValueError):
                continue
            if 0 <= value <= (MAX_DISCOUNT if field == "discount_pct" else sys.float_info.max):
                st.session_state[key(field, sid)] = value
