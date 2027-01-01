"""חיבור לשירות ה-AI: Google Gemini (מסלול חינמי), דרך הממשק התואם ל-OpenAI (chat.completions). להחלפת ספק מחליפים רק את הקובץ הזה.

המפתח (GEMINI_API_KEY) נמצא רק אצל ה-Backend: משתנה סביבה או .streamlit/secrets.toml. לא נכתב בקוד.
"""
from __future__ import annotations

import os

from .prompt import SYSTEM_PROMPT, build_user_message

BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
DEFAULT_MODEL = "gemini-helium"  # אפשר להחליף עם SMARTBASKET_LLM_MODEL
MAX_OUTPUT_TOKENS = 4000  # תקרה לבקשה אחת. כוללת את החשיבה של המודל, ולכן גדולה בהרבה מ-3 משפטים
TIMEOUT_SECONDS = 60.0  # ניסיון אחד בלבד, פחות מההמתנה של ה-Frontend


class LLMUnavailable(Exception):
    """שירות ה-AI לא זמין (אין מפתח, אין רשת, שגיאת שירות או סירוב)."""


def _client(api_key: str):
    """בנפרד, כדי שהבדיקות יחליפו את הרשת בשירות מדומה."""
    from openai import OpenAI

    return OpenAI(api_key=api_key, base_url=BASE_URL, timeout=TIMEOUT_SECONDS, max_retries=0)  # בקשה באפליקציה = קריאה אחת מהמכסה


def model_name() -> str:
    return os.environ.get("SMARTBASKET_LLM_MODEL", DEFAULT_MODEL)


def explain(payload: dict, api_key: str | None = None) -> str:
    api_key = api_key or os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise LLMUnavailable("לא הוגדר מפתח API לשירות ה-AI.")
    try:
        import openai
    except ImportError as e:
        raise LLMUnavailable("חבילת openai אינה מותקנת.") from e

    try:
        response = _client(api_key).chat.completions.create(
            model=model_name(),
            messages=[{"role": "system", "content": SYSTEM_PROMPT},
                      {"role": "user", "content": build_user_message(payload)}],
            reasoning_effort="low",
            max_completion_tokens=MAX_OUTPUT_TOKENS,
        )
    except openai.AuthenticationError as e:
        raise LLMUnavailable("מפתח ה-API אינו תקין.") from e
    except openai.RateLimitError as e:
        raise LLMUnavailable("המכסה החינמית של שירות ה-AI נוצלה כרגע. אפשר לנסות שוב מאוחר יותר.") from e
    except openai.APIConnectionError as e:
        raise LLMUnavailable("אין חיבור לשירות ה-AI (בדקו חיבור לאינטרנט).") from e
    except openai.APIStatusError as e:
        raise LLMUnavailable(f"שירות ה-AI החזיר שגיאה ({e.status_code}).") from e
    except openai.OpenAIError as e:
        raise LLMUnavailable("שירות ה-AI החזיר תשובה שאי אפשר לקרוא.") from e

    choice = response.choices[0] if response.choices else None
    if choice is None or choice.finish_reason != "stop":  # נקטע, נחסם או סורב
        raise LLMUnavailable("המודל לא השלים את התשובה.")
    text = (choice.message.content or "").strip()
    if not text:
        raise LLMUnavailable("המודל לא החזיר טקסט.")
    return text
