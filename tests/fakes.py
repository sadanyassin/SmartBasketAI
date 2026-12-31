"""תחליפים בזיכרון ל-Neon Auth ולמסד הנתונים, לבדיקות ה-pytest ולבדיקות ה-E2E. שום דבר לא יוצא לרשת."""
import json
import secrets

import httpx

from backend import auth
from core import storage

BASE_URL = "https://auth.invalid/neondb/auth"


class FakeNeon:
    """מחקה את ארבע הנקודות של Neon Auth שה-Backend משתמש בהן, כולל עוגיית החיבור."""

    def __init__(self):
        self.users: dict[str, dict] = {}     # מייל -> משתמש
        self.sessions: dict[str, str] = {}   # אסימון -> מייל
        self.requests: list[httpx.Request] = []

    def client(self) -> httpx.Client:
        return httpx.Client(transport=httpx.MockTransport(self.handle))

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path = request.url.path.split("/auth/", 1)[1]
        cookie = request.headers.get("cookie", "")
        token = cookie.split("=", 1)[1] if cookie.startswith(auth.SESSION_COOKIE + "=") else ""
        if path == "get-session":
            email = self.sessions.get(token)
            return httpx.Response(200, json={"user": self._public(email)} if email else None)
        if not request.headers.get("origin"):
            return httpx.Response(403, json={"code": "MISSING_OR_NULL_ORIGIN"})
        if path == "sign-out":
            self.sessions.pop(token, None)
            return httpx.Response(200, json={"success": True})
        body = json.loads(request.content)
        email = body["email"]
        if path == "sign-up/email":
            if email in self.users:
                return httpx.Response(422, json={"code": "USER_ALREADY_EXISTS_USE_ANOTHER_EMAIL"})
            self.users[email] = {"id": f"user-{len(self.users) + 1}", "name": body["name"], "password": body["password"]}
        elif self.users.get(email, {}).get("password") != body["password"]:
            return httpx.Response(401, json={"code": "INVALID_EMAIL_OR_PASSWORD"})
        new = secrets.token_urlsafe(32)
        self.sessions[new] = email
        return httpx.Response(200, json={"user": self._public(email)},
                              headers={"set-cookie": f"{auth.SESSION_COOKIE}={new}; Path=/; Secure; HttpOnly"})

    def _public(self, email: str) -> dict:
        return {"id": self.users[email]["id"], "email": email, "name": self.users[email]["name"]}


class FakeStore:
    """אותן פונקציות כמו core.storage, עם אותם כללי בעלות. ‏rows: מספר -> {owner, name, data}."""

    def __init__(self):
        self.rows: dict[int, dict] = {}
        self._next = 1

    def _mine(self, owner, basket_id) -> dict:
        row = self.rows.get(basket_id)
        if not owner or row is None or row["owner"] != owner:
            raise storage.NotFoundError(storage.NOT_FOUND)
        return row

    def save_basket(self, url, owner, name, data):
        self.rows[self._next] = {"owner": owner, "name": storage.check_name(name), "data": data}
        self._next += 1
        return self._next - 1

    def list_baskets(self, url, owner):
        return [(i, r["name"]) for i, r in reversed(self.rows.items()) if r["owner"] == owner]

    def load_basket(self, url, owner, basket_id):
        return self._mine(owner, basket_id)["data"]

    def update_basket(self, url, owner, basket_id, name, data):
        row = self._mine(owner, basket_id)
        if (name or "").strip():
            row["name"] = storage.check_name(name)
        row["data"] = data

    def delete_basket(self, url, owner, basket_id):
        self._mine(owner, basket_id)
        del self.rows[basket_id]


def install(setattr_):
    """מחבר את התחליפים ל-Backend. ‏setattr_ הוא monkeypatch.setattr או setattr רגיל."""
    from backend import main

    neon, store = FakeNeon(), FakeStore()
    setattr_(auth, "_http", neon.client)
    setattr_(main, "_auth_config", lambda: (BASE_URL, "http://localhost:8000"))
    setattr_(main, "_database_url", lambda: "postgresql://fake")
    for name in ("save_basket", "list_baskets", "load_basket", "update_basket", "delete_basket"):
        setattr_(storage, name, getattr(store, name))
    return neon, store


class FakeGemini:
    """Gemini מדומה מאחורי ספריית openai האמיתית: בודקים את הבקשה שנשלחת, בלי רשת ובלי מכסה."""

    def __init__(self):
        self.requests: list[dict] = []
        self.urls: list[str] = []
        self.reply = None      # None = תשובה תקינה שנבנית מהמספרים שנשלחו
        self.status = 200
        self.finish = "stop"

    def _handle(self, request):
        import httpx2

        body = json.loads(request.content)
        self.requests.append(body)
        self.urls.append(str(request.url))
        if self.status != 200:
            return httpx2.Response(self.status, json={"error": {"message": "fake"}}, request=request)
        text = self.reply
        if text is None:
            sent = body["messages"][-1]["content"]
            payload = json.loads(sent[sent.index("{"):])
            text = (f"תשובה מדומה: הרווח התרומתי המשוער הוא {payload['base']['profit']} ₪. "
                    "כדאי לבדוק שינוי אחד בפחת. זה אומדן ולא רווח נקי.")
        return httpx2.Response(200, request=request, json={
            "id": "chat_fake", "object": "chat.completion", "created": 0, "model": body["model"],
            "choices": [{"index": 0, "finish_reason": self.finish,
                         "message": {"role": "assistant", "content": text}}]})

    def client(self, api_key):
        import httpx2
        from openai import OpenAI

        from backend.ai import llm_client

        return OpenAI(api_key=api_key, base_url=llm_client.BASE_URL, max_retries=0,
                      http_client=httpx2.Client(transport=httpx2.MockTransport(self._handle)))


def install_ai(setattr_):
    """מחליף את הרשת של שירות ה-AI. המפתח בנפרד: משתנה הסביבה GEMINI_API_KEY (מזויף)."""
    from backend.ai import llm_client

    fake = FakeGemini()
    setattr_(llm_client, "_client", fake.client)
    return fake
