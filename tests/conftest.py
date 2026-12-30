"""בבדיקות ה-Frontend מדבר עם ה-Backend האמיתי בתוך אותו תהליך, בלי לפתוח שרת או פורט."""
import pytest
from fastapi.testclient import TestClient

from backend import main
from frontend import api_client


@pytest.fixture(autouse=True)
def backend_in_process(monkeypatch, tmp_path):
    client = TestClient(main.app)
    monkeypatch.setattr(api_client, "_http_client", lambda: client)
    # בדיקות לעולם לא משתמשות במפתח AI אמיתי
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    # ולעולם לא נוגעות במסד נתונים אמיתי
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(main, "SECRETS_PATH", tmp_path / "secrets.toml")
    return client
