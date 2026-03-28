"""
Policy Summariser
-----------------
Extractive stub — returns the first N sentences.
Replace `_llm_summarise` with an actual LLM call when ready.
"""
import re


def _split_sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]


def extractive_summary(text: str, n_sentences: int = 3) -> str:
    """Return the first n_sentences as a naive extractive summary."""
    sentences = _split_sentences(text)
    return " ".join(sentences[:n_sentences])


def _llm_summarise(text: str, max_tokens: int = 200) -> str:
    """
    TODO: Replace this stub with an actual LLM call.
    Example: call OpenAI / Gemini API with an anonymised prompt.
    """
    return extractive_summary(text)


def summarise(text: str, use_llm: bool = False, max_tokens: int = 200, n_sentences: int = 3) -> str:
    if use_llm:
        return _llm_summarise(text, max_tokens=max_tokens)
    return extractive_summary(text, n_sentences=n_sentences)
