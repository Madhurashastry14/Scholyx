"""Public scholarship pages for limited, local academic inspection."""
import json
import re
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from scraping.services.fetcher import Fetcher, StopSource
from scraping.services.normalizer import clean, money

ORIGIN = "https://www.buddy4study.com"
LISTING = ORIGIN + "/scholarships"
CARD = '[class*="Listing_categoriesCard"] a[href*="/scholarship/"]'
NEXT = '.rc-pagination-next[aria-disabled="false"] button[aria-label="next page"]'


def detail_url(url):
    if not re.fullmatch(re.escape(ORIGIN) + r"/scholarship/[a-zA-Z0-9_-]+/?", url):
        raise StopSource("Expected a Buddy4Study HTTPS scholarship detail URL")
    return url.rstrip("/")


def parse_listing(html):
    soup = BeautifulSoup(html, "lxml")
    links = {}
    for anchor in soup.select(CARD):
        try:
            url = urljoin(LISTING, anchor["href"]).split("#")[0].split("?")[0]
            links[detail_url(url)] = None
        except (StopSource, ValueError):
            continue
    return list(links), bool(soup.select_one(NEXT))


def rendered_pages(fetcher, limit):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(user_agent=fetcher.agent, service_workers="block")
        denied = []

        def restrict(route):
            request = route.request
            url = request.url
            if request.resource_type == "document" and url != LISTING:
                return route.abort()
            if urlsplit(url).netloc == urlsplit(ORIGIN).netloc and not fetcher.allowed(url):
                return route.abort()
            if request.resource_type in ("media", "image", "font"):
                return route.abort()
            route.continue_()

        def observe(response):
            if response.status in (401, 403, 429, 451) and response.request.resource_type in (
                "document", "xhr", "fetch"
            ) and (urlsplit(response.url).hostname or "").endswith(".buddy4study.com"):
                denied.append(response.status)

        page.route("**/*", restrict)
        page.on("response", observe)
        fetcher.wait()
        response = page.goto(LISTING, wait_until="domcontentloaded", timeout=30000)
        if not response or response.status != 200:
            raise StopSource("Cannot open the public listing")
        found = {}
        for _ in range(limit):
            page.locator(CARD).first.wait_for(state="attached", timeout=20000)
            links, more = parse_listing(page.content())
            if denied:
                raise StopSource(f"Listing access suspended (HTTP {denied[0]})")
            before = len(found)
            found.update(dict.fromkeys(links))
            if before == len(found):
                raise StopSource("Listing did not advance or contains no supported links")
            if len(found) >= limit or not more:
                break
            fetcher.wait()
            first = page.locator(CARD).first.get_attribute("href")
            page.locator(NEXT).click(timeout=8000)
            page.wait_for_function(
                "([selector, old]) => {const a = document.querySelector(selector); "
                "return a && a.getAttribute('href') !== old;}",
                arg=[CARD, first], timeout=20000,
            )
        browser.close()
        return list(found)[:limit]


def text(node):
    return clean(node.get_text(" ", strip=True)) if node else ""


def criteria(section):
    if not section:
        return {}
    result = {"eligibility_text": text(section)}
    rules = {
        "minimum_age": r"(?:be )?at least (\d{1,2}) years (?:old|of age)(?: at the time of application)?",
        "maximum_age": r"(?:be )?at most (\d{1,2}) years (?:old|of age)",
        "minimum_percentage": r"(?:have )?(?:secured |scored )?(?:at least |a minimum of )(\d+(?:\.\d+)?)%(?: marks)?",
        "minimum_cgpa": r"(?:have )?(?:a )?minimum cgpa of (\d+(?:\.\d+)?)(?: out of 10)?",
        "maximum_family_income": r"annual family income (?:must |should )?not exceed ((?:₹|rs\.?|inr)\s*[\d,.]+(?: lakhs?| crores?)?)",
        "gender": r"(male|female) (?:students|candidates) only",
    }
    lines = [text(li).lower().rstrip(".;") for li in section.select("li")] or [text(section).lower().rstrip(".")]
    for key, pattern in rules.items():
        values = [m[1] for line in lines if (m := re.fullmatch(pattern, line))]
        if len(values) == 1:
            result[key] = values[0]
    return result


def extract(html, url):
    soup = BeautifulSoup(html, "lxml", from_encoding="utf-8" if isinstance(html, bytes) else None)
    title = text(soup.select_one("h1"))
    node = soup.select_one("script#__NEXT_DATA__")
    try:
        record = json.loads(node.string)["props"]["pageProps"]["scholarship"]["scholarship"]
    except (AttributeError, TypeError, ValueError, KeyError) as exc:
        raise StopSource("Unrecognized scholarship page or access challenge") from exc
    if not title or not isinstance(record, dict) or not record.get("id"):
        raise StopSource("Missing scholarship identity")
    raw = {"source_url": detail_url(url), "name": title, "external_id": str(record["id"])}
    providers = [clean(p["providerName"]) for p in record.get("scholarshipProviders") or []
                 if p.get("providerName")]
    if providers:
        raw["provider"] = ", ".join(dict.fromkeys(providers))
    if record.get("deadlineDate") and not record.get("infiniteDeadline"):
        raw["deadline"] = record["deadlineDate"]
    sections = {}
    for h in soup.select("h5, h6"):
        label = text(h.find("b") or h).lower()
        if label == "eligibility" and h.name == "h5" and "closed" in text(h).lower():
            raw["status"] = "closed"
        if h.name == "h5" or label == "award":
            sections[label] = h.find_next_sibling()
    raw.update(criteria(sections.get("eligibility")))
    award = text(sections.get("award"))
    if award:
        raw["benefits"] = award
        if re.match(r"^(₹|rs\.?|inr)", award, re.I):
            try:
                raw["amount"] = money(award)
            except ValueError:
                pass
    docs = sections.get("documents")
    if docs:
        items = [text(li) for li in docs.select("li")]
        raw["required_documents"] = list(dict.fromkeys(items)) or [text(docs)]
    for anchor in soup.select("a[href]"):
        label = text(anchor).lower()
        if label in ("apply online link", "official website"):
            key = "application_url" if label == "apply online link" else "official_website"
            raw[key] = urljoin(url, anchor["href"])
    return raw


class Buddy4Study:
    def __init__(self):
        self.fetcher = Fetcher(ORIGIN)

    def discover(self, limit):
        _, html = self.fetcher.html(LISTING, validate_listing)
        links, more = parse_listing(html)
        if links and (len(links) >= limit or not more):
            return links[:limit]
        soup = BeautifulSoup(html, "lxml")
        if not soup.select_one("script#__NEXT_DATA__") or "scholarships" not in text(soup.title).lower():
            raise StopSource("Unexpected listing or access challenge")
        return rendered_pages(self.fetcher, limit)

    def fetch(self, url):
        final, html = self.fetcher.html(url, detail_url)
        return extract(html, final)


def validate_listing(url):
    if url != LISTING:
        raise StopSource("Unexpected listing redirect")
