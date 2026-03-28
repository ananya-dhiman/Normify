"""
Policy Deduplicator
-------------------
SHA-256 hashes the normalised title + first 500 chars of body.
Policies with matching hashes are considered duplicates.
"""
import hashlib
import re


def _normalise(text: str) -> str:
    """Lowercase, strip punctuation and extra whitespace."""
    text = text.lower()
    text = re.sub(r"[^\w\s]", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def compute_hash(title: str, body: str) -> str:
    """Return a stable SHA-256 fingerprint for a policy."""
    fingerprint = _normalise(title) + " " + _normalise(body[:500])
    return hashlib.sha256(fingerprint.encode("utf-8")).hexdigest()


class Deduplicator:
    def __init__(self):
        self._seen: set[str] = set()

    def is_duplicate(self, title: str, body: str) -> bool:
        h = compute_hash(title, body)
        if h in self._seen:
            return True
        self._seen.add(h)
        return False

    def reset(self):
        self._seen.clear()
