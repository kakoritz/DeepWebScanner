"""
URL classifier — determines what a page is so the driller knows what to do with it.

Types:
  listing     — a single item for sale (the target)
  index       — a list of listings (paginated search results, dealer inventory)
  forum       — a discussion thread that may contain links to listings
  unknown     — fetch and try to extract anything item-like
"""

import re
from urllib.parse import urlparse

# Domain signatures for known listing sites
_LISTING_DOMAINS = {
    "cycletrader.com": "listing",
    "craigslist.org": "listing",
    "autotrader.com": "listing",
    "motohunt.com": "listing",
    "cyclesonline.com": "listing",
    "ebay.com": "listing",
}

_INDEX_DOMAINS = {
    "cycletrader.com": "index",   # search result pages vs detail pages
    "craigslist.org": "index",    # /search/ paths are indexes
}

_FORUM_DOMAINS = {
    "advrider.com": "forum",
    "reddit.com": "forum",
    "horizonsunlimited.com": "forum",
    "thumpertalk.com": "forum",
}

_LISTING_PATH_PATTERNS = [
    r"/listing/",
    r"/motorcycles/\d+",
    r"/for-sale/\d+",
    r"/classified/",
]

_INDEX_PATH_PATTERNS = [
    r"/search/",
    r"/motorcycles-for-sale/",
    r"/inventory/",
    r"\?q=",
    r"\?query=",
]


def classify(url: str) -> str:
    parsed = urlparse(url.lower())
    domain = parsed.netloc.replace("www.", "")
    path = parsed.path

    # Forum check first
    for d, kind in _FORUM_DOMAINS.items():
        if d in domain:
            return kind

    # Path-based listing detection
    for pattern in _LISTING_PATH_PATTERNS:
        if re.search(pattern, path):
            return "listing"

    # Path-based index detection
    for pattern in _INDEX_PATH_PATTERNS:
        if re.search(pattern, path + "?" + parsed.query):
            return "index"

    # Known domains
    for d, kind in _LISTING_DOMAINS.items():
        if d in domain:
            # Heuristic: long numeric path segment = detail page
            if re.search(r"/\d{6,}", path):
                return "listing"
            return "index"

    return "unknown"
