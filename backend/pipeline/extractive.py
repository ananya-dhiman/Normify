"""
extractive.py — sentence-selection summariser for Indian government circulars.

Deliberately dependency-free: standard library only, no torch, no
transformers, no sklearn. That is the whole point of the file. The
transformer summariser in summariser.py imports torch at module level, so on
an install from requirements-lite.txt it fails to import at all, ingest.py
catches the ImportError and falls back to its own one-liner, and the result
was that the summary of every gazette circular in the database became the
first 400 characters of page one.

Page one of a Gazette of India notification is masthead: registry number,
"EXTRAORDINARY", the part and section, "PUBLISHED BY AUTHORITY", the
ministry, usually in Hindi and English. So every gazette circular ended up
summarised as:

    रजिस्ट्री स.ं डी.एल.- 33004/99 REGD. No. D.

the printer's registration number. It looked like a Unicode problem and was
not one: the text extracted perfectly, and the wrong 400 characters were
chosen. A summariser that only works when a 2 GB dependency is installed is
not the fallback, so this file carries the logic and both paths use it.
"""
from __future__ import annotations

import re

# --------------------------------------------------------------------------
# Extractive summarisation for Indian government circulars
# --------------------------------------------------------------------------
# Taking the first N sentences is the obvious extractive baseline and it is
# wrong for this corpus in a specific, repeatable way. Page one of a Gazette
# of India notification is masthead: the registry number, "EXTRAORDINARY",
# the part and section, "PUBLISHED BY AUTHORITY", the ministry name, usually
# in Hindi and English. Every gazette PDF opens with it, so first-N produced
# the identical summary for every gazette circular in the database:
#
#     रजिस्ट्री स.ं डी.एल.- 33004/99 REGD. No. D.
#
# which is the printer's registration number and says nothing about any
# obligation. The fix is to drop the boilerplate and rank what is left by
# the language notifications actually use to impose duties.

_BOILERPLATE = [
    r"रजिस्ट्री",                      # "Registry" on the gazette masthead
    r"\bREGD\.?\s*No\b",
    r"\bD\.?\s*L\.?\s*-?\s*3300",       # the DL-33004/99 registration
    r"EXTRAORDINARY",
    r"असाधारण",
    r"PUBLISHED BY AUTHORITY",
    r"प्राधिकार से प्रकाशित",
    r"\bPART\s+[IVX]+\b",
    r"\bSEC(TION)?\.?\s+\d+\b\s*$",
    r"भारत सरकार",
    r"GOVERNMENT OF INDIA",
    r"MINISTRY OF HEALTH AND FAMILY WELFARE",
    r"खाद्य सरं क्षा",
    r"^\s*No\.\s*[\w/\-\.]+\s*$",       # a bare file number on its own line
    r"NEW DELHI,\s*(THE|MON|TUE|WED|THU|FRI|SAT|SUN)",
    r"नई दिल्ली",
    # The gazette's own issue line: "563] NEW DELHI, FRIDAY, SEPTEMBER 18,
    # 2026/BHADRA 27, 1948". The bracketed serial and the Saka-calendar date
    # are the giveaways, and this line sits immediately above the Hindi text.
    r"^\s*\d{1,5}\s*\]",
    r"/(BHADRA|ASVINA|KARTIKA|AGRAHAYANA|PAUSA|MAGHA|PHALGUNA|CHAITRA"
    r"|VAISAKHA|JYAISTHA|ASADHA|SRAVANA)\b",
]

# Devanagari block. These notifications are published bilingually, Hindi
# first and English after, and both halves are the real notification, so
# neither is boilerplate. The summary still has to choose one, and the UI,
# the digest and every other string in this product are English, so the
# English half is the one to read.
_DEVANAGARI = re.compile(r"[ऀ-ॿ]")


def _devanagari_ratio(sentence: str) -> float:
    letters = [c for c in sentence if c.isalpha()]
    if not letters:
        return 0.0
    return sum(bool(_DEVANAGARI.match(c)) for c in letters) / len(letters)

# The verbs and phrases an Indian statutory notification uses when it is
# actually imposing or changing a duty, as opposed to reciting its own
# provenance.
_OBLIGATION_SIGNALS = (
    "shall", "must", "required to", "is hereby", "are hereby", "hereby",
    "with effect from", "comes into force", "shall come into force",
    "not later than", "within", "on or before", "due date", "last date",
    "every food business operator", "every registered person",
    "every company", "no person shall", "shall not",
    "is extended", "stands extended", "exempt", "prohibited",
    "penalty", "punishable", "liable",
)

# Amendment mechanics. These were in the list above, which was a mistake:
# they are the vocabulary of clause renumbering, so scoring them positively
# chose sentences like "in regulation 2.3, in sub-regulation 2.3.1, for
# clause 2, the following shall be substituted". That is what the
# notification does to the statute book, not what it requires anyone to do.
_MECHANICS = (
    "shall be substituted", "shall be inserted", "shall be omitted",
    "the following shall be", "in sub-regulation", "in regulation",
    "for clause", "the said draft", "namely:-", "namely :-",
)

# A sentence beginning like this is a fragment left by an imperfect split,
# or a continuation that makes no sense alone.
_FRAGMENT_OPENERS = (
    "and ", "or ", "but ", "namely", "provided that", "that the said",
    "thereof", "therein", "thereunder",
)

# Phrases that mark a sentence as recital rather than obligation. They often
# introduce the real content, so they are down-weighted rather than dropped.
_RECITAL = (
    "in exercise of the powers conferred",
    "whereas",
    "the following draft",
    "objections and suggestions",
)


def _is_heading(line: str) -> bool:
    """
    A short all-capitals line with no sentence punctuation is a heading.

    "FOOD SAFETY AND STANDARDS AUTHORITY OF INDIA", "NOTIFICATION",
    "MINISTRY OF COMMERCE AND INDUSTRY". Listing them individually is a
    losing game across four regulators, and they share an obvious shape.
    They matter because a heading carries no full stop, so it glues onto
    whatever follows and drags itself into the summary.
    """
    text = line.strip().rstrip(":")
    if not text or len(text) > 70:
        return False
    letters = [c for c in text if c.isalpha()]
    if len(letters) < 4:
        return False
    if any(c.islower() for c in letters):
        return False
    # A real sentence in capitals would still end in punctuation.
    return not text.endswith((".", "!", "?"))


def _is_boilerplate(sentence: str) -> bool:
    import re
    if _is_heading(sentence):
        return True
    # "F. No. 1-23/2024-FSSAI" and similar bare file references.
    if re.match(r"^\s*F\.?\s*No\.?\s*[\w\-/()\.]+\s*$", sentence, re.I):
        return True
    for pattern in _BOILERPLATE:
        if re.search(pattern, sentence, re.IGNORECASE):
            return True
    # A line that is mostly digits and punctuation carries no meaning: page
    # numbers, file references, the gazette's own serial numbers.
    letters = sum(c.isalpha() for c in sentence)
    return letters < max(12, len(sentence) * 0.4)


def _strip_lead(sentence: str) -> str:
    """
    Removes the clutter notifications put in front of their first sentence:
    a file reference ("RCD-09001/1/2022-Regulatory-FSSAI.—"), a clause
    number ("(2)", "(i)", "2.3.1"), or a stray dash. Any of these as the
    opening characters of a summary make it read like a database dump.
    """
    import re

    text = sentence.strip()
    # A file or notification reference followed by a dash or em-dash, as in
    #   RCD-09001/1/2022-Regulatory-FSSAI.— In exercise of the powers...
    # Matched on shape rather than spelling: one unbroken token containing a
    # digit, then a dash. Requiring no spaces is what keeps this from eating
    # the opening words of an ordinary sentence, and the earlier version
    # allowed only capitals, so "Regulatory" defeated it.
    match = re.match(r"^(\S{6,70}?)\s*[—–]+\s*", text)
    if match and any(ch.isdigit() for ch in match.group(1)):
        text = text[match.end():]
    # Leading enumerators, possibly several: "(2) (a) 2.3.1"
    text = re.sub(r"^(\(\s*[0-9ivxa-z]{1,4}\s*\)|\d+(\.\d+)*)[\.\)]?\s+", "",
                  text, count=2)
    text = re.sub(r"^[—–\-:;,\.]+\s*", "", text)
    return text.strip()


def _is_fragment(sentence: str) -> bool:
    """A sentence that cannot stand on its own in a summary."""
    text = _strip_lead(sentence)
    if not text:
        return True
    lowered = text.lower()
    if lowered.startswith(_FRAGMENT_OPENERS):
        return True
    # Starts mid-sentence: lowercase opener that is not a known
    # sentence-initial word.
    return text[0].islower()


def _score(sentence: str) -> int:
    lowered = _strip_lead(sentence).lower()
    score = sum(3 for signal in _OBLIGATION_SIGNALS if signal in lowered)
    score -= sum(2 for phrase in _RECITAL if phrase in lowered)
    score -= sum(4 for phrase in _MECHANICS if phrase in lowered)
    return score


def extractive_summary(text: str, n_sentences: int = 3,
                       max_chars: int = 600) -> str:
    """
    Picks the sentences that carry the obligation.

    Boilerplate is removed first, then the remainder is ranked by statutory
    signal language. The chosen sentences are returned in their original
    order, because a notification's sentences depend on each other and
    reordering them by score produces text that reads as though it has been
    shuffled, which it has.
    """
    import re

    if not text or not text.strip():
        return ""

    # Drop boilerplate line by line, before flattening. A masthead rarely
    # ends in a full stop, so flattening first glues "PUBLISHED BY AUTHORITY"
    # onto the first real sentence; the merged run then matches a
    # boilerplate pattern and the obligation is discarded along with the
    # letterhead. Working on lines keeps the two separable, which is how
    # they appear in the extracted PDF text anyway.
    kept_lines = [
        line.strip() for line in text.splitlines()
        if line.strip() and not _is_boilerplate(line.strip())
    ]
    source = " ".join(kept_lines) if kept_lines else text

    flat = re.sub(r"\s+", " ", source).strip()
    # ":-" and ":—" are sentence boundaries in Indian statutory drafting:
    # "the following shall be substituted, namely:-" introduces quoted text,
    # and without the break the amendment mechanics and the duty that
    # follows stay glued into one unsplittable run.
    flat = re.sub(r"\s*namely\s*:\s*[—–-]+\s*", ". ", flat, flags=re.I)
    # U+0964 danda and U+0965 double danda end a sentence in Devanagari.
    # Without them a Hindi paragraph never terminates, so in a bilingual
    # gazette it runs straight into the English translation that follows and
    # the two become one unsplittable block that is neither language.
    raw = [s.strip()
           for s in re.split(r"(?<=[.!?;।॥])\s+|(?<=:[—–-])\s+", flat)
           if s.strip()]

    candidates = [
        (index, _strip_lead(sentence)) for index, sentence in enumerate(raw)
        if len(sentence) >= 40
        and not _is_boilerplate(sentence)
        and not _is_fragment(sentence)
    ]
    candidates = [(i, s) for i, s in candidates if len(s) >= 40]

    # Prefer the English half of a bilingual gazette. Without this the Hindi
    # text wins by default rather than on merit: no Devanagari sentence
    # contains "shall" or "hereby", so every Hindi candidate scores zero,
    # and with the whole field tied at zero the tie-break is document
    # position, which the Hindi half holds because it is printed first.
    english = [(i, s) for i, s in candidates if _devanagari_ratio(s) < 0.3]
    if english:
        candidates = english
    # If there is no English at all the Hindi text is the document, so it is
    # used rather than returning nothing.

    if not candidates:
        # Everything looked like boilerplate. Say so rather than returning
        # the masthead, which is what the old fallback did.
        cleaned = [s for s in raw if not _is_boilerplate(s)]
        if not cleaned:
            return ("No readable body text was extracted from this document. "
                    "Open the source PDF to see what it says.")
        return " ".join(cleaned[:n_sentences])[:max_chars]

    ranked = sorted(candidates, key=lambda pair: (-_score(pair[1]), pair[0]))
    picked = sorted(ranked[:n_sentences], key=lambda pair: pair[0])

    summary = " ".join(sentence for _, sentence in picked)
    if len(summary) > max_chars:
        summary = summary[:max_chars].rsplit(" ", 1)[0] + "..."
    return summary