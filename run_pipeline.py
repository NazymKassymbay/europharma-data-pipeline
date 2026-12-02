"""
Run the whole pipeline once WITHOUT Airflow (useful for testing and the demo):

    python run_pipeline.py              # scrape + clean + load + verify
    python run_pipeline.py --skip-scrape   # reuse data/raw_products.csv

Logs go to the console and to logs/pipeline.log.
"""
import argparse
import logging

from src import config
from src.cleaner import clean
from src.loader import load, verify
from src.scraper import scrape


def main() -> None:
    parser = argparse.ArgumentParser(description="Europharma scraping pipeline")
    parser.add_argument("--skip-scrape", action="store_true",
                        help="do not open the browser, reuse data/raw_products.csv")
    args = parser.parse_args()

    config.LOG_DIR.mkdir(exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[logging.StreamHandler(),
                  logging.FileHandler(config.LOG_DIR / "pipeline.log", encoding="utf-8")],
    )
    log = logging.getLogger("pipeline")

    if not args.skip_scrape:
        log.info("STEP 1/4 scraping: %s", scrape())
    log.info("STEP 2/4 cleaning: %s", clean())
    log.info("STEP 3/4 loading: %s", load(source="manual"))
    log.info("STEP 4/4 verify: %s", verify())


if __name__ == "__main__":
    main()
