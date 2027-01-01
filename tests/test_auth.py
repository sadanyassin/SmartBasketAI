"""בדיקות להרשמה, התחברות, יציאה והפרדת סלים בין משתמשים. ‏Neon Auth והמסד מדומים (tests/fakes.py)."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from backend import auth
from core import storage
from frontend import api_client as api

APP = str(Path(__file__).resolve().parent.parent / "frontend" / "app.py")
DATA = {"rows": [], "payment": {}}
PASSWORD = "password-a-1"


def _user(email="a@example.com", name="משתמשת א"):
    return api.sign_up(name, email, PASSWORD)["token"]


def _bearer(token):
    return {"Authorization": f"Bearer {token}"}


ALL_BASKET_REQUESTS = [("GET", "/baskets", None), ("POST", "/baskets", {"name": "x", "data": DATA}),
                       ("GET", "/baskets/1", None), ("PUT", "/baskets/1", {"name": "x", "data": DATA}),
                       ("DELETE", "/baskets/1", None)]


# --- הרשמה, התחברות, יציאה ---

def test_sign_up_sign_in_and_sign_out(accounts, backend_in_process):
    token = _user()
    assert backend_in_process.get("/auth/me", headers=_bearer(token)).json() == \
        {"email": "a@example.com", "name": "משתמשת א"}
    api.sign_out(token)
    assert backend_in_process.get("/auth/me", headers=_bearer(token)).status_code == 401
    again = api.sign_in("A@Example.com ", PASSWORD)  # מייל לא תלוי רישיות ורווחים
    assert again["token"] != token and again["user"]["email"] == "a@example.com"


@pytest.mark.parametrize("name,email,password,message", [
    ("", "a@example.com", PASSWORD, "שם"),
    ("א", "not-an-email", PASSWORD, "המייל"),
    ("א", "a@example.com", "short", "8"),
    ("א", "a@example.com", "x" * 129, "128"),
])
def test_invalid_sign_up_never_reaches_neon(accounts, name, email, password, message):
    with pytest.raises(api.BackendError, match=message):
        api.sign_up(name, email, password)
    assert accounts[0].requests == []


def test_wrong_password_and_unknown_email_look_the_same(accounts):
    _user()
    messages = []
    for email in ("a@example.com", "nobody@example.com"):
        with pytest.raises(api.BackendError) as error:
            api.sign_in(email, "wrong-password")
        messages.append(str(error.value))
    assert messages == [auth.BAD_CREDENTIALS] * 2


def test_existing_email_cannot_sign_up_again(accounts):
    _user()
    with pytest.raises(api.BackendError, match="התחברו"):
        _user()


def test_repeated_wrong_passwords_are_blocked_even_with_the_right_one(accounts):
    _user()
    for _ in range(auth.sign_in_attempts.limit):
        with pytest.raises(api.BackendError, match="שגויים"):
            api.sign_in("a@example.com", "wrong-password")
    before = len(accounts[0].requests)
    with pytest.raises(api.BackendError, match="יותר מדי"):
        api.sign_in("a@example.com", PASSWORD)
    assert len(accounts[0].requests) == before  # לא נשלח ל-Neon בכלל


def test_password_is_never_echoed_back(accounts, backend_in_process):
    for body in ({"email": "a@example.com", "password": ["secret-value"]},
                 {"email": {"x": 1}, "password": "secret-value"},
                 {"email": "a@example.com", "password": "secret-value"}):
        response = backend_in_process.post("/auth/sign-in", json=body)
        assert response.status_code in (401, 422) and "secret-value" not in response.text


def test_auth_service_down_gives_a_clear_message(accounts, monkeypatch):
    import httpx

    def refuse(request):
        raise httpx.ConnectError("refused")
    monkeypatch.setattr(auth, "_http", lambda: httpx.Client(transport=httpx.MockTransport(refuse)))
    with pytest.raises(api.BackendError, match=auth.UNAVAILABLE):
        api.sign_in("a@example.com", PASSWORD)
    with pytest.raises(api.BackendError) as error:  # תקלה בשירות אינה "החיבור פג"
        api.list_baskets("x" * 32)
    assert not isinstance(error.value, api.AuthRequired)


# --- אימות בכל בקשה מוגנת ---

@pytest.mark.parametrize("method,path,body", ALL_BASKET_REQUESTS)
@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer " + "x" * 40}, {"Authorization": "Basic abc"},
                                     {"Authorization": "Bearer abc; other=" + "y" * 30},
                                     {"Origin": "http://localhost:8000"}, {"x-user-id": "user-1"}])
def test_basket_requests_without_a_valid_session_are_rejected(accounts, backend_in_process, method, path, body, headers):
    _user()
    response = backend_in_process.request(method, path, json=body, headers=headers)
    assert response.status_code == 401 and not accounts[1].rows


def test_every_protected_request_is_verified_with_neon(accounts):
    token = _user()
    before = len(accounts[0].requests)
    api.list_baskets(token)
    api.list_baskets(token)
    checks = [r for r in accounts[0].requests[before:] if r.url.path.endswith("get-session")]
    assert len(checks) == 2  # בלי מטמון: חיבור שבוטל נדחה מיד
    accounts[0].sessions.clear()
    with pytest.raises(api.AuthRequired):
        api.list_baskets(token)


# --- הפרדה בין משתמשים ---

def test_one_user_cannot_see_or_change_another_users_basket(accounts, backend_in_process):
    a, b = _user(), _user("b@example.com", "משתמשת ב")
    basket_id = api.save_basket(a, "הסל של א", DATA)
    assert api.list_baskets(b) == []
    for method, path, body in ALL_BASKET_REQUESTS[2:]:
        response = backend_in_process.request(method, path.replace("1", str(basket_id)), json=body, headers=_bearer(b))
        assert (response.status_code, response.json()["detail"]) == (404, storage.NOT_FOUND)
    assert accounts[1].rows[basket_id]["name"] == "הסל של א"
    assert api.load_basket(a, basket_id) == DATA


def test_owner_cannot_be_chosen_by_the_client(accounts, backend_in_process):
    a, b = _user(), _user("b@example.com", "משתמשת ב")
    body = {"name": "x", "data": DATA, "owner_id": "user-1", "owner": "user-1"}
    backend_in_process.post("/baskets", json=body, headers=_bearer(b))
    assert api.list_baskets(a) == [] and len(api.list_baskets(b)) == 1


def test_owner_can_update_and_delete(accounts):
    token = _user()
    basket_id = api.save_basket(token, "לפני", DATA)
    changed = {"rows": [], "payment": {"pay_method": "מזומן"}}
    api.update_basket(token, basket_id, "", changed)
    assert api.list_baskets(token) == [(basket_id, "לפני")] and api.load_basket(token, basket_id) == changed
    api.update_basket(token, basket_id, "אחרי", changed)
    assert api.list_baskets(token) == [(basket_id, "אחרי")]
    api.delete_basket(token, basket_id)
    assert api.list_baskets(token) == []


def test_every_query_is_filtered_by_owner(monkeypatch):
    """השאילתות האמיתיות ב-core/storage.py: כל קריאה, עדכון ומחיקה מסוננים לפי הבעלים."""
    calls = []
    monkeypatch.setattr(storage, "_run", lambda url, sql, params=None: calls.append((sql, params)) or [{"id": 7, "data": {}}])
    storage.save_basket("u", "me", "x", {})
    monkeypatch.setattr(storage, "_run", lambda url, sql, params=None: calls.append((sql, params)) or [])
    storage.list_baskets("u", "me")
    for action in (lambda: storage.load_basket("u", "me", 7), lambda: storage.update_basket("u", "me", 7, "", {}),
                   lambda: storage.delete_basket("u", "me", 7)):
        with pytest.raises(storage.NotFoundError):
            action()
    queries = [(s, p) for s, p in calls if s != storage.SCHEMA]
    assert len(queries) == 5
    for sql, params in queries:
        assert "owner_id" in sql and "me" in params


def test_account_baskets_are_out_of_reach_of_versions_without_accounts(monkeypatch):
    """גרסאות ישנות מציגות את כל team_baskets לכל אחד, ולכן סל אישי לעולם לא נכתב אליה."""
    calls = []
    monkeypatch.setattr(storage, "_run", lambda url, sql, params=None: calls.append(sql) or [{"id": 1, "data": {}}])
    storage.save_basket("u", "me", "x", {})
    monkeypatch.setattr(storage, "_run", lambda url, sql, params=None: calls.append(sql) or [])
    storage.list_baskets("u", "me")
    assert storage.TABLE == "user_baskets" and not any("team_baskets" in sql for sql in calls)


def test_frontend_never_needs_the_database_or_auth_address():
    frontend = Path(APP).parent
    for path in frontend.rglob("*.py"):
        text = path.read_text(encoding="utf-8-sig")
        for name in ("DATABASE_URL", "NEON_AUTH", "st.secrets"):
            assert name not in text, f"{path.name}: {name}"


@pytest.mark.parametrize("owner", ["", None])
def test_storage_refuses_to_work_without_an_owner(monkeypatch, owner):
    monkeypatch.setattr(storage, "_run", lambda *a, **k: pytest.fail("אסור לפנות למסד"))
    for action in (lambda: storage.list_baskets("u", owner), lambda: storage.load_basket("u", owner, 1),
                   lambda: storage.save_basket("u", owner, "x", {}), lambda: storage.delete_basket("u", owner, 1),
                   lambda: storage.update_basket("u", owner, 1, "x", {})):
        with pytest.raises(storage.StorageError):
            action()


# --- המסכים ---

def _app():
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    return at


def _click(at, label):
    next(b for b in at.button if b.label == label).click().run()
    assert not at.exception


def _fill_and_submit(at, mode, email, password=PASSWORD, name=None):
    at.radio(key="auth_mode").set_value(mode).run()
    if name:
        at.text_input(key="auth_name").input(name)
    at.text_input(key="auth_email").input(email)
    at.text_input(key="auth_password").input(password)
    _click(at, "יצירת חשבון" if mode == "הרשמה" else "התחברות")


def test_guest_sees_the_sign_in_form_and_no_save_buttons(accounts):
    at = _app()
    assert at.text_input(key="auth_password").value == ""
    assert not [b for b in at.button if b.label in ("שמירת הסל", "הצגת הסלים השמורים", "יציאה")]


def test_sign_up_then_sign_out_in_the_app(accounts):
    at = _app()
    _fill_and_submit(at, "הרשמה", "a@example.com", name="משתמשת א")
    assert "auth_password" not in at.session_state or not at.session_state["auth_password"]
    assert any("a@example.com" in t.value for t in at.text)
    _click(at, "טעינת סל הדגמה")
    _click(at, "יציאה")
    assert any("תנקה" in w.value for w in at.warning)  # שואלים לפני שמנקים את הסל
    at.button(key="auth_sign_out_yes").click().run()
    assert not at.exception and "auth_token" not in at.session_state
    assert len(at.session_state["basket_df"]) == 0 and not accounts[0].sessions


def test_wrong_password_in_the_app_clears_the_field(accounts):
    _user()
    at = _app()
    _fill_and_submit(at, "התחברות", "a@example.com", "wrong-password")
    assert any(auth.BAD_CREDENTIALS in e.value for e in at.error)
    assert at.text_input(key="auth_password").value == ""


def test_two_browsers_at_the_same_time_stay_separate(accounts):
    """שני משתמשים מול אותו Frontend (לקוח HTTP משותף אחד)."""
    first, second = _app(), _app()
    _fill_and_submit(first, "הרשמה", "a@example.com", name="א")
    _fill_and_submit(second, "הרשמה", "b@example.com", name="ב")
    first.text_input(key="save_name").input("סל של א")
    _click(first, "שמירת הסל")
    _click(second, "הצגת הסלים השמורים")
    assert "saved_list" in second.session_state and second.session_state["saved_list"] == []
    _click(first, "הצגת הסלים השמורים")
    assert [name for _, name in first.session_state["saved_list"]] == ["סל של א"]


def test_delete_asks_first_even_with_an_empty_basket(accounts):
    at = _app()
    _fill_and_submit(at, "הרשמה", "a@example.com", name="א")
    at.text_input(key="save_name").input("למחיקה")
    _click(at, "שמירת הסל")
    _click(at, "מחיקת הסל שנבחר")
    assert accounts[1].rows and any("למחוק" in w.value for w in at.warning)
    at.button(key="saved_delete_yes").click().run()
    assert not at.exception and not accounts[1].rows


def test_expired_session_signs_out_and_keeps_the_basket(accounts):
    at = _app()
    _fill_and_submit(at, "הרשמה", "a@example.com", name="א")
    _click(at, "טעינת סל הדגמה")
    accounts[0].sessions.clear()
    _click(at, "שמירת הסל")
    assert "auth_token" not in at.session_state and any("להתחבר" in e.value for e in at.error)
    assert len(at.session_state["basket_df"]) == 3 and not accounts[1].rows
