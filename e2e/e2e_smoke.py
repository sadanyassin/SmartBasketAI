"""בדיקות End-to-End: מריצות Backend ו-Frontend אמיתיים ובודקות אותם בדפדפן (Microsoft Edge).

הרצה:  .\\.venv\\Scripts\\python.exe -m pytest e2e/e2e_smoke.py
נדרש:  pip install -r requirements-dev.txt
שם הקובץ לא מתחיל ב-test_ בכוונה, כדי שהרגרסיה הרגילה לא תפתח דפדפן.
ה-AI לא נקרא בבדיקה: מפתח מוסר מהסביבה, ו-secrets.toml לא נקרא (ראו run_backend.py).
גם secrets.toml ו-DATABASE_URL לא נקראים, כך שהבדיקה לא נוגעת במסד נתונים.
"""
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import pytest
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
TABS = ["דף ראשי", "בניית סל", "תוצאות וסימולציה", "ספקים", "תכנון מס", "הסבר AI", "הצהרת נגישות"]
expect.set_options(timeout=20_000)


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _start(args: list[str], health_url: str, env: dict) -> subprocess.Popen:
    log = tempfile.TemporaryFile()  # לא PIPE: תור מלא היה תוקע את השרת
    process = subprocess.Popen([sys.executable, "-m", *args], cwd=ROOT, env=env,
                               stdin=subprocess.DEVNULL, stdout=log, stderr=log)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for _ in range(120):
        try:
            opener.open(health_url, timeout=1)
            return process
        except OSError:
            time.sleep(0.5)
    process.kill()
    log.seek(0)
    raise RuntimeError(f"server did not start: {health_url}\n{log.read().decode('utf-8', 'replace')[-1500:]}")


def _env(backend_url: str) -> dict:
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GEMINI_", "OPENAI_", "SMARTBASKET_", "NEON_")) and k != "DATABASE_URL"}
    env.update(BACKEND_URL=backend_url)
    return env


def _frontend(port: int, backend_url: str) -> subprocess.Popen:
    return _start(["streamlit", "run", "frontend/app.py", "--server.headless", "true", "--server.port", str(port),
                   "--server.address", "127.0.0.1",
                   "--browser.gatherUsageStats", "false"],
                  f"http://127.0.0.1:{port}/_stcore/health", _env(backend_url))


@pytest.fixture(scope="module")
def site():
    api_port, ui_port = _free_port(), _free_port()
    api_url = f"http://127.0.0.1:{api_port}"
    processes = []
    try:
        processes.append(_start(["e2e.run_backend", str(api_port)],
                                f"{api_url}/health", _env(api_url)))
        processes.append(_frontend(ui_port, api_url))
        yield f"http://127.0.0.1:{ui_port}"
    finally:
        for p in processes:
            p.terminate()
            p.wait(timeout=30)


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch(channel="msedge", headless=True)
        yield b
        b.close()


@pytest.fixture
def page(browser, site):
    context = browser.new_context(viewport={"width": 1280, "height": 900}, locale="he-IL")
    pg = context.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(site)
    expect(pg.get_by_role("tab")).to_have_count(len(TABS))
    yield pg
    expect(pg.get_by_test_id("stException")).to_have_count(0)
    assert not errors, errors
    context.close()


def panel(page):
    return page.get_by_role("tabpanel")


def go(page, name):
    page.get_by_role("tab").filter(has_text=name).click()
    return panel(page)


def button(scope, name):
    return scope.get_by_role("button", name=name, exact=True)


def gauges(page):
    return panel(page).locator(".sb-gauge .amount")


def load_demo(page, credit=False):
    build = go(page, "בניית סל")
    button(build, "טעינת סל הדגמה").click()
    expect(build.get_by_text("הסל תקין")).to_be_visible()
    if credit:
        build.get_by_test_id("stRadio").get_by_text("אשראי", exact=True).click()
        expect(build.get_by_role("spinbutton", name="עמלה קבועה לעסקה (₪)")).to_be_visible()


def test_home_page_language_and_tabs(page):
    expect(panel(page).get_by_text("כמה באמת נשאר לכם מסל קנייה אחד?")).to_be_visible()
    expect(panel(page).get_by_text("6.32 ₪").first).to_be_visible()
    assert page.evaluate("document.documentElement.lang") == "he"
    for i, name in enumerate(TABS):
        expect(page.get_by_role("tab").nth(i)).to_contain_text(name)


def test_empty_basket_shows_no_results(page):
    results = go(page, "תוצאות וסימולציה")
    expect(results.get_by_text("עדיין אין סל להציג")).to_be_visible()
    expect(gauges(page)).to_have_count(0)


def test_cash_then_credit_results(page):
    load_demo(page)
    go(page, "תוצאות וסימולציה")
    expect(gauges(page).first).to_contain_text("7.38 ₪")
    build = go(page, "בניית סל")
    build.get_by_test_id("stRadio").get_by_text("אשראי", exact=True).click()
    results = go(page, "תוצאות וסימולציה")
    expect(gauges(page).first).to_contain_text("6.32 ₪")
    for value in ("37.00 ₪", "29.62 ₪", "1.06 ₪", "30.58 ₪"):
        expect(results.get_by_text(value).first).to_be_visible()


def test_price_slider_changes_only_the_alternative(page):
    load_demo(page, credit=True)
    results = go(page, "תוצאות וסימולציה")
    expect(gauges(page)).to_have_count(2)
    slider = results.get_by_role("slider").first
    slider.focus()
    slider.press("Home")  # ‎-30%
    expect(gauges(page).nth(1)).to_contain_text("4.61 ₪")
    expect(gauges(page).nth(1)).to_contain_text("הפסד")
    expect(gauges(page).nth(0)).to_contain_text("6.32 ₪")
    expect(results.locator(".js-plotly-plot").first).to_be_visible()


def test_invalid_fee_blocks_the_calculation(page):
    load_demo(page, credit=True)
    build = panel(page)
    rate = build.get_by_role("spinbutton", name="עמלה יחסית (% מסכום העסקה)")
    rate.fill("100")
    rate.press("Enter")
    expect(build.get_by_text("עמלת האשראי היחסית חייבת")).to_be_visible()
    go(page, "תוצאות וסימולציה")
    expect(gauges(page)).to_have_count(0)


def test_suppliers_discount_shows_saving(page):
    load_demo(page)
    suppliers = go(page, "ספקים")
    expect(suppliers.locator(".sb-tip")).to_have_count(7)
    expect(suppliers.get_by_text("חיסכון משוער בסל")).to_have_count(0)
    discount = suppliers.get_by_role("spinbutton").first
    discount.fill("10")
    discount.press("Enter")
    expect(suppliers.get_by_text("חיסכון משוער בסל").first).to_be_visible()


def test_delivery_cost_is_part_of_the_saving(page):
    load_demo(page)
    suppliers = go(page, "ספקים")
    for label, value in (("הנחה שקיבלתי מביכורי השדה (%)", "10"), ("הובלה להזמנה מביכורי השדה (₪)", "100"),
                         ("סכום ההזמנה מביכורי השדה (₪)", "2000")):
        field = suppliers.get_by_role("spinbutton", name=label)
        field.fill(value)
    button(suppliers, "חישוב ההצעה של ביכורי השדה").click()
    first = suppliers.locator(".sb-tip").first
    expect(first).to_contain_text("ביכורי השדה")
    expect(first).to_contain_text("הובלה: -0.68 ₪")


def test_tax_and_accessibility_tabs(page):
    tax = go(page, "תכנון מס")
    expect(tax.locator(".sb-tip")).to_have_count(6)
    expect(tax.get_by_text("לא ייעוץ מס")).to_be_visible()
    access = go(page, "הצהרת נגישות")
    expect(access.get_by_text("יצירת קשר בנושאי נגישות").first).to_be_visible()


def test_ai_button_without_key_is_labelled_not_ai(page):
    load_demo(page, credit=True)
    ai = go(page, "הסבר AI")
    button(ai, "הסבר את התוצאה").click()
    expect(ai.get_by_text("הסבר מבוסס כללים - לא AI")).to_be_visible()
    expect(ai.get_by_text("הסבר שנוצר על ידי AI")).to_have_count(0)


def test_new_basket_asks_before_deleting(page):
    load_demo(page)
    home = go(page, "דף ראשי")
    button(home, "בניית סל חדש").click()
    button(home, "ביטול").click()
    go(page, "תוצאות וסימולציה")
    expect(gauges(page)).to_have_count(2)
    home = go(page, "דף ראשי")
    button(home, "בניית סל חדש").click()
    button(home, "כן, למחוק ולבנות סל חדש").click()
    expect(home.get_by_text("הסל החדש מוכן")).to_be_visible()
    go(page, "תוצאות וסימולציה")
    expect(gauges(page)).to_have_count(0)


def test_home_demo_and_navigation_buttons(page):
    home = panel(page)
    button(home, "נסו עם סל הדגמה").click()
    expect(home.get_by_text("סל ההדגמה נטען")).to_be_visible()
    button(home, "מעבר לתוצאות").click()
    expect(page.get_by_role("tab", selected=True)).to_contain_text("תוצאות וסימולציה")
    expect(gauges(page).first).to_contain_text("7.38 ₪")


def test_accessible_row_form_edits_the_basket(page):
    load_demo(page)
    build = panel(page)
    build.get_by_text("עריכת הסל בשדות רגילים").click()
    qty = build.get_by_role("spinbutton", name="כמות")
    qty.fill("3")
    qty.press("Enter")
    button(build, "שמירת המוצר").click()
    expect(build.get_by_text("השינויים נשמרו")).to_be_visible()
    go(page, "תוצאות וסימולציה")
    expect(gauges(page).first).not_to_contain_text("7.38 ₪")


def test_buying_by_grams_updates_price_and_total(page):
    load_demo(page)
    build = panel(page)
    build.get_by_text("עריכת הסל בשדות רגילים").click()
    unit, grams = build.get_by_role("combobox", name="יחידת מידה"), page.get_by_role("option", name="גרם", exact=True)
    for _ in range(5):  # לחיצה בזמן שהאזור עוד נפתח באנימציה סוגרת מיד את התפריט
        unit.click()
        page.wait_for_timeout(500)
        if grams.is_visible():
            break
    grams.click()
    qty = build.get_by_role("spinbutton", name="כמות")
    expect(qty).to_have_value("750")  # לחם: אריזה של 0.75 ק"ג, ולכן 8 ₪ לק"ג
    qty.fill("500")
    qty.press("Enter")
    button(build, "שמירת המוצר").click()
    line = build.get_by_role("row").filter(has_text="500 גרם")
    expect(line).to_contain_text("4.00 ₪")
    expect(build.locator(".sb-card").first).to_contain_text("35.00 ₪")


def test_saving_is_off_without_a_database_address(page):
    build = go(page, "בניית סל")
    build.get_by_text("שמירה וטעינה של סלים").click()
    expect(build.get_by_text("השמירה לא מחוברת כרגע")).to_be_visible()


def test_backend_down_shows_a_clear_message(browser):
    port = _free_port()
    frontend = _frontend(port, f"http://127.0.0.1:{_free_port()}")
    try:
        pg = browser.new_page()
        pg.goto(f"http://127.0.0.1:{port}")
        expect(pg.get_by_text("השרת של האפליקציה לא זמין כרגע")).to_be_visible()
        expect(pg.get_by_role("tab")).to_have_count(0)
        pg.close()
    finally:
        frontend.terminate()
        frontend.wait(timeout=30)


# --- חשבונות משתמש: Backend נוסף עם Neon Auth ומסד מדומים ---

@pytest.fixture(scope="module")
def account_site():
    api_port, ui_port = _free_port(), _free_port()
    api_url = f"http://127.0.0.1:{api_port}"
    processes = []
    try:
        processes.append(_start(["e2e.run_backend", str(api_port), "--fake-accounts"],
                                f"{api_url}/health", _env(api_url)))
        processes.append(_frontend(ui_port, api_url))
        yield f"http://127.0.0.1:{ui_port}"
    finally:
        for p in processes:
            p.terminate()
            p.wait(timeout=30)


def _visitor(browser, url):
    context = browser.new_context(viewport={"width": 1280, "height": 900}, locale="he-IL")
    pg = context.new_page()
    pg.goto(url)
    build = go(pg, "בניית סל")
    build.get_by_text("שמירה וטעינה של סלים").click()
    return context, pg, build


def _sign_up(build, name, email):
    build.get_by_test_id("stRadio").get_by_text("הרשמה", exact=True).click()
    build.get_by_role("textbox", name="שם", exact=True).fill(name)
    build.get_by_role("textbox", name="מייל").fill(email)
    build.get_by_label("סיסמה", exact=True).fill("e2e-only-password")
    button(build, "יצירת חשבון").click()
    expect(build.get_by_text(f"מחוברים: {name}")).to_be_visible()


def test_two_users_see_only_their_own_baskets(browser, account_site):
    first_context, first, first_build = _visitor(browser, account_site)
    second_context, second, second_build = _visitor(browser, account_site)
    try:
        _sign_up(first_build, "משתמשת א", "a@example.com")
        button(first_build, "טעינת סל הדגמה").click()
        expect(first_build.get_by_text("הסל תקין")).to_be_visible()
        first_build.get_by_role("textbox", name="שם הסל לשמירה").fill("הסל של א")
        first_build.get_by_role("textbox", name="שם הסל לשמירה").press("Enter")
        button(first_build, "שמירת הסל").click()
        expect(first_build.get_by_text("הסל נשמר")).to_be_visible()

        _sign_up(second_build, "משתמשת ב", "b@example.com")
        button(second_build, "הצגת הסלים השמורים").click()
        expect(second_build.get_by_text("אין עדיין סלים שמורים")).to_be_visible()
        expect(second_build.get_by_text("הסל של א")).to_have_count(0)

        button(first_build, "יציאה").click()
        button(first_build, "כן, לצאת").click()
        expect(button(first_build, "התחברות")).to_be_visible()
        expect(button(first_build, "שמירת הסל")).to_have_count(0)
        for pg in (first, second):
            expect(pg.get_by_test_id("stException")).to_have_count(0)
    finally:
        first_context.close()
        second_context.close()


def test_ai_explanation_for_a_signed_in_user_with_the_fake_service(browser, account_site):
    context, pg, build = _visitor(browser, account_site)
    try:
        button(build, "טעינת סל הדגמה").click()
        expect(build.get_by_text("הסל תקין")).to_be_visible()
        ai = go(pg, "הסבר AI")
        button(ai, "הסבר את התוצאה").click()
        expect(ai.get_by_text("הסבר מבוסס כללים - לא AI").first).to_be_visible()  # אורח
        build = go(pg, "בניית סל")
        if not button(build, "התחברות").is_visible():
            build.get_by_text("שמירה וטעינה של סלים").click()
        _sign_up(build, "בודקת הסבר", "ai@example.com")
        ai = go(pg, "הסבר AI")
        button(ai, "הסבר את התוצאה").click()
        expect(ai.get_by_text("הסבר שנוצר על ידי AI")).to_be_visible()
        expect(ai.get_by_text("תשובה מדומה")).to_be_visible()
        expect(pg.get_by_test_id("stException")).to_have_count(0)
    finally:
        context.close()


def test_sign_in_report_spoilage_estimate_and_ai_work_together(browser, account_site):
    context, pg, build = _visitor(browser, account_site)

    def explain():
        ai = go(pg, "הסבר AI")
        button(ai, "הסבר את התוצאה").click()
        return ai

    def report():
        results = go(pg, "תוצאות וסימולציה")
        with pg.expect_download() as download:
            button(results, "הורדת דוח רווחיות").click()
        return Path(download.value.path()).read_text(encoding="utf-8-sig")

    try:
        button(build, "טעינת סל הדגמה").click()
        expect(build.get_by_text("הסל תקין")).to_be_visible()
        if not button(build, "התחברות").is_visible():
            build.get_by_text("שמירה וטעינה של סלים").click()
        _sign_up(build, "בודקת הכול", "all@example.com")
        expect(explain().get_by_text("הסבר שנוצר על ידי AI")).to_be_visible()
        assert "20.00" in report()

        build = go(pg, "בניית סל")
        build.get_by_text("אומדן פחת מנתוני עבר").click()
        pick = build.get_by_role("combobox", name="מוצר לאומדן פחת")
        pick.click()
        pick.press_sequentially("עגבניות")
        pick.press("Enter")
        expect(button(build, "הוספת רישום")).to_be_visible()
        build.get_by_label("כמות שנרכשה").fill("40")
        build.get_by_label("כמות שנזרקה").fill("10")
        button(build, "הוספת רישום").click()
        button(build, "החלת האומדן על עגבניות").click()
        button(build, "כן, להחיל את האומדן").click()
        expect(build.get_by_text("הפחת של עגבניות עודכן ל-25%")).to_be_visible()

        assert "25.00" in report()  # הדוח כולל את האומדן
        ai = explain()  # נתון של המשתמש: לא נשלח ל-AI
        expect(ai.get_by_text("זמין רק לנתוני ההדגמה")).to_be_visible()
        expect(pg.get_by_test_id("stException")).to_have_count(0)
    finally:
        context.close()
