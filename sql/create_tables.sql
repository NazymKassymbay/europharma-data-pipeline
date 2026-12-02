-- =====================================================================
-- SQLite schema for the Europharma pipeline (data/output.db)      Lecture 10
-- Run manually:  sqlite3 data/output.db < sql/create_tables.sql
-- (loader.py runs this script automatically before every load)
--
--   categories 1 ──< products 1 ──< price_history          pipeline_runs
--   (PK slug)        (PK product_id,   (PK product_id + date,  (audit log)
--                     FK category_slug) FK product_id)
-- =====================================================================

PRAGMA foreign_keys = ON;

-- 1) Catalog sections of the website (one row per category)
CREATE TABLE IF NOT EXISTS categories (
    category_slug   TEXT PRIMARY KEY,                 -- e.g. 'analgetiki' (part of the URL)
    category_name   TEXT NOT NULL,                    -- e.g. 'Анальгетики' (<h1> of the page)
    url             TEXT NOT NULL UNIQUE
);

-- 2) Current state of every product (one row per product, updated each run)
CREATE TABLE IF NOT EXISTS products (
    product_id          INTEGER PRIMARY KEY,          -- id from the site (data-id)
    name                TEXT    NOT NULL,
    manufacturer        TEXT    NOT NULL DEFAULT 'Unknown',
    category_slug       TEXT    NOT NULL REFERENCES categories (category_slug),
    category_count      INTEGER NOT NULL DEFAULT 1,   -- in how many categories it appeared
    price_kzt           INTEGER NOT NULL CHECK (price_kzt > 0),   -- current price, tenge
    old_price_kzt       INTEGER NOT NULL CHECK (old_price_kzt >= price_kzt),
    discount_pct        REAL    NOT NULL DEFAULT 0 CHECK (discount_pct BETWEEN 0 AND 100),
    is_discounted       INTEGER NOT NULL CHECK (is_discounted IN (0, 1)),
    promo_label         TEXT    NOT NULL DEFAULT 'none',
    is_prescription     INTEGER NOT NULL CHECK (is_prescription IN (0, 1)),
    dosage_form         TEXT    NOT NULL,             -- tablet / capsule / syrup / ...
    dosage_value        REAL,                         -- 100 (from '100 мг'), NULL if not in name
    dosage_unit         TEXT,                         -- mg / mcg / g / ml / IU
    pack_size           INTEGER,                      -- 20 (from '№ 20'), NULL if not in name
    price_per_unit_kzt  REAL,                         -- price_kzt / pack_size
    url                 TEXT    NOT NULL UNIQUE,
    image_url           TEXT,
    scraped_at          TEXT    NOT NULL,             -- ISO datetime of scraping
    loaded_at           TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE INDEX IF NOT EXISTS idx_products_category     ON products (category_slug);
CREATE INDEX IF NOT EXISTS idx_products_manufacturer ON products (manufacturer);

-- 3) Daily price snapshots: one row per product per day.
--    Because the DAG runs once a day, this table grows into a price history.
CREATE TABLE IF NOT EXISTS price_history (
    product_id      INTEGER NOT NULL REFERENCES products (product_id),
    snapshot_date   TEXT    NOT NULL,                 -- YYYY-MM-DD
    price_kzt       INTEGER NOT NULL,
    old_price_kzt   INTEGER NOT NULL,
    PRIMARY KEY (product_id, snapshot_date)
);

-- 4) Audit table: one row per pipeline run (proof of every execution)
CREATE TABLE IF NOT EXISTS pipeline_runs (
    run_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    run_at          TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    source          TEXT    NOT NULL,                 -- 'airflow' or 'manual'
    clean_records   INTEGER NOT NULL,
    rows_in_table   INTEGER NOT NULL
);
