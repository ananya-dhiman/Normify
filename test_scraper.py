"""
test_scraper.py -- Setup verification script for the Normify scraper module.

Run this FIRST to verify all dependencies are correctly installed before
starting the Flask API or running any individual scrapers.

Usage:
    python test_scraper.py

Expected output: every test prints OK. PDF test may vary based on network.
"""
# Force UTF-8 output on Windows so Unicode symbols don't crash
import sys
import io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

print("=" * 50)
print("  Normify Scraper Setup Test")
print("=" * 50)

# -- Test 1: requests + basic HTTP GET --
print("\n[Test 1] HTTP Request (requests library)...")
try:
    import requests
    resp = requests.get(
        "https://www.mca.gov.in",
        headers={"User-Agent": "NormifyBot/1.0 (test)"},
        timeout=15,
    )
    status = resp.status_code
    result = "OK" if status == 200 else f"FAIL (got {status})"
    print(f"  MCA portal HTTP {status} -- {result}")
except ImportError:
    print("  FAIL: requests not installed. Run: pip install requests")
    sys.exit(1)
except Exception as e:
    print(f"  FAIL: HTTP error: {e}")

# -- Test 2: BeautifulSoup parsing --
print("\n[Test 2] BeautifulSoup parsing...")
try:
    from bs4 import BeautifulSoup
    sample_html = "<html><head><title>Test</title></head><body><p class='x'>Hello</p></body></html>"
    soup = BeautifulSoup(sample_html, "html.parser")
    title = soup.find("title").text
    para = soup.select_one("p.x").text
    print(f"  Parsed title: '{title}', para: '{para}' -- OK")
except ImportError:
    print("  FAIL: beautifulsoup4 not installed. Run: pip install beautifulsoup4")
except Exception as e:
    print(f"  FAIL: BeautifulSoup error: {e}")

# -- Test 3: SHA-256 deduplication hash --
print("\n[Test 3] SHA-256 hash (deduplication)...")
try:
    import hashlib
    sample = "GSTR-3B filing deadline extended for October 2024"
    h = hashlib.sha256(sample.encode()).hexdigest()
    print(f"  Hash: {h[:32]}... -- OK")
except Exception as e:
    print(f"  FAIL: Hash error: {e}")

# -- Test 4: pdfplumber --
print("\n[Test 4] pdfplumber import...")
try:
    import pdfplumber
    print("  pdfplumber imported -- OK")
    print("  (Live PDF download test skipped -- run a scraper endpoint to test)")
except ImportError:
    print("  FAIL: pdfplumber not installed. Run: pip install pdfplumber")

# -- Test 5: feedparser (RSS) --
print("\n[Test 5] feedparser import...")
try:
    import feedparser
    print("  feedparser imported -- OK")
except ImportError:
    print("  FAIL: feedparser not installed. Run: pip install feedparser")

# -- Test 6: Flask --
print("\n[Test 6] Flask import...")
try:
    from flask import Flask
    print("  Flask imported -- OK")
except ImportError:
    print("  FAIL: flask not installed. Run: pip install flask flask-cors")

# -- Test 7: Scraper registry --
print("\n[Test 7] Scraper registry...")
try:
    from scrapers import SCRAPER_REGISTRY
    print(f"  Registered scrapers: {list(SCRAPER_REGISTRY.keys())} -- OK")
except Exception as e:
    print(f"  FAIL: Registry import error: {e}")

# -- Test 8: Selenium (optional) --
print("\n[Test 8] Selenium (optional -- needed for FSSAI)...")
try:
    from selenium import webdriver
    print("  Selenium imported -- OK (FSSAI scraper will use headless Chrome)")
except ImportError:
    print("  INFO: Selenium not installed -- FSSAI will fall back to XHR mode")
    print("        Install with: pip install selenium webdriver-manager")

print()
print("=" * 50)
print("  Setup test complete.")
print("  Start the API with: python -m api.app")
print("=" * 50)
