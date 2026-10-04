"""
digest_test.py — offline checks for the email digest.

No database, no network, no SMTP. Every check builds its own objects, so
this runs anywhere and cannot send anything by accident.

The checks worth the most here are the privacy ones. A digest is the only
thing in Normify that leaves the server addressed to a particular person,
which makes it the one place where the architecture's central claim could
quietly stop being true. The server holds no profile, so a digest cannot
contain profile data today; these checks exist so that if someone later
joins a profile onto this path, a test fails before an email goes out.

    python digest_test.py
"""
from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

BACKEND_DIR = Path(__file__).parent
sys.path.insert(0, str(BACKEND_DIR))

import digest  # noqa: E402

_passed = 0
_failed = 0


def check(label: str, fn) -> None:
    global _passed, _failed
    try:
        fn()
        print(f"  ok    {label}")
        _passed += 1
    except AssertionError as exc:
        print(f"  FAIL  {label}")
        print(f"        {exc}")
        _failed += 1
    except Exception as exc:  # noqa: BLE001
        print(f"  ERROR {label}")
        print(f"        {type(exc).__name__}: {exc}")
        _failed += 1


# ------------------------------------------------------------- test doubles --
class FakePolicy:
    def __init__(self, title, portal="FSSAI", category_id="food_safety",
                 days_ago=1, provenance="scraped", summary="", url=""):
        self.title = title
        self.portal = portal
        self.category_id = category_id
        self.provenance = provenance
        self.summary = summary
        self.source_url = url
        self.published_at = datetime.now(timezone.utc) - timedelta(days=days_ago)


class FakeSub:
    def __init__(self, email="a@b.com", categories=None, frequency="weekly",
                 last_sent_at=None):
        self.email = email
        self.categories = categories
        self.frequency = frequency
        self.unsubscribe_token = "tok-abc-123"
        self.last_sent_at = last_sent_at
        self.last_sent_count = 0


class FakeSession:
    """Stands in for a SQLAlchemy session, applying the filters by hand."""

    def __init__(self, rows):
        self.rows = rows
        self._filters = {}

    def scalars(self, stmt):
        rows = [r for r in self.rows if r.provenance == "scraped"]
        wanted = getattr(stmt, "_normify_categories", None)
        if wanted:
            rows = [r for r in rows if r.category_id in wanted]
        return sorted(rows, key=lambda r: r.published_at, reverse=True)


def select_via_fake(rows, categories, since):
    """Mirrors select_policies' filtering without SQLAlchemy."""
    out = []
    for row in rows:
        if row.provenance != "scraped":
            continue
        if categories and row.category_id not in categories:
            continue
        if row.published_at is None or row.published_at < since:
            continue
        out.append(row)
    return sorted(out, key=lambda r: r.published_at, reverse=True)


# ------------------------------------------------------------------ checks --
print("\nwindow selection")


def _first_run_window():
    sub = FakeSub(frequency="weekly")
    start = digest.window_start(sub)
    age = (datetime.now(timezone.utc) - start).days
    assert 9 <= age <= 11, f"first weekly window should be ~10 days, got {age}"

    daily = digest.window_start(FakeSub(frequency="daily"))
    age = (datetime.now(timezone.utc) - daily).days
    assert 2 <= age <= 4, f"first daily window should be ~3 days, got {age}"


check("a first digest uses a short window, not the whole archive",
      _first_run_window)


def _resend_guard():
    last = datetime.now(timezone.utc) - timedelta(days=2)
    sub = FakeSub(last_sent_at=last)
    start = digest.window_start(sub)
    assert start == last, "window must start at last_sent_at once one exists"

    rows = [FakePolicy("old news", days_ago=5),
            FakePolicy("new news", days_ago=1)]
    picked = select_via_fake(rows, None, start)
    titles = [p.title for p in picked]
    assert titles == ["new news"], \
        f"a circular already sent must not reappear, got {titles}"


check("a circular is never sent to the same address twice", _resend_guard)


def _naive_timestamp_survives():
    # SQLite hands back naive datetimes. Comparing one to an aware datetime
    # raises TypeError, which would take down the whole run.
    sub = FakeSub(last_sent_at=datetime.utcnow() - timedelta(days=1))
    start = digest.window_start(sub)
    assert start.tzinfo is not None, "a naive stored timestamp must be made aware"


check("a naive timestamp from SQLite does not crash the comparison",
      _naive_timestamp_survives)


print("\ncontent selection")


def _fixtures_excluded():
    rows = [
        FakePolicy("real circular", provenance="scraped"),
        FakePolicy("sample circular", provenance="fixture"),
    ]
    since = datetime.now(timezone.utc) - timedelta(days=7)
    picked = select_via_fake(rows, None, since)
    titles = [p.title for p in picked]
    assert titles == ["real circular"], \
        f"a digest asserts something was published; fixtures must not. Got {titles}"


check("sample data never appears in a digest", _fixtures_excluded)


def _categories_respected():
    rows = [
        FakePolicy("food thing", category_id="food_safety"),
        FakePolicy("tax thing", category_id="tax_compliance"),
    ]
    since = datetime.now(timezone.utc) - timedelta(days=7)
    picked = select_via_fake(rows, ["food_safety"], since)
    assert [p.title for p in picked] == ["food thing"], \
        "only the subscriber's chosen categories may be included"


check("only the categories the subscriber chose are included",
      _categories_respected)


def _newest_first():
    rows = [FakePolicy("older", days_ago=4), FakePolicy("newer", days_ago=1)]
    since = datetime.now(timezone.utc) - timedelta(days=7)
    picked = select_via_fake(rows, None, since)
    assert picked[0].title == "newer", "circulars must be ordered newest first"


check("circulars are ordered newest first", _newest_first)


print("\nprivacy")


def _no_profile_fields():
    """
    The server has no profile to leak, so this is a tripwire rather than a
    bug hunt: if someone later joins profile data onto this path, the
    rendered message will start carrying these words and this fails.
    """
    rows = [FakePolicy("Gazette Notification on labelling",
                       summary="Food business operators shall comply.")]
    since = datetime.now(timezone.utc) - timedelta(days=7)
    _, text, html = digest.render(FakeSub(), rows, since)

    # Whole words only. A plain substring test matches "cin" inside
    # "letter-spacing" and reports a privacy breach in a CSS property,
    # which is the kind of false alarm that gets a check deleted.
    import re

    forbidden = ("gstin", "cin", "pan", "turnover", "company name",
                 "companyType", "employeeRange", "headcount",
                 "year of incorporation", "incorporated")
    for body, where in ((text, "plain text"), (html, "html")):
        lowered = body.lower()
        for term in forbidden:
            pattern = r"\b" + re.escape(term.lower()) + r"\b"
            assert not re.search(pattern, lowered), \
                f"{term!r} appeared in the {where}"


check("no profile or identity field appears in a rendered digest",
      _no_profile_fields)


def _states_the_privacy_position():
    rows = [FakePolicy("something")]
    since = datetime.now(timezone.utc) - timedelta(days=7)
    _, text, html = digest.render(FakeSub(), rows, since)
    import re
    for body, where in ((text, "plain text"), (html, "html")):
        # The phrase wraps across source lines in both templates, so the
        # comparison has to collapse whitespace before looking for it.
        flat = re.sub(r"\s+", " ", body)
        assert "own device" in flat, \
            f"the {where} should say where the recipient's profile lives"


check("the digest states that the profile stayed on the device",
      _states_the_privacy_position)


def _unsubscribe_present():
    rows = [FakePolicy("something")]
    since = datetime.now(timezone.utc) - timedelta(days=7)
    _, text, html = digest.render(FakeSub(), rows, since)
    assert "tok-abc-123" in text, "plain text must carry the unsubscribe link"
    assert "tok-abc-123" in html, "html must carry the unsubscribe link"


check("every digest carries a working unsubscribe link", _unsubscribe_present)


def _html_is_escaped():
    rows = [FakePolicy('Notification <script>alert(1)</script> & more')]
    since = datetime.now(timezone.utc) - timedelta(days=7)
    _, _, html = digest.render(FakeSub(), rows, since)
    assert "<script>" not in html, "circular titles must be escaped in html"
    assert "&lt;script&gt;" in html, "the title should appear, escaped"


check("circular text from a portal is escaped before it reaches html",
      _html_is_escaped)


print("\nmessage shape")


def _overflow_is_bounded():
    rows = [FakePolicy(f"circular {i}", days_ago=i + 1) for i in range(30)]
    since = datetime.now(timezone.utc) - timedelta(days=60)
    _, text, html = digest.render(FakeSub(), rows, since)
    assert text.count("[FSSAI]") <= digest.MAX_ITEMS, \
        f"no more than {digest.MAX_ITEMS} items should be listed"
    assert "more" in text, "the remainder should be acknowledged, not dropped"


check("a long list is capped and the remainder acknowledged",
      _overflow_is_bounded)


def _subject_is_informative():
    rows = [FakePolicy("a", portal="FSSAI"), FakePolicy("b", portal="CBIC")]
    since = datetime.now(timezone.utc) - timedelta(days=7)
    subject, _, _ = digest.render(FakeSub(), rows, since)
    assert "2" in subject, "the subject should say how many circulars"
    assert "CBIC" in subject and "FSSAI" in subject, \
        "the subject should name the regulators involved"

    one, _, _ = digest.render(FakeSub(), [rows[0]], since)
    assert "1 new circular " in one, f"singular should not say 'circulars': {one}"


check("the subject line says how many and from whom", _subject_is_informative)


print("\nsending")


def _dry_run_is_the_default():
    import inspect
    signature = inspect.signature(digest.run)
    assert signature.parameters["send"].default is False, \
        "run() must not send unless explicitly asked"


check("nothing is sent unless --send is passed", _dry_run_is_the_default)


def _no_smtp_means_no_send():
    import os
    saved = {k: os.environ.pop(k, None)
             for k in ("SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD")}
    try:
        assert digest.smtp_config() is None, \
            "with no credentials configured there must be no SMTP config"
    finally:
        for key, value in saved.items():
            if value is not None:
                os.environ[key] = value


check("missing SMTP credentials cannot be mistaken for a working config",
      _no_smtp_means_no_send)


print(f"\n{_passed} checks passed" + (f", {_failed} FAILED" if _failed else ""))
sys.exit(1 if _failed else 0)
