"""
diagnose_pdf.py — why did PDF text extraction return nothing?

`[FSSAI] extracted text from 0/30` is the symptom this exists for. The
scraper found 30 documents, downloaded each one and got no text back, and it
said so without saying why. There are four different causes behind that one
line and they need different fixes:

  blocked        the portal refuses a plain HTTP request for the file, even
                 though a browser gets it. Fix: send browser headers, or
                 fetch the file through Selenium alongside the listing.
  not a pdf      the link goes to an HTML viewer page, not the file. Fix:
                 follow it and take the real document link.
  scanned        the PDF is page images with no text layer. This is the
                 common case for gazette notifications, which are scans of
                 the printed Gazette. Fix: OCR, or accept the title as the
                 only text. No amount of parser work extracts text that is
                 not in the file.
  empty          the download worked and the file has a text layer, but
                 extraction still produced nothing. Fix: a parser problem
                 worth looking at directly.

Nothing downstream is broken while this is failing: classification and the
rule engine work from the title, which is why the dashboard looks healthy.
What is lost is the body text, which is what "Explain this for my business"
summarises. So this is a quality ceiling, not an outage, and worth knowing
the cause of before spending effort on it.

Usage
    python diagnose_pdf.py                 # 8 most recent FSSAI documents
    python diagnose_pdf.py --portal CBIC
    python diagnose_pdf.py --limit 15
    python diagnose_pdf.py --url https://fssai.gov.in/docs/....pdf
"""
from __future__ import annotations

import argparse
import io
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).parent
sys.path.insert(0, str(BACKEND_DIR))

import requests  # noqa: E402
from sqlalchemy import select  # noqa: E402

from db import SessionLocal, init_db  # noqa: E402
from models import Policy  # noqa: E402

# The scraper's own headers. A portal that serves a browser and refuses this
# is telling us something specific, so it matters that these match.
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Accept": "application/pdf,text/html;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-IN,en;q=0.9",
}

TIMEOUT = 30


def check_one(url: str) -> dict:
    """Downloads one document and reports what came back, in detail."""
    out = {
        "url": url,
        "status": None,
        "content_type": "",
        "bytes": 0,
        "is_pdf_bytes": False,
        "pages": 0,
        "pages_with_text": 0,
        "chars": 0,
        "verdict": "",
        "note": "",
    }

    try:
        resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
    except Exception as exc:  # noqa: BLE001
        out["verdict"] = "blocked"
        out["note"] = f"{type(exc).__name__}: {exc}"
        return out

    out["status"] = resp.status_code
    out["content_type"] = resp.headers.get("Content-Type", "")
    body = resp.content
    out["bytes"] = len(body)

    if resp.status_code != 200:
        out["verdict"] = "blocked"
        out["note"] = f"HTTP {resp.status_code}"
        return out

    # The magic number, not the declared type. Some portals serve PDFs as
    # application/octet-stream, and some serve an HTML error page with a
    # 200 and a PDF content-type.
    out["is_pdf_bytes"] = body[:5] == b"%PDF-"

    if not out["is_pdf_bytes"]:
        head = body[:400].decode("utf-8", errors="replace").lower()
        out["verdict"] = "not a pdf"
        if "<html" in head or "<!doctype" in head:
            out["note"] = "an HTML page was returned, not a file"
            if "captcha" in head or "denied" in head or "forbidden" in head:
                out["verdict"] = "blocked"
                out["note"] = "an HTML block or captcha page"
        else:
            out["note"] = f"starts with {body[:12]!r}"
        return out

    try:
        import pdfplumber
    except ImportError:
        out["verdict"] = "empty"
        out["note"] = "pdfplumber is not installed, so nothing could parse it"
        return out

    try:
        with pdfplumber.open(io.BytesIO(body)) as pdf:
            pages = pdf.pages[:12]
            out["pages"] = len(pdf.pages)
            texts = []
            for page in pages:
                text = (page.extract_text() or "").strip()
                if text:
                    out["pages_with_text"] += 1
                    texts.append(text)
            out["chars"] = len(" ".join(texts))
    except Exception as exc:  # noqa: BLE001
        out["verdict"] = "empty"
        out["note"] = f"pdfplumber failed: {type(exc).__name__}: {exc}"
        return out

    if out["chars"] >= 200:
        out["verdict"] = "ok"
        out["note"] = f"{out['chars']:,} characters from " \
                      f"{out['pages_with_text']}/{len(pages)} pages read"
    elif out["chars"] > 0:
        out["verdict"] = "scanned"
        out["note"] = (f"only {out['chars']} characters, probably a scan with "
                       f"a stray text layer (a stamp or a header)")
    else:
        out["verdict"] = "scanned"
        out["note"] = (f"{out['pages']} pages, no text layer at all. "
                       f"This is page images; it needs OCR.")
    return out


def pick_urls(portal: str, limit: int) -> list[str]:
    init_db()
    session = SessionLocal()
    try:
        rows = list(session.scalars(
            select(Policy)
            .where(Policy.portal == portal.upper())
            .where(Policy.provenance == "scraped")
            .order_by(Policy.published_at.desc().nullslast())
            .limit(limit)
        ))
        return [r.source_url for r in rows if r.source_url]
    finally:
        session.close()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Find out why PDF text extraction returned nothing")
    parser.add_argument("--portal", default="FSSAI")
    parser.add_argument("--limit", type=int, default=8)
    parser.add_argument("--url", help="check one URL instead of the database")
    args = parser.parse_args()

    if args.url:
        urls = [args.url]
    else:
        urls = pick_urls(args.portal, args.limit)
        if not urls:
            print(f"\nno scraped {args.portal.upper()} documents in the "
                  f"database. Run a crawl first.\n")
            return
        print(f"\nchecking {len(urls)} most recent {args.portal.upper()} "
              f"documents\n")

    results = []
    for index, url in enumerate(urls, 1):
        name = url.rsplit("/", 1)[-1][:52]
        print(f"  {index:>2}. {name}")
        result = check_one(url)
        results.append(result)
        print(f"      {result['verdict']:<10} {result['bytes']:>9,} bytes  "
              f"{result['content_type'][:28]}")
        print(f"      {result['note']}")

    counts: dict[str, int] = {}
    for r in results:
        counts[r["verdict"]] = counts.get(r["verdict"], 0) + 1

    print("\n" + "-" * 62)
    print("verdict")
    for verdict, count in sorted(counts.items(), key=lambda kv: -kv[1]):
        print(f"  {verdict:<12} {count:>3}")

    dominant = max(counts, key=counts.get)  # type: ignore[arg-type]
    print()
    if dominant == "ok":
        print("  Extraction works on these. If the scraper still reported 0,")
        print("  the problem is in the scraper's own call path rather than in")
        print("  the documents: check the url filter in _enrich().")
    elif dominant == "scanned":
        print("  These are scans. There is no text in the files to extract,")
        print("  so no parser change will help. The options are OCR")
        print("  (pytesseract plus poppler, roughly 2 to 5 seconds a page) or")
        print("  accepting the title as the document's only text. Titles are")
        print("  already enough for classification and for the rule engine,")
        print("  so the second option costs only summary quality.")
    elif dominant == "blocked":
        print("  The portal serves a browser but refuses this client. Fetch")
        print("  the files through the Selenium session that already loaded")
        print("  the listing, so they arrive with the same cookies.")
    elif dominant == "not a pdf":
        print("  The stored links point at viewer pages rather than files.")
        print("  The parser should follow one level further to the real")
        print("  document link.")
    else:
        print("  The downloads worked and the files have text, but parsing")
        print("  produced nothing. Look at pdfplumber's output directly.")
    print()


if __name__ == "__main__":
    main()