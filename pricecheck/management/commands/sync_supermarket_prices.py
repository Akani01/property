import hashlib
import json
import logging
import re
import time
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import urljoin, urlparse, urldefrag

from bs4 import BeautifulSoup
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout

from pricecheck.models import ExternalRetailerPrice

logger = logging.getLogger(__name__)

SHOPRITE_HOME = "https://www.shoprite.co.za/"
SPAR_SPECIALS = "https://www.spar.co.za/national-specials"
SPAR_REGION_PREFIX = "https://www.spar.co.za/regional-specials/"
WOOLWORTHS_FOOD_HOME = "https://www.woolworths.co.za/browse/food"
CHECKERS_HOME = "https://www.checkers.co.za/"
PNP_HOME = "https://www.pnp.co.za/"
PUBLIC_CATALOGUE_SITES = {
    "woolworths": {"home": WOOLWORTHS_FOOD_HOME, "patterns": (r"/cat/food/", r"/browse/food")},
    "checkers": {"home": CHECKERS_HOME, "patterns": (r"/c/", r"/category/", r"/department/", r"/groceries/", r"/food/", r"/browse/", r"/shop/", r"/catalog/")},
    "pnp": {"home": PNP_HOME, "patterns": (r"/c/", r"/category/", r"/department/")},
}
SHOPRITE_SITEMAP = "https://www.shoprite.co.za/sitemap.xml"
SHOPRITE_CATEGORY_SITEMAP = "https://www.shoprite.co.za/api/sitemaps/display-category-sitemap_shoprite.xml"
MAX_PRICE = Decimal("99999999.99")


def normalize_title(value):
    value = re.sub(r"[^a-z0-9\s]", " ", str(value or "").lower())
    return re.sub(r"\s+", " ", value).strip()


def parse_decimal(value):
    """Parse a price like R1,299.99, R1 299,99 or 1299.99."""
    if value is None:
        return None

    text = re.sub(r"[^0-9,.]", "", str(value)).strip()
    if not text:
        return None

    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        left, right = text.rsplit(",", 1)
        text = left.replace(",", "") + ("." + right if len(right) in (1, 2) else right)
    elif "." in text:
        left, right = text.rsplit(".", 1)
        if len(right) == 3:
            text = left + right

    try:
        result = Decimal(text)
        if result.is_finite() and Decimal("0") < result <= MAX_PRICE:
            return result.quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        pass
    return None


def find_prices(text):
    """Return explicit rand prices. The order is the order shown on the page."""
    if not text:
        return []

    # Require the currency marker so pack sizes such as 2 L or 500 g
    # cannot accidentally be interpreted as a price.
    matches = re.findall(
        r"(?:\bR\s*|\bZAR\s*)(\d[\d\s,.]*\d|\d)",
        str(text),
        flags=re.IGNORECASE,
    )
    return [price for price in (parse_decimal(item) for item in matches) if price]


def parse_price_element(element):
    if not element:
        return None
    raw = (
        element.get("content")
        or element.get("data-price")
        or element.get("value")
        or element.get_text(" ", strip=True)
    )
    prices = find_prices(raw)
    if prices:
        return prices[-1]
    # Price elements sometimes contain only a bare amount, e.g. 24.99.
    return parse_decimal(raw)


def stable_sku(retailer, title, product_url, variant=""):
    identity = f"{retailer}|{product_url}|{normalize_title(title)}|{variant}"
    digest = hashlib.sha1(identity.encode("utf-8")).hexdigest()[:24]
    return f"{retailer}-{digest}"[:128]


def get_image_url(container, base_url):
    image = container.select_one("img") if container else None
    if not image:
        return ""
    raw = (
        image.get("data-src")
        or image.get("data-lazy-src")
        or image.get("data-original")
        or image.get("src")
        or image.get("content")
        or ""
    )
    if not raw or raw.startswith("data:"):
        return ""
    return urljoin(base_url, raw)


def jsonld_products(soup, base_url):
    """Extract Product + Offer data when pages publish schema.org JSON-LD."""
    products = []

    def walk(node):
        if isinstance(node, list):
            for child in node:
                walk(child)
            return
        if not isinstance(node, dict):
            return

        raw_type = node.get("@type", [])
        types = raw_type if isinstance(raw_type, list) else [raw_type]
        is_product = any(str(item).lower().split("/")[-1] == "product" for item in types)

        if is_product:
            title = node.get("name") or node.get("headline")
            offer_data = node.get("offers") or {}
            if isinstance(offer_data, list):
                offer_data = offer_data[0] if offer_data else {}
            if not isinstance(offer_data, dict):
                offer_data = {}

            price_spec = offer_data.get("priceSpecification") or {}
            if isinstance(price_spec, list):
                price_spec = price_spec[0] if price_spec else {}
            if not isinstance(price_spec, dict):
                price_spec = {}

            raw_price = (
                offer_data.get("price")
                or offer_data.get("lowPrice")
                or price_spec.get("price")
            )
            price = parse_decimal(raw_price)
            availability = str(offer_data.get("availability", "")).lower()
            in_stock = not any(word in availability for word in ("outofstock", "soldout", "discontinued"))

            product_url = node.get("url") or offer_data.get("url") or base_url
            image = node.get("image") or ""
            if isinstance(image, list):
                image = image[0] if image else ""
            if isinstance(image, dict):
                image = image.get("url", "")

            if title and price:
                products.append({
                    "title": str(title).strip(),
                    "price": price,
                    "promo_price": None,
                    "url": urljoin(base_url, str(product_url)),
                    "image": urljoin(base_url, str(image)) if image else "",
                    "in_stock": in_stock,
                })

        for child in node.values():
            if isinstance(child, (dict, list)):
                walk(child)

    for script in soup.select('script[type="application/ld+json"]'):
        raw = script.string or script.get_text()
        if not raw:
            continue
        try:
            walk(json.loads(raw))
        except (json.JSONDecodeError, TypeError):
            continue

    return products


def product_link_items(soup, page_url, retailer):
    """Extract Shoprite product links and inspect nearby card markup for a price."""
    results = []
    seen = set()
    links = [
        link for link in soup.select("a[href]")
        if re.search(r"/(?:product|p)/", link.get("href", ""), flags=re.IGNORECASE)
    ]

    for link in links:
        href = link.get("href", "").strip()
        if not href:
            continue

        product_url = urljoin(page_url, href)
        title = (
            link.get("title")
            or link.get("aria-label")
            or link.get_text(" ", strip=True)
        ).strip()
        container = link
        best_text = link.get_text(" ", strip=True)
        best_prices = find_prices(best_text)

        # Product links are usually nested inside a card. Inspect nearby
        # ancestors until one contains a Rand price and a meaningful title.
        for _ in range(5):
            if container.parent is None:
                break
            container = container.parent
            container_text = re.sub(r"\s+", " ", container.get_text(" ", strip=True))
            container_prices = find_prices(container_text)
            if container_prices:
                best_text = container_text
                best_prices = container_prices
                break

        if not title:
            image = link.select_one("img[alt]")
            title = image.get("alt", "").strip() if image else ""
        if not title:
            title_node = container.select_one(
                "[itemprop='name'], [class*='product-name'], [class*='product-title'], h2, h3, h4"
            )
            title = title_node.get_text(" ", strip=True) if title_node else ""

        title = re.sub(r"\s+", " ", title).strip()
        if not title or len(title) < 2:
            continue

        price = best_prices[-1] if best_prices else None
        if not price:
            price_node = container.select_one(
                "[itemprop='price'], [data-price], [class*='price']"
            )
            price = parse_price_element(price_node)
        if not price:
            continue

        # If a card visibly contains an old and a lower current price,
        # represent the lower amount as the promotion.
        normal_price = price
        promo_price = None
        if len(best_prices) >= 2 and best_prices[-2] > best_prices[-1]:
            normal_price = best_prices[-2]
            promo_price = best_prices[-1]

        identity = (normalize_title(title), product_url)
        if identity in seen:
            continue
        seen.add(identity)

        results.append({
            "title": title[:255],
            "price": normal_price,
            "promo_price": promo_price,
            "url": product_url,
            "image": get_image_url(container, page_url),
            "in_stock": True,
            "sku": stable_sku(retailer, title, product_url),
        })

    return results


def generic_card_items(soup, page_url, retailer):
    """Fallback extraction for retailer cards whose CSS classes vary."""
    selectors = [
        "[data-product-code]", "[data-product-id]", "[data-sku]",
        "[data-testid*='product']", "[itemtype*='Product']",
        "[class*='product-card']", "[class*='productCard']",
        "[class*='ProductCard']", "[class*='product-item']",
        "[class*='product-tile']", "[class*='ProductTile']",
    ]
    cards = []
    seen_ids = set()
    for selector in selectors:
        for card in soup.select(selector):
            if id(card) not in seen_ids:
                seen_ids.add(id(card))
                cards.append(card)

    results = []
    for card in cards:
        title_node = card.select_one(
            "[itemprop='name'], [class*='product-name'], [class*='productName'], "
            "[class*='product-title'], [class*='productTitle'], h2, h3, h4"
        )
        title = ""
        if title_node:
            title = title_node.get("content") or title_node.get_text(" ", strip=True)
        if not title:
            title = card.get("data-product-name") or card.get("aria-label") or ""
        if not title:
            link = card.select_one("a[href]")
            title = (link.get("title") or link.get_text(" ", strip=True)) if link else ""
        title = re.sub(r"\s+", " ", title).strip()
        if not title or len(title) < 2:
            continue

        price_node = card.select_one(
            "[itemprop='price'], [data-price], [class*='special-price'], "
            "[class*='current-price'], [class*='sale-price'], [class*='product-price'], [class*='price']"
        )
        price_text = ""
        if price_node:
            price_text = (
                price_node.get("content")
                or price_node.get("data-price")
                or price_node.get_text(" ", strip=True)
            )
        prices = find_prices(price_text) or find_prices(card.get_text(" ", strip=True))
        price = prices[-1] if prices else parse_price_element(price_node)
        if not price:
            continue

        normal_price = price
        promo_price = None
        if len(prices) >= 2 and prices[-2] > prices[-1]:
            normal_price, promo_price = prices[-2], prices[-1]

        link = card.select_one("a[href*='/product/'], a[href*='/p/'], a[href]")
        product_url = urljoin(page_url, link.get("href")) if link and link.get("href") else page_url
        sku = (
            card.get("data-product-code")
            or card.get("data-product-id")
            or card.get("data-sku")
            or stable_sku(retailer, title, product_url)
        )

        results.append({
            "title": title[:255],
            "price": normal_price,
            "promo_price": promo_price,
            "url": product_url,
            "image": get_image_url(card, page_url),
            "in_stock": True,
            "sku": str(sku)[:128],
        })

    return results


def extract_shoprite_products(soup, page_url):
    products = jsonld_products(soup, page_url)
    products.extend(product_link_items(soup, page_url, "shoprite"))
    products.extend(generic_card_items(soup, page_url, "shoprite"))

    unique = {}
    for item in products:
        title = item.get("title", "").strip()
        price = item.get("price")
        if not title or not price:
            continue
        key = (normalize_title(title), str(price), str(item.get("promo_price")))
        if key not in unique:
            unique[key] = item
    return list(unique.values())



def extract_catalogue_products(soup, page_url, retailer):
    """Extract priced product cards and product links from a public retailer listing page."""
    products = []
    products.extend(jsonld_products(soup, page_url))
    products.extend(product_link_items(soup, page_url, retailer))
    products.extend(generic_card_items(soup, page_url, retailer))

    unique = {}
    for item in products:
        title = re.sub(r"\s+", " ", str(item.get("title") or "")).strip()
        price = item.get("price")
        if not title or not price:
            continue
        if not isinstance(price, Decimal):
            price = parse_decimal(price)
        if price is None:
            continue
        item["title"] = title[:255]
        item["price"] = price
        item["sku"] = str(item.get("sku") or stable_sku(retailer, title, item.get("url") or page_url))[:128]
        key = (normalize_title(title), str(price), str(item.get("promo_price")))
        unique.setdefault(key, item)
    return list(unique.values())

def clean_spar_special_title(text):
    """Remove the saving and final price while retaining product/offer detail."""
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    text = re.sub(r"(?i)^save\s+R\s*[\d\s,.]+\s*", "", text)
    text = re.sub(r"(?i)^special\s*:?\s*", "", text)

    # The SPAR special page sometimes joins the product and multi-buy line.
    # Preserve the condition in the title so the displayed price is not misleading.
    multi_buy = re.search(
        r"(?i)(buy\s+(?:any\s+)?\d+.*?\bfor\s+R\s*[\d\s,.]+)$",
        text,
    )
    if multi_buy:
        condition = multi_buy.group(1).strip()
        product = text[:multi_buy.start()].strip(" -|,;")
        title = f"{product} ({condition})" if product else condition
    else:
        title = re.sub(r"(?i)\s+R\s*[\d][\d\s,.]*$", "", text).strip()

    return title.strip(" -|,;")


def extract_spar_specials(soup, page_url):
    """Extract products advertised on SPAR's public national/regional specials pages."""
    results = []
    seen = set()

    # Product cards first, if the page exposes structured card markup.
    for item in jsonld_products(soup, page_url) + generic_card_items(soup, page_url, "spar"):
        key = (normalize_title(item["title"]), str(item["price"]))
        if key not in seen:
            seen.add(key)
            results.append(item)

    # The public SPAR specials page also renders offer copy as linked text.
    for link in soup.select("a[href]"):
        text = re.sub(r"\s+", " ", link.get_text(" ", strip=True)).strip()
        prices = find_prices(text)
        if not prices or len(text) < 8:
            continue
        if any(word in text.lower() for word in (
            "customer care", "contact us", "download app", "view all", "find a store"
        )):
            continue

        title = clean_spar_special_title(text)
        if len(title) < 3:
            continue

        price = prices[-1]
        key = (normalize_title(title), str(price))
        if key in seen:
            continue
        seen.add(key)

        href = link.get("href", "")
        product_url = urljoin(page_url, href) if href and not href.startswith(("#", "javascript:")) else page_url
        results.append({
            "title": title[:255],
            "price": price,
            "promo_price": None,
            "url": product_url,
            "image": get_image_url(link, page_url),
            "in_stock": True,
            "sku": stable_sku("spar", title, product_url, str(price)),
        })

    return results


class Command(BaseCommand):
    help = "Discover public product listings from Shoprite, SPAR, Woolworths, Checkers and Pick n Pay."

    def add_arguments(self, parser):
        parser.add_argument(
            "--retailers", nargs="+", default=["shoprite", "spar", "woolworths", "checkers", "pnp"],
            help="Retailers to sync: shoprite spar woolworths checkers pnp.",
        )
        parser.add_argument(
            "--headed", action="store_true",
            help="Show the Chromium browser while scraping.",
        )
        parser.add_argument(
            "--debug-dir", default="scrape_debug",
            help="Folder for saved HTML/screenshots when extraction returns no products.",
        )
        parser.add_argument(
            "--max-categories", type=int, default=35,
            help="Maximum department/category pages to visit per catalogue retailer.",
        )
        parser.add_argument(
            "--max-products", type=int, default=1500,
            help="Maximum unique products to save per retailer per run.",
        )
        # Keep compatibility with your old command line. These values are
        # intentionally ignored: catalogue discovery no longer searches keywords.
        parser.add_argument(
            "--queries", nargs="+", default=None,
            help="Deprecated; accepted for compatibility but ignored. The scraper discovers current listings.",
        )

    def handle(self, *args, **options):
        retailers = [item.lower() for item in options["retailers"]]
        supported = {"shoprite", "spar", "woolworths", "checkers", "pnp"}
        invalid = sorted(set(retailers) - supported)
        if invalid:
            raise CommandError(f"Unsupported retailer(s): {', '.join(invalid)}")

        if options.get("queries"):
            self.stdout.write(self.style.WARNING(
                "--queries is deprecated and ignored. The scraper discovers current listings."
            ))

        self.debug_dir = Path(options["debug_dir"])
        self.debug_dir.mkdir(parents=True, exist_ok=True)

        # IMPORTANT: collect scraped data while Playwright is running, but do not
        # touch Django's synchronous ORM until after sync_playwright has exited.
        # The Playwright sync API runs an asyncio loop internally; Django blocks
        # ORM calls made while that loop is active (SynchronousOnlyOperation).
        collected = {}

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(
                headless=not options["headed"],
                args=["--no-sandbox", "--disable-dev-shm-usage"],
            )
            try:
                context = browser.new_context(
                    user_agent=(
                        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) "
                        "Chrome/131.0.0.0 Safari/537.36"
                    ),
                    locale="en-ZA",
                    timezone_id="Africa/Johannesburg",
                    viewport={"width": 1366, "height": 900},
                )
                page = context.new_page()
                page.set_default_timeout(12000)

                if "shoprite" in retailers:
                    collected["shoprite"] = self.sync_shoprite_catalogue(
                        page,
                        max_categories=max(1, options["max_categories"]),
                        max_products=max(1, options["max_products"]),
                    )

                if "spar" in retailers:
                    collected["spar"] = self.sync_spar_public_specials(page)

                for retailer in ("woolworths", "checkers", "pnp"):
                    if retailer in retailers:
                        collected[retailer] = self.sync_public_catalogue(
                            page,
                            retailer=retailer,
                            max_categories=max(1, options["max_categories"]),
                            max_products=max(1, options["max_products"]),
                        )

                context.close()
            finally:
                browser.close()

        # Django database writes happen only after Playwright's internal event
        # loop has shut down.
        total_saved = 0
        for retailer, items in collected.items():
            saved = self.save_items(retailer, items)
            total_saved += saved
            self.stdout.write(self.style.SUCCESS(
                f"[{retailer.upper()}] Scraped {len(items)} items; saved/updated {saved}."
            ))

        self.stdout.write(self.style.SUCCESS(
            f"Supermarket catalogue discovery finished. Total saved/updated: {total_saved}."
        ))

    def goto(self, page, url, timeout=45000):
        """Navigate without waiting for a potentially-never-ending full page load."""
        response = None
        try:
            # 'commit' returns as soon as the response is committed. Waiting for
            # domcontentloaded separately avoids leaving a timed-out navigation
            # running in the background and interrupting the next page.goto().
            response = page.goto(url, wait_until="commit", timeout=timeout)
        except PlaywrightTimeout:
            self.stdout.write(self.style.WARNING(
                f"Navigation did not commit before timeout; inspecting current page: {url}"
            ))
        except Exception as exc:
            self.stdout.write(self.style.WARNING(f"Navigation failed for {url}: {exc}"))
            return response

        try:
            page.wait_for_load_state("domcontentloaded", timeout=15000)
        except PlaywrightTimeout:
            self.stdout.write(self.style.WARNING(
                f"DOM did not finish loading in time; inspecting available content: {url}"
            ))
        try:
            page.wait_for_timeout(900)
        except Exception:
            pass
        return response

    def fetch_sitemap_text(self, page, sitemap_url):
        """Fetch XML through Playwright's request client, not page.goto()."""
        try:
            response = page.request.get(sitemap_url, timeout=60000)
            if not response.ok:
                self.stdout.write(self.style.WARNING(
                    f"[Catalogue] Sitemap HTTP {response.status}: {sitemap_url}"
                ))
                return None
            return response.text()
        except Exception as exc:
            logger.warning("Could not fetch sitemap %s: %s", sitemap_url, exc)
            self.stdout.write(self.style.WARNING(
                f"[Catalogue] Could not fetch sitemap {sitemap_url}: {exc}"
            ))
            return None

    def save_debug(self, page, label, response=None):
        slug = re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_") or "page"
        try:
            html = page.content()
        except Exception:
            html = ""
        try:
            body = page.locator("body").inner_text(timeout=4000)
        except Exception:
            body = ""
        html_path = self.debug_dir / f"{slug}.html"
        html_path.write_text(html, encoding="utf-8")
        shot_path = self.debug_dir / f"{slug}.png"
        try:
            page.screenshot(path=str(shot_path), full_page=True)
        except Exception:
            shot_path = None

        self.stdout.write(self.style.WARNING(f"No products extracted from {label}"))
        self.stdout.write(f"HTTP status: {response.status if response else 'unknown'}")
        self.stdout.write(f"Page title: {page.title()}")
        self.stdout.write(f"Final URL: {page.url}")
        self.stdout.write(f"HTML size: {len(html)} characters")
        self.stdout.write(f"Page text: {body[:1000]}")
        self.stdout.write(f"HTML: {html_path.resolve()}")
        if shot_path:
            self.stdout.write(f"Screenshot: {shot_path.resolve()}")

    def save_items(self, retailer, items):
        saved = 0
        for item in items:
            title = re.sub(r"\s+", " ", str(item.get("title") or "")).strip()[:255]
            price = item.get("price")
            url = str(item.get("url") or "").strip()
            if not title or not url or not price:
                continue
            if not isinstance(price, Decimal):
                price = parse_decimal(price)
            if price is None or price <= 0:
                continue

            promo = item.get("promo_price")
            if promo is not None and not isinstance(promo, Decimal):
                promo = parse_decimal(promo)
            if promo is not None and not (Decimal("0") < promo < price):
                promo = None

            sku = str(item.get("sku") or stable_sku(retailer, title, url))[:128]
            ExternalRetailerPrice.objects.update_or_create(
                retailer=retailer,
                external_sku=sku,
                defaults={
                    "title": title,
                    "normalized_key": normalize_title(title)[:255],
                    "price": price,
                    "promo_price": promo,
                    "product_url": url[:500],
                    "image_url": str(item.get("image") or "")[:500],
                    # This means visible in the retailer's current catalogue/page,
                    # not a guarantee of stock at every physical branch.
                    "in_stock": bool(item.get("in_stock", True)),
                    "last_synced": timezone.now(),
                },
            )
            saved += 1
        return saved

    def discover_shoprite_categories(self, page):
        """Find department URLs without navigating the browser through huge product sitemaps."""
        urls = []
        response = self.goto(page, SHOPRITE_HOME)
        if response and response.status >= 400:
            self.save_debug(page, "shoprite_home", response)
            return [], response

        soup = BeautifulSoup(page.content(), "lxml")
        for link in soup.select("a[href]"):
            href = link.get("href", "").strip()
            if "/department/" not in href:
                continue
            absolute = urldefrag(urljoin(SHOPRITE_HOME, href))[0]
            parsed = urlparse(absolute)
            if parsed.netloc.endswith("shoprite.co.za") and absolute not in urls:
                urls.append(absolute)

        # Some Shoprite pages do not include the department navigation in the
        # initial HTML. Read the known category sitemap directly using an HTTP
        # request instead of page.goto(). Product sitemaps can be very large and
        # previously caused Playwright navigation-interrupted errors.
        sitemap_candidates = [SHOPRITE_CATEGORY_SITEMAP]
        root_xml = self.fetch_sitemap_text(page, SHOPRITE_SITEMAP)
        if root_xml:
            root_soup = BeautifulSoup(root_xml, "xml")
            for loc in root_soup.find_all("loc"):
                location = (loc.get_text(strip=True) or "").strip()
                if not location:
                    continue
                host = urlparse(location).netloc.lower()
                path = urlparse(location).path.lower()
                if not host.endswith("shoprite.co.za"):
                    continue
                # Ignore product-sitemap shards: they contain individual
                # product URLs and can be enormous. We only need category URLs.
                if "category-sitemap" in path or "display-category-sitemap" in path:
                    sitemap_candidates.insert(0, location)

        seen_sitemaps = set()
        for sitemap_url in sitemap_candidates:
            if sitemap_url in seen_sitemaps:
                continue
            seen_sitemaps.add(sitemap_url)
            xml_text = self.fetch_sitemap_text(page, sitemap_url)
            if not xml_text:
                continue

            xml_soup = BeautifulSoup(xml_text, "xml")
            for loc in xml_soup.find_all("loc"):
                location = (loc.get_text(strip=True) or "").strip()
                if not location:
                    continue
                parsed = urlparse(location)
                if not parsed.netloc.lower().endswith("shoprite.co.za"):
                    continue
                if "/department/" in parsed.path.lower():
                    absolute = urldefrag(location)[0]
                    if absolute not in urls:
                        urls.append(absolute)

        cleaned = []
        for url in urls:
            url = url.split("?", 1)[0].rstrip("/")
            if url not in cleaned:
                cleaned.append(url)

        return cleaned, response

    def sync_shoprite_catalogue(self, page, max_categories=35, max_products=1500):
        self.stdout.write(self.style.HTTP_INFO("\n[Shoprite] Discovering current departments and category pages..."))
        category_urls, home_response = self.discover_shoprite_categories(page)
        if not category_urls:
            self.stdout.write(self.style.ERROR(
                "[Shoprite] Could not discover department links from the homepage or sitemap. "
                "No keyword-search URL will be used because it was returning 404."
            ))
            return []

        category_urls = category_urls[:max_categories]
        self.stdout.write(f"[Shoprite] Discovered {len(category_urls)} category pages; visiting up to {max_categories}.")

        all_items = {}
        for index, category_url in enumerate(category_urls, start=1):
            try:
                response = self.goto(page, category_url)
                if response and response.status >= 400:
                    self.stdout.write(self.style.WARNING(
                        f"[Shoprite] Skipping category ({response.status}): {category_url}"
                    ))
                    continue

                soup = BeautifulSoup(page.content(), "lxml")
                items = extract_shoprite_products(soup, page.url)
                added = 0
                for item in items:
                    key = (normalize_title(item["title"]), str(item["price"]), str(item.get("promo_price")))
                    if key not in all_items:
                        all_items[key] = item
                        added += 1
                self.stdout.write(
                    f"[Shoprite] Category {index}/{len(category_urls)}: "
                    f"{added} new products ({len(all_items)} unique found)"
                )

                if len(all_items) >= max_products:
                    break
                time.sleep(0.7)

            except Exception as exc:
                logger.exception("Shoprite category failed: %s", category_url)
                self.stdout.write(self.style.ERROR(f"[Shoprite] Category failed: {exc}"))

        discovered = list(all_items.values())[:max_products]
        if not discovered:
            self.save_debug(page, "shoprite_categories_no_products", home_response)
            self.stdout.write(self.style.WARNING(
                "[Shoprite] Category pages were found, but no priced product cards could be parsed. "
                "Check scrape_debug/shoprite_categories_no_products.html."
            ))
            return []

        self.stdout.write(self.style.SUCCESS(
            f"[Shoprite] Discovered {len(discovered)} priced catalogue products; preparing database sync."
        ))
        return discovered

    def discover_spar_region_urls(self, soup):
        regions = []
        for link in soup.select("a[href]"):
            href = link.get("href", "").strip()
            if "/regional-specials/" not in href:
                continue
            url = urldefrag(urljoin(SPAR_SPECIALS, href))[0]
            if url.startswith(SPAR_REGION_PREFIX) and url not in regions:
                regions.append(url)
        return regions

    def sync_spar_public_specials(self, page):
        self.stdout.write(self.style.HTTP_INFO("\n[SPAR] Discovering current national and regional public specials..."))
        response = self.goto(page, SPAR_SPECIALS)
        if response and response.status >= 400:
            self.save_debug(page, "spar_national_specials", response)
            self.stdout.write(self.style.ERROR(f"[SPAR] National specials page returned HTTP {response.status}."))
            return []

        soup = BeautifulSoup(page.content(), "lxml")
        region_urls = self.discover_spar_region_urls(soup)
        pages = [(SPAR_SPECIALS, soup)]

        # Region pages contain local leaflets/special information. Limit the
        # crawl to the unique regions linked by SPAR itself.
        for region_url in region_urls[:8]:
            try:
                region_response = self.goto(page, region_url)
                if region_response and region_response.status >= 400:
                    self.stdout.write(self.style.WARNING(
                        f"[SPAR] Skipping regional page ({region_response.status}): {region_url}"
                    ))
                    continue
                pages.append((page.url, BeautifulSoup(page.content(), "lxml")))
                time.sleep(0.5)
            except Exception as exc:
                logger.exception("SPAR regional page failed: %s", region_url)
                self.stdout.write(self.style.WARNING(f"[SPAR] Region page failed: {exc}"))

        all_items = {}
        for page_url, page_soup in pages:
            for item in extract_spar_specials(page_soup, page_url):
                key = (normalize_title(item["title"]), str(item["price"]))
                all_items[key] = item

        items = list(all_items.values())
        if not items:
            self.save_debug(page, "spar_specials_no_products", response)
            self.stdout.write(self.style.WARNING(
                "[SPAR] No priced specials were extracted. Check scrape_debug/spar_specials_no_products.html."
            ))
            return []

        self.stdout.write(self.style.SUCCESS(
            f"[SPAR] Found {len(items)} current public national/regional special listings; preparing database sync."
        ))
        self.stdout.write(self.style.WARNING(
            "[SPAR] These are public specials, not a complete SPAR2U store catalogue or guaranteed branch stock."
        ))
        return items

    def discover_public_catalogue_pages(self, page, retailer):
        """Discover public category/listing URLs from a retailer's own pages and sitemap.

        This deliberately uses pages linked by the retailer, not private/mobile-app APIs.
        Prices may still depend on a delivery address or selected store.
        """
        config = PUBLIC_CATALOGUE_SITES[retailer]
        home_url = config["home"]
        patterns = [re.compile(pattern, re.IGNORECASE) for pattern in config["patterns"]]
        urls = [home_url]
        response = self.goto(page, home_url)
        if response and response.status >= 400:
            self.stdout.write(self.style.WARNING(
                f"[{retailer.upper()}] Home/listing page returned HTTP {response.status}: {home_url}"
            ))
            return urls, response

        def add_category_links(soup, base_url):
            for link in soup.select("a[href]"):
                href = (link.get("href") or "").strip()
                if not href or href.startswith(("#", "javascript:", "mailto:")):
                    continue
                absolute = urldefrag(urljoin(base_url, href))[0]
                parsed = urlparse(absolute)
                host = (parsed.netloc or "").lower().removeprefix("www.")
                expected_host = urlparse(home_url).netloc.lower().removeprefix("www.")
                if host != expected_host:
                    continue
                path = parsed.path.lower()
                if any(pattern.search(path) for pattern in patterns):
                    # A category/listing path should not be an individual product page.
                    if re.search(r"/(?:product|p)/", path, re.IGNORECASE):
                        continue
                    absolute = absolute.rstrip("/")
                    if absolute not in urls:
                        urls.append(absolute)

        try:
            home_soup = BeautifulSoup(page.content(), "lxml")
            add_category_links(home_soup, page.url or home_url)
        except Exception as exc:
            self.stdout.write(self.style.WARNING(
                f"[{retailer.upper()}] Could not read navigation links: {exc}"
            ))

        # Try conventional XML sitemap locations. Some retailers block or omit
        # these; a failure must not prevent the public homepage from being used.
        sitemap_candidates = [
            urljoin(home_url, "/sitemap.xml"),
            urljoin(home_url, "/sitemap_index.xml"),
        ]
        for sitemap_url in sitemap_candidates:
            xml_text = self.fetch_sitemap_text(page, sitemap_url)
            if not xml_text:
                continue
            try:
                xml_soup = BeautifulSoup(xml_text, "xml")
                locs = [loc.get_text(strip=True) for loc in xml_soup.find_all("loc")]
                # If this is a sitemap index, inspect a small number of child sitemaps.
                child_sitemaps = [u for u in locs if u.lower().endswith(".xml") and "sitemap" in u.lower()]
                for child_url in child_sitemaps[:5]:
                    child_text = self.fetch_sitemap_text(page, child_url)
                    if not child_text:
                        continue
                    child_soup = BeautifulSoup(child_text, "xml")
                    locs.extend(loc.get_text(strip=True) for loc in child_soup.find_all("loc"))
                for location in locs:
                    if not location:
                        continue
                    parsed = urlparse(location)
                    host = (parsed.netloc or "").lower().removeprefix("www.")
                    expected_host = urlparse(home_url).netloc.lower().removeprefix("www.")
                    path = parsed.path.lower()
                    if host != expected_host:
                        continue
                    if re.search(r"/(?:product|p)/", path, re.IGNORECASE):
                        continue
                    if any(pattern.search(path) for pattern in patterns):
                        candidate = urldefrag(location)[0].rstrip("/")
                        if candidate not in urls:
                            urls.append(candidate)
            except Exception as exc:
                logger.debug("Could not parse %s sitemap %s: %s", retailer, sitemap_url, exc)

        return urls, response

    def sync_public_catalogue(self, page, retailer, max_categories=35, max_products=1500):
        """Scrape public category/product listing pages for Woolworths, Checkers and PnP."""
        display = {"woolworths": "Woolworths", "checkers": "Checkers", "pnp": "Pick n Pay"}[retailer]
        self.stdout.write(self.style.HTTP_INFO(
            f"\n[{display}] Discovering public category and product listing pages..."
        ))
        category_urls, home_response = self.discover_public_catalogue_pages(page, retailer)
        category_urls = category_urls[:max_categories]
        self.stdout.write(
            f"[{display}] Found {len(category_urls)} public listing/category page(s); "
            f"visiting up to {max_categories}."
        )

        all_items = {}
        for index, category_url in enumerate(category_urls, start=1):
            try:
                response = self.goto(page, category_url)
                if response and response.status >= 400:
                    self.stdout.write(self.style.WARNING(
                        f"[{display}] Skipping HTTP {response.status}: {category_url}"
                    ))
                    continue

                # These stores use client-rendered catalogues. Allow the page a
                # little extra time to hydrate before reading only visible page HTML.
                try:
                    page.wait_for_timeout(1500)
                except Exception:
                    pass
                try:
                    page.wait_for_function(
                        "document.querySelectorAll('a[href*=\"/product/\"],a[href*=\"/p/\"], [itemtype*=\"Product\"], [data-product-id], [data-product-code]').length > 0",
                        timeout=5000,
                    )
                except PlaywrightTimeout:
                    pass

                soup = BeautifulSoup(page.content(), "lxml")
                items = extract_catalogue_products(soup, page.url, retailer)
                added = 0
                for item in items:
                    key = (normalize_title(item["title"]), str(item["price"]), str(item.get("promo_price")))
                    if key not in all_items:
                        all_items[key] = item
                        added += 1

                self.stdout.write(
                    f"[{display}] Page {index}/{len(category_urls)}: "
                    f"{added} new priced products ({len(all_items)} unique found)"
                )
                if len(all_items) >= max_products:
                    break
                time.sleep(0.6)

            except Exception as exc:
                logger.exception("%s catalogue page failed: %s", display, category_url)
                self.stdout.write(self.style.WARNING(
                    f"[{display}] Page failed; continuing: {exc}"
                ))

        products = list(all_items.values())[:max_products]
        if not products:
            slug = retailer + "_catalogue_no_products"
            self.save_debug(page, slug, home_response)
            self.stdout.write(self.style.WARNING(
                f"[{display}] No priced products were readable from the public pages. "
                "The retailer may require a delivery address/store selection or may have changed its page markup. "
                f"Debug HTML is in {self.debug_dir}."
            ))
            return []

        self.stdout.write(self.style.SUCCESS(
            f"[{display}] Discovered {len(products)} priced public listing(s)."
        ))
        self.stdout.write(self.style.WARNING(
            f"[{display}] Public online prices can vary by delivery area/store; "
            "these listings are not a guarantee of stock at a nearby branch."
        ))
        return products
