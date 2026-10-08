"""
find_api.py — discover the API calls a government portal makes.

Why this exists
---------------
taxinformation.cbic.gov.in returns a 46 KB Angular shell containing stylesheets,
scripts and social-media links, and no circulars at all. Rendering it in a
browser does not help, because the circulars are not in the page: the app
fetches them from its own backend after loading.

Scraping the rendered DOM of an application like that is the worst of both
worlds. It costs a browser launch, it breaks whenever the markup changes, and
it reconstructs data that was JSON a moment earlier. Calling the endpoint the
app itself calls is faster, more stable, and gives structured fields with
dates already parsed, instead of dates recovered from text.

So before writing a parser for an SPA, find out what it talks to. This drives
Chrome with network logging on, loads the page, and reports every XHR and
fetch request it made, with status, type and size, so the data endpoint is
obvious.

Usage
    python find_api.py cbic
    python find_api.py mca
    python find_api.py --url https://example.gov.in/some/page
    python find_api.py cbic --body        # also print a sample response body
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

BACKEND_DIR = Path(__file__).parent
sys.path.insert(0, str(BACKEND_DIR))

HOMEPAGES = {
    "cbic": "https://taxinformation.cbic.gov.in/",
    "mca": "https://www.mca.gov.in/content/mca/global/en/home.html",
    "fssai": "https://fssai.gov.in/",
}

KNOWN = {
    "cbic": [
        "https://taxinformation.cbic.gov.in/content-page/explore-circulars",
        "https://taxinformation.cbic.gov.in/content-page/explore-notification",
    ],
    "mca": [
        "https://www.mca.gov.in/content/mca/global/en/notifications-tender/"
        "whats-new.html",
    ],
    "fssai": [
        "https://fssai.gov.in/food-law/notifications",
    ],
}

# Requests that are never the data call. Without this the output is 200 lines
# of fonts and analytics and the one line that matters is lost in it.
NOISE = (
    ".css", ".js", ".woff", ".woff2", ".ttf", ".png", ".jpg", ".jpeg",
    ".svg", ".gif", ".ico", ".map", "google-analytics", "googletagmanager",
    "gstatic", "fontawesome", "/assets/", "doubleclick", "facebook.com",
    "twitter.com", "youtube.com",
)


def _build_driver():
    """Headless Chrome with performance logging turned on."""
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options

    opts = Options()
    opts.add_argument("--headless=new")
    opts.add_argument("--disable-gpu")
    opts.add_argument("--no-sandbox")
    opts.add_argument("--window-size=1400,1200")
    opts.add_argument("--disable-dev-shm-usage")
    opts.add_argument(
        "--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    )
    # This is the part that matters: without it the network events never
    # reach get_log().
    opts.set_capability("goog:loggingPrefs", {"performance": "ALL"})
    return webdriver.Chrome(options=opts)


def _is_interesting(url: str, mime: str) -> bool:
    lowered = url.lower()
    if any(marker in lowered for marker in NOISE):
        return False
    return ("json" in mime.lower()
            or "xml" in mime.lower()
            or "/api/" in lowered
            or "/rest/" in lowered
            or "getdata" in lowered
            or "search" in lowered)


def inspect(url: str, show_body: bool = False, wait: int = 12) -> list[dict]:
    driver = _build_driver()
    try:
        print(f"\n  loading {url}")
        driver.get(url)
        # SPAs fetch after first paint, and some wait for an idle callback,
        # so a fixed settle is more reliable here than any readiness check.
        time.sleep(wait)

        entries = driver.get_log("performance")
        responses: dict[str, dict] = {}

        for entry in entries:
            try:
                message = json.loads(entry["message"])["message"]
            except Exception:
                continue
            if message.get("method") != "Network.responseReceived":
                continue
            resp = message["params"]["response"]
            responses[message["params"]["requestId"]] = {
                "url": resp.get("url", ""),
                "status": resp.get("status"),
                "mime": resp.get("mimeType", ""),
                "type": message["params"].get("type", ""),
            }

        interesting = [
            r for r in responses.values()
            if _is_interesting(r["url"], r["mime"])
        ]

        print(f"  {len(responses)} requests, {len(interesting)} look like data\n")

        if not interesting:
            print("  No data-shaped request was seen. Either the content is")
            print("  server-rendered after all, or it arrives over a websocket,")
            print("  or the page needs a click before it fetches anything.")
            print("\n  Every non-asset request, for reference:")
            for r in responses.values():
                if not any(m in r["url"].lower() for m in NOISE):
                    print(f"    {r['status']} {r['mime'][:28]:28} {r['url'][:96]}")
            return []

        for r in interesting:
            print(f"  {r['status']} {r['type']:10} {r['mime'][:24]:24}")
            print(f"      {r['url']}")

        if show_body and interesting:
            print("\n  sample response from the first data call:\n")
            target = interesting[0]["url"]
            # Fetched from inside the page so cookies, referer and any
            # origin checks match what the app itself sends.
            script = """
                const done = arguments[arguments.length - 1];
                fetch(arguments[0])
                  .then(r => r.text())
                  .then(t => done(t.slice(0, 2000)))
                  .catch(e => done('fetch failed: ' + e));
            """
            driver.set_script_timeout(30)
            try:
                body = driver.execute_async_script(script, target)
                print("  " + "\n  ".join(body.splitlines()[:30]))
            except Exception as exc:
                print(f"  could not read the body: {type(exc).__name__}: {exc}")

        return interesting
    finally:
        try:
            driver.quit()
        except Exception:
            pass



# ---------------------------------------------------------------- links ---
LINK_KEYWORDS = (
    "notification", "circular", "gazette", "update", "press", "order",
    "instruction", "trade-notice", "tender", "whats-new", "latest",
)


def discover_links(url: str, wait: int = 10) -> None:
    """
    Lists the internal links on a page that look like document listings.

    This exists because of a mistake worth not repeating: the MCA scraper
    was pointed at three URLs built by guessing from an old path pattern.
    All three returned 404, MCA served its homepage instead of an error,
    and the scraper happily parsed the homepage highlights widget and
    reported "7 items" three times. A 404 that renders as a normal page is
    indistinguishable from success unless something checks, so the correct
    URLs have to come from the site itself rather than from inference.
    """
    driver = _build_driver()
    try:
        print(f"\n  loading {url}")
        driver.get(url)
        time.sleep(wait)

        print(f"  final URL: {driver.current_url}")
        if driver.current_url.rstrip("/") != url.rstrip("/"):
            print("  (redirected, so the URL you asked for does not exist)")

        links = driver.execute_script("""
            return Array.from(document.querySelectorAll('a[href]'))
              .map(a => ({href: a.href, text: (a.innerText || '').trim()}))
              .filter(l => l.href && !l.href.startsWith('javascript'));
        """)

        seen = set()
        matches = []
        for link in links:
            href = link["href"]
            if href in seen:
                continue
            seen.add(href)
            haystack = (href + " " + link["text"]).lower()
            if any(word in haystack for word in LINK_KEYWORDS):
                matches.append(link)

        print(f"  {len(links)} links, {len(matches)} look like listings\n")
        for link in matches[:40]:
            label = link["text"][:52] or "(no text)"
            print(f"    {label:54} {link['href'][:92]}")
        if not matches:
            print("    None. The navigation may itself be JavaScript-driven,")
            print("    in which case open the site and copy the URL by hand.")
    finally:
        try:
            driver.quit()
        except Exception:
            pass


def fetch_json(url: str, from_page: str, wait: int = 8) -> None:
    """
    Fetches a JSON endpoint from inside the page, so cookies, referer and
    any origin check match what the application itself sends. Several of
    these portals reject the same request made directly.
    """
    driver = _build_driver()
    try:
        driver.get(from_page)
        time.sleep(wait)
        driver.set_script_timeout(40)
        body = driver.execute_async_script("""
            const done = arguments[arguments.length - 1];
            fetch(arguments[0]).then(r => r.text())
              .then(t => done(t.slice(0, 6000)))
              .catch(e => done('fetch failed: ' + e));
        """, url)
        print(f"\n  {url}\n")
        print("  " + "\n  ".join(body.splitlines()[:60]))
    finally:
        try:
            driver.quit()
        except Exception:
            pass


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Find the API calls a portal's page makes")
    parser.add_argument("portal", nargs="?", default="cbic",
                        help=f"one of {', '.join(KNOWN)}")
    parser.add_argument("--url", help="inspect this URL instead")
    parser.add_argument("--body", action="store_true",
                        help="also print a sample response body")
    parser.add_argument("--wait", type=int, default=12,
                        help="seconds to wait for the app to fetch (default 12)")
    parser.add_argument("--links", action="store_true",
                        help="list the listing-shaped links on the page "
                             "instead of watching network traffic")
    parser.add_argument("--fetch", metavar="API_URL",
                        help="fetch this JSON endpoint from inside the page")
    args = parser.parse_args()

    urls = [args.url] if args.url else KNOWN.get(args.portal.lower())
    if not urls:
        print(f"unknown portal '{args.portal}'. options: {', '.join(KNOWN)}")
        return

    if args.fetch:
        fetch_json(args.fetch, urls[0], wait=max(args.wait // 2, 5))
        return

    print("=" * 74)
    print("  link discovery" if args.links else "  network inspection")
    print("=" * 74)

    if args.links:
        # The navigation lives on the home page, not on a 404.
        home = HOMEPAGES.get(args.portal.lower())
        for url in ([args.url] if args.url else [home] if home else urls):
            discover_links(url, wait=max(args.wait // 2, 5))
        print()
        return

    found = []
    for url in urls:
        found += inspect(url, show_body=args.body, wait=args.wait)

    print("\n" + "=" * 74)
    if found:
        print(f"  {len(found)} data endpoint(s) found.")
        print("  If one of these returns the circular list, the scraper should")
        print("  call it directly rather than rendering the page.")
    else:
        print("  No data endpoints found. The listing may need a click, or a")
        print("  year or category to be selected, before the app fetches.")
    print()


if __name__ == "__main__":
    main()