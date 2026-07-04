import json
import re

from playwright.async_api import async_playwright

from src.config import SearchConfig
from src.models import RawListing
from src.scrapers.base import BaseScraper

# CycleTrader uses React — requires Playwright for content rendering.
# Selectors verified against cycletrader.com as of 2026-07.
# Update selectors here if the site changes structure.

SEARCH_URL = "https://www.cycletrader.com/motorcycles-for-sale/{query}/"


class CycleTraderScraper(BaseScraper):
    def __init__(self, config: SearchConfig):
        super().__init__(config)

    async def search(self) -> list[RawListing]:
        query_slug = self.config.query.replace(" ", "-").lower()
        url = SEARCH_URL.format(query=query_slug)
        listings: list[RawListing] = []

        async with async_playwright() as pw:
            browser = await pw.chromium.launch(headless=True)
            page = await browser.new_page()
            await page.goto(url, wait_until="networkidle")

            # Scroll to trigger lazy loading
            for _ in range(3):
                await page.keyboard.press("End")
                await page.wait_for_timeout(1500)

            cards = await page.query_selector_all("[data-qa='listing-card']")
            for card in cards:
                try:
                    listing = await self._parse_card(card, page)
                    if listing and self._in_range(listing):
                        listings.append(listing)
                except Exception:
                    continue

            await browser.close()

        return listings

    async def _parse_card(self, card, page) -> RawListing | None:
        title_el = await card.query_selector("[data-qa='listing-title']")
        price_el = await card.query_selector("[data-qa='listing-price']")
        link_el = await card.query_selector("a")

        if not (title_el and price_el and link_el):
            return None

        title = (await title_el.inner_text()).strip()
        price_text = (await price_el.inner_text()).strip()
        href = await link_el.get_attribute("href")

        price = self._parse_price(price_text)
        year = self._parse_year(title)

        return RawListing(
            url=f"https://www.cycletrader.com{href}" if href and href.startswith("/") else (href or ""),
            source="cycletrader",
            title=title,
            price=price,
            description="",  # populated by fetch_detail
            image_urls=[],    # populated by fetch_detail
            year=year,
            miles=None,
            location=None,
        )

    async def _fetch_detail(self, listing: RawListing, page) -> RawListing:
        await page.goto(listing.url, wait_until="networkidle")
        await self._polite_delay()

        desc_el = await page.query_selector("[data-qa='description-text']")
        description = (await desc_el.inner_text()).strip() if desc_el else ""

        images = await page.query_selector_all("img[data-qa='listing-photo']")
        image_urls = []
        for img in images:
            src = await img.get_attribute("src")
            if src:
                image_urls.append(src)

        miles_el = await page.query_selector("[data-qa='listing-miles']")
        miles_text = (await miles_el.inner_text()).strip() if miles_el else ""
        miles = self._parse_miles(miles_text)

        location_el = await page.query_selector("[data-qa='listing-location']")
        location = (await location_el.inner_text()).strip() if location_el else None

        listing.description = description
        listing.image_urls = image_urls[:15]
        listing.miles = miles
        listing.location = location
        return listing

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
    def _parse_year(title: str) -> int | None:
        m = re.search(r"\b(20\d{2})\b", title)
        return int(m.group(1)) if m else None

    @staticmethod
    def _parse_miles(text: str) -> int | None:
        digits = re.sub(r"[^\d]", "", text)
        return int(digits) if digits else None
