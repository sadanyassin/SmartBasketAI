"""בבדיקות ה-Frontend מדבר עם ה-Backend האמיתי בתוך אותו תהליך, בלי לפתוח שרת או פורט."""
import pytest
from fastapi.testclient import TestClient

from backend import auth, main
from backend.ai import cache, limits
from frontend import api_client
from tests import fakes


@pytest.fixture(autouse=True)
def backend_in_process(monkeypatch, tmp_path):
    client = TestClient(main.app)
    monkeypatch.setattr(api_client, "_http_client", lambda: client)
    # בדיקות לעולם לא משתמשות במפתח AI אמיתי
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("SMARTBASKET_LLM_MODEL", raising=False)
    monkeypatch.delenv("SMARTBASKET_AI_PER_MINUTE", raising=False)
    monkeypatch.delenv("SMARTBASKET_AI_PER_DAY", raising=False)
    limits.clear()
    cache.clear()
    # ולעולם לא נוגעות במסד נתונים אמיתי
    monkeypatch.delenv("DATABASE_URL", raising=False)
    # ולא בשירות ההתחברות האמיתי
    monkeypatch.delenv("NEON_AUTH_BASE_URL", raising=False)
    monkeypatch.delenv("NEON_AUTH_ORIGIN", raising=False)
    monkeypatch.setattr(main, "SECRETS_PATH", tmp_path / "secrets.toml")
    auth.sign_in_attempts.clear()
    auth.sign_up_attempts.clear()
    return client


@pytest.fixture
def accounts(monkeypatch):
    """Neon Auth ומסד נתונים בזיכרון. מחזיר (neon, store)."""
    return fakes.install(monkeypatch.setattr)


@pytest.fixture
def fake_ai(monkeypatch):
    """שירות AI מדומה עם מפתח מזויף."""
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key-for-tests")
    return fakes.install_ai(monkeypatch.setattr)
