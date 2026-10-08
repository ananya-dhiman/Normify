"""
Normify — FastAPI application entry point.

Run from the backend directory:
    uvicorn main:app --reload --port 8000

Interactive docs at http://localhost:8000/docs

There is no authentication layer here, and its absence is the design rather
than an omission. The server holds only public government circulars and the
public rulebook, so there is no per-user data for an auth layer to protect.
The user's company profile and checklist live in IndexedDB on their own
device and are never transmitted.
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.policies import router as policies_router
from api.runs import router as runs_router
from api.rules import router as rules_router
from api.subscribe import router as subscribe_router
from api.summarise import router as summarise_router
from db import init_db

@asynccontextmanager
async def lifespan(_app: FastAPI):
    # on_event("startup") is deprecated in current FastAPI; lifespan is the
    # supported hook.
    init_db()
    yield


app = FastAPI(
    lifespan=lifespan,
    title="Normify API",
    description=(
        "Regulatory compliance intelligence for Indian FMCG food businesses. "
        "Serves public government circulars (MCA, GST/CBIC, FSSAI) and the "
        "public compliance rulebook. Stores no user data."
    ),
    version="0.2.0",
)

app.add_middleware(
    CORSMiddleware,
    # The API serves only public data, so a permissive origin policy costs
    # nothing. Narrow this if the deployment ever adds a non-public endpoint.
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["*"],
)

app.include_router(policies_router, prefix="/policies", tags=["Policies"])
app.include_router(rules_router, tags=["Rulebook"])
app.include_router(runs_router, tags=["Ops"])
app.include_router(summarise_router, prefix="/summarise", tags=["Summarise"])
app.include_router(subscribe_router, prefix="/subscribe", tags=["Subscribe"])


@app.get("/health", tags=["Ops"])
def health():
    """
    Liveness plus a report of which scrapers loaded. A scraper whose optional
    dependencies are missing is skipped rather than fatal, so this is where
    you find out that happened.
    """
    try:
        from scrapers import registry_status
        scrapers = registry_status()
    except Exception as exc:
        scrapers = {"error": f"{type(exc).__name__}: {exc}"}

    return {
        "status": "ok",
        "version": app.version,
        "vertical": "fmcg_food",
        "stores_user_data": False,
        "scrapers": scrapers,
    }