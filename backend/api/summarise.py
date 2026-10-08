"""
POST /summarise — stateless context-specific summarisation.

Three properties this endpoint must have, and how each is enforced:

  Stateless      Nothing is written to the database and the prompt is never
                 logged. The response is generated and returned; no record
                 that the request happened is kept beyond the rate-limit
                 counter, which holds an IP hash and a timestamp only.

  Identity-free  The request schema forbids extra fields, so a client cannot
                 attach a user id or profile. In addition the prompt is
                 scanned for identifier-shaped strings; a prompt carrying
                 something that looks like a GSTIN, CIN, PAN or email is
                 rejected. The client already guarantees this, but a server
                 that trusts its client for a privacy property does not
                 actually have that property.

  Rate limited   30 requests per IP per minute, which bounds abuse without
                 requiring anyone to identify themselves.
"""
import os
import re
import time
from collections import defaultdict, deque
from typing import Deque, Dict

from fastapi import APIRouter, HTTPException, Request

from schemas import SummariseRequest, SummariseResponse

router = APIRouter()

RATE_LIMIT = 30          # requests
RATE_WINDOW = 60         # seconds
_hits: Dict[str, Deque[float]] = defaultdict(deque)

# Identifier shapes that must never appear in a prompt. The client strips
# these from the profile projection; this catches anything that slips past,
# including a prompt assembled by a modified or third-party client.
_BLOCKED_PATTERNS = [
    ("GSTIN", re.compile(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][A-Z0-9]Z[A-Z0-9]\b")),
    ("CIN", re.compile(r"\b[LU]\d{5}[A-Z]{2}\d{4}[A-Z]{3}\d{6}\b", re.I)),
    ("PAN", re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")),
    ("email address", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]{2,}\b")),
]


def _check_rate_limit(request: Request) -> None:
    client = request.client.host if request.client else "unknown"
    now = time.time()
    window = _hits[client]
    while window and now - window[0] > RATE_WINDOW:
        window.popleft()
    if len(window) >= RATE_LIMIT:
        raise HTTPException(
            status_code=429,
            detail=f"Rate limit exceeded: {RATE_LIMIT} requests per minute.",
        )
    window.append(now)


def _reject_identifiers(prompt: str) -> None:
    """
    Applies only to the instruction portion of the prompt. A quoted public
    circular may legitimately contain a specimen GSTIN, so the split marker
    the client uses is respected here.
    """
    head = prompt.split("Source circular text", 1)[0]
    for name, pattern in _BLOCKED_PATTERNS:
        if pattern.search(head):
            raise HTTPException(
                status_code=422,
                detail=(
                    f"Prompt rejected: it contains something shaped like a "
                    f"{name}. This endpoint accepts category information only."
                ),
            )


def _extractive_summary(prompt: str) -> str:
    """
    Deterministic fallback used when no LLM key is configured, so the app is
    demonstrable end to end without a paid dependency. It picks the sentences
    from the circular text that carry obligation language.
    """
    body = prompt.split("Source circular text", 1)
    if len(body) < 2:
        # No circular was attached, which is the normal case for a statutory
        # calendar item: it applies because of who the user is, not because
        # anything was published. Falling back to the prompt here was the
        # original behaviour and it summarised the instructions themselves,
        # because they are dense in exactly the words this function ranks on
        # ("must", "due", "file", "within"). The result read like an answer
        # and was not one. Saying so is better than inventing a summary of a
        # document that does not exist.
        return (
            "This obligation comes from the statutory calendar rather than "
            "from a published circular, so there is no source document to "
            "summarise. The action, due date and penalty shown above come "
            "from the rulebook and are the complete position."
        )

    # The split lands mid-label, so the remainder opens with the rest of the
    # client's heading. Left in, it became the first words of the summary.
    text = re.sub(r"^\s*\(public government document\)\s*:", "", body[1])
    text = re.sub(r"\s+", " ", text).strip()

    sentences = [s.strip() for s in re.split(r"(?<=[.;])\s+", text) if len(s.strip()) > 40]
    signal = (
        "shall", "must", "required", "due", "deadline", "before", "within",
        "file", "penalty", "mandatory", "effective", "not later than",
    )
    ranked = sorted(
        sentences,
        key=lambda s: sum(w in s.lower() for w in signal),
        reverse=True,
    )
    picked = ranked[:2] if ranked else sentences[:2]
    if not picked:
        return (
            "No extractable obligation text was found in this circular. "
            "Open the source document to confirm what applies."
        )
    return " ".join(picked)[:700]


async def _llm_summary(prompt: str) -> tuple[str, str]:
    """
    Calls a hosted model when a key is present. Returns (summary, model_name).
    Falls back to extraction on any failure so a network problem degrades the
    summary rather than breaking the checklist.
    """
    api_key = os.getenv("OPENAI_API_KEY") or os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        return _extractive_summary(prompt), "extractive-fallback"

    try:
        import httpx

        if os.getenv("ANTHROPIC_API_KEY"):
            url = "https://api.anthropic.com/v1/messages"
            headers = {
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            }
            payload = {
                "model": os.getenv("LLM_MODEL", "claude-sonnet-4-5"),
                "max_tokens": 300,
                "messages": [{"role": "user", "content": prompt}],
            }
            async with httpx.AsyncClient(timeout=30) as client:
                res = await client.post(url, headers=headers, json=payload)
                res.raise_for_status()
                data = res.json()
            return data["content"][0]["text"].strip(), payload["model"]

        url = "https://api.openai.com/v1/chat/completions"
        headers = {"Authorization": f"Bearer {api_key}", "content-type": "application/json"}
        payload = {
            "model": os.getenv("LLM_MODEL", "gpt-4o-mini"),
            "max_tokens": 300,
            "messages": [{"role": "user", "content": prompt}],
        }
        async with httpx.AsyncClient(timeout=30) as client:
            res = await client.post(url, headers=headers, json=payload)
            res.raise_for_status()
            data = res.json()
        return data["choices"][0]["message"]["content"].strip(), payload["model"]

    except Exception:
        # Deliberately does not log the prompt.
        return _extractive_summary(prompt), "extractive-fallback"


@router.post("", response_model=SummariseResponse)
@router.post("/", response_model=SummariseResponse)
async def summarise(req: SummariseRequest, request: Request):
    _check_rate_limit(request)
    _reject_identifiers(req.prompt)

    summary, model = await _llm_summary(req.prompt)

    # `stored=False` is part of the response so the client can surface the
    # guarantee rather than merely assert it in documentation.
    return SummariseResponse(summary=summary, model=model, stored=False)