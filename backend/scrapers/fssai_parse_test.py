"""
Tests for fssai_parse, run with:  python scrapers/fssai_parse_test.py

The point of these is not that they match FSSAI's current markup, which none
of us can see from here. It is that the parser extracts the same entries from
several genuinely different layouts, so that when FSSAI changes its markup
again the scraper keeps working instead of silently returning zero.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from scrapers.fssai_parse import (  # noqa: E402
    normalise_date, is_document_link, parse_listing, summarise_parse,
)

passed = 0


def check(name, fn):
    global passed
    try:
        fn()
        print(f"  ok    {name}")
        passed += 1
    except AssertionError as e:
        print(f"  FAIL  {name}\n        {e}")
        sys.exit(1)
    except Exception as e:  # noqa: BLE001
        print(f"  ERROR {name}\n        {type(e).__name__}: {e}")
        sys.exit(1)


TITLE_A = "Food Safety and Standards (Labelling and Display) Amendment Regulations 2026"
TITLE_B = "Direction regarding operationalisation of standards for millet based foods"

# ---------------------------------------------------------------- layouts ---

# 1. The OLD layout: diamond bullets with an inline upload date.
LAYOUT_BULLETS = f"""
<html><body><div class="content">
  <p>April 2026</p>
  <p>&#9830; {TITLE_A} [Uploaded on : 13-04-2026]
     <a href="/upload/notifications/labelling-2026.pdf">Download [0.73 MB]</a></p>
  <p>&#9830; {TITLE_B} [Uploaded on : 02-04-2026]
     <a href="/upload/notifications/millet-2026.pdf">Download [1.10 MB]</a></p>
</div></body></html>
"""

# 2. A TABLE layout, where the title sits in one cell and the link in another.
LAYOUT_TABLE = f"""
<html><body>
<nav><a href="/upload/brochure.pdf">Our citizen charter</a></nav>
<table class="table">
  <thead><tr><th>S.No</th><th>Subject</th><th>Date</th><th>Download</th></tr></thead>
  <tbody>
    <tr><td>1</td><td>{TITLE_A}</td><td>13-04-2026</td>
        <td><a href="/upload/notifications/labelling-2026.pdf">PDF</a></td></tr>
    <tr><td>2</td><td>{TITLE_B}</td><td>02/04/2026</td>
        <td><a href="/upload/notifications/millet-2026.pdf">View</a></td></tr>
  </tbody>
</table>
</body></html>
"""

# 3. A CARD layout of nested divs, dates written long-form.
LAYOUT_CARDS = f"""
<html><body><main>
  <div class="notification-card">
    <h3 class="card-title">{TITLE_A}</h3>
    <span class="card-date">13 April 2026</span>
    <a class="btn" href="https://fssai.gov.in/upload/notifications/labelling-2026.pdf">Download</a>
  </div>
  <div class="notification-card">
    <h3 class="card-title">{TITLE_B}</h3>
    <span class="card-date">2 Apr 2026</span>
    <a class="btn" href="/upload/notifications/millet-2026.pdf">Download</a>
  </div>
</main></body></html>
"""

# 4. A LIST layout where the descriptive text is the link itself.
LAYOUT_LINKTEXT = f"""
<html><body><ul class="notif-list">
  <li><a href="/view-gazette.php?id=101">{TITLE_A}</a> <em>(13-04-2026)</em></li>
  <li><a href="/view-gazette.php?id=102">{TITLE_B}</a> <em>(02-04-2026)</em></li>
</ul></body></html>
"""

ALL_LAYOUTS = {
    "diamond bullets (old site)": LAYOUT_BULLETS,
    "table with separate cells": LAYOUT_TABLE,
    "cards of nested divs": LAYOUT_CARDS,
    "descriptive link text": LAYOUT_LINKTEXT,
}

# ------------------------------------------------------------------ tests ---

print("\ndate normalisation")
check("parses DD-MM-YYYY", lambda: (
    _ := normalise_date("[Uploaded on : 13-04-2026]"),
    (_ [1] == "2026-04-13") or (_ for _ in ()).throw(AssertionError(f"got {_[1]}")),
)[-1])
check("parses DD/MM/YYYY", lambda: (
    normalise_date("02/04/2026")[1] == "2026-04-02"
) or (_ for _ in ()).throw(AssertionError("slash format failed")))
check("parses '13 April 2026'", lambda: (
    normalise_date("13 April 2026")[1] == "2026-04-13"
) or (_ for _ in ()).throw(AssertionError("long format failed")))
check("parses 'April 13, 2026'", lambda: (
    normalise_date("April 13, 2026")[1] == "2026-04-13"
) or (_ for _ in ()).throw(AssertionError("US format failed")))
check("rejects an impossible date", lambda: (
    normalise_date("45-99-2026")[1] is None
) or (_ for _ in ()).throw(AssertionError("accepted month 99")))
check("returns None with no date", lambda: (
    normalise_date("no date at all here")[1] is None
) or (_ for _ in ()).throw(AssertionError("invented a date")))

print("\ndocument link detection")
check("accepts a pdf path", lambda: (
    is_document_link("/upload/notifications/x.pdf")
) or (_ for _ in ()).throw(AssertionError("rejected a pdf")))
check("accepts a pdf with a query string", lambda: (
    is_document_link("/getfile.pdf?id=9")
) or (_ for _ in ()).throw(AssertionError("rejected pdf with query")))
check("accepts the gazette viewer", lambda: (
    is_document_link("/view-gazette.php?pages=3")
) or (_ for _ in ()).throw(AssertionError("rejected gazette viewer")))
check("rejects navigation and anchors", lambda: (
    not any(is_document_link(h) for h in
            ("#top", "javascript:void(0)", "/about-us.php", "mailto:a@b.com", ""))
) or (_ for _ in ()).throw(AssertionError("accepted a non-document link")))

print("\nthe same two notifications, four different layouts")
for name, html in ALL_LAYOUTS.items():
    def _test(html=html, name=name):
        items = parse_listing(html)
        assert len(items) == 2, f"{name}: expected 2 items, got {len(items)}"

        titles = [i.title for i in items]
        assert any(TITLE_A[:40] in t for t in titles), \
            f"{name}: first title not found, got {titles}"
        assert any(TITLE_B[:40] in t for t in titles), \
            f"{name}: second title not found, got {titles}"

        for item in items:
            assert item.url.startswith("http"), f"{name}: url not absolute: {item.url}"
            assert item.iso_date, f"{name}: no date for {item.title[:40]}"
            assert "Download" not in item.title, \
                f"{name}: action word leaked into title: {item.title!r}"
            assert "[0.73 MB]" not in item.title, f"{name}: size leaked into title"
            assert "Uploaded on" not in item.title, f"{name}: date tag leaked into title"

        dates = sorted(i.iso_date for i in items)
        assert dates == ["2026-04-02", "2026-04-13"], f"{name}: dates were {dates}"

    check(name, _test)

print("\nrobustness")
check("navigation links are excluded", lambda: (
    all("citizen charter" not in i.title.lower() for i in parse_listing(LAYOUT_TABLE))
) or (_ for _ in ()).throw(AssertionError("picked up a nav link")))
check("an empty page yields nothing rather than erroring", lambda: (
    parse_listing("") == [] and parse_listing("<html><body></body></html>") == []
) or (_ for _ in ()).throw(AssertionError("empty page misbehaved")))
check("a page with no documents yields nothing", lambda: (
    parse_listing("<html><body><p>Website under maintenance</p></body></html>") == []
) or (_ for _ in ()).throw(AssertionError("invented items")))


def _shell():
    # This is what the live site currently returns to a plain HTTP request:
    # a title and a viewport tag and nothing else. It must yield zero items
    # AND that must be distinguishable from a parser failure, which is what
    # the caller checks by looking at whether any document links existed.
    shell = ('<html><head><meta name="viewport" content="width=device-width">'
             '<title>FSSAI</title></head><body><ul><li></li><li></li>'
             '<li></li><li></li></ul></body></html>')
    items = parse_listing(shell)
    assert items == [], f"shell page produced {len(items)} items"


check("the empty shell the live site returns yields nothing", _shell)

check("duplicate links collapse to one entry", lambda: (
    len(parse_listing(f'''<html><body><table>
      <tr><td>{TITLE_A}</td><td>13-04-2026</td>
          <td><a href="/upload/x.pdf">EN</a><a href="/upload/x.pdf#page=1">HI</a></td></tr>
    </table></body></html>''')) == 1
) or (_ for _ in ()).throw(AssertionError("did not de-duplicate")))

check("an item with no date is still returned", lambda: (
    len(parse_listing(f'<html><body><li>{TITLE_A} '
                      f'<a href="/upload/x.pdf">PDF</a></li></body></html>')) == 1
) or (_ for _ in ()).throw(AssertionError("dropped an undated item")))


def _serial_stripped():
    items = parse_listing(LAYOUT_TABLE)
    bad = [i.title for i in items if i.title[:1].isdigit()]
    assert not bad, f"serial number leaked into title: {bad}"


check("a leading serial number is stripped from the title", _serial_stripped)


def _leading_year_survives():
    # "2026 Amendment ..." starts with digits but they are part of the title,
    # not a serial number. Stripping them would corrupt real titles.
    html = ('<html><body><li>2026 Amendment to the food safety regulations '
            '<a href="/upload/x.pdf">PDF</a></li></body></html>')
    titles = [i.title for i in parse_listing(html)]
    assert titles == ["2026 Amendment to the food safety regulations"], \
        f"stripped a real leading year: {titles}"


check("a title legitimately starting with a year survives", _leading_year_survives)


# ---------------------------------------------- the real live page ----------
# Captured 11 Sep 2026 from the rebuilt FSSAI site via headless Chrome. This
# is the regression test that matters: the four layouts above were guesses,
# this is what the site actually serves. Before the fix it produced
# "div-text=1, link-text=1, none=9", i.e. nine titles reading just "PDF".

LIVE_FIXTURE = Path(__file__).parent / "fixtures" / "fssai_live_2026-09.html"


def _live_page():
    assert LIVE_FIXTURE.exists(), f"fixture missing at {LIVE_FIXTURE}"
    items = parse_listing(LIVE_FIXTURE.read_text(encoding="utf-8"))

    # Ten rows on the page; the eleventh document is an attachment of row 3.
    assert len(items) == 10, f"expected 10 entries, got {len(items)}"

    # Every title must be real text, never the link's label.
    for item in items:
        assert item.title not in ("PDF", "Download", "View"), \
            f"title fell back to the link label: {item.title!r}"
        assert len(item.title) > 20, f"title too short: {item.title!r}"
        assert item.iso_date, f"no date for {item.title[:40]}"
        assert item.url.startswith("https://fssai.gov.in/docs/"), \
            f"unexpected url: {item.url}"

    # Spot-check the first and last against the page.
    assert items[0].title == "Gazette Notification of Central Food Safety Officer", \
        f"first title was {items[0].title!r}"
    assert items[0].iso_date == "2026-09-09"
    assert items[-1].title.startswith("Final FSS (Vegan Foods) amendment Regulations, 2026")
    assert items[-1].iso_date == "2026-06-03"


check("the live FSSAI page yields 10 entries with real titles", _live_page)


def _live_attachment_grouped():
    items = parse_listing(LIVE_FIXTURE.read_text(encoding="utf-8"))
    # Row 3 carries the notification plus a comment-submission form. Those
    # are one obligation, not two, so the form is an attachment.
    row3 = [i for i in items if i.title.startswith("Draft Food Safety")]
    assert len(row3) == 1, f"row 3 produced {len(row3)} entries"
    assert len(row3[0].extra_urls) == 1, \
        f"attachment not grouped: {row3[0].extra_urls}"
    assert "format" in row3[0].extra_urls[0].lower()

    # And the form must not appear as an entry of its own.
    stray = [i for i in items
             if i.title.lower().startswith("format for submitting")]
    assert not stray, "the comment form got its own entry"


check("a multi-attachment row becomes one entry", _live_attachment_grouped)


def _live_urls_encoded():
    items = parse_listing(LIVE_FIXTURE.read_text(encoding="utf-8"))
    # FSSAI filenames contain spaces and commas. An unencoded URL cannot be
    # fetched later and cannot go into a href.
    for item in items:
        assert " " not in item.url, f"unencoded space in {item.url}"
        assert item.url.startswith("https://"), item.url
    with_spaces = [i for i in items if "%20" in i.url]
    assert with_spaces, "expected at least one encoded filename"


check("document URLs are percent-encoded", _live_urls_encoded)


def _live_hash_prefix():
    # Several filenames carry a 13-character cache-busting hash. Titles come
    # from the page here, so this only matters for the filename fallback,
    # but the fallback must strip it.
    from scrapers.fssai_parse import _title_from_url
    got = _title_from_url("/docs/food-law/notice-comment/6a59b75458dd9Notification dated 13.07.2026.pdf")
    assert got == "Notification dated 13.07.2026", f"got {got!r}"
    kept = _title_from_url("/docs/x/Final Food Safety and Standards (Packaging) Regulations.pdf")
    assert kept.startswith("Final Food Safety"), f"got {kept!r}"


check("the filename fallback strips FSSAI's hash prefix", _live_hash_prefix)

print("\nshared document-URL matching")


def _document_urls_across_portals():
    from scrapers.listing_parse import is_fetchable_document as f
    cases = [
        ("https://fssai.gov.in/docs/food-law/Notification.pdf?csrt=30719", True,
         "FSSAI appends a CSRF token, so a suffix test fails"),
        ("https://www.mca.gov.in/bin/dms/getdocument?doc=AOC4-2026.pdf", True,
         "MCA names the document in the query, not the path"),
        ("https://www.cbic.gov.in/htdocs-cbec/gst/circular-212.pdf", True,
         "the straightforward case still works"),
        ("https://www.mca.gov.in/notifications-tender/notifications.html", False,
         "a listing page is not a document"),
        ("https://taxinformation.cbic.gov.in/content-page/explore-circular", False,
         "nor is an SPA route"),
    ]
    for url, expected, why in cases:
        assert f(url) == expected, f"{why}: {url}"


check("document URLs are recognised across all three portals",
      _document_urls_across_portals)


print(f"\n{passed} checks passed\n")

print("what each layout produced:")
for name, html in ALL_LAYOUTS.items():
    items = parse_listing(html)
    print(f"  {name:28} {summarise_parse(items)}")
    for item in items:
        print(f"      {item.iso_date}  {item.title[:62]}")
print()
