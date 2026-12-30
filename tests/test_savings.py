"""הצעות לצמצום עלויות בסל, וההסבר החינמי של ה-AI. בלי רשת: httpx.post מוחלף בכל בדיקה."""
from decimal import Decimal as Dec
from pathlib import Path

import httpx
import pytest
from streamlit.testing.v1 import AppTest

from backend import main
from backend.ai import savings as ai
from backend.ai.llm_client import LLMUnavailable
from core.calculations import compute, round2
from core.models import Basket
from core.savings import KIND_BELOW_COST, KIND_BUY, KIND_FEE, KIND_SPOILAGE, MAX_TIPS, saving_tips
from frontend import api_client as api

from .helpers import item, stitch_basket

APP = str(Path(__file__).resolve().parent.parent / "frontend" / "app.py")


def _payload(basket=None):
    basket = basket or stitch_basket()
    return ai.build_savings_payload(basket, compute(basket), saving_tips(basket))


def _reply(monkeypatch, text="כדאי להתחיל בעגבניות.", status=200, finish="stop", body=None):
    calls = []

    def post(url, **kwargs):
        calls.append(kwargs)
        data = body if body is not None else {"choices": [{"finish_reason": finish, "message": {"content": text}}]}
        return httpx.Response(status, json=data)

    monkeypatch.setattr(ai.httpx, "post", post)
    return calls


# ---------- ההצעות ----------

def test_tips_are_ranked_and_match_known_scenario():
    tips = saving_tips(stitch_basket())
    assert tips[0].kind == KIND_SPOILAGE and tips[0].product == "עגבניות"
    assert round2(tips[0].saving) == Dec("1.67")  # כמו בתרחיש הבדיקה: פחת מ-20% ל-10%
    assert "מ-20% ל-10%" in tips[0].action
    assert [t.saving for t in tips] == sorted((t.saving for t in tips), reverse=True)
    assert len(tips) <= MAX_TIPS


def test_tips_differ_between_baskets():
    assert saving_tips(Basket([item(5, 8, name="אורז")]))[0].product == "אורז"
    assert saving_tips(Basket([item(3, 8, name="קמח")]))[0].product == "קמח"


def test_fee_tip_only_for_credit_and_equals_the_fee():
    fee_tip = next(t for t in saving_tips(stitch_basket()) if t.kind == KIND_FEE)
    assert fee_tip.saving == compute(stitch_basket()).fee
    assert not any(t.kind == KIND_FEE for t in saving_tips(Basket([item(5, 8)])))


def test_product_sold_below_cost_gets_a_break_even_buy_price():
    tips = saving_tips(Basket([item(10, 9, 2, "0.10")]))
    tip = next(t for t in tips if t.kind == KIND_BELOW_COST)
    assert "ל-8.1 ₪" in tip.action  # 9 * 0.9
    assert not any(t.kind == KIND_BUY for t in tips)


def test_no_tips_when_nothing_costs_money():
    assert saving_tips(Basket([item(0, 5)])) == []


def test_tips_do_not_change_the_basket_and_reject_invalid_input():
    basket = stitch_basket()
    saving_tips(basket)
    assert basket == stitch_basket()
    with pytest.raises(ValueError):
        saving_tips(Basket([item(None, 5)]))


# ---------- ה-AI והגיבוי ----------

def test_ai_text_is_returned_and_only_the_payload_is_sent(monkeypatch):
    calls = _reply(monkeypatch, "כדאי להתחיל בעגבניות: חיסכון של 1.67 ₪.")
    assert "1.67" in ai.explain_savings(_payload(), "test-key")
    assert calls[0]["headers"] == {"Authorization": "Bearer test-key"}
    assert "test-key" not in str(calls[0]["json"])


@pytest.mark.parametrize("reply", [
    {"text": "אפשר לחסוך 999 ₪."},                      # מספר שלא חושב
    {"status": 429}, {"status": 400}, {"status": 503},
    {"finish": "length"}, {"text": ""}, {"text": None},
    {"body": {"choices": []}}, {"body": []},
])
def test_bad_replies_are_unavailable(monkeypatch, reply):
    _reply(monkeypatch, **reply)
    with pytest.raises(LLMUnavailable):
        ai.explain_savings(_payload(), "test-key")


def test_network_error_is_unavailable(monkeypatch):
    def post(*a, **k):
        raise httpx.ConnectTimeout("x")
    monkeypatch.setattr(ai.httpx, "post", post)
    with pytest.raises(LLMUnavailable):
        ai.explain_savings(_payload(), "test-key")


@pytest.mark.parametrize("key", [None, "", "הדביקו-כאן"])
def test_missing_key_never_calls_the_service(monkeypatch, key):
    calls = _reply(monkeypatch)
    with pytest.raises(LLMUnavailable):
        ai.explain_savings(_payload(), key)
    assert calls == []


def test_api_falls_back_to_rules_and_uses_ai_with_a_key(monkeypatch):
    res = api.explain_savings(stitch_basket())
    assert res["ai"] is False and "עגבניות" in res["text"] and "1.67" in res["text"] and res["error"]
    _reply(monkeypatch)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    assert api.explain_savings(stitch_basket()) == {"ai": True, "text": "כדאי להתחיל בעגבניות.", "error": None}


def test_api_rejects_invalid_basket(backend_in_process):
    assert backend_in_process.post("/savings", json={"items": []}).status_code == 422


# ---------- המסך ----------

def _md(at):
    return " ".join(m.value for m in at.markdown)


def test_screen_shows_tips_and_labels_the_fallback():
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert "איך לצמצם עלויות בסל הזה?" not in [h.value for h in at.header]
    next(b for b in at.button if b.key == "ai_demo").click().run()
    assert "איך לצמצם עלויות בסל הזה?" in [h.value for h in at.header]
    assert "savings_result" not in at.session_state  # אין קריאה ל-AI בלי לחיצה
    next(b for b in at.button if b.key == "savings_explain").click().run()
    assert not at.exception
    assert "הסבר מבוסס כללים - לא AI" in _md(at) and "הסבר שנוצר על ידי AI" not in _md(at)


def test_screen_escapes_and_labels_ai_text(monkeypatch):
    _reply(monkeypatch, "<b>שלום</b>")
    monkeypatch.setattr(main, "_secret", lambda name: "test-key" if name == "GEMINI_API_KEY" else None)
    at = AppTest.from_file(APP, default_timeout=60).run()
    next(b for b in at.button if b.key == "ai_demo").click().run()
    next(b for b in at.button if b.key == "savings_explain").click().run()
    assert "הסבר שנוצר על ידי AI" in _md(at) and "&lt;b&gt;" in _md(at)
