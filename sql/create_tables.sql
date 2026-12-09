PRAGMA foreign_keys = ON;


CREATE TABLE IF NOT EXISTS categories (
    category_slug   TEXT PRIMARY KEY,                 
    category_name   TEXT NOT NULL,                   
    url             TEXT NOT NULL UNIQUE
);


CREATE TABLE IF NOT EXISTS products (
    product_id          INTEGER PRIMARY KEY,          
    name                TEXT    NOT NULL,
    manufacturer        TEXT    NOT NULL DEFAULT 'Unknown',
    category_slug       TEXT    NOT NULL REFERENCES categories (category_slug),
    category_count      INTEGER NOT NULL DEFAULT 1,  
    price_kzt           INTEGER NOT NULL CHECK (price_kzt > 0),   
    old_price_kzt       INTEGER NOT NULL CHECK (old_price_kzt >= price_kzt),
    discount_pct        REAL    NOT NULL DEFAULT 0 CHECK (discount_pct BETWEEN 0 AND 100),
    is_discounted       INTEGER NOT NULL CHECK (is_discounted IN (0, 1)),
    promo_label         TEXT    NOT NULL DEFAULT 'none',
    is_prescription     INTEGER NOT NULL CHECK (is_prescription IN (0, 1)),
    dosage_form         TEXT    NOT NULL,            
    dosage_value        REAL,                        
    dosage_unit         TEXT,                        
    pack_size           INTEGER,                     
    price_per_unit_kzt  REAL,                         
    url                 TEXT    NOT NULL UNIQUE,
    image_url           TEXT,
    scraped_at          TEXT    NOT NULL,            
    loaded_at           TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE INDEX IF NOT EXISTS idx_products_category     ON products (category_slug);
CREATE INDEX IF NOT EXISTS idx_products_manufacturer ON products (manufacturer);


CREATE TABLE IF NOT EXISTS price_history (
    product_id      INTEGER NOT NULL REFERENCES products (product_id),
    snapshot_date   TEXT    NOT NULL,                
    price_kzt       INTEGER NOT NULL,
    old_price_kzt   INTEGER NOT NULL,
    PRIMARY KEY (product_id, snapshot_date)
);


CREATE TABLE IF NOT EXISTS pipeline_runs (
    run_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    run_at          TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    source          TEXT    NOT NULL,                 
    clean_records   INTEGER NOT NULL,
    rows_in_table   INTEGER NOT NULL
);
