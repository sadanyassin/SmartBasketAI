"""חיבור לשירות ה-AI: OpenAI, דרך Responses API. להחלפת ספק מחליפים רק את הקובץ הזה.

המפתח (OPENAI_API_KEY) נמצא רק אצל ה-Backend: משתנה סביבה או .streamlit/secrets.toml. לא נכתב בקוד.
"""
from __future__ import annotations

import os

from .prompt import SYSTEM_PROMPT, build_user_message

DEFAULT_MODEL = "gpt-6-luna"  # אפשר להחליף עם SMARTBASKET_LLM_MODEL
MAX_OUTPUT_TOKENS = 2000  # תקרה לעלות של בקשה אחת. כולל את החשיבה של המודל, ולכן גדולה מ-3 משפטים
TIMEOUT_SECONDS = 30.0


class LLMUnavailable(Exception):
    """שירות ה-AI לא זמין (אין מפתח, אין רשת, שגיאת שירות או סירוב)."""


def _client(api_key: str):
    """בנפרד, כדי שהבדיקות יחליפו את הרשת בשירות מדומה."""
    from openai import OpenAI

    return OpenAI(api_key=api_key, timeout=TIMEOUT_SECONDS, max_retries=1)


def explain(payload: dict, api_key: str | None = None) -> str:
    api_key = api_key or os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise LLMUnavailable("לא הוגדר מפתח API לשירות ה-AI.")
    try:
        import openai
    except ImportError as e:
        raise LLMUnavailable("חבילת openai אינה מותקנת.") from e

    try:
        response = _client(api_key).responses.create(
            model=os.environ.get("SMARTBASKET_LLM_MODEL", DEFAULT_MODEL),
            instructions=SYSTEM_PROMPT,
            input=build_user_message(payload),
            reasoning={"effort": "low"},
            max_output_tokens=MAX_OUTPUT_TOKENS,
            store=False,  # שהתשובה לא תישמר אצל הספק
        )
    except openai.AuthenticationError as e:
        raise LLMUnavailable("מפתח ה-API אינו תקין.") from e
    except openai.RateLimitError as e:  # כולל תקרת הוצאה או יתרה שנגמרה
        raise LLMUnavailable("שירות ה-AI הגביל את הבקשות (מגבלת קצב או תקציב).") from e
    except openai.APIConnectionError as e:
        raise LLMUnavailable("אין חיבור לשירות ה-AI (בדקו חיבור לאינטרנט).") from e
    except openai.APIStatusError as e:
        raise LLMUnavailable(f"שירות ה-AI החזיר שגיאה ({e.status_code}).") from e
    except openai.OpenAIError as e:
        raise LLMUnavailable("שירות ה-AI החזיר תשובה שאי אפשר לקרוא.") from e

    if response.status != "completed":
        raise LLMUnavailable("המודל לא השלים את התשובה.")
    text = (response.output_text or "").strip()
    if not text:  # גם סירוב מגיע כך: בלי טקסט
        raise LLMUnavailable("המודל לא החזיר טקסט.")
    return text
