"""
diagnose_scraper.py — find out why a scraper returned zero items.

A scraper reporting "0 items found" has three quite different possible
causes, and they need different fixes:

  1. The request never succeeded (403, 404, timeout, bot blocking).
     Fix: headers, session cookies, or a different URL.
  2. The request succeeded but the page is built by JavaScript, so the HTML
     we receive has no content in it.
     Fix: Selenium for that portal.
  3. The request succeeded and the content is there, but the page structure
     changed, so our selectors match nothing.
     Fix: update the parser.

This script distinguishes them. It fetches each page a scraper targets and
reports the status code, the page size, whether the markers our parsers look
for are present, and how many PDF links exist. It saves each page to
diagnostics/ so the HTML can be read directly.

Usage
    python diagnose_scraper.py fssai
    python diagnose_scraper.py mca
    python diagnose_scraper.py all
"""
import re
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).parent
sys.path.insert(0, str(BACKEND_DIR))

OUT_DIR = BACKEND_DIR / "diagnostics"

# The listing pages each scraper depends on.
# These must stay in step with each scraper's own listing URLs. A
# diagnostic that probes a page the scraper no longer fetches reports on
# something nobody is running: the FSSAI entries below were /cms/*.php long
# after the scraper had moved to /food-law/notifications, so the diagnostic
# kept confirming a failure that had already been fixed.
TARGETS = {
    "fssai": [
        ("Notifications", "https://fssai.gov.in/food-law/notifications"),
        ("Legacy notice-for-comments",
         "https://www.fssai.gov.in/cms/notice-for-comments.php"),
    ],
    "mca": [
        ("Notifications",
         "https://www.mca.gov.in/content/mca/global/en/notifications-tender/"
         "notifications.html"),
        ("Circulars",
         "https://www.mca.gov.in/content/mca/global/en/notifications-tender/"
         "circulars.html"),
        ("MCA home", "https://www.mca.gov.in/"),
    ],
    "cbic": [
        ("GST circulars",
         "https://taxinformation.cbic.gov.in/content-page/explore-circular"),
        ("GST notifications",
         "https://taxinformation.cbic.gov.in/content-page/explore-notification"),
        ("Legacy CGST circulars",
         "https://www.cbic.gov.in/htdocs-cbec/gst/cgst-circular"),
    ],
    "gst": [
        ("GST notifications", "https://www.gst.gov.in/newsandupdates"),
    ],
}

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


def looks_js_rendered(html: str) -> bool:
    """A page whose body is mostly script tags is almost certainly JS-built."""
    scripts = len(re.findall(r"<script", html, re.I))
    text_len = len(re.sub(r"<[^>]+>", " ", html).strip())
    return scripts > 10 and text_len < 3000


def probe(label: str, url: str, use_browser: bool = False) -> dict:
    import requests

    print(f"\n  {label}")
    print(f"  {url}")

    status = None
    html = ""
    via = "http"

    try:
        res = requests.get(url, headers=HEADERS, timeout=30,
                           allow_redirects=True)
        status = res.status_code
        html = res.text
        print(f"    HTTP {status}, {len(html):,} bytes")
        if res.url != url:
            print(f"    redirected to: {res.url}")
    except Exception as exc:
        print(f"    HTTP failed: {type(exc).__name__}: {exc}")
        if "CERTIFICATE_VERIFY_FAILED" in str(exc):
            print("    -> the server sends an incomplete certificate chain.")
            print("       A browser repairs this itself; Python cannot. Fix:")
            print("         pip install truststore")
            print("       which makes Python use the OS trust store. The")
            print("       scrapers already do this, so this failure may not")
            print("       affect them.")

    # A 403 or an SSL failure here does not mean the portal is unreachable:
    # it means it is unreachable THIS WAY. MCA refuses non-browser clients
    # outright, which is the whole reason its scraper drives Chrome. A
    # diagnostic that stops at the HTTP layer would report "0 of 2 pages
    # reachable" for a portal the scraper reads fine, which is worse than
    # no diagnostic at all.
    if use_browser and (status != 200 or not html):
        print(f"    retrying with headless Chrome, since HTTP "
              f"{'failed' if status is None else status} ...")
        try:
            from scrapers.browser import quit_quietly, render, start_browser
            driver = start_browser(label)
            try:
                html = render(driver, url, timeout=30)
                via = "browser"
                print(f"    browser: {len(html):,} bytes")
            finally:
                quit_quietly(driver)
        except Exception as exc:
            print(f"    browser also failed: {type(exc).__name__}: {exc}")

    if not html:
        print("    -> cause 1: nothing was retrieved by any method")
        return {"label": label, "ok": False, "status": status}

    if via == "http" and status != 200:
        print(f"    -> cause 1: server refused ({status}). Re-run with "
              f"--browser to test whether Chrome gets through.")
        return {"label": label, "ok": False, "status": status}

    # What our parsers look for.
    diamonds = html.count("♦") + html.count("&#9830;")
    uploaded = len(re.findall(r"Uploaded\s+on", html, re.I))
    pdf_links = re.findall(r'href="([^"]+\.pdf[^"]*)"', html, re.I)
    tables = len(re.findall(r"<table", html, re.I))
    rows = len(re.findall(r"<tr", html, re.I))
    list_items = len(re.findall(r"<li", html, re.I))
    dates = len(re.findall(r"\d{2}[-/]\d{2}[-/]\d{4}", html))

    print(f"    diamond bullets (what the parser needs) : {diamonds}")
    print(f"    'Uploaded on' labels                    : {uploaded}")
    print(f"    PDF links                               : {len(pdf_links)}")
    print(f"    tables / rows / list items              : {tables} / {rows} / {list_items}")
    print(f"    date-shaped strings                     : {dates}")

    OUT_DIR.mkdir(exist_ok=True)
    safe = re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")
    path = OUT_DIR / f"{safe}.html"
    path.write_text(html, encoding="utf-8", errors="replace")
    print(f"    saved: {path.relative_to(BACKEND_DIR)}")

    # Interpret.
    if looks_js_rendered(html):
        print("    -> cause 2: page appears to be built by JavaScript")
        print("       the HTML has almost no text, so BeautifulSoup cannot help")
    elif diamonds == 0 and len(pdf_links) > 0:
        print("    -> cause 3: content IS here, but the layout changed")
        print("       no diamond bullets, yet PDF links are present, so the")
        print("       parser should find documents via the links instead")
        for link in pdf_links[:5]:
            print(f"         {link[:100]}")
    elif diamonds == 0 and len(pdf_links) == 0 and rows > 5:
        print("    -> cause 3: content may be in a table now, not a bullet list")
    elif diamonds > 0:
        print("    -> markers present; the parser should be matching")
        print("       check MAX_PAGES and the PDF-link lookup instead")
    else:
        print("    -> no recognisable document markers on this page at all")
        print("       the URL itself may have moved; open it in a browser")

    return {
        "label": label,
        "ok": True,
        "diamonds": diamonds,
        "pdf_links": len(pdf_links),
        "rows": rows,
        "js": looks_js_rendered(html),
    }


def main() -> None:
    use_browser = "--browser" in sys.argv
    which = (sys.argv[1] if len(sys.argv) > 1 else "fssai").lower()
    if which == "all":
        targets = [(k, v) for k, vs in TARGETS.items() for v in vs]
        groups = {k: TARGETS[k] for k in TARGETS}
    elif which in TARGETS:
        groups = {which: TARGETS[which]}
    else:
        print(f"unknown portal '{which}'. options: {', '.join(TARGETS)}, all")
        return

    print("=" * 74)
    print("  Normify scraper diagnostics")
    print("=" * 74)

    try:
        from scrapers.base_scraper import TRUSTSTORE_ACTIVE
    except Exception:
        TRUSTSTORE_ACTIVE = False
    if not TRUSTSTORE_ACTIVE:
        print("\n  note: truststore is not installed, so sites that serve an")
        print("        incomplete certificate chain (cbic.gov.in) will fail")
        print("        here. Fix with: pip install truststore")
    if use_browser:
        print("\n  browser fallback is ON: pages that refuse an HTTP client")
        print("  will be retried with headless Chrome.")

    results = []
    for portal, pages in groups.items():
        print(f"\n[{portal.upper()}]")
        for label, url in pages:
            results.append(probe(label, url, use_browser))

    print("\n" + "=" * 74)
    reachable = [r for r in results if r.get("ok")]
    print(f"  {len(reachable)} of {len(results)} pages reachable")
    if reachable:
        total_pdfs = sum(r.get("pdf_links", 0) for r in reachable)
        total_diamonds = sum(r.get("diamonds", 0) for r in reachable)
        print(f"  PDF links found across all pages : {total_pdfs}")
        print(f"  diamond bullets found            : {total_diamonds}")
        if total_pdfs and not total_diamonds:
            print("\n  Verdict: the documents are reachable, the parser is")
            print("  looking for the wrong thing. This is fixable.")
        elif any(r.get("js") for r in reachable):
            print("\n  Verdict: at least one page needs a real browser.")
        elif not total_pdfs:
            print("\n  Verdict: no documents on these URLs. They have moved.")
    print("=" * 74)
    print(f"\n  Saved HTML is in {OUT_DIR.name}/ if you want to look.\n")


if __name__ == "__main__":
    main()