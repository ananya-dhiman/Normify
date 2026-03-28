"""
Normify - FastAPI Application Entry Point
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.policies import router as policies_router
from api.summarise import router as summarise_router
from api.subscribe import router as subscribe_router

app = FastAPI(
    title="Normify API",
    description="Regulatory compliance intelligence platform",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register routers
app.include_router(policies_router, prefix="/policies", tags=["Policies"])
app.include_router(summarise_router, prefix="/summarise", tags=["Summarise"])
app.include_router(subscribe_router, prefix="/subscribe", tags=["Subscribe"])


@app.get("/health")
async def health():
    return {"status": "ok"}
