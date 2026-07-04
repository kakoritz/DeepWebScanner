from dataclasses import dataclass, field
from typing import Literal


@dataclass
class RawListing:
    url: str
    source: str
    title: str
    price: int
    description: str
    image_urls: list[str]
    year: int | None = None
    miles: int | None = None
    location: str | None = None
    metadata: dict = field(default_factory=dict)


@dataclass
class DetectedMod:
    slug: str
    source: Literal["text", "image"]
    confidence: float  # 0.0–1.0
    evidence: str      # phrase or image label that triggered detection


@dataclass
class ScoredListing:
    listing: RawListing
    detected_mods: list[DetectedMod]
    triggered_flags: list[str]
    estimated_upgrade_value: int
    condition_score: float   # 0–10, LLM judgment
    value_score: float       # primary sort key
