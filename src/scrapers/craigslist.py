import re
from html.parser import HTMLParser

import httpx

from src.config import SearchConfig
from src.models import RawListing
from src.scrapers.base import BaseScraper

# Craigslist regional multi-city search. Server-rendered, httpx is sufficient.
# Rate-limits after ~20 requests per IP without delays — _polite_delay() is mandatory.

# Cities within 500mi of Asheville NC
_CITIES = [
    "asheville", "charlotte", "raleigh", "greensboro",
    "knoxville", "nashville", "chattanooga",
    "atlanta", "greenville",
    "roanoke", "richmond",
    "columbia",
    "huntsville",
]

SEARCH_URL = "https://{city}.craigslist.org/search/mca?query={query}&min_price=1&max_price={max_price}&hasPic=1"


class CraigslistScraper(BaseScraper):
    def __init__(self, config: SearchConfig):
        super().__init__(config)

    async def search(self) -> list[RawListing]:
        listings: list[RawListing] = []
        headers = {
            "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36"
        }
        async with httpx.AsyncClient(headers=headers) as client:
            for city in _CITIES:
                url = SEARCH_URL.format(
                    city=city,
                    query=self.config.query.replace(" ", "+"),
                    max_price=self.config.price_max,
                )
                try:
                    html = await self._fetch(url, client)
                    city_listings = self._parse_search_results(html, city)
                    for listing in city_listings:
                        if self._in_range(listing):
                            listing = await self._fetch_detail(listing, client)
                            listings.append(listing)
                            await self._polite_delay()
                except Exception:
                    continue

        return listings

    def _parse_search_results(self, html: str, city: str) -> list[RawListing]:
        listings = []
        # Craigslist listing items: <li class="cl-search-result" data-pid="...">
        pattern = re.compile(
            r'<a[^>]+href="(https://[^"]+/mto/d/[^"]+)"[^>]*>\s*<span[^>]*>([^<]+)</span>.*?'
            r'<span[^>]*class="[^"]*price[^"]*"[^>]*>\s*\$?([\d,]+)',
            re.DOTALL,
        )
        for m in pattern.finditer(html):
            url, title, price_str = m.group(1), m.group(2).strip(), m.group(3)
            price = int(price_str.replace(",", ""))
            year = self._parse_year(title)
            listings.append(RawListing(
                url=url,
                source="craigslist",
                title=title,
                price=price,
                description="",
                image_urls=[],
                year=year,
                location=city.capitalize(),
            ))
        return listings

    async def _fetch_detail(self, listing: RawListing, client: httpx.AsyncClient) -> RawListing:
        html = await self._fetch(listing.url, client)

        desc_m = re.search(r'<section[^>]*id="postingbody"[^>]*>(.*?)</section>', html, re.DOTALL)
        if desc_m:
            listing.description = re.sub(r"<[^>]+>", " ", desc_m.group(1)).strip()

        images = re.findall(r'"url":"(https://images\.craigslist\.org/[^"]+_600\.jpg)"', html)
        listing.image_urls = images[:15]

        miles_m = re.search(r'odometer["\s:]+(\d+)', html, re.IGNORECASE)
        if miles_m:
            listing.miles = int(miles_m.group(1))

        return listing

    def _in_range(self, listing: RawListing) -> bool:
        if listing.price > self.config.price_max:
            return False
        if listing.year and self.config.year_range:
            lo, hi = self.config.year_range
            if not (lo <= listing.year <= hi):
                return False
        return True

    @staticmethod
    def _parse_year(title: str) -> int | None:
        m = re.search(r"\b(20\d{2})\b", title)
        return int(m.group(1)) if m else None
