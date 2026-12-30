"""מד רווחיות: חצי עיגול עם מחוג. תצוגה בלבד של BasketResult, בלי חישוב עסקי חדש.

הפסד משמאל, איזון באמצע, רווח מימין. המחוג זז לפי שיעור הרווחיות (P/R), והמצב
(הפסד/איזון/רווח) נלקח מ-result.status כדי שהמד לא יסתור את החישוב.
"""
from __future__ import annotations

import base64
import html
import math

from core.calculations import STATUS_BREAK_EVEN, STATUS_LOSS, STATUS_PROFIT, BasketResult
from frontend.ui import components as ui

# בחירות תצוגה (לא נתוני ענף). המיקומים בסולם של -1 (קצה שמאל) עד 1 (קצה ימין).
FULL_SCALE_MARGIN = 0.5      # שיעור רווחיות (או הפסד) שמביא את המחוג לקצה
YELLOW_HALF_WIDTH = 0.08     # חצי רוחב פס האיזון
MIN_OFFSET = 0.12            # רווח או הפסד זעיר עדיין נראה מחוץ לפס הצהוב

_CX, _CY, _R = 100, 100, 80


def needle_position(result: BasketResult) -> float:
    if result.status == STATUS_BREAK_EVEN:
        return 0.0
    share = 1.0 if result.margin is None else min(abs(float(result.margin)) / FULL_SCALE_MARGIN, 1.0)
    offset = MIN_OFFSET + (1 - MIN_OFFSET) * share
    return -offset if result.status == STATUS_LOSS else offset


def _point(position: float, radius: float) -> str:
    angle = math.radians(90 - 90 * position)
    return f"{_CX + radius * math.cos(angle):.2f} {_CY - radius * math.sin(angle):.2f}"


def _arc(start: float, end: float, color: str) -> str:
    return (f'<path d="M {_point(start, _R)} A {_R} {_R} 0 0 1 {_point(end, _R)}" '
            f'fill="none" stroke="{color}" stroke-width="22"/>')


def gauge_svg(position: float) -> str:
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 112">'
            + _arc(-1, -YELLOW_HALF_WIDTH, ui.LOSS)
            + _arc(-YELLOW_HALF_WIDTH, YELLOW_HALF_WIDTH, ui.YELLOW)
            + _arc(YELLOW_HALF_WIDTH, 1, ui.PRIMARY)
            + f'<path d="M {_CX} {_CY} L {_point(position, 74)}" stroke="{ui.INK}" '
              'stroke-width="4" stroke-linecap="round"/>'
            + f'<circle cx="{_CX}" cy="{_CY}" r="7" fill="{ui.INK}"/></svg>')


def gauge_html(result: BasketResult, title: str) -> str:
    icon, label, color = {
        STATUS_PROFIT: ("✔", "רווח תרומתי משוער", ui.PRIMARY),
        STATUS_BREAK_EVEN: ("●", "איזון, רווח תרומתי משוער", ui.AMBER),
        STATUS_LOSS: ("▲", "הפסד תרומתי משוער", ui.LOSS),
    }[result.status]
    # המילה "הפסד" מציינת את הכיוון; סימן מינוס מוצג הפוך בטקסט מימין לשמאל
    amount = ui.money(abs(result.profit))
    alt = html.escape(f"מד רווחיות, {title}: {label} {amount}")
    svg = base64.b64encode(gauge_svg(needle_position(result)).encode("utf-8")).decode("ascii")
    return ('<div class="sb-gauge">'
            f'<img src="data:image/svg+xml;base64,{svg}" alt="{alt}">'
            '<div class="ends"><span>הפסד</span><span>איזון</span><span>רווח</span></div>'
            f'<div class="amount" style="color:{color}">{icon} {label}: <bdi>{amount}</bdi></div>'
            '<div class="note">מיקום המחוג לפי שיעור הרווחיות; קצה המד = 50% או יותר</div>'
            '</div>')
