"""
Shared settings for the whole pipeline.

Every module (scraper, cleaner, loader, Airflow DAG) imports its paths and
parameters from here, so there is a single place to change them.
"""
from pathlib import Path

# --- Paths -----------------------------------------------------------------
# PROJECT_DIR = the folder that contains src/, data/, sql/, airflow_dag.py
PROJECT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_DIR / "data"
SQL_DIR = PROJECT_DIR / "sql"
LOG_DIR = PROJECT_DIR / "logs"

RAW_CSV = DATA_DIR / "raw_products.csv"        # output of scraper.py
CLEAN_CSV = DATA_DIR / "clean_products.csv"    # output of cleaner.py
DB_PATH = DATA_DIR / "output.db"               # SQLite database (loader.py)
SCHEMA_SQL = SQL_DIR / "create_tables.sql"     # table creation script

# --- Website ---------------------------------------------------------------
BASE_URL = "https://europharma.kz"

# Catalog categories we scrape (slug -> part of the URL /catalog/<slug>).
CATEGORIES = [
    "analgetiki",                               # painkillers
    "antibiotiki",                              # antibiotics
    "vitaminy-i-mineraly",                      # vitamins and minerals
    "protivovirusnyye-preparaty",               # antivirals
    "sredstva-ot-allergii",                     # anti-allergy
    "protivokashlevyye-preparaty",              # cough medicine
    "probiotiki-i-prebiotiki",                  # probiotics
    "lecenie-serdecno-sosudistyh-zabolevanij",  # cardiovascular
    "uhod-za-licom",                            # face care (cosmetics)
    "detskoye-pitaniye-i-kormleniye",           # baby food
    "special-offers",                           # discounted products (overlaps other categories)
]

# Most categories live at /catalog/<slug>; a few need a special URL path.
CATEGORY_PATHS = {
    "special-offers": "/catalog?segment=special",
}
# Name used when a page has no <h1> heading
CATEGORY_FALLBACK_NAMES = {
    "special-offers": "Акционные товары",
}

# Sort order of the catalog. The default order repeats some products on
# several pages (in Dec 2026 only 62 of 90 cards on 3 pages were unique);
# sorting by name gives a stable order without repeats.
CATALOG_SORT = "name"

# How many catalog pages (30 products each) to read per category.
MAX_PAGES_PER_CATEGORY = 3

# Browser behaviour
HEADLESS = True
PAGE_TIMEOUT_MS = 60_000      # max wait for a page / element
PAGE_RETRIES = 3              # retries for one page before giving up
POLITE_DELAY_MS = 1_500       # pause between page loads (do not overload the site)

# Data quality rule from the assignment: at least 200 records after cleaning
MIN_CLEAN_RECORDS = 200
