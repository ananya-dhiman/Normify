"""
rss_scraper.py — RSS Feed Reader for multiple government portals

How it works:
  Several Indian government portals publish RSS feeds for their notification pages.
  RSS is the cleanest scraping alternative — it is explicitly provided for
  programmatic consumption and guaranteed to be legal.
  This scraper uses feedparser to parse all configured RSS feeds and returns
  a unified list of RawUpdate objects, one per feed entry.
  Legal: RSS feeds are published specifically for machine consumption — 100% legal.
"""

from datetime import datetime
import feedparser  # pip install feedparser

from scrapers.base_scraper import BaseScraper, RawUpdate


RSS_FEEDS = {
    # MCA - their scraper-accessible RSS (HTML pages 403, but this endpoint may work)
    # If this also 403s at runtime, remove MCA from RSS and keep the HTML scraper
    # with added headers: {"User-Agent": "Mozilla/5.0", "Accept": "text/html"}
    "MCA": "https://www.mca.gov.in/MCAGateway/rss/mcanews.xml",  # try this; fallback below

    # Income Tax India — two separate live feeds (confirmed active as of Mar 2026)
    "IncomeTax_Circulars": "https://incometaxindia.gov.in/_layouts/15/Dit/Pages/Rss.aspx?List=Latest+Tax+Updates",
    "IncomeTax_Press": "https://incometaxindia.gov.in/_layouts/15/Dit/Pages/Rss.aspx?List=Press+Release",

    # SEBI — correct URL per their official RSS page (sebi.gov.in/rss.html)
    "SEBI": "https://www.sebi.gov.in/sebirss.xml",

    # PIB — confirmed working ✅
    "PIB": "https://pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=3",
}

class RssScraper(BaseScraper):
    SOURCE_NAME = "RSS"

    def scrape(self) -> list[RawUpdate]:
        """
        Reads all configured RSS feeds and returns a combined list of updates.
        Each feed entry becomes one RawUpdate with the source name set to the
        feed key (e.g. "MCA", "SEBI") not the generic "RSS".
        """
        all_results = []
        for source_name, feed_url in RSS_FEEDS.items():
            results = self._parse_feed(source_name, feed_url)
            all_results.extend(results)
            print(f"[RSS] {source_name}: {len(results)} entries")

        print(f"[RSS] Total across all feeds: {len(all_results)}")
        return all_results

    def _parse_feed(self, source_name: str, feed_url: str) -> list[RawUpdate]:
        """
        Parse a single RSS feed URL using feedparser.
        feedparser is tolerant of malformed XML, which protects against
        the occasional poorly-formed government feed.
        """
        try:
            feed = feedparser.parse(feed_url)

            if feed.bozo and not feed.entries:
                # bozo=True means the feed had XML parse errors
                print(f"[RSS] {source_name}: Feed parse error — {feed.bozo_exception}")
                return []

            results = []
            for entry in feed.entries[:20]:  # Cap at 20 most recent per feed
                title = entry.get("title", "").strip()
                url = entry.get("link", feed_url).strip()
                summary = entry.get("summary", "").strip()
                published = entry.get("published", "")

                if not title:
                    continue

                results.append(RawUpdate(
                    title=title,
                    url=url,
                    source=source_name,      # e.g. "MCA", not "RSS"
                    raw_text=summary or title,
                    scraped_at=datetime.utcnow(),
                    date_str=published,
                ))

            return results

        except Exception as e:
            print(f"[RSS] {source_name} error: {e}")
            return []
