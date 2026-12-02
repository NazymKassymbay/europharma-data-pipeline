"""
EXPLORATORY DATA ANALYSIS of the clean data          Lectures 4 and 5

    python -m src.eda

  * GroupBy + named aggregation  -> docs/summary_by_category.csv
  * pivot_table (form x category) -> docs/pivot_form_by_category.csv
  * Matplotlib / Seaborn charts   -> docs/fig1..fig4 *.png
"""
import logging
import sqlite3

import matplotlib
matplotlib.use("Agg")                      # draw to files, no window
import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns

try:
    from src import config
except ImportError:        # pragma: no cover
    import config

log = logging.getLogger(__name__)
DOCS = config.PROJECT_DIR / "docs"


def load_products() -> pd.DataFrame:
    """Read the products together with the category names (SQL JOIN)."""
    with sqlite3.connect(config.DB_PATH) as conn:
        return pd.read_sql_query(
            """SELECT p.*, c.category_name FROM products p
               JOIN categories c ON p.category_slug = c.category_slug""", conn)


def summaries(df: pd.DataFrame) -> None:
    # Split - Apply - Combine with named aggregation
    summary = (df.groupby("category_name")
                 .agg(products=("product_id", "count"),
                      avg_price=("price_kzt", "mean"),
                      median_price=("price_kzt", "median"),
                      max_price=("price_kzt", "max"),
                      discounted=("is_discounted", "sum"),
                      prescription_share=("is_prescription", "mean"))
                 .round(1)
                 .sort_values("products", ascending=False))
    summary.to_csv(DOCS / "summary_by_category.csv")
    log.info("Summary by category:\n%s", summary)

    # pivot_table: how many products of each dosage form are in each category
    pivot = pd.pivot_table(df, index="dosage_form", columns="category_slug",
                           values="product_id", aggfunc="count", fill_value=0)
    pivot.to_csv(DOCS / "pivot_form_by_category.csv")


def charts(df: pd.DataFrame) -> None:
    sns.set_theme(style="whitegrid")

    # 1. bar chart: products per category
    fig, ax = plt.subplots(figsize=(8, 4.5))
    sns.countplot(data=df, y="category_slug", order=df["category_slug"].value_counts().index,
                  color="#2a6f97", ax=ax)
    ax.set(title="Products per category", xlabel="Products (after cleaning)", ylabel="")
    for c in ax.containers:
        ax.bar_label(c, fontsize=9)
    fig.tight_layout(); fig.savefig(DOCS / "fig1_categories.png", dpi=160); plt.close(fig)

    # 2. histogram: price distribution (top 3% cut so the plot is readable)
    fig, ax = plt.subplots(figsize=(8, 4.5))
    prices = df["price_kzt"].clip(upper=df["price_kzt"].quantile(0.97))
    sns.histplot(prices, bins=30, color="#2a6f97", ax=ax)
    ax.axvline(df["price_kzt"].median(), color="#c0392b", ls="--",
               label=f"median = {int(df['price_kzt'].median()):,} KZT".replace(",", " "))
    ax.set(title="Price distribution", xlabel="Price, KZT (top 3% clipped)", ylabel="Products")
    ax.legend(frameon=False)
    fig.tight_layout(); fig.savefig(DOCS / "fig2_prices.png", dpi=160); plt.close(fig)

    # 3. bar chart: dosage forms
    fig, ax = plt.subplots(figsize=(8, 4.5))
    sns.countplot(data=df, y="dosage_form", order=df["dosage_form"].value_counts().index,
                  color="#2a6f97", ax=ax)
    ax.set(title="Dosage form extracted from the product name", xlabel="Products", ylabel="")
    fig.tight_layout(); fig.savefig(DOCS / "fig3_forms.png", dpi=160); plt.close(fig)

    # 4. boxplot: prescription vs OTC prices (outliers are visible)
    fig, ax = plt.subplots(figsize=(8, 4.5))
    d = df.assign(type=df["is_prescription"].map({1: "prescription", 0: "OTC"}))
    sns.boxplot(data=d, x="type", y="price_kzt", hue="type", palette=["#2a6f97", "#e67e22"], ax=ax)
    ax.set(yscale="log", title="Prices: prescription vs over-the-counter", xlabel="", ylabel="Price, KZT (log scale)")
    fig.tight_layout(); fig.savefig(DOCS / "fig4_prescription_box.png", dpi=160); plt.close(fig)


def main() -> None:
    df = load_products()
    log.info("EDA on %d products", len(df))
    summaries(df)
    charts(df)
    log.info("EDA files saved to %s", DOCS)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    main()
