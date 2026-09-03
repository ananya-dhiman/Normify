"""
scrapers/pdf_store.py — Persistent PDF download store with timestamp deduplication.

Every PDF the scrapers download is:
  1. Saved to data/pdfs/ with a timestamped filename:
       <stem>__<YYYYMMDD_HHMMSS>.pdf
     (double-underscore separates the canonical name from the stamp)
  2. Recorded in data/pdfs/manifest.json:
       { url: { filename, downloaded_at, sha256, size_bytes } }

On the next scrape run, before issuing an HTTP request, the scraper calls
PDFStore.already_downloaded(url).  If the URL is already in the manifest
the download is skipped — the on-disk text extraction is reused instead.

Thread-safety: the manifest is read/written atomically (rename swap).
Multiple scraper instances in the same process share one store singleton.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

# ── Paths ──────────────────────────────────────────────────────────────────────
_PROJECT_ROOT = Path(__file__).parent.parent
PDF_DIR = _PROJECT_ROOT / "data" / "pdfs"
MANIFEST_PATH = PDF_DIR / "manifest.json"


# ── Helpers ────────────────────────────────────────────────────────────────────

def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _safe_stem(url: str) -> str:
    """
    Derive a filesystem-safe filename stem from a URL.
    Keeps the last path segment (minus extension) and strips non-alphanum chars.
    Falls back to 'document' if nothing useful remains.
    """
    import re
    segment = url.rstrip("/").split("/")[-1]
    stem = re.sub(r"\.pdf.*$", "", segment, flags=re.IGNORECASE)
    stem = re.sub(r"[^\w\-]", "_", stem).strip("_")
    return stem[:80] or "document"


def _ts_now() -> str:
    """UTC timestamp string for filenames: YYYYMMDD_HHMMSS"""
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")


# ── PDFStore ───────────────────────────────────────────────────────────────────

class PDFStore:
    """
    Singleton-style PDF download store.

    Usage (from BaseScraper.fetch_pdf):
        store = PDFStore()
        if store.already_downloaded(url):
            return store.load_extraction_hint(url)   # path for reference
        pdf_bytes = <download>
        saved_path = store.save(url, pdf_bytes)
        # then extract text from saved_path or from pdf_bytes directly
    """

    def __init__(self, pdf_dir: Path = PDF_DIR, manifest_path: Path = MANIFEST_PATH):
        self.pdf_dir = pdf_dir
        self.manifest_path = manifest_path
        self.pdf_dir.mkdir(parents=True, exist_ok=True)
        self._manifest: dict = self._load_manifest()

    # ── Public API ─────────────────────────────────────────────────────────────

    def already_downloaded(self, url: str) -> bool:
        """Return True if this URL was previously downloaded and its file still exists."""
        entry = self._manifest.get(url)
        if not entry:
            return False
        fpath = self.pdf_dir / entry["filename"]
        return fpath.exists()

    def get_path(self, url: str) -> Optional[Path]:
        """Return the on-disk path for a previously downloaded URL, or None."""
        entry = self._manifest.get(url)
        if not entry:
            return None
        fpath = self.pdf_dir / entry["filename"]
        return fpath if fpath.exists() else None

    def save(self, url: str, pdf_bytes: bytes, stem: Optional[str] = None) -> Path:
        """
        Write pdf_bytes to a timestamped file in pdf_dir and record in manifest.
        Returns the saved Path.

        If the URL already exists in the manifest (e.g. called twice in the
        same session), the existing entry is reused without re-writing the file.
        """
        if self.already_downloaded(url):
            return self.get_path(url)  # type: ignore[return-value]

        stem = stem or _safe_stem(url)
        filename = f"{stem}__{_ts_now()}.pdf"
        dest = self.pdf_dir / filename

        # Atomic write: write to temp then rename
        tmp_fd, tmp_path = tempfile.mkstemp(dir=self.pdf_dir, suffix=".tmp")
        try:
            with os.fdopen(tmp_fd, "wb") as fh:
                fh.write(pdf_bytes)
            shutil.move(tmp_path, dest)
        except Exception:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
            raise

        entry = {
            "filename": filename,
            "downloaded_at": datetime.now(timezone.utc).isoformat(),
            "sha256": _sha256(pdf_bytes),
            "size_bytes": len(pdf_bytes),
        }
        self._manifest[url] = entry
        self._save_manifest()

        return dest

    def register_existing(
        self,
        url: str,
        path: Path,
        downloaded_at: Optional[str] = None,
    ) -> None:
        """
        Register a PDF that already exists on disk (e.g. pre-existing files
        that were renamed with timestamps by the stamp_existing_pdfs script).
        Does nothing if the URL is already in the manifest.
        """
        if url in self._manifest:
            return
        data = path.read_bytes()
        entry = {
            "filename": path.name,
            "downloaded_at": downloaded_at or datetime.now(timezone.utc).isoformat(),
            "sha256": _sha256(data),
            "size_bytes": len(data),
        }
        self._manifest[url] = entry
        self._save_manifest()

    # ── Internals ──────────────────────────────────────────────────────────────

    def _load_manifest(self) -> dict:
        if self.manifest_path.exists():
            try:
                with open(self.manifest_path, encoding="utf-8") as f:
                    return json.load(f)
            except (json.JSONDecodeError, OSError):
                return {}
        return {}

    def _save_manifest(self) -> None:
        """Atomic manifest write (temp → rename)."""
        tmp_fd, tmp_path = tempfile.mkstemp(
            dir=self.manifest_path.parent, suffix=".tmp.json"
        )
        try:
            with os.fdopen(tmp_fd, "w", encoding="utf-8") as fh:
                json.dump(self._manifest, fh, indent=2, ensure_ascii=False)
            shutil.move(tmp_path, self.manifest_path)
        except Exception:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
            raise

    def stats(self) -> dict:
        """Return a summary dict for logging."""
        return {
            "total_tracked": len(self._manifest),
            "pdf_dir": str(self.pdf_dir),
            "manifest": str(self.manifest_path),
        }
