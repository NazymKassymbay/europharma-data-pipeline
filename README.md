# Europharma Data Pipeline - Final Project

**Course:** Data Collection and Preparation (instructor Dina Koishiyeva)  
**Team:** Sailaukhan Yenglik (24B031989), Kassymbay Nazym (24B032147), Beisenova Dilnaz (24B031699), Al-Farabikyzy Asylai (23B030330)  
**Website:** <https://europharma.kz> - online pharmacy "Europharma" (Kazakhstan)
**Lecture time:** Wednesday, 16:00-18:00


A mini data pipeline "from website to database":

```
europharma.kz ─► scraper.py ─► raw_products.csv ─► cleaner.py ─► clean_products.csv ─► loader.py ─► output.db ─► eda.py
   (Playwright)                                 (pandas + Pandera)                    (sqlite3)                (seaborn)
          └────────────── orchestrated daily by Apache Airflow 3 (airflow_dag.py) ──────────────┘
```

---

## 1. Website description

Europharma is one of the largest pharmacy chains in Kazakhstan. Its online store
lists medicines, vitamins, cosmetics and baby products grouped into catalog
categories (`/catalog/<category>`), 30 products per page.

**Why the site is dynamic (needs a browser):**

| What | Static HTML (`requests.get`) | Live DOM (Playwright) |
|---|---|---|
| Pagination ("Вперед") | only page 1 | AJAX/PJAX: `GET ?page=2&_pjax=#pjax-catalog__content`; JavaScript replaces only the product list, the page is not reloaded |
| Product cards | no class `sl-item--loaded` | JavaScript sends `POST /sl` and marks every card `sl-item--loaded` |

The catalog is opened sorted by name (`?sort=name`): with the default order the site shows
some products on two pages (in Dec 2026 only 62 of 90 cards on 3 pages were unique).

The scraper starts headless Chromium, waits for the elements, **clicks** the
pagination button and waits until the product list changes. Network monitoring
(`page.on("response")`) logs the AJAX requests as proof: in one run we saw
~150 AJAX requests, among them ~19 pagination `_pjax` requests and ~12 `POST /sl`.

**Responsible scraping:** robots.txt is checked before scraping (`/catalog` is
allowed, only `/search`, `/cart`, `/cabinet`, … are disallowed); a User-Agent is
sent; 1.5 s pause between pages; images are not downloaded; only public catalog
data, no personal data; the DAG runs at most once a day.

**Fields collected per product:** id, name, URL, manufacturer, current price,
old price (before discount), discount badge, promo label, "prescription only"
flag, image URL, category, page number, scrape time.

---

## 2. Project structure

```
europharma-data-pipeline/
├── README.md
├── requirements.txt
├── airflow_dag.py          # Airflow DAG: scrape -> clean -> load -> verify -> EDA
├── run_pipeline.py         # run the whole pipeline once without Airflow
├── start_airflow.sh        # starts Airflow locally (UI on http://localhost:8080)
├── .airflowignore          # Airflow parses only airflow_dag.py
├── src/
│   ├── config.py           # paths, categories, limits
│   ├── scraper.py          # STEP 1: Playwright scraping
│   ├── cleaner.py          # STEP 2: pandas cleaning + Pandera validation
│   ├── loader.py           # STEP 3: SQLite loading, verification, metadata.json
│   └── eda.py              # STEP 4: groupby / pivot_table summaries + charts
├── sql/
│   ├── create_tables.sql   # table creation script (schema)
│   └── example_queries.sql # JOIN, GROUP BY/HAVING, window function, CTE
├── data/
│   ├── raw_products.csv    # scraper output (raw)
│   ├── clean_products.csv  # cleaner output
│   ├── output.db           # SQLite database
│   └── metadata.json       # metadata + provenance of the last load
├── docs/
│   ├── data_dictionary.md  # meaning of every column
│   ├── profiling.py        # ydata-profiling report (separate env)
│   ├── profile_report.html # automatic profiling report
│   ├── summary_by_category.csv, pivot_form_by_category.csv
│   └── *.png               # charts and Airflow screenshots
├── logs/                   # pipeline log, exported Airflow task logs, SQL output
└── report/                 # project report (.docx) and slides (.pptx)
```

---

## 3. Installation

Python **3.12** (Airflow 3.4 supports Python 3.11–3.13).

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install "apache-airflow==3.4.0" playwright pandas pandera matplotlib seaborn \
    --constraint "https://raw.githubusercontent.com/apache/airflow/constraints-3.4.0/constraints-3.12.txt"
playwright install chromium        # browser used by the scraper
```

---

## 4. How to run the scraping

```bash
python -m src.scraper              # only scraping -> data/raw_products.csv
python run_pipeline.py             # scrape + clean + load + verify (log: logs/pipeline.log)
python run_pipeline.py --skip-scrape   # reuse the raw CSV, no browser
python -m src.eda                  # charts and summary tables in docs/
```

Settings (categories, pages per category, timeouts) are in `src/config.py`.

---

## 5. How to run Airflow

```bash
./start_airflow.sh
```

The script sets `AIRFLOW_HOME=./airflow_home`, points the DAGs folder to the
project root and runs `airflow standalone` (API server/UI + scheduler + DAG
processor + triggerer). Open <http://localhost:8080>, find **`europharma_pipeline`**,
switch it on and press **Trigger** (otherwise it runs automatically once a day).

Check and test the DAG from a second terminal (same environment variables):

```bash
airflow dags list                                   # DAG is registered
airflow dags list-import-errors                     # no import errors
airflow tasks test europharma_pipeline clean_products 2026-12-02   # one task
airflow dags test europharma_pipeline               # whole DAG once
airflow dags trigger europharma_pipeline            # run through the scheduler
airflow dags list-runs europharma_pipeline
```

**DAG settings:** `schedule="@daily"` (no more than once per 24 h), `catchup=False`,
`max_active_runs=1`, `retries=2`, `retry_delay=5 min` with exponential back-off,
`execution_timeout=30 min`.

| Task | What it does | XCom output |
|---|---|---|
| `scrape_products` | `src/scraper.py` | raw CSV path, number of raw records |
| `clean_products` | `src/cleaner.py` (pandas + Pandera) | clean records, removed invalid/duplicates |
| `load_to_sqlite` | `src/loader.py` (upsert, one transaction) | rows inserted/updated |
| `verify_database` | ≥ 200 rows, no duplicate ids, no NULL prices, no orphan FK rows | summary |
| `build_eda_report` | `src/eda.py` | folder with charts |

**Failure handling in practice.** On 2 Dec 2026 at 05:00 the laptop was asleep and
the internet was off (`ERR_INTERNET_DISCONNECTED`). `scrape_products` was tried
3 times (retries), then the run was marked *failed*. The other tasks got
*upstream_failed* and did not run, so the database kept the good data of the
previous day (`logs/airflow/scheduled__2026-12-02…log`, `docs/airflow_failed_retry.png`).
After that the scraper also refuses to write a raw file if more than half of the
categories fail.

---

## 6. Cleaning, preprocessing and validation

Process from Lecture 9: **profiling → cleaning → validation**.

| Step | Example |
|---|---|
| Profiling | `df.shape`, `df.isna().sum()`, `df.duplicated(subset=["product_id"]).sum()` are logged |
| String cleaning | `.str.strip()`, regex: non-breaking spaces, repeated spaces, quotes `«»`, prefix `Производитель:` |
| Type conversion | `"1 480 ₸"` → `1480` with `pd.to_numeric(errors="coerce")`; dates → datetime; `category_slug`, `dosage_form` → `category` |
| Missing values | **flag**: `is_discounted`; **impute**: no old price → `old_price = price`, no manufacturer → `Unknown`, no promo → `none`; **preserve**: pack size / dosage not in the name stay NULL |
| Invalid rows | rows without id / name / price are dropped (out-of-stock cards have no price) |
| Duplicates | same product in a category and in "special offers" → `drop_duplicates(subset=["product_id"], keep="first")`, `category_count` keeps the number of categories |
| Features (regex) | `pack_size` (`№ 20` → 20), `dosage_value` + `dosage_unit` (`100 мг` → 100 mg, `10 000мкг` → 10000 mcg), `dosage_form`, `discount_pct`, `price_per_unit_kzt` |
| Validation (Pandera) | 15 column rules + 1 cross-column rule (`old_price ≥ price`), `lazy=True`; failures are saved to `data/validation_errors.csv` and stop the pipeline; at least **200** rows |
| Profiling report | `docs/profile_report.html` (ydata-profiling) |

Pandera caught two real bugs: `"Peachy Keen 0м+"` was parsed as pack size `N 0` (fixed: `N` must be a
separate word), and `"Natrol Биотин 10 000мкг"` was
parsed as dosage `0` because of the space in the number; the regex was fixed.

---

## 7. Storage (SQLite)

Schema: [`sql/create_tables.sql`](sql/create_tables.sql), column meanings:
[`docs/data_dictionary.md`](docs/data_dictionary.md).

```
categories 1 ──< products 1 ──< price_history          pipeline_runs
(PK slug)       (PK product_id,  (PK product_id + date)  (audit log)
                 FK category_slug)
```

* **Constraints:** PRIMARY KEY, FOREIGN KEY (`PRAGMA foreign_keys = ON`), UNIQUE url,
  CHECK `price > 0`, `old_price ≥ price`, flags in (0, 1).
* **Upsert** `INSERT … ON CONFLICT DO UPDATE` with `?` placeholders, inside one
  transaction (`commit`, or `rollback` on error) → re-running is idempotent.
* **price_history** gets one snapshot per product per day.
* **metadata.json** - title, source, collection method, time, record count, lineage.

```bash
sqlite3 data/output.db ".schema"
sqlite3 -header -column data/output.db < sql/example_queries.sql
```

---

## 8. Expected output

Run of **2 December 2026** (numbers change a little every day, the shop's catalog changes):

| Stage | Result |
|---|---|
| Scraping | **847** raw records, 11 categories, ~1.5 min, robots.txt OK |
| Cleaning | 6 rows without price + 15 duplicates removed → **826** clean records, Pandera passed |
| Loading | 11 categories, 826 products, 826 price snapshots |
| Airflow | 5 successful runs + 1 failed run (no internet, 3 retries) |

```
INFO src.scraper: robots.txt checked: all 11 catalog paths are allowed
INFO src.scraper: Network monitoring: 152 AJAX requests (19 pagination _pjax, 12 POST /sl)
INFO europharma_dag: SCRAPE done: 847 raw records from 11 categories in 95.0s
INFO src.cleaner: Pandera validation passed: 16 rules checked on 826 rows
INFO europharma_dag: CLEAN done: 847 raw -> 826 clean (invalid removed: 6, duplicates removed: 15)
INFO europharma_dag: LOAD done: 826 rows upserted, 0 new, 826 rows now in table 'products'
INFO europharma_dag: VERIFY passed: 826 products, 0 duplicate ids, 3 pipeline runs recorded
INFO europharma_dag: EDA done for 826 products
```

Example rows of `products`:

| product_id | name | manufacturer | price_kzt | old_price_kzt | dosage_form | pack_size |
|---|---|---|---|---|---|---|
| 5120 | Нимесулид 100 мг № 20 табл | Лекфарм ООО | 805 | 805 | tablet | 20 |
| 258 | Нимесил 2 гр № 30 пакетики | МЕНАРИНИ ГРУП | 5625 | 5625 | powder/sachet | 30 |

---

## 9. Course topics used

| Lecture | Where in the project |
|---|---|
| 1 Data formats | CSV (raw/clean), JSON (metadata), SQLite |
| 3–4 pandas, groupby, pivot | `cleaner.py`, `eda.py` (named aggregation, `pivot_table`) |
| 5 Visualization | `eda.py` (seaborn countplot, histplot, boxplot) |
| 7 Static scraping, ethics | CSS selectors, robots.txt, User-Agent, delays, list of dicts → DataFrame |
| 8 Dynamic scraping | Playwright Browser/Context/Page, locators, waits, AJAX pagination, network monitoring, blocking images |
| 9 Cleaning & validation | missing values, duplicates, types, regex, Pandera, ydata-profiling |
| 10 SQL & SQLite | PK/FK, constraints, transactions, placeholders, JOIN, HAVING, window function, CTE, `read_sql_query` |
| 11 Pipelines & Airflow | ETL, TaskFlow `@dag/@task`, XCom, retries, `@daily`, logging, idempotency |
| 13 Documentation | README, data dictionary, metadata.json, lineage, requirements.txt |

---

## 10. Team

| Member | ID | Part |
|---|---|---|
| Sailaukhan Yenglik | 24B031989 | website analysis, architecture, documentation (README, data dictionary, metadata) |
| Kassymbay Nazym | 24B032147 | Playwright scraper |
| Beisenova Dilnaz | 24B031699 | cleaning, Pandera validation, SQLite schema and loader |
| Al-Farabikyzy Asylai | 23B030330 | Airflow DAG, EDA, results |
