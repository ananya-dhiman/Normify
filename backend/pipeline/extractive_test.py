"""
extractive_test.py — checks for the circular summariser.

No dependencies, no database, no network.

The check that matters most is the first one. Every gazette circular in the
database was once summarised as the Gazette of India registry number,
because the fallback took the first 400 characters and a gazette opens with
its masthead. It read like a Unicode bug and was not one: the text had
extracted perfectly and the wrong part of it was chosen.

    python pipeline/extractive_test.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from pipeline.extractive import extractive_summary  # noqa: E402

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


GAZETTE = """रजिस्ट्री स.ं डी.एल.- 33004/99 REGD. No. D. L.-33004/99
EXTRAORDINARY
PART II - Section 3 - Sub-section (i)
PUBLISHED BY AUTHORITY
No. 412 NEW DELHI, THE 18 SEPTEMBER 2026
MINISTRY OF HEALTH AND FAMILY WELFARE
(Food Safety and Standards Authority of India)
NOTIFICATION
In exercise of the powers conferred by clause (e) of sub-section (2) of \
section 92 of the Food Safety and Standards Act, 2006, the Food Authority \
hereby makes the following regulations.
Every food business operator engaged in the manufacture of pre-packaged \
food shall declare the nutritional information per 100 grams on the \
principal display panel.
These regulations shall come into force on the 1st day of April 2027.
Any contravention shall be punishable with a penalty which may extend to \
two lakh rupees."""

CBIC = """Circular No. 212/6/2026-GST
F. No. CBIC-20001/8/2026-GST
Government of India
Ministry of Finance
Department of Revenue
Central Board of Indirect Taxes and Customs
References have been received seeking clarification on the rate of GST \
applicable to pre-packaged and labelled savoury snacks.
It is clarified that such goods shall attract GST at the rate of 12 per \
cent with effect from 1 November 2026.
Suitable trade notices may be issued to publicise the contents of this \
circular."""


print("\nthe masthead bug")


def _no_registry_number():
    summary = extractive_summary(GAZETTE)
    assert "रजिस्ट्री" not in summary, \
        f"the gazette registry masthead is in the summary: {summary[:80]}"
    assert "REGD" not in summary, \
        f"the registration number is in the summary: {summary[:80]}"
    assert "33004" not in summary, \
        f"the printer's registration number is in the summary: {summary[:80]}"


check("a gazette masthead never becomes the summary", _no_registry_number)


def _picks_the_obligation():
    summary = extractive_summary(GAZETTE)
    assert "shall declare the nutritional information" in summary, \
        f"the actual obligation is missing: {summary[:120]}"


check("the sentence carrying the obligation is chosen", _picks_the_obligation)


def _first_n_would_have_failed():
    """Guards against anyone reverting to the naive baseline."""
    import re
    flat = re.sub(r"\s+", " ", GAZETTE)
    naive = " ".join(
        [s.strip() for s in re.split(r"(?<=[.!?])\s+", flat) if s.strip()][:3]
    )
    assert "रजिस्ट्री" in naive, \
        "this fixture no longer reproduces the original bug; it should"
    assert extractive_summary(GAZETTE) != naive, \
        "the summariser has reverted to taking the first N sentences"


check("the first-N baseline still fails on this fixture, and we do not",
      _first_n_would_have_failed)


print("\nother document shapes")


def _cbic_circular():
    summary = extractive_summary(CBIC)
    assert "CBIC-20001" not in summary, "the file number is letterhead"
    assert "12 per cent" in summary or "clarified" in summary, \
        f"the clarification itself should be chosen: {summary[:120]}"


check("a CBIC circular is summarised from its ruling, not its letterhead",
      _cbic_circular)


def _short_document_survives():
    text = ("The due date for furnishing FORM GSTR-3B for August 2026 is "
            "hereby extended to 25 September 2026.")
    summary = extractive_summary(text)
    assert "25 September 2026" in summary, \
        "a document too short to need summarising should pass through"


check("a short document passes through intact", _short_document_survives)


def _recital_is_outranked():
    summary = extractive_summary(GAZETTE, n_sentences=1)
    assert "In exercise of the powers conferred" not in summary, \
        ("'In exercise of the powers conferred' is how every notification "
         "opens; it should lose to the sentence that states the duty")


check("boilerplate recital loses to the operative sentence",
      _recital_is_outranked)


def _original_order_kept():
    summary = extractive_summary(GAZETTE, n_sentences=3)
    force = summary.find("come into force")
    penalty = summary.find("punishable")
    assert force != -1 and penalty != -1, "expected both sentences"
    assert force < penalty, \
        "sentences must stay in document order, not be reordered by score"


check("chosen sentences stay in document order", _original_order_kept)


print("\nedge cases")


def _empty_input():
    assert extractive_summary("") == ""
    assert extractive_summary("   \n  ") == ""


check("empty input returns empty, not a crash", _empty_input)


def _boilerplate_only():
    summary = extractive_summary("रजिस्ट्री स.ं डी.एल.- 33004/99 REGD. No. D.")
    assert "No readable body text" in summary, \
        f"should say nothing usable was found, got: {summary[:80]}"


check("a document that is only masthead says so", _boilerplate_only)


def _length_is_bounded():
    long_text = "\n".join(
        f"Every registered person shall furnish the return within {i} days "
        f"of the end of the tax period as prescribed." for i in range(60)
    )
    summary = extractive_summary(long_text)
    assert len(summary) <= 620, f"summary ran to {len(summary)} characters"


check("a long document produces a bounded summary", _length_is_bounded)


def _no_dependencies():
    """
    The reason this module exists. If it ever grows a heavy import, it stops
    loading on a requirements-lite install and the masthead comes back.
    """
    # encoding is not optional here. On Windows read_text() defaults to
    # cp1252, which cannot decode the Devanagari in extractive.py's
    # boilerplate patterns, so this check died with a UnicodeDecodeError on
    # a file it was only meant to grep.
    source = (Path(__file__).parent / "extractive.py").read_text(
        encoding="utf-8")
    for banned in ("import torch", "import transformers", "from transformers",
                   "import sklearn", "from sklearn", "import numpy"):
        assert banned not in source, \
            f"extractive.py must stay dependency-free, found: {banned}"


check("the summariser has no heavy dependencies", _no_dependencies)



print("\nsummary readability")

AMENDMENT = """(2) They shall come into force on 1st April, 2027.
In the Food Safety and Standards (Laboratory and Sample Analysis) \
Regulations, 2011, in regulation 2.3, in sub-regulation 2.3.1, for clause 2, \
the following shall be substituted, namely:-
Every food analyst shall complete the analysis of a sample within fourteen \
days of its receipt and issue the report in the prescribed format."""

FILE_REF = """RCD-09001/1/2022-Regulatory-FSSAI.\u2014 In exercise of the powers \
conferred under sub-section (1) of section 11 of the Food Safety and \
Standards Act, 2006, the Food Authority hereby makes the following regulations.
The Central Advisory Committee shall meet at least twice in every financial year."""

FRAGMENT = """and notice is hereby given that the said draft regulations shall be \
taken into consideration after the expiry of a period of sixty days.
No food business operator shall manufacture or sell paneer made of \
constituents not derived from milk."""


def _no_file_reference():
    summary = extractive_summary(FILE_REF)
    assert not summary.startswith("RCD-"), \
        f"a summary must not open with a file reference: {summary[:60]}"


check("a leading file reference is stripped", _no_file_reference)


def _no_fragment_opener():
    summary = extractive_summary(FRAGMENT)
    assert not summary.lower().startswith("and "), \
        f"a summary must not open mid-sentence: {summary[:60]}"
    assert "paneer" in summary, "the actual prohibition should be chosen"


check("a sentence fragment is not chosen as the opener", _no_fragment_opener)


def _mechanics_lose_to_duty():
    summary = extractive_summary(AMENDMENT, n_sentences=2)
    assert "sub-regulation" not in summary, \
        f"clause renumbering is not a summary: {summary[:120]}"
    assert "food analyst shall complete the analysis" in summary, \
        f"the duty the amendment creates should be chosen: {summary[:120]}"


check("clause renumbering loses to the duty it creates",
      _mechanics_lose_to_duty)


def _enumerator_stripped():
    summary = extractive_summary(AMENDMENT, n_sentences=1)
    assert not summary.startswith("(2)"), \
        f"a leading clause number should be removed: {summary[:40]}"


check("a leading clause number is removed", _enumerator_stripped)



print("\nbilingual gazettes")

BILINGUAL = """रजिस्ट्री स.ं डी.एल.- 33004/99 REGD. No. D. L.-33004/99
563] NEW DELHI, FRIDAY, SEPTEMBER 18, 2026/BHADRA 27, 1948
भारतीय खाद्य सुरक्षा और मानक प्राधिकरण फा. सं. आरसीडी-09001/1/2022-विनियामक-एफएसएसएआई.— खाद्य सुरक्षा और मानक अधिनियम, 2006 की धारा 11 की उपधारा (1) के तहत प्रदत्त शक्तियों का प्रयोग करते हुए खाद्य प्राधिकरण केंद्रीय सलाहकार समिति का गठन करता है।
FOOD SAFETY AND STANDARDS AUTHORITY OF INDIA
RCD-09001/1/2022-Regulatory-FSSAI.— In exercise of the powers conferred under sub-section (1) of section 11 of the Food Safety and Standards Act, 2006, the Food Authority hereby constitutes the Central Advisory Committee.
The Central Advisory Committee shall meet at least twice in every financial year."""


def _prefers_english():
    summary = extractive_summary(BILINGUAL, n_sentences=2)
    from pipeline.extractive import _devanagari_ratio
    assert _devanagari_ratio(summary) < 0.1, \
        f"the English half should be summarised, got: {summary[:90]}"
    assert "Central Advisory Committee shall meet" in summary, \
        f"the operative English sentence should be chosen: {summary[:120]}"


check("the English half of a bilingual gazette is summarised",
      _prefers_english)


def _gazette_issue_line_dropped():
    summary = extractive_summary(BILINGUAL)
    assert "563]" not in summary, "the gazette serial is not content"
    assert "BHADRA" not in summary, "the Saka-calendar date line is not content"


check("the gazette issue line is treated as masthead",
      _gazette_issue_line_dropped)


def _hindi_only_still_summarised():
    """A Hindi-only notification should not come back empty."""
    hindi = ("भारतीय खाद्य सुरक्षा और मानक प्राधिकरण की अधिसूचना के अनुसार सभी "
             "खाद्य कारोबारकर्ता को पंजीकरण कराना अनिवार्य है और यह नियम एक "
             "अप्रैल दो हजार सत्ताईस से लागू होगा।")
    summary = extractive_summary(hindi)
    assert len(summary) > 40 and "No readable body text" not in summary, \
        "with no English present the Hindi text is the document"


check("a Hindi-only notification is not discarded",
      _hindi_only_still_summarised)



HEADINGS = """FOOD SAFETY AND STANDARDS AUTHORITY OF INDIA
NOTIFICATION
F. No. 1-23/2024-FSSAI
Products already licensed under the 'Analogue in Dairy Context' category \
shall discontinue the use of the term Paneer in their nomenclature.
These regulations shall come into force on the date of their final publication."""


def _headings_dropped():
    summary = extractive_summary(HEADINGS, n_sentences=2)
    assert not summary.startswith("FOOD SAFETY AND STANDARDS AUTHORITY"), \
        f"an all-caps heading must not open the summary: {summary[:70]}"
    assert "NOTIFICATION" not in summary, "the word NOTIFICATION is a heading"
    assert "F. No." not in summary, "a bare file number is not content"
    assert "discontinue the use of the term Paneer" in summary, \
        f"the actual requirement should be chosen: {summary[:120]}"


check("all-caps headings and file numbers are dropped", _headings_dropped)


def _capitalised_sentence_is_kept():
    """
    The heading rule keys on shape, so it must not swallow a real sentence
    that happens to be set in capitals.
    """
    from pipeline.extractive import _is_heading
    assert not _is_heading("NO PERSON SHALL SELL SUCH FOOD."), \
        "a capitalised sentence ending in a full stop is not a heading"
    assert _is_heading("MINISTRY OF COMMERCE AND INDUSTRY"), \
        "a capitalised line with no terminator is a heading"


check("a sentence set in capitals is not mistaken for a heading",
      _capitalised_sentence_is_kept)


print(f"\n{_passed} checks passed" + (f", {_failed} FAILED" if _failed else ""))
sys.exit(1 if _failed else 0)