"""בדיקות למד הרווחיות (חצי עיגול עם מחוג). המד הוא תצוגה בלבד של BasketResult.

הסכומים הצפויים חושבו קודם בנפרד לפי נוסחאות האפיון.
"""
from decimal import Decimal as Dec
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from core.calculations import compute
from core.models import Basket, PaymentTerms
from tests.helpers import CREDIT_TERMS, item, stitch_basket
from frontend.ui.gauge import YELLOW_HALF_WIDTH, gauge_html, needle_position

APP = str(Path(__file__).resolve().parent.parent / "frontend" / "app.py")


def _cash(buy, sell, qty=1):
    return compute(Basket([item(buy, sell, qty)], PaymentTerms()))


def _html(result):
    return gauge_html(result, "תרחיש בסיס")


def test_01_demo_basket_is_profit():
    r = compute(stitch_basket())
    assert needle_position(r) > YELLOW_HALF_WIDTH
    assert "✔ רווח תרומתי משוער: <bdi>6.32 ₪</bdi>" in _html(r)


def test_02_reference_basket_is_profit():
    r = compute(Basket([item("6", "9", 2, "0.20")], CREDIT_TERMS))
    assert needle_position(r) > YELLOW_HALF_WIDTH
    assert "<bdi>2.23 ₪</bdi>" in _html(r)


def test_03_loss_is_on_the_left_and_has_no_minus_sign():
    r = _cash("10", "8")
    out = _html(r)
    assert needle_position(r) < -YELLOW_HALF_WIDTH
    assert "▲ הפסד תרומתי משוער: <bdi>2.00 ₪</bdi>" in out
    assert "-2.00" not in out


def test_04_break_even_points_to_the_middle():
    r = _cash("5", "5")
    assert needle_position(r) == 0
    assert "● איזון, רווח תרומתי משוער: <bdi>0.00 ₪</bdi>" in _html(r)


@pytest.mark.parametrize("sell", ["1.004", "0.996"])
def test_05_amount_that_rounds_to_zero_is_break_even(sell):
    r = _cash("1", sell)
    assert needle_position(r) == 0
    assert "<bdi>0.00 ₪</bdi>" in _html(r)


def test_06_one_agora_is_already_outside_the_yellow_zone():
    assert needle_position(_cash("1", "1.005")) > YELLOW_HALF_WIDTH
    assert needle_position(_cash("1", "0.99")) < -YELLOW_HALF_WIDTH


def test_07_needle_stops_at_the_ends():
    assert needle_position(_cash("1", "10")) == pytest.approx(1)     # שיעור רווחיות 90%
    assert needle_position(_cash("10", "2")) == pytest.approx(-1)    # הפסד גדול מההכנסות


def test_08_zero_revenue_does_not_crash():
    r = _cash("3", "0")
    assert r.margin is None
    assert needle_position(r) == -1
    assert "<bdi>3.00 ₪</bdi>" in _html(r)


def test_09_bigger_margin_moves_needle_right():
    positions = [needle_position(_cash("10", s)) for s in ("8", "9.5", "10", "10.5", "13")]
    assert positions == sorted(positions) and len(set(positions)) == len(positions)


def test_image_has_text_alternative():
    out = _html(compute(stitch_basket()))
    assert 'alt="מד רווחיות, תרחיש בסיס: רווח תרומתי משוער 6.32 ₪"' in out
    assert "data:image/svg+xml;base64," in out


# --- ממשק ---

def _run_demo(method="מזומן"):
    at = AppTest.from_file(APP, default_timeout=60).run()
    next(b for b in at.button if b.label == "טעינת סל הדגמה").click().run()
    if method == "אשראי":
        next(r for r in at.radio if r.label == "אמצעי תשלום של העסקה").set_value("אשראי").run()
    assert not at.exception
    return at


def _gauges(at):
    return [m.value for m in at.markdown if 'class="sb-gauge"' in m.value]


def test_10_two_gauges_replace_the_status_boxes():
    at = _run_demo("אשראי")
    base, alt = _gauges(at)
    assert "תרחיש בסיס" in base and "תרחיש חלופי" in alt
    assert "<bdi>6.32 ₪</bdi>" in base and "<bdi>6.32 ₪</bdi>" in alt
    assert not any("מצב הסל:" in m.value for m in at.markdown)


def test_11_slider_updates_only_the_alternative_gauge():
    at = _run_demo("אשראי")
    at.slider(key="sim_price").set_value(-30).run()
    base, alt = _gauges(at)
    assert "<bdi>6.32 ₪</bdi>" in base
    assert "הפסד תרומתי משוער: <bdi>4.61 ₪</bdi>" in alt


def test_12_changing_payment_method_updates_amount():
    assert "<bdi>7.38 ₪</bdi>" in _gauges(_run_demo("מזומן"))[0]
    assert "<bdi>6.32 ₪</bdi>" in _gauges(_run_demo("אשראי"))[0]


def test_13_no_gauge_for_empty_basket():
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    assert _gauges(at) == []
