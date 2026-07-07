"""MotoHunt scraper — server-rendered, no JS required."""

import re
from urllib.parse import urljoin

import httpx

from src.config import SearchConfig
from src.models import RawListing
from src.scrapers.base import BaseScraper

_BASE = "https://motohunt.com"
_HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64; rv:125.0) Gecko/20100101 Firefox/125.0",
    "Accept-Language": "en-US,en;q=0.9",
}


class MotoHuntScraper(BaseScraper):
    def __init__(self, config: SearchConfig):
        super().__init__(config)
        params = config.source_params.get("motohunt", {})
        self.srp_url: str = params.get("url", "")

    async def search(self) -> list[RawListing]:
        if not self.srp_url:
            print("⚠  MotoHunt: no URL configured in source_params.motohunt.url — skipping")
            return []

        async with httpx.AsyncClient(headers=_HEADERS, follow_redirects=True, timeout=20) as client:
            listing_urls = await self._get_listing_urls(client)
            results = []
            for url in listing_urls:
                try:
                    listing = await self._fetch_listing(client, url)
                    if listing:
                        results.append(listing)
                    await self._polite_delay()
                except Exception:
                    continue
        return results

    async def _get_listing_urls(self, client: httpx.AsyncClient) -> list[str]:
        urls = []
        page_url = self.srp_url
        while page_url:
            r = await client.get(page_url)
            text = r.text
            links = re.findall(r'href="(/l/\d+/[^"]+)"', text)
            for link in dict.fromkeys(links):  # dedup, preserve order
                urls.append(urljoin(_BASE, link))

            # Follow next page if present
            next_match = re.search(r'href="([^"]+)"[^>]*>[^<]*Next', text)
            page_url = urljoin(_BASE, next_match.group(1)) if next_match else None

            if len(urls) >= 200:
                break
        return urls

    async def _fetch_listing(self, client: httpx.AsyncClient, url: str) -> RawListing | None:
        r = await client.get(url)
        text = r.text

        # Title from <h1> or <title>
        h1 = re.search(r"<h1[^>]*>(.*?)</h1>", text, re.DOTALL)
        title_tag = re.search(r"<title>(.*?) for sale", text)
        title = (h1.group(1) if h1 else title_tag.group(1) if title_tag else "").strip()
        title = re.sub(r"<[^>]+>", "", title).strip()

        # Price: private listings use <span class="h1">$X</span>, dealers use <div class="col">$X</div>
        price_match = re.search(r'class="h1">\s*\$([\d,]+)', text) or \
                      re.search(r'<div class="col">\s*\$([\d,]+)\s*</div>', text)
        price = int(price_match.group(1).replace(",", "")) if price_match else 0

        # Mileage
        miles_match = re.search(
            r"Mileage:</b>\s*</div>\s*<div[^>]*>\s*([\d,]+)m?\b", text, re.DOTALL
        )
        miles = int(miles_match.group(1).replace(",", "")) if miles_match else None

        # Description
        desc_match = re.search(
            r"Description</h4>.*?<div[^>]*>\s*(.*?)\s*</div>", text, re.DOTALL
        )
        description = re.sub(r"<[^>]+>", "", desc_match.group(1)).strip() if desc_match else ""

        # Location from title tag: "... for sale in City, ST"
        loc_match = re.search(r"for sale in ([^<\"]+)", text)
        location = loc_match.group(1).strip() if loc_match else None

        # Images
        images = re.findall(r'src="(https://storage\.googleapis\.com/mhimg/[^"]+)"', text)
        images = [i for i in dict.fromkeys(images) if "_s.jpg" not in i or True][:15]

        # Year from title
        year_match = re.search(r"\b(20\d{2})\b", title)
        year = int(year_match.group(1)) if year_match else None

        if not title or not price:
            return None

        # Basic range check
        if self.config.price_max and price > self.config.price_max:
            return None
        if year and self.config.year_range:
            lo, hi = self.config.year_range
            if not (lo <= year <= hi):
                return None

        return RawListing(
            url=url,
            source="motohunt",
            title=title,
            price=price,
            description=description,
            image_urls=images,
            year=year,
            miles=miles,
            location=location,
        )
