"""מעתיק ל-Neon את נתוני הבסיס של האפליקציה, ואז משווה כל שורה מול הקבצים.

הקבצים בתיקייה data הם המקור. הטבלאות ב-Neon הן העתק: האפליקציה ממשיכה לקרוא מהקבצים,
ולכן אחרי שינוי בקובץ מריצים שוב. אפשר להריץ כמה פעמים שרוצים, בלי כפילויות.

הרצה (DATABASE_URL הוא משתנה סביבה, ולא מודפס):  python -m scripts.load_data_to_neon
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime
from decimal import Decimal

from core.advice import load_suppliers, load_tax_tips
from core.catalog import load_catalog
from core.storage import StorageError, _run

# שם טבלה -> (תיאור, עמודות, מפתח)
TABLES = {
    "demo_products": (
        "מוצרי ההדגמה. כל המחירים, הפחת, המשקלים והברקודים מדומים, ולא מחירי שוק. מקור: data/demo_catalog.csv",
        {"name": "TEXT", "category": "TEXT", "buy_price": "NUMERIC", "sell_price": "NUMERIC",
         "default_spoilage": "NUMERIC", "supply_group": "TEXT", "weight_kg": "NUMERIC", "barcode": "TEXT"},
        ("name",)),
    "suppliers": (
        "ספקים אמיתיים לפי מידע פומבי בלבד, בלי מחירים ובלי טענה על הנחה. מקור: data/suppliers.json",
        {"id": "TEXT", "name": "TEXT", "icon": "TEXT", "categories": "JSONB", "general": "BOOLEAN",
         "audience": "TEXT", "area": "TEXT", "area_text": "TEXT", "online": "BOOLEAN", "no_minimum": "BOOLEAN",
         "why": "TEXT", "check": "TEXT", "checked_on": "DATE"},
        ("id",)),
    "tax_tips": (
        "מידע כללי על מס, לא ייעוץ מס. הציונים fit, benefit ו-ease הם הערכה של הצוות. מקור: data/tax_tips.json",
        {"id": "TEXT", "tax_year": "INTEGER", "title": "TEXT", "icon": "TEXT", "fit": "INTEGER", "benefit": "INTEGER",
         "ease": "INTEGER", "deadline": "TEXT", "what": "TEXT", "numbers": "TEXT", "check": "TEXT"},
        ("id",)),
    "data_sources": (
        "הקישורים שעליהם מבוססים הספקים ורעיונות המס. item_table ו-item_id אומרים לאיזו שורה הקישור שייך",
        {"item_table": "TEXT", "item_id": "TEXT", "position": "INTEGER", "title": "TEXT", "url": "TEXT"},
        ("item_table", "item_id", "position")),
}


def build_rows() -> dict[str, list[dict]]:
    """השורות של כל טבלה, ישר מהקבצים."""
    suppliers, tax = load_suppliers(), load_tax_tips()
    checked = datetime.strptime(suppliers["checked"], "%d.%m.%Y").date().isoformat()
    raw = {
        "demo_products": json.loads(load_catalog().to_json(orient="records", force_ascii=False)),
        "suppliers": [{**s, "checked_on": checked} for s in suppliers["suppliers"]],
        "tax_tips": [{**t, "tax_year": tax["tax_year"]} for t in tax["tips"]],
        "data_sources": [{"item_table": table, "item_id": item["id"], "position": n, "title": title, "url": url}
                         for table, items in (("suppliers", suppliers["suppliers"]), ("tax_tips", tax["tips"]))
                         for item in items for n, (title, url) in enumerate(item["sources"], 1)],
    }
    return {t: [{c: row.get(c) for c in TABLES[t][1]} for row in rows] for t, rows in raw.items()}


def _names(columns) -> str:
    return ", ".join(f'"{c}"' for c in columns)


def _write(url: str, table: str, rows: list[dict]) -> None:
    note, columns, key = TABLES[table]
    typed = ", ".join(f'"{c}" {kind}' for c, kind in columns.items())
    _run(url, f"CREATE TABLE IF NOT EXISTS {table} ({typed}, PRIMARY KEY ({_names(key)}))")
    _run(url, f"COMMENT ON TABLE {table} IS '{note}'")
    update = ", ".join(f'"{c}" = EXCLUDED."{c}"' for c in columns if c not in key)
    _run(url, f"INSERT INTO {table} ({_names(columns)}) SELECT {_names(columns)} "
              f"FROM jsonb_to_recordset($1::jsonb) AS r({typed}) "
              f"ON CONFLICT ({_names(key)}) DO UPDATE SET {update}", [json.dumps(rows, ensure_ascii=False)])


def _same(kind: str, a, b) -> bool:
    if kind == "NUMERIC" and None not in (a, b):
        return Decimal(str(a)) == Decimal(str(b))
    return a == b


def differences(url: str, table: str, rows: list[dict]) -> list[str]:
    """מה שונה בין הקבצים לבין Neon. רשימה ריקה = זהה."""
    _, columns, key = TABLES[table]
    stored = {tuple(r[k] for k in key): r
              for r in (x["row"] for x in _run(url, f"SELECT to_jsonb(t) AS row FROM {table} t"))}
    wanted = {tuple(r[k] for k in key): r for r in rows}
    problems = [f"{table}: שורה {k} קיימת רק באחד הצדדים" for k in wanted.keys() ^ stored.keys()]
    return problems + [f"{table}: {k} שונה בעמודה {c}" for k in wanted.keys() & stored.keys()
                       for c, kind in columns.items() if not _same(kind, wanted[k][c], stored[k][c])]


def main() -> int:
    url = os.environ.get("DATABASE_URL")
    problems = []
    try:
        for table, rows in build_rows().items():
            _write(url, table, rows)
            found = differences(url, table, rows)
            problems += found
            print(f"{table}: {len(rows)} שורות, {'זהה לקבצים' if not found else 'יש הבדלים'}")
    except StorageError as e:
        problems.append(str(e))
    print(*problems, sep="\n")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
