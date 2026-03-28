# # """
# # mca_scraper.py — Scraper for Ministry of Corporate Affairs (mca.gov.in)

# # How it works:
# #   The MCA updates page is JavaScript-rendered (pagination widget loads items
# #   via JS after page load), so requests + BeautifulSoup always return 0 items.
# #   The server also returns 403 for requests without browser headers.

# #   Fix: Use MCA's official RSS feed instead. It is machine-readable XML,
# #   requires no JS execution, and is the intended programmatic interface.

# #   Fallback: If the RSS feed is unavailable, fall back to scraping the HTML
# #   page with Selenium (optional — only if RSS is removed in future).

# #   Legal: MCA public notifications are government publications — public domain.
# #         RSS feeds are explicitly published for machine consumption.
# # """

# # import time
# # from datetime import datetime

# # import feedparser  # pip install feedparser
# # from bs4 import BeautifulSoup

# # from scrapers.base_scraper import BaseScraper, RawUpdate


# # # Headers that mimic a real browser — required to avoid 403 on HTML fallback
# # BROWSER_HEADERS = {
# #     "User-Agent": (
# #         "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
# #         "AppleWebKit/537.36 (KHTML, like Gecko) "
# #         "Chrome/123.0.0.0 Safari/537.36"
# #     ),
# #     "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
# #     "Accept-Language": "en-IN,en;q=0.9",
# #     "Referer": "https://www.mca.gov.in/",
# # }


# # class MCAScraper(BaseScraper):
# #     SOURCE_NAME = "MCA"
# #     BASE_URL = "https://www.mca.gov.in"

# #     # PRIMARY: RSS feed — no JS needed, no 403, official machine-readable source
# #     RSS_URL = "https://www.mca.gov.in/rss/mcanews.xml"

# #     # FALLBACK: Static HTML page — only works if RSS is down, requires browser
# #     # headers and will return 0 items without a headless browser (JS-rendered)
# #     NEWS_URL = "https://www.mca.gov.in/content/mca/global/en/notifications-tender/news-updates/updates.html"

# #     def scrape(self) -> list[RawUpdate]:
# #         """Try RSS first. Fall back to HTML scraping if RSS fails."""
# #         results = self._scrape_rss()
# #         if results:
# #             return results

# #         print("[MCA] RSS returned 0 results — falling back to HTML scraper")
# #         return self._scrape_html()

# #     # ------------------------------------------------------------------
# #     # PRIMARY: RSS-based scraping
# #     # ------------------------------------------------------------------

# #     def _scrape_rss(self) -> list[RawUpdate]:
# #         """
# #         Parse MCA's official RSS feed.
# #         feedparser is tolerant of malformed XML, which guards against
# #         occasional poorly-formed government feeds.
# #         """
# #         print(f"[MCA] Fetching RSS feed: {self.RSS_URL}")
# #         try:
# #             feed = feedparser.parse(self.RSS_URL)

# #             if feed.bozo and not feed.entries:
# #                 print(f"[MCA] RSS parse error: {feed.bozo_exception}")
# #                 return []

# #             results = []
# #             for entry in feed.entries[:30]:  # cap at 30 most recent
# #                 title = entry.get("title", "").strip()
# #                 url = entry.get("link", self.RSS_URL).strip()
# #                 summary = entry.get("summary", "").strip()
# #                 published = entry.get("published", "")

# #                 if not title or len(title) < 5:
# #                     continue

# #                 # Strip HTML tags from summary if present (some feeds include them)
# #                 if summary and "<" in summary:
# #                     summary = BeautifulSoup(summary, "html.parser").get_text(strip=True)

# #                 # For PDF links, attempt to download and extract text
# #                 raw_text = summary or title
# #                 if url.lower().endswith(".pdf"):
# #                     pdf_text = self.fetch_pdf_text(url)
# #                     if pdf_text:
# #                         raw_text = pdf_text
# #                     time.sleep(1)  # polite delay only when downloading PDFs

# #                 results.append(RawUpdate(
# #                     title=title,
# #                     url=url,
# #                     source=self.SOURCE_NAME,
# #                     raw_text=raw_text,
# #                     scraped_at=datetime.utcnow(),
# #                     date_str=published,
# #                 ))

# #             print(f"[MCA] RSS: Found {len(results)} items")
# #             return results

# #         except Exception as e:
# #             print(f"[MCA] RSS error: {e}")
# #             return []

# #     # ------------------------------------------------------------------
# #     # FALLBACK: HTML scraping (limited — page is JS-rendered)
# #     # ------------------------------------------------------------------

# #     def _scrape_html(self) -> list[RawUpdate]:
# #         """
# #         Fallback HTML scraper. NOTE: This will return 0 items in most
# #         environments because the MCA updates page is JavaScript-rendered.
# #         A headless browser (Selenium/Playwright) is required to get real
# #         results from this path. Kept here for completeness and future use.
# #         """
# #         print(f"[MCA] Scraping HTML (JS-rendered — may return 0): {self.NEWS_URL}")
# #         resp = self.safe_get(self.NEWS_URL, headers=BROWSER_HEADERS)
# #         if not resp:
# #             print("[MCA] HTML fetch failed (403 or network error)")
# #             return []

# #         soup = BeautifulSoup(resp.text, "html.parser")
# #         results = []

# #         # MCA V3 portal selectors — update these if the site redesigns again
# #         # The page uses a JS pagination widget; these selectors only work if
# #         # the server-side renders the first page (which it currently does NOT)
# #         selectors = [
# #             "div.container ul.list-unstyled li",   # original Bootstrap guess
# #             ".newsList li",                          # alternate class
# #             "table.views-table tbody tr",            # table layout variant
# #             ".view-content .views-row",              # Drupal views layout
# #             "ul.notification-list li",               # common gov portal pattern
# #         ]

# #         items = []
# #         for selector in selectors:
# #             items = soup.select(selector)
# #             if items:
# #                 print(f"[MCA] HTML: Matched selector: '{selector}'")
# #                 break

# #         if not items:
# #             print(
# #                 "[MCA] HTML WARNING: No items found.\n"
# #                 "      The page is JavaScript-rendered — requests/BeautifulSoup\n"
# #                 "      cannot execute JS. Use Selenium or Playwright if you need\n"
# #                 "      this fallback to work. RSS path is strongly preferred."
# #             )
# #             return []

# #         for item in items[:30]:
# #             try:
# #                 link_tag = item.find("a")
# #                 if not link_tag:
# #                     continue

# #                 title = link_tag.get_text(strip=True)
# #                 href = link_tag.get("href", "")

# #                 if not title or len(title) < 5:
# #                     continue

# #                 # Resolve relative URLs
# #                 if href.startswith("/"):
# #                     full_url = self.BASE_URL + href
# #                 elif href.startswith("http"):
# #                     full_url = href
# #                 else:
# #                     full_url = self.BASE_URL + "/" + href

# #                 date_tag = item.find("span", class_="date")
# #                 date_str = date_tag.get_text(strip=True) if date_tag else ""

# #                 raw_text = title
# #                 if full_url.lower().endswith(".pdf"):
# #                     raw_text = self.fetch_pdf_text(full_url) or title
# #                     time.sleep(2)

# #                 results.append(RawUpdate(
# #                     title=title,
# #                     url=full_url,
# #                     source=self.SOURCE_NAME,
# #                     raw_text=raw_text,
# #                     scraped_at=datetime.utcnow(),
# #                     date_str=date_str,
# #                 ))

# #             except Exception as e:
# #                 print(f"[MCA] HTML error parsing item: {e}")
# #                 continue

# #         print(f"[MCA] HTML: Found {len(results)} items")
# #         return results
# """
# mca_scraper.py — Scraper for Ministry of Corporate Affairs (mca.gov.in)

# How it works:
#   The MCA updates page is JavaScript-rendered (items are injected by JS after
#   page load), so requests + BeautifulSoup always return 0 items. The server
#   also returns 403 for non-browser requests, but BaseScraper.HEADERS handles that.

#   Primary path: MCA's official RSS feed — machine-readable XML, no JS needed,
#   the intended programmatic interface.
#   Fallback: HTML scrape — will log a clear warning since it can't execute JS.
#             Kept for future Selenium/Playwright upgrade if RSS is ever removed.

#   Legal: MCA public notifications are government publications — public domain.
#          RSS feeds are published explicitly for machine consumption.
# """

# import time
# from datetime import datetime

# import feedparser  # pip install feedparser
# from bs4 import BeautifulSoup

# from scrapers.base_scraper import BaseScraper, RawUpdate


# class MCAScraper(BaseScraper):
#     SOURCE_NAME = "MCA"
#     BASE_URL = "https://www.mca.gov.in"
#     RSS_URL = "https://www.mca.gov.in/rss/mcanews.xml"
#     NEWS_URL = "https://www.mca.gov.in/content/mca/global/en/notifications-tender/news-updates/updates.html"

#     def scrape(self) -> list[RawUpdate]:
#         """Try RSS first. Fall back to HTML scraping if RSS fails."""
#         results = self._scrape_rss()
#         if results:
#             return results

#         print("[MCA] RSS returned 0 results — falling back to HTML scraper")
#         return self._scrape_html()

#     # ------------------------------------------------------------------
#     # PRIMARY: RSS-based scraping
#     # ------------------------------------------------------------------

#     def _scrape_rss(self) -> list[RawUpdate]:
#         print(f"[MCA] Fetching RSS: {self.RSS_URL}")
#         try:
#             feed = feedparser.parse(self.RSS_URL)

#             if feed.bozo and not feed.entries:
#                 print(f"[MCA] RSS parse error: {feed.bozo_exception}")
#                 return []

#             results = []
#             for entry in feed.entries[:30]:
#                 title = entry.get("title", "").strip()
#                 url = entry.get("link", self.RSS_URL).strip()
#                 summary = entry.get("summary", "").strip()
#                 published = entry.get("published", "")

#                 if not title or len(title) < 5:
#                     continue

#                 # Strip HTML tags from summary if the feed includes them
#                 if summary and "<" in summary:
#                     summary = BeautifulSoup(summary, "html.parser").get_text(strip=True)

#                 raw_text = summary or title
#                 if url.lower().endswith(".pdf"):
#                     pdf_text = self.fetch_pdf_text(url)
#                     if pdf_text:
#                         raw_text = pdf_text
#                     time.sleep(1)  # polite delay only when downloading PDFs

#                 results.append(RawUpdate(
#                     title=title,
#                     url=url,
#                     source=self.SOURCE_NAME,
#                     raw_text=raw_text,
#                     scraped_at=datetime.utcnow(),
#                     date_str=published,
#                 ))

#             print(f"[MCA] RSS: Found {len(results)} items")
#             return results

#         except Exception as e:
#             print(f"[MCA] RSS error: {e}")
#             return []

#     # ------------------------------------------------------------------
#     # FALLBACK: HTML scraping (will return 0 — page is JS-rendered)
#     # ------------------------------------------------------------------

#     def _scrape_html(self) -> list[RawUpdate]:
#         """
#         Fallback HTML scraper.
#         NOTE: Will always return 0 items until upgraded to Selenium/Playwright —
#         the MCA updates page executes JavaScript to inject list items after load,
#         which requests cannot do.
#         """
#         print(f"[MCA] Scraping HTML (JS-rendered — expect 0 items): {self.NEWS_URL}")
#         resp = self.safe_get(self.NEWS_URL)  # BaseScraper.HEADERS handles browser spoofing
#         if not resp:
#             print("[MCA] HTML fetch failed (403 or network error)")
#             return []

#         soup = BeautifulSoup(resp.text, "html.parser")
#         results = []

#         selectors = [
#             "div.container ul.list-unstyled li",
#             ".newsList li",
#             "table.views-table tbody tr",
#             ".view-content .views-row",
#             "ul.notification-list li",
#         ]

#         items = []
#         for selector in selectors:
#             items = soup.select(selector)
#             if items:
#                 print(f"[MCA] HTML: Matched selector '{selector}'")
#                 break

#         if not items:
#             print(
#                 "[MCA] HTML: No items found — page requires JavaScript execution.\n"
#                 "      Upgrade this path to Selenium/Playwright to fix."
#             )
#             return []

#         for item in items[:30]:
#             try:
#                 link_tag = item.find("a")
#                 if not link_tag:
#                     continue

#                 title = link_tag.get_text(strip=True)
#                 href = link_tag.get("href", "")

#                 if not title or len(title) < 5:
#                     continue

#                 if href.startswith("/"):
#                     full_url = self.BASE_URL + href
#                 elif href.startswith("http"):
#                     full_url = href
#                 else:
#                     full_url = self.BASE_URL + "/" + href

#                 date_tag = item.find("span", class_="date")
#                 date_str = date_tag.get_text(strip=True) if date_tag else ""

#                 raw_text = title
#                 if full_url.lower().endswith(".pdf"):
#                     raw_text = self.fetch_pdf_text(full_url) or title
#                     time.sleep(2)

#                 results.append(RawUpdate(
#                     title=title,
#                     url=full_url,
#                     source=self.SOURCE_NAME,
#                     raw_text=raw_text,
#                     scraped_at=datetime.utcnow(),
#                     date_str=date_str,
#                 ))

#             except Exception as e:
#                 print(f"[MCA] HTML error parsing item: {e}")
#                 continue

#         print(f"[MCA] HTML: Found {len(results)} items")
#         return results
"""
mca_scraper.py — Scraper for Ministry of Corporate Affairs (mca.gov.in)

Why Google Search instead of direct scraping:
  - mca.gov.in returns 403 on ALL endpoints (HTML pages, RSS feed) without a
    logged-in session cookie. The portal requires authentication even for public
    notification pages ("Profile Update page is not available for this User Role").
  - All JS-rendered pages use "Page Shows 5 10 15 20" pagination loaded after
    page load — requests/BeautifulSoup see an empty shell regardless of headers.
  - Google has fully indexed MCA's public PDFs and notification pages. Searching
    site:mca.gov.in gives us fresh, real results with direct PDF links — no auth
    needed, no JS needed.

  Legal: Searching Google for publicly indexed government documents is legal.
         MCA notifications are government publications — public domain.
"""

import time
from datetime import datetime
from urllib.parse import quote_plus, urlencode

from bs4 import BeautifulSoup

from scrapers.base_scraper import BaseScraper, RawUpdate


# Search queries targeting MCA's indexed content on Google
# Each tuple is (search query, label) — add more as needed
MCA_SEARCH_QUERIES = [
    ("site:mca.gov.in circular OR notification OR order 2026", "circulars_2026"),
    ("site:mca.gov.in filetype:pdf circular 2026", "pdf_circulars"),
]

GOOGLE_SEARCH_URL = "https://www.google.com/search?q={query}&num=20&hl=en"


class MCAScraper(BaseScraper):
    SOURCE_NAME = "MCA"
    BASE_URL = "https://www.mca.gov.in"

    def scrape(self) -> list[RawUpdate]:
        all_results = []
        seen_urls = set()

        for query, label in MCA_SEARCH_QUERIES:
            print(f"[MCA] Google search: {label}")
            results = self._search_google(query)

            for r in results:
                if r.url not in seen_urls:
                    seen_urls.add(r.url)
                    all_results.append(r)

            time.sleep(3)  # polite delay between searches

        print(f"[MCA] Total unique items: {len(all_results)}")
        return all_results

    def _search_google(self, query: str) -> list[RawUpdate]:
        """
        Fetch Google search results for a site:mca.gov.in query.
        Parses result titles and URLs from the HTML response.
        Google's search result HTML is stable enough for this use case.
        """
        encoded = quote_plus(query)
        url = f"https://www.google.com/search?q={encoded}&num=20&hl=en"

        resp = self.safe_get(url)
        if not resp:
            print(f"[MCA] Google search failed for: {query}")
            return []

        soup = BeautifulSoup(resp.text, "html.parser")
        results = []

        # Google wraps each result in a <div class="g"> with an <a> inside <h3>
        for result_div in soup.select("div.g"):
            try:
                # Title
                h3 = result_div.find("h3")
                if not h3:
                    continue
                title = h3.get_text(strip=True)

                # URL — the real href is inside the first <a> tag
                a_tag = result_div.find("a")
                if not a_tag:
                    continue
                href = a_tag.get("href", "")

                # Skip non-MCA results (shouldn't happen with site: query but be safe)
                if "mca.gov.in" not in href:
                    continue

                if not title or len(title) < 5:
                    continue

                # For PDF links, extract text; otherwise use title
                raw_text = title
                if href.lower().endswith(".pdf"):
                    pdf_text = self.fetch_pdf_text(href)
                    if pdf_text:
                        raw_text = pdf_text
                    time.sleep(1)

                results.append(RawUpdate(
                    title=title,
                    url=href,
                    source=self.SOURCE_NAME,
                    raw_text=raw_text,
                    scraped_at=datetime.utcnow(),
                    date_str="",  # Google snippets don't reliably include dates
                ))

            except Exception as e:
                print(f"[MCA] Error parsing Google result: {e}")
                continue

        print(f"[MCA] Google search returned {len(results)} results")
        return results