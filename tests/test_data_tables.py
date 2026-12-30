"""נתוני הבסיס שמועתקים ל-Neon. הבדיקות לא ניגשות לרשת."""
from core.advice import load_suppliers, load_tax_tips
from core.catalog import load_catalog
from scripts.load_data_to_neon import TABLES, build_rows


def test_every_item_and_source_is_included():
    rows, suppliers, tips = build_rows(), load_suppliers()["suppliers"], load_tax_tips()["tips"]
    assert [r["name"] for r in rows["demo_products"]] == list(load_catalog()["name"])
    assert [r["id"] for r in rows["suppliers"]] == [s["id"] for s in suppliers]
    assert [r["id"] for r in rows["tax_tips"]] == [t["id"] for t in tips]
    assert len(rows["data_sources"]) == sum(len(x["sources"]) for x in suppliers + tips)


def test_no_field_from_the_files_is_dropped():
    assert set(load_catalog().columns) == set(TABLES["demo_products"][1])
    for table, items in (("suppliers", load_suppliers()["suppliers"]), ("tax_tips", load_tax_tips()["tips"])):
        assert {k for item in items for k in item} - {"sources"} <= set(TABLES[table][1])


def test_keys_are_unique():
    for table, rows in build_rows().items():
        keys = [tuple(r[k] for k in TABLES[table][2]) for r in rows]
        assert len(keys) == len(set(keys))
