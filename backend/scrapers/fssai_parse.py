"""
fssai_parse.py — FSSAI's view of the shared listing parser.

The implementation moved to listing_parse.py when MCA needed the same logic.
Copying 450 lines would have meant two parsers drifting apart, and the one
not being actively debugged would quietly rot. This module is what remains
FSSAI-specific: its base URL.
"""
from scrapers.listing_parse import (  # noqa: F401
    ParsedItem,
    is_document_link,
    normalise_date,
    parse_listing as _parse_listing,
    summarise_parse,
    # Re-exported for the parser tests, which exercise these directly
    # because each one encodes a bug that was found in live HTML.
    _title_from_url,
    _clean,
    _usable_title,
    _strip_dates,
)

FSSAI_BASE = "https://fssai.gov.in/"


def parse_listing(html: str, base_url: str = FSSAI_BASE) -> list[ParsedItem]:
    """Parses an FSSAI listing page. See listing_parse.parse_listing."""
    return _parse_listing(html, base_url=base_url)
