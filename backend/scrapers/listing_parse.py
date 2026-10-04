"""
listing_parse.py — layout-agnostic extraction of notification entries from a
rendered government listing page.

Written for FSSAI and then found to be portal-agnostic, which is why it lives
here rather than in one scraper. Nothing in it keys on a class name, a table
shape or a CSS selector: it starts from the document links on the page and
walks outward to find the title and date that belong to each one. That is the
property that matters, because these portals are redesigned without notice
and a selector-based parser dies silently when they are. FSSAI moved to a
React app and the old parser returned zero items while reporting success.

Each scraper supplies its own base_url and its own way of getting rendered
HTML; everything after that is shared.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import quote, unquote, urljoin, urlparse

try:
    from bs4 import BeautifulSoup, Tag
except ImportError as exc:  # pragma: no cover
    raise ImportError("fssai_parse needs beautifulsoup4") from exc


# A link is a document link if its path looks like a file we can read, or if
# it goes through one of FSSAI's document viewer endpoints.
_DOC_PATTERNS = (
    re.compile(r"\.pdf(\?|$)", re.I),
    re.compile(r"/upload/", re.I),
    re.compile(r"/docs/", re.I),
    re.compile(r"view-gazette", re.I),
    re.compile(r"view-pdf", re.I),
    re.compile(r"/notification[s]?/.*\.(pdf|doc|docx)", re.I),
)

# Link text that describes the action rather than the document, so it must
# never be used as a title.
_ACTION_WORDS = re.compile(
    r"^\s*(download|view|click here|open|pdf|read more|details?|here|"
    r"\[?\d+(\.\d+)?\s*(kb|mb)\]?|english|hindi)\s*$",
    re.I,
)

_DATE_PATTERNS = (
    # 13-04-2026, 13/04/2026, 13.04.2026
    re.compile(r"\b(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})\b"),
    # 13 April 2026, 13 Apr 2026
    re.compile(
        r"\b(\d{1,2})\s+"
        r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+"
        r"(\d{4})\b",
        re.I,
    ),
    # April 13, 2026
    re.compile(
        r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+"
        r"(\d{1,2}),?\s+(\d{4})\b",
        re.I,
    ),
)

_MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}

# Boilerplate that appears on every page and is never a notification title.
_BOILERPLATE = re.compile(
    r"^\s*(home|about|contact|sitemap|screen reader|skip to|search|login|"
    r"feedback|disclaimer|privacy policy|terms|faq|rti|tenders?|careers?|"
    r"archive|next|previous|first|last|\d+)\s*$",
    re.I,
)


@dataclass
class ParsedItem:
    title: str
    url: str
    date_str: str
    iso_date: str | None
    strategy: str
    # Attachments listed alongside the primary document in the same entry:
    # comment-submission forms, annexures, Hindi versions.
    extra_urls: list[str] = field(default_factory=list)

    def __repr__(self) -> str:  # pragma: no cover
        return f"ParsedItem({self.title[:48]!r}, {self.date_str!r})"


def normalise_date(text: str) -> tuple[str, str | None]:
    """
    Returns (matched_text, iso_date). iso_date is None when no date is found
    or the components do not form a real date.
    """
    if not text:
        return "", None

    for pattern in _DATE_PATTERNS:
        m = pattern.search(text)
        if not m:
            continue
        groups = m.groups()
        try:
            if pattern is _DATE_PATTERNS[0]:
                day, month, year = int(groups[0]), int(groups[1]), int(groups[2])
            elif pattern is _DATE_PATTERNS[1]:
                day = int(groups[0])
                month = _MONTHS[groups[1][:3].lower()]
                year = int(groups[2])
            else:
                month = _MONTHS[groups[0][:3].lower()]
                day = int(groups[1])
                year = int(groups[2])

            if not (1 <= month <= 12 and 1 <= day <= 31 and 1900 <= year <= 2100):
                continue
            return m.group(0), f"{year:04d}-{month:02d}-{day:02d}"
        except (ValueError, KeyError):
            continue

    return "", None


def is_document_link(href: str) -> bool:
    if not href:
        return False
    href = href.strip()
    if href.startswith(("#", "javascript:", "mailto:", "tel:")):
        return False
    return any(p.search(href) for p in _DOC_PATTERNS)


def _clean(text: str) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    # Strip the diamond bullet and the size annotation the old layout used.
    text = text.replace("♦", "").replace("◆", "")
    text = re.sub(r"\[\s*\d+(\.\d+)?\s*(kb|mb)\s*\]", "", text, flags=re.I)
    text = re.sub(r"\[\s*uploaded\s+on\s*:?.*?\]", "", text, flags=re.I)
    return text.strip(" •-|:–—")


def _usable_title(text: str) -> bool:
    text = _clean(text)
    if len(text) < 12:
        return False
    if _ACTION_WORDS.match(text) or _BOILERPLATE.match(text):
        return False
    # A "title" that is mostly digits is a date or a serial number.
    letters = sum(c.isalpha() for c in text)
    return letters >= max(8, len(text) * 0.4)


_HEADING_TAGS = ("h1", "h2", "h3", "h4", "h5", "h6", "strong", "b")


def _strip_dates(text: str) -> str:
    """
    Removes date strings and a leading serial number from a title.

    The date is captured separately and card layouts keep it in a sibling
    element, so it otherwise trails the title as noise. Table layouts put an
    S.No in the first cell, which ends up glued to the front of the title
    when the row's text is read as a whole.
    """
    for pattern in _DATE_PATTERNS:
        text = pattern.sub(" ", text)
    text = re.sub(r"\((\s*)\)", " ", text)
    text = _clean(text)
    # A leading serial number, only when real text follows it.
    #
    # Capped at three digits deliberately. Four digits is a year, and plenty
    # of real titles open with one ("2026 Amendment to ..."), so stripping
    # those would corrupt the title rather than tidy it. A serial with
    # punctuation after it ("1.", "2)") is unambiguous at any length.
    text = re.sub(r"^\d{1,3}\s*[.)\]]\s+(?=\S{3,})", "", text)
    text = re.sub(r"^\d{1,3}\s+(?=\S{3,})", "", text)
    return _clean(text)


def _heading_inside(container: Tag) -> str:
    """A heading within one entry's container is the most reliable title."""
    for tag_name in _HEADING_TAGS:
        node = container.find(tag_name)
        if node is None:
            continue
        text = _strip_dates(_clean(node.get_text(" ")))
        if _usable_title(text):
            return text
    # A class name that says "title" is nearly as good.
    node = container.find(class_=re.compile(r"title|subject|heading", re.I))
    if isinstance(node, Tag):
        text = _strip_dates(_clean(node.get_text(" ")))
        if _usable_title(text):
            return text
    return ""


def _container_text(container: Tag) -> str:
    """
    The container's own descriptive text, with every link label removed.

    Removing *all* anchor text, not just the current link's, is what makes
    multi-attachment rows work. An FSSAI entry can carry three links (the
    notification, a comment-submission form, and an "Online Comments" button),
    and leaving the other two labels in place appended
    "Format for submitting the comments and suggestions Online Comments"
    to the title.
    """
    clone = container.get_text(" ")
    for link in container.find_all("a"):
        label = _clean(link.get_text(" "))
        if label:
            clone = clone.replace(link.get_text(" "), " ")
    return _strip_dates(_clean(clone))


# Length above which a container is a section holding several entries rather
# than one entry. FSSAI rows run to about 280 characters on the longest
# titles, and the listing body runs to thousands.
_MAX_ENTRY_TEXT = 600


def _title_from_container(anchor: Tag) -> tuple[str, str, Tag | None]:
    """
    Walks outward from a document link looking for the text that describes it.
    Returns (title, strategy_used, entry_container).

    The container is returned as well as the title because it identifies the
    entry: several links inside the same container are attachments of one
    notification, not separate notifications.

    Climbing the full ancestor chain matters. The previous version asked for
    the nearest parent of each tag type in turn, so on the live FSSAI layout
    `find_parent("div")` returned the flex wrapper holding the download
    buttons, whose only text is "PDF [0.78 MB]". Unusable, and the search
    stopped there instead of climbing one more level to the grid row that
    actually holds the title.
    """
    own = _clean(anchor.get_text(" "))

    # 1. Climb ancestors one level at a time looking for the entry container:
    #    the nearest ancestor carrying descriptive text of its own once every
    #    link label is removed. Prefer a heading inside it.
    #
    #    This runs BEFORE considering the link's own text, and that order is
    #    deliberate. An FSSAI entry can hold several links, and one of them
    #    ("Format for submitting the comments and suggestions") has
    #    descriptive text of its own. Trusting that text first gave the
    #    attachment its own entry and its own container, so it never grouped
    #    with the notification it belongs to, and the listing double-counted
    #    the obligation. The row's subject cell is the authoritative title;
    #    a link label is only a fallback.
    node: Tag | None = anchor.parent if isinstance(anchor.parent, Tag) else None
    depth = 0
    while isinstance(node, Tag) and depth < 8:
        if node.name in ("body", "html", "main"):
            break

        heading = _heading_inside(node)
        if heading:
            return heading, f"{node.name}>heading", node

        text = _container_text(node)
        if _usable_title(text) and len(text) <= _MAX_ENTRY_TEXT:
            return text, f"{node.name}-text", node

        node = node.parent if isinstance(node.parent, Tag) else None
        depth += 1

    # 2. The link's own text, when no container described it.
    if _usable_title(own):
        return _strip_dates(own), "link-text", None

    # 3. The link's own attributes.
    for attr in ("title", "aria-label"):
        value = _strip_dates(_clean(anchor.get(attr, "")))
        if _usable_title(value):
            return value, f"@{attr}", anchor.parent

    # 4. A preceding heading, for links outside any per-entry container.
    node = anchor
    for _ in range(3):
        if not isinstance(node, Tag):
            break
        for sibling in node.find_previous_siblings(limit=3):
            if not isinstance(sibling, Tag) or sibling.name not in _HEADING_TAGS:
                continue
            text = _strip_dates(_clean(sibling.get_text(" ")))
            if _usable_title(text):
                return text, "previous-heading", None
        node = node.parent if isinstance(node.parent, Tag) else None

    # 5. Nothing in the page describes this link, so fall back to its own
    #    filename. Better than "PDF", and government filenames are often
    #    the document's actual title.
    from_url = _title_from_url(anchor.get("href", ""))
    if from_url:
        return from_url, "filename", None

    return (_strip_dates(own) if own else ""), "none", None


def _title_from_url(href: str) -> str:
    """
    Derives a readable title from a document filename.

    FSSAI prefixes some filenames with a 13-character cache-busting hash,
    as in "6a59b75458dd9Notification dated 13.07.2026.pdf", which has to come
    off before the rest is usable.
    """
    if not href:
        return ""
    name = unquote(urlparse(href).path.rsplit("/", 1)[-1])
    name = re.sub(r"\.(pdf|docx?|xlsx?)$", "", name, flags=re.I)
    # Leading hex hash, only when real words follow it.
    name = re.sub(r"^[0-9a-f]{8,16}(?=[A-Za-z]{3,})", "", name)
    name = name.replace("_", " ").replace("-", " ")
    name = _clean(name)
    return name if _usable_title(name) else ""


def _date_near(anchor: Tag) -> tuple[str, str | None]:
    """Looks for a date in progressively wider context around the link."""
    node: Tag | None = anchor
    for _ in range(5):
        if node is None:
            break
        text = node.get_text(" ") if isinstance(node, Tag) else ""
        matched, iso = normalise_date(text)
        if iso:
            return matched, iso
        node = node.parent if isinstance(node.parent, Tag) else None
    return "", None


def _absolute(href: str, base_url: str) -> str:
    """
    Absolute, fragment-free, and percent-encoded.

    FSSAI filenames contain spaces and commas, as in
    "Notification dt 02.09.2026.pdf". Those have to be encoded or the stored
    URL cannot be fetched later and cannot safely go in a href.
    """
    absolute = urljoin(base_url, href)
    parsed = urlparse(absolute)._replace(fragment="")
    path = quote(unquote(parsed.path), safe="/()")
    return parsed._replace(path=path).geturl()


def parse_listing(html: str, base_url: str) -> list[ParsedItem]:
    """
    Extracts notification entries from a rendered listing page.

    Works on whatever the page is made of, because it starts from document
    links rather than from a particular markup shape.

    Links sharing an entry container are treated as one notification with
    attachments, not as separate notifications. A single FSSAI entry commonly
    carries the notification PDF plus a comment-submission form, and listing
    those as two obligations would double-count the same requirement.

    base_url is required here because this module belongs to no single
    portal; each scraper passes its own.
    """
    soup = BeautifulSoup(html or "", "html.parser")

    # Navigation and boilerplate regions never contain notifications, and
    # including them produces junk entries.
    for junk in soup.find_all(["nav", "header", "footer", "script", "style", "aside"]):
        junk.decompose()

    # Pass one: resolve every document link to (entry, title, date, url).
    entries: list[dict] = []
    by_container: dict[int, dict] = {}
    seen_urls: set[str] = set()

    for anchor in soup.find_all("a", href=True):
        href = anchor["href"].strip()
        if not is_document_link(href):
            continue

        url = _absolute(href, base_url)
        if url in seen_urls:
            continue
        seen_urls.add(url)

        title, strategy, container = _title_from_container(anchor)
        if not title:
            continue

        date_str, iso = _date_near(anchor)

        # Group by container identity when one was found. Without a
        # container the link stands alone.
        key = id(container) if container is not None else None
        if key is not None and key in by_container:
            by_container[key]["extra_urls"].append(url)
            # A later link may carry a date the first one lacked.
            if not by_container[key]["iso_date"] and iso:
                by_container[key]["iso_date"] = iso
                by_container[key]["date_str"] = date_str
            continue

        record = {
            "title": title[:500],
            "url": url,
            "date_str": date_str,
            "iso_date": iso,
            "strategy": strategy,
            "extra_urls": [],
        }
        entries.append(record)
        if key is not None:
            by_container[key] = record

    return [
        ParsedItem(
            title=r["title"],
            url=r["url"],
            date_str=r["date_str"],
            iso_date=r["iso_date"],
            strategy=r["strategy"],
            extra_urls=r["extra_urls"],
        )
        for r in entries
    ]


def summarise_parse(items: list[ParsedItem]) -> str:
    """One-line report of how titles were found, useful when debugging."""
    if not items:
        return "0 items"
    by_strategy: dict[str, int] = {}
    for item in items:
        by_strategy[item.strategy] = by_strategy.get(item.strategy, 0) + 1
    dated = sum(1 for i in items if i.iso_date)
    parts = ", ".join(f"{k}={v}" for k, v in sorted(by_strategy.items()))
    return f"{len(items)} items ({dated} dated) via {parts}"


# --------------------------------------------------------------------------
def is_fetchable_document(url: str) -> bool:
    """
    True if a URL is worth downloading and running through a PDF parser.

    Used by the scrapers before enrichment, and deliberately broader than a
    suffix test, because the three portals hide the document three different
    ways:

      FSSAI  /docs/food-law/Notification.pdf?csrt=3071907672
             a real suffix, hidden behind a CSRF token
      MCA    /bin/dms/getdocument?doc=AOC4-amendment-2026.pdf
             no suffix on the path at all; the document is named in the query
      CBIC   /htdocs-cbec/gst/circular-212.pdf
             the straightforward case

    A plain endswith(".pdf") is wrong for the first two, and getting it wrong
    is silent: every document is skipped before a single download is
    attempted, which reads downstream as a parsing failure rather than as a
    link-matching one. That is precisely what "extracted text from 0/30"
    turned out to mean.
    """
    from urllib.parse import unquote, urlsplit

    parts = urlsplit(url)
    path = unquote(parts.path).lower()

    if path.endswith((".pdf", ".doc", ".docx")):
        return True
    if any(segment in path for segment in
           ("/upload/", "/docs/", "/cms/", "/dms/", "getdocument")):
        return True

    # The document named inside the query string, as MCA does.
    query = unquote(parts.query).lower()
    return ".pdf" in query or ".docx" in query or ".doc=" in query
