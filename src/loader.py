"""
STEP 3 - LOADING (Load)                       Lectures 10 and 13

Reads data/clean_products.csv and stores it in the SQLite database
data/output.db with the standard sqlite3 module.

  * the schema is created from sql/create_tables.sql (CREATE TABLE IF NOT EXISTS)
  * categories     -> parent table, products.category_slug is a FOREIGN KEY to it
  * products       -> UPSERT: new product = INSERT, known product = UPDATE,
                      so running the pipeline twice gives the same result (idempotent)
  * price_history  -> one snapshot per product per day
  * pipeline_runs  -> one audit row per run
  * everything is one transaction: COMMIT if all steps worked, ROLLBACK otherwise
  * data/metadata.json is written after the load (metadata / provenance / lineage)
"""
import json
import logging
import sqlite3
from datetime import datetime

import pandas as pd

try:
    from src import config
except ImportError:        # pragma: no cover
    import config

log = logging.getLogger(__name__)

PRODUCT_COLUMNS = [
    "product_id", "name", "manufacturer", "category_slug",
    "category_count", "price_kzt", "old_price_kzt", "discount_pct",
    "is_discounted", "promo_label", "is_prescription",
    "dosage_form", "dosage_value", "dosage_unit", "pack_size",
    "price_per_unit_kzt", "url", "image_url", "scraped_at",
]

CATEGORY_SQL = """
INSERT INTO categories (category_slug, category_name, url) VALUES (?, ?, ?)
ON CONFLICT(category_slug) DO UPDATE SET category_name = excluded.category_name
"""

# INSERT ... ON CONFLICT DO UPDATE = "upsert"; ? = placeholders (safe values)
UPSERT_SQL = f"""
INSERT INTO products ({", ".join(PRODUCT_COLUMNS)})
VALUES ({", ".join("?" for _ in PRODUCT_COLUMNS)})
ON CONFLICT(product_id) DO UPDATE SET
    {", ".join(f"{c} = excluded.{c}" for c in PRODUCT_COLUMNS if c != "product_id")},
    loaded_at = datetime('now', 'localtime')
"""

HISTORY_SQL = """
INSERT OR REPLACE INTO price_history (product_id, snapshot_date, price_kzt, old_price_kzt)
VALUES (?, ?, ?, ?)
"""


def _to_python(value):
    """pandas NA/NaN -> None (SQL NULL); numpy numbers -> plain Python numbers."""
    if pd.isna(value):
        return None
    return value.item() if hasattr(value, "item") else value


def load(clean_csv=None, db_path=None, source: str = "manual") -> dict:
    clean_csv = clean_csv or config.CLEAN_CSV
    db_path = db_path or config.DB_PATH

    df = pd.read_csv(clean_csv)
    log.info("Loading %d clean rows from %s into %s", len(df), clean_csv, db_path)

    categories = (df[["category_slug", "category_name"]].drop_duplicates("category_slug")
                  .assign(url=lambda d: config.BASE_URL + d["category_slug"].map(
                      lambda s: config.CATEGORY_PATHS.get(s, f"/catalog/{s}"))))
    products = [tuple(_to_python(v) for v in row)
                for row in df[PRODUCT_COLUMNS].itertuples(index=False, name=None)]
    snapshot = pd.to_datetime(df["scraped_at"]).dt.date.astype(str)
    history = list(zip(df["product_id"].astype(int), snapshot,
                       df["price_kzt"].astype(int), df["old_price_kzt"].astype(int)))

    conn = sqlite3.connect(db_path)          # creates the file if it does not exist
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.executescript(config.SCHEMA_SQL.read_text(encoding="utf-8"))
        cur = conn.cursor()
        before = cur.execute("SELECT COUNT(*) FROM products").fetchone()[0]
        cur.executemany(CATEGORY_SQL, categories.itertuples(index=False, name=None))
        cur.executemany(UPSERT_SQL, products)
        cur.executemany(HISTORY_SQL, history)
        total = cur.execute("SELECT COUNT(*) FROM products").fetchone()[0]
        cur.execute("INSERT INTO pipeline_runs (source, clean_records, rows_in_table) VALUES (?, ?, ?)",
                    (source, len(df), total))
        conn.commit()                        # all steps worked -> save everything
        history_rows = cur.execute("SELECT COUNT(*) FROM price_history").fetchone()[0]
    except sqlite3.Error:
        conn.rollback()                      # something failed -> undo the whole load
        log.exception("Load failed, transaction rolled back")
        raise
    finally:
        conn.close()

    stats = {
        "db_path": str(db_path),
        "rows_upserted": len(products),
        "new_products": total - before,
        "rows_in_products": total,
        "rows_in_categories": len(categories),
        "rows_in_price_history": history_rows,
    }
    write_metadata(df, stats, source)
    log.info("Loading finished: %s", stats)
    return stats


def write_metadata(df: pd.DataFrame, stats: dict, source: str) -> None:
    """Lecture 13: metadata file with descriptive, structural and provenance information."""
    meta = {
        "title": "Europharma product catalog",
        "description": "Products, prices and discounts scraped from the online pharmacy europharma.kz",
        "authors": ["Sailaukhan Yenglik", "Kassymbay Nazym", "Beisenova Dilnaz", "Al-Farabikyzy Asylai"],
        "source": config.BASE_URL,
        "collection_method": "Playwright (headless Chromium), catalog pages + AJAX pagination",
        "collected_at": str(df["scraped_at"].min()),
        "loaded_at": datetime.now().isoformat(timespec="seconds"),
        "run_source": source,
        "records": int(len(df)),
        "columns": {c: str(t) for c, t in df.dtypes.items()},
        "lineage": [
            "europharma.kz catalog pages",
            "src/scraper.py -> data/raw_products.csv",
            "src/cleaner.py (pandas + Pandera) -> data/clean_products.csv",
            "src/loader.py (sqlite3) -> data/output.db",
        ],
        "database": {k: v for k, v in stats.items() if k != "db_path"},
        "license_note": "Public catalog data, collected for an educational project only",
    }
    path = config.DATA_DIR / "metadata.json"
    path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    log.info("Metadata written to %s", path)


def verify(db_path=None) -> dict:
    """Checks used by the last Airflow task and in the defense demo.

    Uses pd.read_sql_query (Lecture 10: SQLite3 with pandas).
    """
    db_path = db_path or config.DB_PATH
    conn = sqlite3.connect(db_path)
    try:
        q = lambda sql: pd.read_sql_query(sql, conn)
        result = {
            "products": int(q("SELECT COUNT(*) AS n FROM products")["n"][0]),
            "duplicate_ids": int(q("SELECT COUNT(*) - COUNT(DISTINCT product_id) AS n FROM products")["n"][0]),
            "null_prices": int(q("SELECT COUNT(*) AS n FROM products WHERE price_kzt IS NULL")["n"][0]),
            "orphan_products": int(q("""SELECT COUNT(*) AS n FROM products p
                                       LEFT JOIN categories c ON p.category_slug = c.category_slug
                                       WHERE c.category_slug IS NULL""")["n"][0]),
            "by_category": q("""SELECT c.category_name, COUNT(*) AS products
                                FROM products p JOIN categories c ON p.category_slug = c.category_slug
                                GROUP BY c.category_name ORDER BY products DESC""").values.tolist(),
            "discounted": int(q("SELECT COUNT(*) AS n FROM products WHERE is_discounted = 1")["n"][0]),
            "runs": int(q("SELECT COUNT(*) AS n FROM pipeline_runs")["n"][0]),
        }
    finally:
        conn.close()
    for key, value in result.items():
        log.info("VERIFY %s = %s", key, value)
    if (result["products"] < config.MIN_CLEAN_RECORDS or result["duplicate_ids"]
            or result["null_prices"] or result["orphan_products"]):
        raise ValueError(f"Database verification failed: {result}")
    return result


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    print(load())
    print(verify())
