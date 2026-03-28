"""
POST /summarise — stateless LLM summarisation endpoint.
"""
from fastapi import APIRouter
from schemas import SummariseRequest, SummariseResponse

router = APIRouter()


@router.post("/", response_model=SummariseResponse)
async def summarise(req: SummariseRequest):
    # TODO: replace with actual LLM call (OpenAI / Gemini)
    stub_summary = f"[STUB] Summary of {len(req.text.split())} words of regulatory text."
    return SummariseResponse(summary=stub_summary)
