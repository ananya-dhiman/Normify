"""
Base scraper interface. Each portal scraper inherits from this.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class RawPolicy:
    title: str
    raw_text: str
    source_url: str
    portal: str
    published_at: Optional[datetime] = None


class BaseScraper(ABC):
    @abstractmethod
    def scrape(self) -> list[RawPolicy]:
        """Return a list of raw policies scraped from the portal."""
        ...
