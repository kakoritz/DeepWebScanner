from dataclasses import dataclass, field
from pathlib import Path

import yaml


@dataclass
class ModConfig:
    keywords: list[str]
    value: int
    weight: int


@dataclass
class FlagConfig:
    keywords: list[str]
    penalty: int
    miles_threshold: int | None = None
    note: str = ""


@dataclass
class CrawlConfig:
    concurrency: int = 20
    max_depth: int = 2


@dataclass
class SearchConfig:
    name: str
    description: str
    query: str
    year_range: tuple[int, int]
    price_max: int
    radius_miles: int
    center: str
    sources: list[str]
    search_engines: list[str]
    crawl: CrawlConfig
    preferred_mods: dict[str, ModConfig]
    negative_flags: dict[str, FlagConfig]
    source_params: dict = field(default_factory=dict)


def load(path: str | Path) -> SearchConfig:
    raw = yaml.safe_load(Path(path).read_text())
    s = raw["search"]
    mods = {
        k: ModConfig(**{kk: v for kk, v in vv.items() if kk in ("keywords", "value", "weight")})
        for k, vv in raw.get("preferred_mods", {}).items()
    }
    flags = {
        k: FlagConfig(
            keywords=vv.get("keywords", []),
            penalty=vv["penalty"],
            miles_threshold=vv.get("miles_threshold"),
            note=vv.get("note", ""),
        )
        for k, vv in raw.get("negative_flags", {}).items()
    }
    crawl_raw = raw.get("crawl", {})
    return SearchConfig(
        name=s["name"],
        description=s["description"],
        query=s["query"],
        year_range=tuple(s["year_range"]),
        price_max=s["price_max"],
        radius_miles=s["radius_miles"],
        center=s["center"],
        sources=raw.get("sources", []),
        search_engines=raw.get("search_engines", []),
        crawl=CrawlConfig(
            concurrency=crawl_raw.get("concurrency", 20),
            max_depth=crawl_raw.get("max_depth", 2),
        ),
        preferred_mods=mods,
        negative_flags=flags,
        source_params=raw.get("source_params", {}),
    )
