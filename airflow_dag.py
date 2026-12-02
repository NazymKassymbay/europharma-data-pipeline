"""
STEP 4 - AUTOMATION with Apache Airflow 3 (TaskFlow API)

DAG "europharma_pipeline":

    scrape_products -> clean_products -> load_to_sqlite -> verify_database -> build_eda_report

  * schedule "@daily"   -> runs at most once every 24 hours
  * catchup=False       -> Airflow does not try to "catch up" missed past days
  * max_active_runs=1   -> two runs never overlap (they would fight over the files)
  * retries=2 with a 5-minute delay (exponential back-off) for every task
  * every step writes INFO logs (counts of records), visible in the Airflow UI

Tasks pass only small summaries (file paths and counts) through XCom;
the data itself lives in CSV files and the SQLite database.
"""
import logging
import sys
from datetime import datetime, timedelta
from pathlib import Path

from airflow.sdk import dag, task

# The project folder (where this file lives) must be importable as "src"
PROJECT_DIR = Path(__file__).resolve().parent
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

log = logging.getLogger("europharma_dag")   # readable name in task logs

default_args = {
    "owner": "europharma-team",
    "retries": 2,                              # try each task up to 3 times in total
    "retry_delay": timedelta(minutes=5),
    "retry_exponential_backoff": True,         # 5 min, then 10 min
    "execution_timeout": timedelta(minutes=30),
}


@dag(
    dag_id="europharma_pipeline",
    description="Scrape europharma.kz -> clean -> load into SQLite (daily)",
    schedule="@daily",
    start_date=datetime(2026, 11, 25),
    catchup=False,
    max_active_runs=1,
    default_args=default_args,
    tags=["final-project", "scraping", "sqlite"],
)
def europharma_pipeline():

    @task
    def scrape_products() -> dict:
        from src.scraper import scrape          # imported inside the task: DAG file parses fast
        summary = scrape()
        log.info("SCRAPE done: %d raw records from %d categories in %ss",
                 summary["raw_records"], summary["categories_ok"], summary["seconds"])
        return summary

    @task
    def clean_products(scrape_summary: dict) -> dict:
        from src.cleaner import clean
        stats = clean(raw_csv=scrape_summary["raw_csv"])
        log.info("CLEAN done: %d raw -> %d clean (invalid removed: %d, duplicates removed: %d)",
                 stats["raw_records"], stats["clean_records"],
                 stats["invalid_removed"], stats["duplicates_removed"])
        return stats

    @task
    def load_to_sqlite(clean_stats: dict) -> dict:
        from src.loader import load
        stats = load(clean_csv=clean_stats["clean_csv"], source="airflow")
        log.info("LOAD done: %d rows upserted, %d new, %d rows now in table 'products'",
                 stats["rows_upserted"], stats["new_products"], stats["rows_in_products"])
        return stats

    @task
    def verify_database(load_stats: dict) -> dict:
        from src.loader import verify
        result = verify(load_stats["db_path"])
        log.info("VERIFY passed: %d products, %d duplicate ids, %d pipeline runs recorded",
                 result["products"], result["duplicate_ids"], result["runs"])
        return {k: v for k, v in result.items() if k != "by_category"}

    @task
    def build_eda_report(verify_result: dict) -> str:
        from src.eda import main as eda
        eda()                                 # summary tables + charts in docs/
        log.info("EDA done for %d products", verify_result["products"])
        return "docs/"

    # Dependencies: scraping -> cleaning -> loading -> verification -> EDA report
    build_eda_report(verify_database(load_to_sqlite(clean_products(scrape_products()))))


europharma_pipeline()
