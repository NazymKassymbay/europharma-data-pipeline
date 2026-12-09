"""
STEP 1 - SCRAPING (Extract)          Lectures 7 and 8

Collects product cards from the online pharmacy https://europharma.kz
with Playwright (Chromium), because the site is dynamic:

  * the catalog pagination works through AJAX (PJAX): clicking "Вперед"
    sends GET ...?page=2&_pjax=... and JavaScript replaces only the product
    list - the page itself is not reloaded;
  * after the page loads, JavaScript sends a POST request to /sl and then
    marks every product card with the CSS class "sl-item--loaded"
    (this class is absent in the HTML that the server sends).

A plain requests.get() would only see the first page, so we drive a browser:
Browser -> Context -> Page, wait for the elements, click "Вперед" and read
the live DOM with locators.

Responsible scraping (Lecture 7): we check robots.txt first, send a
User-Agent, wait between pages and only read public catalog pages.

Output: data/raw_products.csv (raw values - cleaning is step 2).
"""
import logging
import time
import urllib.robotparser
from datetime import datetime

import pandas as pd
from playwright.sync_api import TimeoutError as PlaywrightTimeout
from playwright.sync_api import sync_playwright

try:                       # works both as "python -m src.scraper" and from Airflow
    from src import config
except ImportError:        # pragma: no cover
    import config

log = logging.getLogger(__name__)

USER_AGENT = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")

# CSS selectors found with DevTools -> Inspect (Lecture 7)
CARD = "#catalog-list .card-product"          # repeated container = one product
SELECTORS = {
    "name":             "a.card-product__link",
    "manufacturer_raw": ".card-product__desc",
    "price_raw":        ".card-product__price_discount",
    "old_price_raw":    ".card-product__price_original",
    "discount_label":   ".product-percent",
    "promo_label":      ".eclub-label__text",
}
NEXT_BUTTON = ".pagination__item.next a.pagination__link"


def check_robots_txt(paths) -> None:
    """Lecture 7: read robots.txt and stop if a path we want is disallowed."""
    rp = urllib.robotparser.RobotFileParser(config.BASE_URL + "/robots.txt")
    rp.read()
    for path in paths:
        if not rp.can_fetch("*", config.BASE_URL + path):
            raise PermissionError(f"robots.txt disallows {path}")
    log.info("robots.txt checked: all %d catalog paths are allowed", len(paths))


def category_path(slug: str) -> str:
    return config.CATEGORY_PATHS.get(slug, f"/catalog/{slug}")


def category_url(slug: str) -> str:
    """Full URL with a stable sort order, e.g. .../catalog/analgetiki?sort=name"""
    path = category_path(slug)
    separator = "&" if "?" in path else "?"
    return f"{config.BASE_URL}{path}{separator}sort={config.CATALOG_SORT}"


def text_or_none(card, selector):
    """Lecture 7: check that the element exists before reading its text."""
    element = card.locator(selector)
    return element.first.inner_text().strip() if element.count() > 0 else None


def parse_card(card) -> dict:
    """Turn one product card (a Playwright locator) into a dictionary."""
    row = {key: text_or_none(card, sel) for key, sel in SELECTORS.items()}
    link = card.locator("a.card-product__link").first
    img = card.locator("img.card-product__img").first
    row["product_id"] = card.get_attribute("data-id")
    row["url"] = config.BASE_URL + link.get_attribute("href")
    row["image_url"] = img.get_attribute("src") if card.locator("img").count() else None
    row["is_prescription"] = 1 if card.locator(".card-product-recipe").count() > 0 else 0
    return row


def open_with_retries(page, url: str) -> None:
    """Open a URL; on failure retry with exponential back-off (2s, 4s) - Lecture 11."""
    for attempt in range(1, config.PAGE_RETRIES + 1):
        try:
            response = page.goto(url, wait_until="domcontentloaded", timeout=config.PAGE_TIMEOUT_MS)
            if response is not None and response.status != 200:
                raise RuntimeError(f"HTTP {response.status}")
            # explicit wait: product cards must appear in the DOM
            page.locator(CARD).first.wait_for(timeout=config.PAGE_TIMEOUT_MS)
            return
        except (PlaywrightTimeout, RuntimeError) as exc:
            log.warning("Attempt %d/%d failed for %s: %s", attempt, config.PAGE_RETRIES, url, exc)
            if attempt == config.PAGE_RETRIES:
                raise
            time.sleep(2 * 2 ** (attempt - 1))


def wait_for_js_cards(page) -> None:
    """Wait until JavaScript has marked the cards with the class sl-item--loaded."""
    try:
        page.locator(".card-product.sl-item--loaded").first.wait_for(state="attached", timeout=10_000)
    except PlaywrightTimeout:
        log.info("JavaScript did not mark cards as loaded on %s - continuing", page.url)


def go_to_next_page(page) -> bool:
    """Click "Вперед". Returns False when there is no next page.

    The click starts an AJAX request. We wait until the first product name
    changes - this proves JavaScript has inserted the new product list.
    """
    next_button = page.locator(NEXT_BUTTON)
    if next_button.count() == 0 or "disabled" in (next_button.get_attribute("class") or ""):
        return False
    first_name = page.locator(SELECTORS["name"]).first.inner_text()
    next_button.click()
    page.wait_for_function(
        """old => {
            const a = document.querySelector('a.card-product__link');
            return a && a.innerText.trim() !== old.trim();
        }""",
        arg=first_name,
        timeout=config.PAGE_TIMEOUT_MS,
    )
    return True


def scrape_category(page, slug: str, max_pages: int) -> list[dict]:
    """Scrape up to `max_pages` pages of one catalog category."""
    url = category_url(slug)
    log.info("Category '%s': opening %s", slug, url)
    open_with_retries(page, url)
    wait_for_js_cards(page)
    category_name = text_or_none(page, "h1") or config.CATEGORY_FALLBACK_NAMES.get(slug, slug)

    records = []
    for page_number in range(1, max_pages + 1):
        cards = page.locator(CARD)
        now = datetime.now().isoformat(timespec="seconds")
        for i in range(cards.count()):
            row = parse_card(cards.nth(i))
            row.update(category_slug=slug, category_name=category_name,
                       page_number=page_number, scraped_at=now)
            records.append(row)
        log.info("Category '%s' page %d: %d cards", slug, page_number, cards.count())

        if page_number == max_pages:
            break
        page.wait_for_timeout(config.POLITE_DELAY_MS)       # be polite to the server
        try:
            if not go_to_next_page(page):
                log.info("Category '%s': no more pages", slug)
                break
        except PlaywrightTimeout:
            log.warning("Category '%s': next page did not load, stopping category", slug)
            break
    return records


def scrape(categories=None, max_pages=None, out_csv=None) -> dict:
    """Run the scraper for all categories and save the raw CSV.

    Returns a small summary dict - Airflow passes it to the next task (XCom).
    """
    categories = categories or config.CATEGORIES
    max_pages = max_pages or config.MAX_PAGES_PER_CATEGORY
    out_csv = out_csv or config.RAW_CSV
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)

    check_robots_txt([category_path(s) for s in categories])

    records, failed = [], []
    ajax_requests = []                                   # network monitoring (Lecture 8)
    started = time.time()

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=config.HEADLESS)        # Browser
        context = browser.new_context(locale="ru-RU", user_agent=USER_AGENT,
                                      viewport={"width": 1400, "height": 900})  # Context
        page = context.new_page()                                     # Page
        # do not download images/fonts - we only need text (faster, less traffic)
        page.route("**/*.{png,jpg,jpeg,webp,svg,gif,woff,woff2}", lambda route: route.abort())
        # log AJAX requests of the site: they prove that the content is dynamic
        page.on("response", lambda r: ajax_requests.append(r.url)
                if r.request.resource_type in ("xhr", "fetch") and "europharma.kz" in r.url else None)

        for slug in categories:
            try:
                records.extend(scrape_category(page, slug, max_pages))
            except Exception as exc:          # one broken category must not stop the run
                log.error("Category '%s' failed: %s", slug, exc)
                failed.append(slug)
        context.close()
        browser.close()

    # Do not overwrite the raw file with partial data (e.g. internet went down):
    # fail the task, so Airflow retries it and the old data stays untouched.
    if not records or len(failed) > len(categories) // 2:
        raise RuntimeError(f"Too many categories failed ({len(failed)}/{len(categories)}): {failed}")

    pjax = sum("_pjax=" in u for u in ajax_requests)
    sl = sum(u.endswith("/sl") for u in ajax_requests)
    log.info("Network monitoring: %d AJAX requests (%d pagination _pjax, %d POST /sl)",
             len(ajax_requests), pjax, sl)

    df = pd.DataFrame(records)              # list of dicts -> DataFrame (Lecture 7)
    df.to_csv(out_csv, index=False, encoding="utf-8")

    summary = {
        "raw_csv": str(out_csv),
        "raw_records": len(df),
        "categories_ok": len(categories) - len(failed),
        "categories_failed": failed,
        "ajax_requests": len(ajax_requests),
        "seconds": round(time.time() - started, 1),
    }
    log.info("Scraping finished: %s", summary)
    return summary


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    print(scrape())
