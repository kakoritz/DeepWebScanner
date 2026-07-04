import asyncio
import random
from abc import ABC, abstractmethod

import httpx

from src.config import SearchConfig
from src.models import RawListing


class BaseScraper(ABC):
    def __init__(self, config: SearchConfig):
        self.config = config

    @abstractmethod
    async def search(self) -> list[RawListing]:
        """Return all listings matching the search config."""

    async def _fetch(self, url: str, client: httpx.AsyncClient) -> str:
        resp = await client.get(url, follow_redirects=True, timeout=30)
        resp.raise_for_status()
        return resp.text

    async def _polite_delay(self) -> None:
        """Randomized delay to avoid rate limiting."""
        await asyncio.sleep(random.uniform(1.5, 4.0))
