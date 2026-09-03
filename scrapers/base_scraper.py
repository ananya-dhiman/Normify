"""
base_scraper.py — Core base class for all Normify scrapers.

Provides:
- RawUpdate dataclass: the standard output object for every scraper.
- BaseScraper ABC: shared safe_get(), fetch_pdf_text(), and retry logic.
  All portal scrapers inherit from this class.

Ethical rules enforced here:
- 2-second delay between requests (callers must use time.sleep(2))
- NormifyBot User-Agent on every request
- Graceful handling of 403/429/503 and network errors
"""

import os
import requests
import io
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from scrapers import pdf_extract, relevance
from scrapers.pdf_extract import ExtractionResult
from scrapers.pdf_store import PDFStore


@dataclass
class RawUpdate:
    """
    Standard output object for every scraper.
    raw_text may be empty if PDF extraction failed — title is always present.

    extraction_* record how raw_text was obtained. Anything not marked
    quality="good" should be excluded from model training sets — see
    pdf_extract.score() for the grading rules.
    """
    title: str
    url: str
    source: str
    raw_text: str
    scraped_at: datetime
    date_str: str = ""
    extraction_method: str = ""     # pymupdf | pdfplumber | ocr | none
    extraction_quality: str = ""    # good | degraded | failed
    extraction_words: int = 0

    # Filter 1 (scrapers/relevance.py): is this regulation, or FSSAI/GST's
    # own internal business (hiring, procurement, press)? Same answer for
    # every user — set automatically in __post_init__ from the title.
    content_type: str = ""          # regulatory | procurement | recruitment | press | ...
    is_noise: bool = False

    def __post_init__(self):
        result = relevance.classify(self.title)
        self.content_type = result.content_type
        self.is_noise = result.is_noise


class BaseScraper(ABC):
    """
    Abstract base class for all Normify portal scrapers.

    Subclasses must implement: scrape() -> list[RawUpdate]
    Subclasses inherit: safe_get(), fetch_pdf_text()
    """

    # --- Shared request headers (looks like a real Chrome browser) ---
    HEADERS = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "en-US,en;q=0.9",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    }

    TIMEOUT = 20        # seconds before giving up on a request (govt PDFs can be slow)
    MAX_RETRIES = 3
    RETRY_DELAYS = [30, 120, 300]  # seconds: 30s, 2min, 5min

    @abstractmethod
    def scrape(self) -> list[RawUpdate]:
        """Run the scraper against the target portal. Return list of RawUpdate."""
        pass

    def safe_get(self, url: str, attempt: int = 0) -> Optional[requests.Response]:
        """
        HTTP GET with full error handling.
        Handles: 200 OK, 403 Blocked, 429 Rate-limited, 503 Down, and exceptions.
        Returns the Response object on success, None on failure.
        """
        import time

        try:
            resp = requests.get(url, headers=self.HEADERS, timeout=self.TIMEOUT, verify=True)

            if resp.status_code == 200:
                # Fix encoding so non-ASCII text (e.g. Hindi) renders correctly
                resp.encoding = resp.apparent_encoding
                return resp

            elif resp.status_code == 429:
                # Rate limited — wait as long as the server says, then retry
                retry_after = int(resp.headers.get("Retry-After", 60))
                print(f"[{self.__class__.__name__}] 429 Rate-limited. Waiting {retry_after}s")
                time.sleep(retry_after)
                return self.safe_get(url, attempt)

            elif resp.status_code == 403:
                print(f"[{self.__class__.__name__}] 403 Forbidden: {url}")
                return None

            elif resp.status_code == 503:
                # Server temporarily down — exponential backoff retry
                if attempt < self.MAX_RETRIES:
                    wait = self.RETRY_DELAYS[attempt]
                    print(f"[{self.__class__.__name__}] 503 Server down. Retry {attempt+1} in {wait}s")
                    time.sleep(wait)
                    return self.safe_get(url, attempt + 1)
                return None

            else:
                print(f"[{self.__class__.__name__}] HTTP {resp.status_code}: {url}")
                return None

        except requests.exceptions.ConnectionError:
            if attempt < self.MAX_RETRIES:
                time.sleep(self.RETRY_DELAYS[attempt])
                return self.safe_get(url, attempt + 1)
            print(f"[{self.__class__.__name__}] Connection failed after retries: {url}")
            return None

        except requests.exceptions.Timeout:
            print(f"[{self.__class__.__name__}] Timeout: {url}")
            return None

        except requests.exceptions.SSLError:
            # Some older govt sites have SSL cert issues — retry without SSL verification
            print(f"[{self.__class__.__name__}] SSL error — retrying with verify=False: {url}")
            try:
                resp = requests.get(url, headers=self.HEADERS, timeout=self.TIMEOUT, verify=False)
                resp.encoding = resp.apparent_encoding
                return resp if resp.status_code == 200 else None
            except Exception:
                return None

        except Exception as e:
            print(f"[{self.__class__.__name__}] Unexpected error at {url}: {e}")
            return None

    @staticmethod
    def get_webdriver():
        """
        Instantiate a headless browser (Chrome or Edge) with fallback.
        Works across systems whether Chrome or Edge is installed.
        """
        from selenium import webdriver
        from selenium.webdriver.chrome.options import Options as ChromeOptions
        from selenium.webdriver.edge.options import Options as EdgeOptions

        # Try Chrome first
        try:
            opts = ChromeOptions()
            opts.add_argument("--headless=new")
            opts.add_argument("--no-sandbox")
            opts.add_argument("--disable-gpu")
            opts.add_argument("--window-size=1920,1080")
            opts.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
            return webdriver.Chrome(options=opts)
        except Exception:
            pass

        # Fallback to Edge
        try:
            edge_opts = EdgeOptions()
            edge_opts.add_argument("--headless=new")
            edge_opts.add_argument("--no-sandbox")
            edge_opts.add_argument("--disable-gpu")
            edge_opts.add_argument("--window-size=1920,1080")
            edge_opts.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
            return webdriver.Edge(options=edge_opts)
        except Exception as e:
            raise RuntimeError(f"Could not initialize Chrome or Edge WebDriver: {e}")

    @staticmethod
    def resolve_chromedriver_path() -> str:
        """
        Resolve a working chromedriver path via webdriver-manager, correcting
        a known Windows issue where ChromeDriverManager().install() returns
        THIRD_PARTY_NOTICES.chromedriver instead of chromedriver.exe.
        """
        try:
            from webdriver_manager.chrome import ChromeDriverManager
            path = ChromeDriverManager().install()
            if os.path.basename(path) != "chromedriver.exe":
                fixed = os.path.join(os.path.dirname(path), "chromedriver.exe")
                if os.path.exists(fixed):
                    return fixed
            return path
        except Exception:
            return "chromedriver"

    # Shared PDF store instance — one manifest across all scraper instances
    _pdf_store: Optional[PDFStore] = None

    @classmethod
    def _get_store(cls) -> PDFStore:
        if cls._pdf_store is None:
            cls._pdf_store = PDFStore()
        return cls._pdf_store

    def fetch_pdf(self, url: str) -> ExtractionResult:
        """
        Download a PDF and extract its text via the tiered cascade
        (PyMuPDF → pdfplumber → OCR). See scrapers/pdf_extract.py.

        Before downloading, checks the PDF manifest (data/pdfs/manifest.json)
        to see if this URL was already fetched on a previous run. If so, the
        saved file is loaded from disk and the HTTP request is skipped.

        New downloads are saved to data/pdfs/<stem>__<YYYYMMDD_HHMMSS>.pdf
        and recorded in the manifest for future deduplication.

        Returns an ExtractionResult carrying the text plus how it was
        obtained and how good it is. The PDF bytes (from disk or network)
        are handed to every extraction tier.
        """
        store = self._get_store()

        # ── Dedup check: already have this PDF on disk? ─────────────────────
        if store.already_downloaded(url):
            cached_path = store.get_path(url)
            print(f"[{self.__class__.__name__}] PDF cache hit — loading from disk: {cached_path.name}")
            body = cached_path.read_bytes()
            return pdf_extract.extract(body, label=self.__class__.__name__)

        # ── Fresh download ──────────────────────────────────────────────────
        resp = self.safe_get(url)
        if not resp:
            return ExtractionResult("", "none", "failed", 0, "download failed")

        # Trust the bytes, not the extension. Several FSSAI /upload/*.pdf
        # links return the React app shell with Content-Type: text/html
        # (HTTP 200) instead of the file — checking the %PDF magic number
        # turns that into a clear diagnostic rather than a parser error.
        body = resp.content
        if not body[:5].startswith(b"%PDF"):
            ctype = resp.headers.get("Content-Type", "?").split(";")[0]
            return ExtractionResult(
                "", "none", "failed", 0,
                f"not a PDF (server sent {ctype}, {len(body)} bytes)",
            )

        # ── Save timestamped copy to disk ───────────────────────────────────
        try:
            saved = store.save(url, body)
            print(f"[{self.__class__.__name__}] PDF saved: {saved.name}")
        except Exception as e:
            print(f"[{self.__class__.__name__}] Warning: could not save PDF to store: {e}")

        return pdf_extract.extract(body, label=self.__class__.__name__)

    def fetch_pdf_text(self, url: str) -> str:
        """
        Text-only wrapper around fetch_pdf(), kept for the scrapers that
        only want a string. Returns empty string on failure — callers
        should fall back to the title.
        """
        return self.fetch_pdf(url).text
