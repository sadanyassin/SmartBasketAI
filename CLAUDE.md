# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project status

The MVP is built (Streamlit app, calculations, validation, scenarios, AI explanation component, tests). It is on GitHub, a demo runs on Railway, and it has not been user-tested.

### Commands (Windows, PowerShell; Python 3.12 in `.venv`)
- Setup once: `python -m venv .venv` then `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`
- Run the app (two terminals, from the repo root): backend `.\.venv\Scripts\python.exe -m uvicorn backend.main:app --port 8000`, then frontend `.\.venv\Scripts\python.exe -m streamlit run frontend/app.py` (opens http://localhost:8501)
- Run tests: `.\.venv\Scripts\python.exe -m pytest -q`
- Saving baskets (optional): `DATABASE_URL` in the same secrets file or as an environment variable. Without it the app works and saving is off.
- Copy the base data to Neon after a change in `data/`: `.\.venv\Scripts\python.exe -m scripts.load_data_to_neon` (reads `DATABASE_URL` from the environment only)
- AI key: `GEMINI_API_KEY` (Google Gemini free tier, no billing) in `.streamlit/secrets.toml` (git-ignored; copy from `secrets.toml.example`) or as an environment variable, for the backend only. Never commit a key.

### Layout
`core/` business logic with no Streamlit (models, calculations in Decimal, validation, scenarios, basket_io, catalog, storage) · `backend/` FastAPI API (`main.py`, `schemas.py`, `auth.py`, `ai/`) · `frontend/` Streamlit (`app.py`, `api_client.py`, `ui/` one module per tab) · `data/` (demo catalog, suppliers, tax tips) · `scripts/` · `tests/`. The frontend only displays: it gets every calculation and every saved basket from the backend (`BACKEND_URL`, default `http://127.0.0.1:8000`), and a test enforces this. Only the backend reads `DATABASE_URL` and the AI key. The AI provider in `backend/ai/llm_client.py` is Google Gemini on the free tier (OpenAI-compatible `chat.completions`, `gemini-helium`, overridable by `SMARTBASKET_LLM_MODEL`); a team member decided on 2026-12-30 not to pay for an API. The free tier may use what is sent to improve Google products, so `backend/ai/demo_only.py` sends only baskets made of unchanged demo-catalog values. `/explain` takes the basket and scenario parameters, never computed values or free text from the client. Model answers are for signed-in users only, rate limited (`backend/ai/limits.py`: the free quota is 5 per minute and 20 per day per Google project, reset at Pacific midnight; each server takes a share, default 1 and 4, set by `SMARTBASKET_AI_PER_MINUTE` / `SMARTBASKET_AI_PER_DAY`; no retries), cached in memory for identical payloads (`backend/ai/cache.py`, read only after the sign-in and demo-data checks), and hidden if they contain a number that was not sent (`backend/ai/guard.py`). Tests use a fake service; never call the real one from a test.

The source of truth is the product spec (Hebrew, v2.0) that the team supplied. This file condenses the parts that constrain the code.

## Who you are working with

The team is three students with little programming background, working on a course project. Act as technical PM, systems analyst and development mentor:
- Work in small, incremental steps. Present decisions, alternatives and risks. Explain code simply. Propose tests for every calculation.
- **Do not build the whole app before the team brings the lecturer's weekly task.** Do not expand the MVP without explicit approval.
- When a critical decision is missing, ask **one focused question at a time** and challenge unfounded assumptions ("grill me").
- At the end of each stage, summarize: what was decided, what was actually done, what is still open.
- Never fabricate test results, business data or usage/user-testing results.
- Speak Hebrew with the team.

## Product in one paragraph

A Hebrew-language desktop web app for owners of small Israeli neighborhood groceries. It simulates the **contribution margin of a single customer purchase (one basket)**. Inputs are buy price, sell price, quantity, spoilage (פחת) and credit card fees. The app compares a base scenario with an alternative one and adds a short AI-generated Hebrew explanation of the results that Python has already computed.

## UI/UX design (Stitch)

The UI mockups live in a Google Stitch project: **"SmartBasket AI", id `3544294369882181384`**. Use the Stitch MCP to access it. It holds a design system (Rubik, green primary, RTL, with semantic profit/break-even/loss colors and data-certainty chips) and 4 desktop screens that map to the app's tabs:
- Home `0b66375cc57441628554b9f77f865083`
- Build basket `df778ffdb4e343478a9795701bc6ac19` (the other two "בניית סל" screens are discarded drafts)
- Results & simulation `a7c8b104179e45f69cef25399b126918`
- AI explanation `192b88748ece48479111c1115915807f`

Fixes were applied as Stitch edits. Files downloaded via `download_file` may still show the pre-edit version, so check them against the rules in this file before reusing any text. All mockups use the same demo basket: bread 4.20→6.00 ×1 at 5% spoilage; milk 5.10→6.50 ×2 at 0%; tomatoes 6.00→9.00 ×2 at 20%; credit fee 1.5% + 0.50. That gives R = 37.00, K = 29.62, fee = 1.06, P = 6.32 and R* = 30.58. The alternative scenario (tomato spoilage cut to 10%) gives K = 27.95, P = 7.99 and R* = 28.89. Use the same numbers as a second test case.

## Planned stack (final choice subject to the lecturer)

Python · Streamlit (UI, screens as tabs in one app) · Pandas · Plotly · local CSV/JSON for demo data · Git/GitHub · an LLM through a course-approved connection. Neon (Postgres) stores saved baskets, and the demo is hosted on Railway. The backend in the Railway `dev` environment uses the Neon `development` branch (since 2026-12-30). Saving baskets requires an account (Neon Auth, email and password); the rest of the app is open to guests.

## Domain model and invariants (must hold in code)

- **Basket = one customer transaction at the register.** It is not a day's or a week's sales. A basket has one payment method (cash or credit).
- All prices and fees are **excluding VAT**. Rent, wages, taxes and other opex are out of scope.
- **Spoilage** is a periodic estimate built into the cost of the units sold. Never charge it again as a separate line, because that double-counts it.
- The **fixed credit fee F is charged once per basket**, never per item.
- Label the result **"רווח תרומתי משוער" (estimated contribution margin)**, never net profit.

- **Unit of measure** (`BasketItem.unit`): יחידה, ק"ג or גרם. For both weight units the price is **per kg**; formulas use `priced_qty` (grams / 1000), never raw `qty`. Changing the unit converts price and quantity with the mock package weight (`convert_row` in `core/basket_io.py`); a user-entered price converted this way is tagged "הערכה". Baskets saved without a unit load as יחידה.

### Formulas
- Revenue: `R = Σ sell_price_i × qty_i`
- Effective unit cost: `C_i / (1 − d_i)`, where `0 ≤ d_i < 1`; basket cost `K = Σ C_i/(1−d_i) × qty_i`
- Fee: credit → `R × r + F`; cash → `0`
- Contribution: `P = R − K − fee`
- Break-even revenue (fixed mix and quantity): credit → `R* = (K + F) / (1 − r)` (requires `r < 1`); cash → `R* = K`

### Reference test case (must pass, rounded to 2 decimals)
Fresh product: buy 6 ₪, sell 9 ₪, qty 2, spoilage 20%, credit fee 1.5% + 0.50 ₪.
→ R = 18.00, K = 15.00, fee = 0.77, P = 2.23, R* ≈ 15.74.

The target is ≥ 12 test cases, including invalid input and edge cases, all passing.

## Data provenance and validation

- Every input value carries a certainty tag: **"הוזן" (entered) / "הערכה" (estimate) / "הדגמה" (demo)**. Show it next to the value. Never present an estimate as fact.
- A missing buy price means **no profit is computed for that item**. Show the gap instead of making up a number. Only demo mode may show a simulated price, and it must be marked as demo.
- A missing sell price must be filled in before the calculation runs. Quantity must be positive, and whole when sold by unit. Spoilage must be in `[0, 1)`. Invalid or missing values must never pass silently into a calculation.
- The example spoilage defaults by category (fresh 10%, shelf 0%) are **illustrative only**. They are not verified industry data, so label them that way.
- The demo catalog holds 10–15 mock products.

## AI explanation component (required in the MVP)

- The model receives **only values Python has already computed**: revenue, costs, fee, profit, the delta between scenarios, and the list of fields that are estimates. Send no personal or customer data.
- The model must not recompute profit, invent market prices, forecast demand or promise profit.
- Output is 2–3 Hebrew sentences. It names the main driver of the result and suggests **one** change to test (not claimed to be good in every case), and it states the limits of the estimate.
- If the model is unavailable, show a clear message, or a rule-based explanation **visibly labeled as not AI**. Never pass rule-based text off as AI output.

**Accessibility goal (decided):** the public site must fully meet Israeli Standard 5568 (WCAG 2.0 AA). Do not claim compliance until a person has checked the app with a screen reader. The labelled form in `frontend/ui/row_form.py` is the accessible alternative to the basket table: every column in the table must also have a field there.

## MVP scope

**In:** demo catalog and editing of prices and quantities; cash/credit with a per-basket fee; known or estimated spoilage; profit/loss, break-even, input validation, a before/after chart and a loss/break-even/profit indicator; sliders for price and spoilage; the AI explanation.

**Out (needs approval):** multi-basket comparison, report export, advanced sensitivity analysis, smart recommendations, POS/real-time sales, inventory, payments processing, ordering from suppliers, customers, accounting, demand forecasting, "optimal pricing". In the MVP, "optimization" means comparing scenarios only.

**Added after the MVP, approved by the lecturer (reported by the team on 2026-12-27):**

1. Saving and loading baskets in Neon (`core/storage.py`, `frontend/ui/saved_baskets.py`, `/baskets` in `backend/main.py`), plus a copy of the base data (`scripts/load_data_to_neon.py`). Rules:
- Sign-up / sign-in is Neon Auth (Managed Better Auth) through its REST API, only from the backend (`backend/auth.py`, `frontend/ui/account.py`). It needs `NEON_AUTH_BASE_URL` next to `DATABASE_URL`; without both, saving is off.
- Every `/baskets` request verifies the session with Neon and filters by `owner_id`. Never take the owner from the client. Another user's basket answers "not found".
- Account baskets live in `user_baskets`. Never put them in `team_baskets`: app versions without accounts list that whole table to everyone. `team_baskets` is kept, unread by the new code.
- `DATABASE_URL` and `NEON_AUTH_BASE_URL` belong to the backend only. Remaining security limits (no email verification, no password reset, and others) are listed in `README.md`.
- The `Origin` header is sent because Neon asks for it; it is not a protection. The backend must stay private.
- Basket names are free text shown to their owner only; still never ask for personal data beyond the account's name and email.
- `DATABASE_URL` holds a password. Keep it out of Git, chat and screenshots. A Neon address goes over HTTPS, any other Postgres address (such as Railway) uses `psycopg`. Neon branches: `production` for the site, `development` for local work and Railway `dev`, `testing` for tests.
- The old Railway Postgres in `dev` is kept, not deleted. To roll back, set the `dev` backend's `DATABASE_URL` to the reference `${{Postgres.DATABASE_URL}}`; baskets saved since the switch exist only in Neon.
- The app reads its base data from the files in `data/`. The Neon tables are a copy.
- Loading a saved basket asks before it replaces the current one.

2. A public demo site on Railway. Its `production` service is connected to `main` on GitHub, so assume a merge to `main` deploys it, and coordinate first. It needs two services since the frontend/backend split. The `dev` environment is deployed by hand.

3. The "ספקים" and "תכנון מס" tabs (`core/advice.py`, `frontend/ui/advice_tabs.py`, `data/suppliers.json`, `data/tax_tips.json`), a supplier price slider, and mock weights and barcodes. Rules:
- Never show a supplier discount or saving unless the user entered a real quote. The fit score is not a price claim.
- Both tabs follow the current basket (requested by a team member on 2026-12-30). Supplier fit uses the share of basket cost the supplier sells. Tax scores move by team-estimated points for spoilage, a losing basket and goods cost, never as a personal tax calculation.
- **Delivery** is charged per supplier order, so it is spread by value: `C' = C × (1 − p) × (1 + delivery / order_value)`. Without an order value nothing is computed. A blank delivery fee means unknown, and the screen says so. Today's buy price is treated as already including delivery.
- Quotes belong to one basket (`frontend/ui/quotes.py`): replacing the basket clears them, and saving a basket saves its quotes in the same account.
- Tax tips are general information for one tax year, never tax advice. Recheck the figures every year.
- Every suggestion keeps its source link. Illustrations in `frontend/ui/art.py` are original SVG.

**Open decisions:** the lecturer's approval of Gemini, export, extra cost types, whether the public site must fully meet Israeli Standard 5568, and the accessibility contact details (still missing from the statement in the app).
