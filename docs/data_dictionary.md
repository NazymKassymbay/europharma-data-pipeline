# Data dictionary

Dataset: **Europharma product catalog**. Source: <https://europharma.kz>.
Metadata (source, collection time, record count, lineage) is written to `data/metadata.json` after every load.

## Table `categories`

| Column | Type | Description | Valid values / format | Nullable |
|---|---|---|---|---|
| category_slug | TEXT, PK | Category id taken from the URL `/catalog/<slug>` | one of 11 slugs in `src/config.py` | No |
| category_name | TEXT | Category title (`<h1>` of the page) | Russian text | No |
| url | TEXT, UNIQUE | Address of the category page | `https://europharma.kz/...` | No |

## Table `products`

| Column | Type | Description | Valid values / format | Nullable |
|---|---|---|---|---|
| product_id | INTEGER, PK | Product id from the site (`data-id` attribute of the card) | positive integer, unique | No |
| name | TEXT | Product name as shown on the card | text, ≥ 2 characters | No |
| manufacturer | TEXT | Manufacturer, the prefix "Производитель:" is removed | text, `Unknown` if missing | No |
| category_slug | TEXT, FK → categories | First category in which the product was found | 11 slugs | No |
| category_count | INTEGER | In how many scraped categories the product appeared | 1–11 | No |
| price_kzt | INTEGER | Current price, tenge | > 0 | No |
| old_price_kzt | INTEGER | Price before discount; equals `price_kzt` if there is no discount | ≥ price_kzt | No |
| discount_pct | REAL | (old − price) / old × 100 | 0–100 | No |
| is_discounted | INTEGER | 1 if the site shows an old price | 0 / 1 | No |
| promo_label | TEXT | Promo badge, e.g. "Особая скидка" | text, `none` if missing | No |
| is_prescription | INTEGER | 1 if the card has the "По рецепту" badge | 0 / 1 | No |
| dosage_form | TEXT | Form detected from the name with regex | tablet, capsule, syrup, cream, … , other | No |
| dosage_value | REAL | Dosage from the name ("100 мг" → 100) | > 0 | Yes (not in name) |
| dosage_unit | TEXT | Unit of the dosage | mg, mcg, g, ml, IU | Yes |
| pack_size | INTEGER | Units in the package ("№ 20" → 20) | > 0 | Yes (not in name) |
| price_per_unit_kzt | REAL | price_kzt / pack_size | > 0 | Yes |
| url | TEXT, UNIQUE | Product page | `https://europharma.kz/...` | No |
| image_url | TEXT | Product picture | URL | Yes |
| scraped_at | TEXT | Time the card was read | ISO 8601 `YYYY-MM-DDTHH:MM:SS` | No |
| loaded_at | TEXT | Time the row was inserted / updated in SQLite | `YYYY-MM-DD HH:MM:SS` | No |

## Table `price_history`

| Column | Type | Description | Nullable |
|---|---|---|---|
| product_id | INTEGER, PK part, FK → products | Product | No |
| snapshot_date | TEXT, PK part | Day of the run, `YYYY-MM-DD` | No |
| price_kzt | INTEGER | Price on that day | No |
| old_price_kzt | INTEGER | Old price on that day | No |

## Table `pipeline_runs`

| Column | Type | Description | Nullable |
|---|---|---|---|
| run_id | INTEGER, PK | Run number | No |
| run_at | TEXT | Time of the load | No |
| source | TEXT | `airflow` or `manual` | No |
| clean_records | INTEGER | Rows after cleaning | No |
| rows_in_table | INTEGER | Rows in `products` after the load | No |

## Raw file `data/raw_products.csv`

Same information as on the card, before cleaning: `product_id, name, url, manufacturer_raw,
price_raw ("1 480 ₸"), old_price_raw, discount_label ("20%"), promo_label, is_prescription,
image_url, category_slug, category_name, page_number, scraped_at`.
