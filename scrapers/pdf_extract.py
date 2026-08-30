"""
pdf_extract.py — Tiered PDF text extraction for Normify scrapers.

Government circulars come in three flavours, and no single library handles
all of them:

  1. Clean digital PDFs        → any extractor works
  2. Embedded fonts with no    → pdfplumber emits "(cid:12)(cid:15)" glyph
     ToUnicode map                soup; PyMuPDF resolves most of these
  3. Scanned images            → no text layer at all; needs OCR

So we cascade: PyMuPDF → pdfplumber → OCR, scoring the output at each tier
and stopping at the first result that looks like real text.

Every dependency past pdfplumber is imported lazily and is optional. With
nothing extra installed this behaves like the original pdfplumber-only
path; each package you add switches on another tier.

  pip install pymupdf                  # tier 1
  pip install pytesseract pillow       # tier 3 (also needs the tesseract
                                       #   binary + hin/eng language data)
"""

import io
import re
from dataclasses import dataclass
from typing import Optional

import pdfplumber

# ── Tuning ────────────────────────────────────────────────────────────────────
MAX_PAGES = 12          # most govt circulars are short
MAX_OCR_PAGES = 8       # OCR is slow (~1-3s/page) — cap it harder
OCR_DPI = 300           # 300 is the usual floor for reliable OCR
MIN_GOOD_WORDS = 50     # below this a result is "degraded", not "good"
MIN_ANY_WORDS = 7       # below this we treat the tier as having produced nothing
MAX_CID_RATIO = 0.02    # >2% cid artifacts per word = corrupt glyph mapping

OCR_LANGS = "hin+eng"   # FSSAI gazettes are bilingual Devanagari/English

_CID_RE = re.compile(r"\(cid:\d+\)")
_WS_RE = re.compile(r"\s+")


@dataclass
class ExtractionResult:
    """
    Outcome of one extraction attempt.

    quality:
      good      — real text, long enough to train/summarise on
      degraded  — text came out, but short or partially corrupt; keep the
                  record, exclude it from training sets
      failed    — nothing usable; caller should fall back to the title
    """
    text: str
    method: str        # pymupdf | pdfplumber | ocr | none
    quality: str       # good | degraded | failed
    word_count: int
    note: str = ""

    @property
    def usable(self) -> bool:
        return self.quality == "good"


# ── Quality scoring ───────────────────────────────────────────────────────────

def _clean(text: str) -> str:
    return _WS_RE.sub(" ", text or "").strip()


def cid_ratio(text: str) -> float:
    """
    Fraction of tokens that are cid-glyph artifacts.

    Counted against (cid tokens + real words) rather than whitespace
    tokens, because a fully corrupt extraction often has no spaces at
    all — "(cid:0)5(cid:0)%(cid:0)(cid:17)..." is one whitespace token
    but hundreds of glyphs.
    """
    if not text:
        return 0.0
    cids = len(_CID_RE.findall(text))
    if not cids:
        return 0.0
    real_words = len(_CID_RE.sub(" ", text).split())
    return cids / max(cids + real_words, 1)


def score(text: str) -> tuple[str, int, str]:
    """
    Grade extracted text. Returns (quality, word_count, note).

    word_count excludes cid artifacts, so it reflects real recovered text.

    A cid-corrupt result is deliberately graded 'failed' rather than
    'degraded' so the cascade keeps going and tries the next tier — the
    glyph soup is worse than useless as model input. Corruption is checked
    before length so the diagnostic stays accurate for a fully corrupt
    extraction, which collapses to a single whitespace token.
    """
    text = _clean(text)

    ratio = cid_ratio(text)
    words = len(_CID_RE.sub(" ", text).split())

    if ratio > MAX_CID_RATIO:
        return "failed", words, f"cid corruption ({ratio:.0%} of glyphs)"

    if words < MIN_ANY_WORDS:
        return "failed", words, "no text layer"

    if words < MIN_GOOD_WORDS:
        return "degraded", words, f"only {words} words"

    return "good", words, ""


# ── Tier 1: PyMuPDF ───────────────────────────────────────────────────────────

def _extract_pymupdf(data: bytes) -> Optional[str]:
    try:
        import pymupdf
    except ImportError:
        return None

    try:
        with pymupdf.open(stream=data, filetype="pdf") as doc:
            pages = [doc[i].get_text() for i in range(min(len(doc), MAX_PAGES))]
        return " ".join(pages)
    except Exception as e:
        print(f"[pdf_extract] PyMuPDF failed: {e}")
        return None


# ── Tier 2: pdfplumber ────────────────────────────────────────────────────────

def _extract_pdfplumber(data: bytes) -> Optional[str]:
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            pages = pdf.pages[:MAX_PAGES]
            return " ".join(p.extract_text() or "" for p in pages)
    except Exception as e:
        print(f"[pdf_extract] pdfplumber failed: {e}")
        return None


# ── Tier 3: OCR ───────────────────────────────────────────────────────────────

def _extract_ocr(data: bytes) -> Optional[str]:
    """
    Rasterise with PyMuPDF, then OCR with pytesseract.

    Rendering via PyMuPDF rather than pdf2image keeps poppler off the
    dependency list — one less system binary to install on Windows.
    """
    try:
        import pymupdf
        import pytesseract
        from PIL import Image
    except ImportError:
        return None

    try:
        out = []
        zoom = OCR_DPI / 72.0  # PDF user-space is 72 dpi
        with pymupdf.open(stream=data, filetype="pdf") as doc:
            for i in range(min(len(doc), MAX_OCR_PAGES)):
                pix = doc[i].get_pixmap(matrix=pymupdf.Matrix(zoom, zoom))
                img = Image.open(io.BytesIO(pix.tobytes("png")))
                out.append(pytesseract.image_to_string(img, lang=OCR_LANGS))
        return " ".join(out)
    except Exception as e:
        print(f"[pdf_extract] OCR failed: {e}")
        return None


# ── Cascade ───────────────────────────────────────────────────────────────────

_TIERS = (
    ("pymupdf",    _extract_pymupdf),
    ("pdfplumber", _extract_pdfplumber),
    ("ocr",        _extract_ocr),
)


def extract(data: bytes, label: str = "") -> ExtractionResult:
    """
    Run the tier cascade over raw PDF bytes and return the best result.

    Stops at the first tier scoring 'good'. If none do, returns the best
    'degraded' result seen, or a 'failed' result if every tier came up empty.
    """
    tag = f"[{label}] " if label else ""
    best: Optional[ExtractionResult] = None

    for method, fn in _TIERS:
        text = fn(data)
        if text is None:
            continue  # tier unavailable or errored

        text = _clean(text)
        quality, words, note = score(text)
        result = ExtractionResult(text, method, quality, words, note)

        if quality == "good":
            if method != _TIERS[0][0]:
                print(f"{tag}extracted via {method} ({words} words)")
            return result

        print(f"{tag}{method}: {quality} — {note}")
        if quality == "degraded" and best is None:
            best = result

    if best is not None:
        return best
    return ExtractionResult("", "none", "failed", 0, "all extraction tiers failed")


def available_tiers() -> dict:
    """Which tiers can actually run right now. Useful for diagnostics."""
    status = {}
    try:
        import pymupdf  # noqa: F401
        status["pymupdf"] = True
    except ImportError:
        status["pymupdf"] = False

    status["pdfplumber"] = True  # hard dependency

    try:
        import pytesseract
        from PIL import Image  # noqa: F401
        pytesseract.get_tesseract_version()
        status["ocr"] = status["pymupdf"]  # OCR renders via PyMuPDF
    except Exception:
        status["ocr"] = False

    return status
