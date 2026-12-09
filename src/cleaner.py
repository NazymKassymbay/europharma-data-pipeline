import logging
import re

import numpy as np
import pandas as pd
import pandera.pandas as pa
from pandera.pandas import Check, Column, DataFrameSchema

try:
    from src import config
except ImportError:        
    import config

log = logging.getLogger(__name__)


DOSAGE_FORMS = [
    (r"табл|таб\.|\bтаб\b|драже", "tablet"),
    (r"капс", "capsule"),
    (r"порош|\bпор\b|пор\.|пор/|пакет|\bпак\b|саше|гранул|стик", "powder/sachet"),
    (r"сироп", "syrup"),
    (r"суспенз|сусп", "suspension"),
    (r"капли", "drops"),
    (r"спрей|аэрозол", "spray"),
    (r"мазь|линимент", "ointment"),
    (r"крем", "cream"),
    (r"гель|gel", "gel"),
    (r"амп|д/ин|для инъек", "injection"),
    (r"раствор|р-р|\bфл\b|фл\.", "solution/vial"),
    (r"супп|свеч", "suppository"),
    (r"пастил|леденц|жеват", "lozenge"),
    (r"масло", "oil"),
    (r"смесь|пюре|каша|сок|вода питьев|вода для детей|печенье", "baby food/drink"),
    (r"мицелляр|маска|сыворот|тоник|пенка|лосьон|шампун|бальзам|уход|набор", "cosmetic"),
    (r"подгуз|трусик|паста|ополаскив|салфет|пелен", "hygiene"),
]


def normalize_text(series: pd.Series) -> pd.Series:
    """Unify whitespace and quotes in a text column."""
    return (series.astype("string")
                  .str.replace(" ", " ", regex=False)     
                  .str.replace(r"[«»\"“”]", "", regex=True)    
                  .str.replace(r"\s+", " ", regex=True)        
                  .str.strip()
                  .replace("", pd.NA))


def parse_money(series: pd.Series) -> pd.Series:
    """'1 480 ₸' / '781 ₸ с учётом кешбэка' -> 1480 / 781 (nullable integer)."""
    digits = series.astype("string").str.replace(r"[^\d]", "", regex=True)
    return pd.to_numeric(digits.replace("", pd.NA), errors="coerce").astype("Int64")


def extract_pack_size(name: str):
    """'Нимесулид 100 мг № 20 табл' -> 20 (number of units in the package)."""
   
    m = re.search(r"(?:№|\bNo?\.?)\s*(\d+)", name or "", flags=re.IGNORECASE)
    return int(m.group(1)) if m else np.nan


def extract_dosage(name: str):
    """'Кетонал 50 мг № 25 капс' -> (50.0, 'mg'); handles 'мг', 'г', 'мл', 'МЕ'."""
    
    m = re.search(r"(\d{1,3}(?: \d{3})+|\d+(?:[.,]\d+)?)\s*(мг|мкг|гр|г|мл|МЕ|ME)\b", name or "",
                  flags=re.IGNORECASE)
    if not m:
        return np.nan, pd.NA
    value = float(m.group(1).replace(" ", "").replace(",", "."))
    unit = {"мг": "mg", "мкг": "mcg", "гр": "g", "г": "g", "мл": "ml",
            "ме": "IU"}.get(m.group(2).lower().replace("me", "ме"), m.group(2))
    return value, unit


def detect_form(name: str) -> str:
    low = (name or "").lower()
    for pattern, form in DOSAGE_FORMS:
        if re.search(pattern, low):
            return form
    return "other"



SCHEMA = DataFrameSchema(
    {
        "product_id":     Column(int, Check.greater_than(0), unique=True),
        "name":           Column(str, Check.str_length(min_value=2)),
        "manufacturer":   Column(str),
        "category_slug":  Column("category", Check.isin(config.CATEGORIES)),
        "category_count": Column(int, Check.in_range(1, len(config.CATEGORIES))),
        "price_kzt":      Column(int, [Check.greater_than(0), Check.less_than(5_000_000)]),
        "old_price_kzt":  Column(int, Check.greater_than(0)),
        "discount_pct":   Column(float, Check.in_range(0, 100)),
        "is_discounted":  Column(int, Check.isin([0, 1])),
        "is_prescription": Column(int, Check.isin([0, 1])),
        "dosage_form":    Column("category"),
        "dosage_value":   Column(float, Check.greater_than(0), nullable=True),
        "pack_size":      Column("Int64", Check.greater_than(0), nullable=True),
        "url":            Column(str, Check.str_startswith(config.BASE_URL), unique=True),
        "scraped_at":     Column(pa.DateTime),
    },
    checks=[
        
        Check(lambda d: d["old_price_kzt"] >= d["price_kzt"], element_wise=False,
              error="old price must be >= current price"),
    ],
)

COLUMNS = [
    "product_id", "name", "manufacturer", "category_slug", "category_name",
    "category_count", "price_kzt", "old_price_kzt", "discount_pct",
    "is_discounted", "promo_label", "is_prescription",
    "dosage_form", "dosage_value", "dosage_unit", "pack_size",
    "price_per_unit_kzt", "url", "image_url", "scraped_at",
]


def clean(raw_csv=None, out_csv=None) -> dict:
    raw_csv = raw_csv or config.RAW_CSV
    out_csv = out_csv or config.CLEAN_CSV

    df = pd.read_csv(raw_csv, dtype=str)
    stats = {"raw_records": len(df)}

    
    log.info("Loaded %d rows x %d columns from %s", df.shape[0], df.shape[1], raw_csv)
    missing = df.isna().sum()
    log.info("Missing values per column (raw): %s", missing[missing > 0].to_dict())
    log.info("Duplicated product_id (raw): %d", df.duplicated(subset=["product_id"]).sum())

   
    for col in ["name", "manufacturer_raw", "category_name", "promo_label"]:
        df[col] = normalize_text(df[col])
    df["manufacturer"] = (df["manufacturer_raw"]
                          .str.replace(r"^Производитель:\s*", "", regex=True)
                          .str.strip())

    
    df["product_id"] = pd.to_numeric(df["product_id"], errors="coerce").astype("Int64")
    df["price_kzt"] = parse_money(df["price_raw"])
    df["old_price_kzt"] = parse_money(df["old_price_raw"])
    df["is_prescription"] = pd.to_numeric(df["is_prescription"], errors="coerce").fillna(0).astype(int)
    df["scraped_at"] = pd.to_datetime(df["scraped_at"], errors="coerce")

    
    stats["missing_before"] = {c: int(df[c].isna().sum()) for c in
                               ["product_id", "name", "manufacturer", "price_kzt",
                                "old_price_kzt", "promo_label"]}
    no_old = df["old_price_kzt"].isna()
    df["is_discounted"] = (~no_old).astype(int)                          
    df["old_price_kzt"] = df["old_price_kzt"].fillna(df["price_kzt"])    
    df["manufacturer"] = df["manufacturer"].fillna("Unknown")            
    df["promo_label"] = df["promo_label"].fillna("none")                 
    log.info("Missing values handled: %s", stats["missing_before"])

   
    before = len(df)
    df = df.dropna(subset=["product_id", "name", "price_kzt"])
    df = df[df["price_kzt"] > 0]
    stats["invalid_removed"] = before - len(df)
    log.info("Removed %d invalid rows (no id / name / price)", stats["invalid_removed"])

    
    df["category_count"] = df.groupby("product_id")["category_slug"].transform("nunique")
    stats["duplicates_removed"] = int(df.duplicated(subset=["product_id"]).sum())
    df = df.drop_duplicates(subset=["product_id"], keep="first")
    log.info("Removed %d duplicate rows (same product in several categories)",
             stats["duplicates_removed"])

   
    df["pack_size"] = df["name"].apply(extract_pack_size).astype("Int64")
    dosage = df["name"].apply(extract_dosage)
    df["dosage_value"] = dosage.str[0].astype(float)
    df["dosage_unit"] = dosage.str[1].astype("string")
    df["dosage_form"] = df["name"].apply(detect_form)
    df["discount_pct"] = ((df["old_price_kzt"] - df["price_kzt"]) * 100.0
                          / df["old_price_kzt"]).round(1).astype(float)
    df["price_per_unit_kzt"] = (df["price_kzt"] / df["pack_size"]).round(1).astype(float)

    
    for col in ["product_id", "price_kzt", "old_price_kzt", "category_count"]:
        df[col] = df[col].astype("int64")
    for col in ["category_slug", "dosage_form"]:
        df[col] = df[col].astype("category")
    df = df[COLUMNS].sort_values("product_id").reset_index(drop=True)

    
    try:
        df = SCHEMA.validate(df, lazy=True)
    except pa.errors.SchemaErrors as exc:
        exc.failure_cases.to_csv(config.DATA_DIR / "validation_errors.csv", index=False)
        log.error("Validation failed, %d problems:\n%s", len(exc.failure_cases), exc.failure_cases.head(20))
        raise
    log.info("Pandera validation passed: %d rules checked on %d rows",
             len(SCHEMA.columns) + len(SCHEMA.checks), len(df))
    if len(df) < config.MIN_CLEAN_RECORDS:
        raise ValueError(f"Only {len(df)} clean records, need at least {config.MIN_CLEAN_RECORDS}")

    df.to_csv(out_csv, index=False, encoding="utf-8")
    stats.update(clean_records=len(df), clean_csv=str(out_csv))
    log.info("Cleaning finished: %d -> %d rows, saved to %s",
             stats["raw_records"], len(df), out_csv)
    return stats


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    print(clean())
