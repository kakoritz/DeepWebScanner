"""
Facebook Marketplace scraper — Firefox only.

Reads cookies directly from the user's Firefox profile (no login prompt,
no new browser window). If the user isn't logged in to Facebook in Firefox,
prints a clear message and returns an empty list.

Never opens Chromium. Never opens any visible browser window.
"""

import os
import re
import shutil
import sqlite3
import tempfile
from pathlib import Path

from playwright.async_api import async_playwright

from src.config import SearchConfig
from src.models import RawListing
from src.scrapers.base import BaseScraper

# Cities within 500 miles of Asheville NC
_CITIES = [
    "asheville", "charlotte", "knoxville", "nashville",
    "atlanta", "greenville", "columbia", "richmond",
    "roanoke", "huntsville", "birmingham",
]

_SEARCH_URL = "https://www.facebook.com/marketplace/{city}/search/?query={query}&exact=false"

_FF_PROFILE_DIR = Path.home() / ".mozilla" / "firefox"


def _get_firefox_cookies() -> list[dict] | None:
    """Extract Facebook cookies from Firefox's cookies.sqlite. Returns None if not logged in."""
    profile = None
    for p in _FF_PROFILE_DIR.glob("*.default-release"):
        profile = p
        break
    if not profile:
        for p in _FF_PROFILE_DIR.glob("*.default"):
            profile = p
            break
    if not profile:
        return None

    cookies_db = profile / "cookies.sqlite"
    if not cookies_db.exists():
        return None

    # Copy while Firefox may have it open
    tmp = tempfile.mktemp(suffix=".sqlite")
    shutil.copy2(str(cookies_db), tmp)
    try:
        conn = sqlite3.connect(tmp)
        rows = conn.execute(
            "SELECT name, value, host, path, expiry, isSecure, isHttpOnly "
            "FROM moz_cookies WHERE host LIKE '%facebook.com'"
        ).fetchall()
        conn.close()
    finally:
        os.unlink(tmp)

    if not any(r[0] == "c_user" for r in rows):
        return None  # not logged in

    return [
        {
            "name": name,
            "value": value,
            "domain": host.lstrip("."),
            "path": path_,
            "expires": expiry,
            "httpOnly": bool(http_only),
            "secure": bool(secure),
            "sameSite": "None",
        }
        for name, value, host, path_, expiry, secure, http_only in rows
    ]


class FacebookScraper(BaseScraper):
    def __init__(self, config: SearchConfig):
        super().__init__(config)

    async def search(self) -> list[RawListing]:
        cookies = _get_firefox_cookies()
        if cookies is None:
            print(
                "\n⚠  Facebook Marketplace: not logged in to Facebook in Firefox.\n"
                "   Log in at facebook.com in Firefox, then re-run to include Marketplace results.\n"
            )
            return []

        print("✓ Facebook: using Firefox session")

        async with async_playwright() as pw:
            browser = await pw.firefox.launch(headless=True)
            context = await browser.new_context()
            await context.add_cookies(cookies)
            page = await context.new_page()

            listings: list[RawListing] = []
            query = self.config.query.replace(" ", "+")

            for city in _CITIES:
                url = _SEARCH_URL.format(city=city, query=query)
                try:
                    city_listings = await self._scrape_city(page, url, city.title())
                    listings.extend(city_listings)
                    await self._polite_delay()
                except Exception:
                    continue

            await browser.close()

        return listings

    async def _scrape_city(self, page, url: str, location: str) -> list[RawListing]:
        await page.goto(url, wait_until="domcontentloaded", timeout=30000)
        await page.wait_for_timeout(2000)

        for _ in range(3):
            await page.keyboard.press("End")
            await page.wait_for_timeout(1200)

        links: list[str] = await page.evaluate("""
            () => [...new Set(
                Array.from(document.querySelectorAll('a[href*="/marketplace/item/"]'))
                     .map(a => a.href)
            )]
        """)

        results = []
        for link in links[:20]:
            try:
                listing = await self._fetch_listing(page, link, location)
                if listing and self._in_range(listing):
                    results.append(listing)
                    await self._polite_delay()
            except Exception:
                continue
        return results

    async def _fetch_listing(self, page, url: str, location: str) -> RawListing | None:
        await page.goto(url, wait_until="domcontentloaded", timeout=20000)
        await page.wait_for_timeout(1200)

        title = (await page.title()).replace(" | Facebook", "").strip()

        price_el = await page.query_selector('[class*="x1gslohp"]')
        price_text = await price_el.inner_text() if price_el else ""

        desc_el = await page.query_selector('[data-testid="marketplace-pdp-description"]')
        description = (await desc_el.inner_text()).strip() if desc_el else ""

        images: list[str] = await page.evaluate("""
            () => Array.from(document.querySelectorAll('img[src*="fbcdn"]'))
                       .map(i => i.src)
                       .filter(s => s.includes('_n.jpg') || s.includes('_o.jpg'))
                       .slice(0, 15)
        """)

        loc_el = await page.query_selector('[class*="x1xmf6yo"]')
        page_location = (await loc_el.inner_text()).strip() if loc_el else location

        return RawListing(
            url=url,
            source="facebook",
            title=title,
            price=self._parse_price(price_text),
            description=description,
            image_urls=images,
            year=self._parse_year(title + " " + description),
            miles=self._parse_miles(description),
            location=page_location,
        )

    def _in_range(self, listing: RawListing) -> bool:
        if listing.price and listing.price > self.config.price_max:
            return False
        if listing.year and self.config.year_range:
            lo, hi = self.config.year_range
            if not (lo <= listing.year <= hi):
                return False
        return True

    @staticmethod
    def _parse_price(text: str) -> int:
        digits = re.sub(r"[^\d]", "", text)
        return int(digits) if digits else 0

    @staticmethod
    def _parse_year(text: str) -> int | None:
        m = re.search(r"\b(20\d{2})\b", text)
        return int(m.group(1)) if m else None

    @staticmethod
    def _parse_miles(text: str) -> int | None:
        m = re.search(r"([\d,]+)\s*(?:miles?|mi\b)", text, re.IGNORECASE)
        return int(m.group(1).replace(",", "")) if m else None
