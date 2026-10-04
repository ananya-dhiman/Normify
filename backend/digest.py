"""
digest.py — composes and sends the email digests that POST /subscribe opts
people into.

Until now that endpoint stored an opt-in and nothing ever read it. This is
the other half.

What a digest may contain, and why it is so narrow
--------------------------------------------------
Only public circulars, selected by the categories the subscriber chose.
Nothing else is available to this module, and that is structural rather than
a matter of discipline: the subscriptions table holds an address, a list of
category names, a frequency and a token, and there is no column, foreign key
or join anywhere in the schema that could reach a company profile. Profiles
live in IndexedDB on the user's own device and the server has never seen one.

So the digest cannot say "your FSSAI licence expires next month", because the
server does not know the subscriber holds a licence, when it expires, or who
they are. It says "three new FSSAI circulars were published in food safety
this week". The personalised version of that sentence is produced in the
browser by the rule engine, where the profile actually lives.

This is a real product constraint and it is worth stating plainly rather than
working around. A digest that knew the recipient's turnover would be a more
useful email and a different architecture.

Sending
-------
SMTP settings come from the environment. With none configured the module
runs in dry-run mode: it composes every message and prints it, sends nothing,
and records nothing. That is the default on purpose. A demo should never
depend on credentials, and an accidental `python digest.py` on a laptop
should never email anybody.

    SMTP_HOST      smtp.gmail.com
    SMTP_PORT      587
    SMTP_USER      the account that authenticates
    SMTP_PASSWORD  an app password, not the account password
    SMTP_FROM      optional; defaults to SMTP_USER
    NORMIFY_BASE_URL  used to build the unsubscribe link

Usage
    python digest.py                          # dry run, weekly, prints
    python digest.py --frequency daily
    python digest.py --send                   # actually sends; needs SMTP
    python digest.py --to you@example.com     # one address, for testing
    python digest.py --list                   # who is subscribed
"""
from __future__ import annotations

import argparse
import os
import smtplib
import sys
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import formataddr
from html import escape
from pathlib import Path

BACKEND_DIR = Path(__file__).parent
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select  # noqa: E402

from db import SessionLocal, init_db  # noqa: E402
from models import EmailSubscription, Policy  # noqa: E402

# How far back to look when a subscriber has never been sent anything. The
# first digest should feel like a digest rather than an archive dump.
FIRST_RUN_WINDOW = {"daily": 3, "weekly": 10}

# Nobody reads forty circulars in an email. Beyond this the message says how
# many more there were and links to the app.
MAX_ITEMS = 12

PRODUCT = "Normify"


# ----------------------------------------------------------------- config --
def smtp_config() -> dict | None:
    """Returns SMTP settings, or None when the environment has none."""
    host = os.getenv("SMTP_HOST")
    user = os.getenv("SMTP_USER")
    password = os.getenv("SMTP_PASSWORD")
    if not (host and user and password):
        return None
    return {
        "host": host,
        "port": int(os.getenv("SMTP_PORT", "587")),
        "user": user,
        "password": password,
        "from": os.getenv("SMTP_FROM") or user,
    }


def base_url() -> str:
    return os.getenv("NORMIFY_BASE_URL", "http://localhost:5173").rstrip("/")


# ------------------------------------------------------------- selection ---
def window_start(sub: EmailSubscription, days: int | None = None) -> datetime:
    """
    The beginning of this digest's window.

    last_sent_at when there is one, so a subscriber is never sent the same
    circular twice even if a run is retried or fired by hand. Otherwise a
    short fixed window, because a first digest should not arrive carrying
    everything ever crawled.

    `days` overrides both. Government portals publish in bursts with long
    quiet stretches between, so a default window can easily be empty through
    no fault of the pipeline, and a demo needs to be able to reach back far
    enough to show a real digest without anyone editing publication dates.
    """
    if days is not None:
        # Measured from midnight, so "--days 10" includes a circular dated
        # ten days ago rather than missing it by the current time of day.
        midnight = datetime.now(timezone.utc).replace(
            hour=0, minute=0, second=0, microsecond=0)
        return midnight - timedelta(days=days)

    if sub.last_sent_at:
        stamp = sub.last_sent_at
        return stamp if stamp.tzinfo else stamp.replace(tzinfo=timezone.utc)
    days = FIRST_RUN_WINDOW.get(sub.frequency or "weekly", 10)
    return datetime.now(timezone.utc) - timedelta(days=days)


def select_policies(session, categories: list[str] | None,
                    since: datetime) -> list[Policy]:
    """
    Public circulars in the subscriber's categories, published since the
    window opened.

    Ordered newest first. Fixtures are excluded: a digest is an outbound
    claim that something was published, and sample data must never make
    that claim.
    """
    stmt = (
        select(Policy)
        .where(Policy.provenance == "scraped")
        .order_by(Policy.published_at.desc().nullslast())
    )
    if categories:
        stmt = stmt.where(Policy.category_id.in_(categories))

    rows = []
    for row in session.scalars(stmt):
        published = row.published_at
        if published is None:
            continue
        if published.tzinfo is None:
            published = published.replace(tzinfo=timezone.utc)
        if published >= since:
            rows.append(row)
    return rows


# --------------------------------------------------------------- render ----
def _plural(count: int, word: str) -> str:
    return f"{count} {word}" if count == 1 else f"{count} {word}s"


def render(sub: EmailSubscription, policies: list[Policy],
           since: datetime) -> tuple[str, str, str]:
    """Returns (subject, plain_text, html) for one subscriber."""
    shown = policies[:MAX_ITEMS]
    overflow = len(policies) - len(shown)
    portals = sorted({p.portal for p in policies if p.portal})

    period = "today" if (sub.frequency or "weekly") == "daily" else "this week"
    subject = (
        f"{PRODUCT}: {_plural(len(policies), 'new circular')} "
        f"{period}" + (f" from {', '.join(portals)}" if portals else "")
    )

    unsubscribe = f"{base_url()}/unsubscribe?token={sub.unsubscribe_token}"
    since_label = since.strftime("%d %b %Y")

    # ---- plain text
    lines = [
        f"{PRODUCT} regulatory digest",
        f"Published since {since_label}",
        "",
    ]
    for policy in shown:
        date = policy.published_at.strftime("%d %b") if policy.published_at else ""
        lines.append(f"[{policy.portal}] {date}  {policy.title}")
        if policy.summary:
            lines.append(f"    {policy.summary[:240]}")
        if policy.source_url:
            lines.append(f"    {policy.source_url}")
        lines.append("")
    if overflow:
        lines.append(f"...and {overflow} more. Open {base_url()} to see them all.")
        lines.append("")
    lines += [
        "-" * 58,
        "This digest covers the categories you chose. It contains public",
        "government circulars only. Normify holds no company profile for",
        "you: your profile and checklist stay in your browser, on your own",
        "device, and were not used to build this email.",
        "",
        f"Unsubscribe: {unsubscribe}",
    ]
    text = "\n".join(lines)

    # ---- html
    items = []
    for policy in shown:
        date = policy.published_at.strftime("%d %b %Y") if policy.published_at else ""
        title = escape(policy.title or "")
        link = escape(policy.source_url or "")
        summary = escape((policy.summary or "")[:240])
        heading = f'<a href="{link}" style="color:#1d4ed8;text-decoration:none">{title}</a>' if link else title
        items.append(f"""
          <tr><td style="padding:14px 0;border-bottom:1px solid #e5e7eb">
            <div style="font:600 11px/1.4 system-ui,sans-serif;color:#6b7280;
                        letter-spacing:.04em;text-transform:uppercase">
              {escape(policy.portal or '')} &middot; {date}
            </div>
            <div style="font:600 15px/1.45 system-ui,sans-serif;color:#111827;
                        margin:4px 0 0">{heading}</div>
            {f'<div style="font:400 13px/1.55 system-ui,sans-serif;color:#4b5563;margin:6px 0 0">{summary}</div>' if summary else ''}
          </td></tr>""")

    overflow_html = (
        f'<p style="font:400 13px/1.6 system-ui,sans-serif;color:#6b7280">'
        f'and {overflow} more. '
        f'<a href="{base_url()}" style="color:#1d4ed8">Open {PRODUCT}</a>.</p>'
        if overflow else ""
    )

    html = f"""<!doctype html>
<html><body style="margin:0;background:#f9fafb;padding:24px">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0"
         style="max-width:640px;margin:0 auto;background:#ffffff;
                border:1px solid #e5e7eb;border-radius:10px">
    <tr><td style="padding:26px 28px 10px">
      <div style="font:700 19px/1.3 system-ui,sans-serif;color:#111827">
        {PRODUCT} regulatory digest
      </div>
      <div style="font:400 13px/1.5 system-ui,sans-serif;color:#6b7280;margin-top:4px">
        {_plural(len(policies), 'circular')} published since {since_label}
      </div>
    </td></tr>
    <tr><td style="padding:0 28px">
      <table role="presentation" width="100%" cellpadding="0" cellspacing="0">
        {''.join(items)}
      </table>
      {overflow_html}
    </td></tr>
    <tr><td style="padding:18px 28px 26px;border-top:1px solid #e5e7eb">
      <p style="font:400 12px/1.6 system-ui,sans-serif;color:#6b7280;margin:0">
        This digest covers the categories you chose and contains public
        government circulars only. {PRODUCT} holds no company profile for you:
        your profile and checklist stay in your browser, on your own device,
        and were not used to build this email.
      </p>
      <p style="font:400 12px/1.6 system-ui,sans-serif;color:#6b7280;margin:10px 0 0">
        <a href="{escape(unsubscribe)}" style="color:#6b7280">Unsubscribe</a>
      </p>
    </td></tr>
  </table>
</body></html>"""

    return subject, text, html


# ----------------------------------------------------------------- send ----
def send_message(config: dict, to_address: str, subject: str,
                 text: str, html: str) -> None:
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = formataddr((PRODUCT, config["from"]))
    message["To"] = to_address
    message.set_content(text)
    message.add_alternative(html, subtype="html")

    with smtplib.SMTP(config["host"], config["port"], timeout=30) as server:
        server.starttls()
        server.login(config["user"], config["password"])
        server.send_message(message)


def run(frequency: str | None = None, send: bool = False,
        only: str | None = None, verbose: bool = True,
        days: int | None = None) -> dict:
    """
    Composes a digest for every matching subscriber.

    Sends only when send=True and SMTP is configured. Without both it is a
    dry run: messages are composed and shown, nothing leaves the machine and
    last_sent_at is not advanced, so a dry run never costs a real digest.
    """
    init_db()
    config = smtp_config() if send else None

    if send and config is None:
        print("\nSMTP is not configured, so nothing can be sent.")
        print("Set SMTP_HOST, SMTP_USER and SMTP_PASSWORD, or drop --send "
              "to preview.\n")
        return {"sent": 0, "skipped": 0, "empty": 0}

    session = SessionLocal()
    sent = skipped = empty = 0

    try:
        stmt = select(EmailSubscription)
        if frequency:
            stmt = stmt.where(EmailSubscription.frequency == frequency)
        if only:
            stmt = stmt.where(EmailSubscription.email == only)
        subscriptions = list(session.scalars(stmt))

        if not subscriptions:
            print("\nno matching subscriptions. Opt in with POST /subscribe, "
                  "or check --list\n")
            return {"sent": 0, "skipped": 0, "empty": 0}

        mode = "sending" if config else "dry run, nothing will be sent"
        print(f"\n{len(subscriptions)} subscription(s), {mode}\n")

        for sub in subscriptions:
            since = window_start(sub, days=days)
            policies = select_policies(session, sub.categories, since)

            if not policies:
                empty += 1
                # No email at all rather than an empty one. A digest that
                # arrives saying nothing happened trains people to ignore it.
                print(f"  {sub.email:<34} nothing new since "
                      f"{since.strftime('%d %b')}, not sending")
                continue

            subject, text, html = render(sub, policies, since)

            if config is None:
                print(f"  {sub.email:<34} {len(policies)} circular(s)")
                if verbose:
                    print(f"    subject: {subject}")
                    preview = "\n".join(
                        "      " + line for line in text.splitlines()[:14]
                    )
                    print(preview)
                    print("      ...\n")
                skipped += 1
                continue

            try:
                send_message(config, sub.email, subject, text, html)
                sub.last_sent_at = datetime.now(timezone.utc)
                sub.last_sent_count = len(policies)
                session.commit()
                sent += 1
                print(f"  {sub.email:<34} sent, {len(policies)} circular(s)")
            except Exception as exc:  # noqa: BLE001
                # One bad address must not stop the rest of the run, and
                # last_sent_at stays put so the next run retries this window.
                session.rollback()
                print(f"  {sub.email:<34} FAILED: {type(exc).__name__}: {exc}")
    finally:
        session.close()

    print(f"\n{sent} sent, {skipped} previewed, {empty} had nothing new\n")
    return {"sent": sent, "skipped": skipped, "empty": empty}


def show_subscriptions() -> None:
    init_db()
    session = SessionLocal()
    try:
        rows = list(session.scalars(select(EmailSubscription)))
        if not rows:
            body = ('{"email":"you@example.com",'
                    '"categories":["food_safety"],"frequency":"weekly"}')
            print("\nno subscriptions yet. Add one with the backend running:")
            # PowerShell aliases curl to Invoke-WebRequest, which rejects
            # -H and -d outright, so printing a curl command on Windows
            # hands the reader an error rather than a subscription.
            print("\n  PowerShell:")
            print("    Invoke-RestMethod -Uri http://localhost:8000/subscribe "
                  "-Method Post `")
            print("      -ContentType \"application/json\" "
                  f"-Body '{body}'")
            print("\n  bash, or curl.exe on Windows:")
            print("    curl -X POST http://localhost:8000/subscribe \\")
            print("      -H 'Content-Type: application/json' \\")
            print(f"      -d '{body}'\n")
            return

        print(f"\n{len(rows)} subscription(s)\n")
        print(f"  {'email':<34} {'freq':<8} {'last sent':<13} categories")
        print("  " + "-" * 76)
        for row in rows:
            last = (row.last_sent_at.strftime("%d %b %H:%M")
                    if row.last_sent_at else "never")
            cats = ", ".join(row.categories or []) or "all"
            print(f"  {row.email:<34} {row.frequency or '':<8} "
                  f"{last:<13} {cats[:34]}")
        print()
    finally:
        session.close()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Compose and send Normify email digests")
    parser.add_argument("--frequency", choices=["daily", "weekly"],
                        help="only subscribers on this cadence")
    parser.add_argument("--send", action="store_true",
                        help="actually send. Without it, compose and print "
                             "only, which is the default")
    parser.add_argument("--to", dest="only",
                        help="one email address, for testing")
    parser.add_argument("--list", action="store_true",
                        help="show subscriptions and exit")
    parser.add_argument("--days", type=int,
                        help="look back this many days instead of using "
                             "last_sent_at. Useful when the portals have "
                             "been quiet and a demo needs a real digest")
    parser.add_argument("--quiet", action="store_true",
                        help="in a dry run, do not print message bodies")
    args = parser.parse_args()

    if args.list:
        show_subscriptions()
        return

    run(frequency=args.frequency, send=args.send, only=args.only,
        verbose=not args.quiet, days=args.days)


if __name__ == "__main__":
    main()