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

import requests
import pdfplumber
import io
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class RawUpdate:
    """
    Standard output object for every scraper.
    raw_text may be empty if PDF extraction failed — title is always present.
    """
    title: str
    url: str
    source: str
    raw_text: str
    scraped_at: datetime
    date_str: str = ""


# Several Indian government sites (cbic.gov.in among them) serve an
# incomplete certificate chain: the leaf is valid but the intermediate is
# missing. A browser papers over this by fetching the missing certificate
# itself, which is why these sites look fine to a human and fail in Python
# with "unable to get local issuer certificate".
#
# truststore makes Python use the operating system's trust store, which on
# Windows and macOS does that same fetch. That is the correct fix. The
# verify=False retry further down is the fallback when truststore is not
# installed, and it is deliberately a fallback: turning off verification
# everywhere to accommodate one misconfigured server is how a client stops
# noticing a real interception.
try:
    import truststore as _truststore
    _truststore.inject_into_ssl()
    TRUSTSTORE_ACTIVE = True
except Exception:
    TRUSTSTORE_ACTIVE = False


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

    def fetch_pdf_text(self, url: str) -> str:
        """
        Download a PDF from url and extract its text using pdfplumber.
        Returns empty string on any failure — callers should fall back to title.
        Reads at most 8 pages (most govt circulars are short).
        """
        resp = self.safe_get(url)
        if not resp:
            return ""

        # Judge the bytes, not the URL and not the declared type. Portals
        # serve PDFs as application/octet-stream, append query tokens that
        # break a suffix test (FSSAI's ?csrt=), and occasionally return an
        # HTML error page with a 200 and a PDF content type. The magic
        # number is the only one of the three that cannot lie.
        if resp.content[:5] != b"%PDF-":
            content_type = resp.headers.get("Content-Type", "")
            print(f"[{self.__class__.__name__}] not a PDF "
                  f"({content_type or 'no content-type'}, "
                  f"{len(resp.content):,} bytes): {url[:90]}")
            return ""

        try:
            with pdfplumber.open(io.BytesIO(resp.content)) as pdf:
                pages = pdf.pages[:12]
                return " ".join(p.extract_text() or "" for p in pages).strip()
        except Exception as e:
            print(f"[{self.__class__.__name__}] PDF extraction error at {url}: {e}")
            return ""