"""
browser.py — shared headless Chrome for the scrapers that need one.

FSSAI, MCA and CBIC all serve their listings from JavaScript, so all three
need a rendered DOM rather than the HTML the server first returns. The setup
is identical for each: same flags, same anti-automation headers, same "did
anything actually render" wait. Having three copies would mean fixing a
Chrome flag in three places, and in practice fixing it in one and not
noticing the other two.

Nothing here is portal-specific. Each scraper passes its own URL and its own
idea of what "the page has loaded" means.
"""
from __future__ import annotations

import time
from pathlib import Path

DIAGNOSTICS_DIR = Path(__file__).parent.parent / "diagnostics"

# A document link is the thing every one of these parsers starts from, so its
# presence is the most meaningful "the page is ready" signal available, and
# it is the same signal on every portal.
DEFAULT_READY_SELECTOR = (
    "a[href*='.pdf'], a[href*='/upload/'], a[href*='/docs/'], "
    "a[href*='view-gazette'], a[href*='view-pdf']"
)


def start_browser(portal: str):
    """
    Starts headless Chrome.

    Raises with a message naming the fix, because "selenium is not installed"
    and "Chrome is not installed" need different actions and a bare
    ImportError tells the reader neither.
    """
    try:
        from selenium import webdriver
        from selenium.webdriver.chrome.options import Options
    except ImportError as exc:
        raise RuntimeError(
            f"{portal} needs Selenium because the site renders its listings "
            f"in the browser. Install it with: pip install selenium"
        ) from exc

    opts = Options()
    opts.add_argument("--headless=new")
    opts.add_argument("--disable-gpu")
    opts.add_argument("--no-sandbox")
    opts.add_argument("--window-size=1400,1200")
    opts.add_argument("--disable-dev-shm-usage")
    # Presenting as an ordinary browser. The whole reason for being here is
    # that these sites withhold content from non-browser clients, and MCA
    # returns 403 to anything that looks automated.
    opts.add_argument("--disable-blink-features=AutomationControlled")
    opts.add_argument(
        "--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    )
    opts.add_experimental_option("excludeSwitches", ["enable-automation"])
    opts.add_experimental_option("useAutomationExtension", False)

    try:
        driver = webdriver.Chrome(options=opts)
    except Exception as exc:
        raise RuntimeError(
            f"Could not start Chrome for the {portal} scraper: "
            f"{type(exc).__name__}: {exc}\n"
            f"Install Google Chrome or Chromium. Selenium 4.6+ locates the "
            f"driver itself, so chromedriver does not need downloading."
        ) from exc

    # webdriver appears in navigator unless this is overridden, and some
    # government portals check it.
    try:
        driver.execute_cdp_cmd(
            "Page.addScriptToEvaluateOnNewDocument",
            {"source": "Object.defineProperty(navigator, 'webdriver', "
                       "{get: () => undefined})"},
        )
    except Exception:
        pass  # not fatal; only a slightly more visible automation signature

    return driver


def render(driver, url: str, ready_selector: str = DEFAULT_READY_SELECTOR,
           timeout: int = 25, settle: float = 1.5) -> str:
    """
    Loads a URL and returns the DOM once something worth parsing appears.

    A timeout is not an error here. An empty page is a real and important
    result: it is what a redesigned portal looks like, and it needs to reach
    the caller as "zero items found" rather than as an exception, so the
    difference between "ran and found nothing" and "could not run" survives
    into the crawl history.
    """
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support import expected_conditions as EC
    from selenium.webdriver.support.ui import WebDriverWait

    driver.get(url)

    try:
        WebDriverWait(driver, timeout).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, ready_selector))
        )
    except Exception:
        pass

    time.sleep(settle)  # content that arrives just after the first link
    return driver.page_source


def save_dump(portal: str, label: str, page: int, html: str) -> Path:
    """Writes rendered HTML to diagnostics/ so a failure can be inspected."""
    DIAGNOSTICS_DIR.mkdir(exist_ok=True)
    slug = label.lower().replace(" ", "-")
    path = DIAGNOSTICS_DIR / f"rendered-{portal.lower()}-{slug}-p{page}.html"
    path.write_text(html, encoding="utf-8", errors="replace")
    return path


def quit_quietly(driver) -> None:
    """Closes the browser without letting teardown mask a real error."""
    try:
        driver.quit()
    except Exception:
        pass
