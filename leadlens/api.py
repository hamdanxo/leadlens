"""REST API: POST a message, get a structured lead back."""

from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor

from fastapi import FastAPI
from pydantic import BaseModel, Field

from . import __version__
from .extract import extract_lead
from .llm import LLMConfig
from .schema import Lead

DEFAULT_CATALOGUE = [
    name.strip() for name in os.getenv(
        "LEADLENS_CATALOGUE",
        "tile adhesive,grout,waterproofing,primer,sealant,epoxy,screed,paint,membrane,bitumen",
    ).split(",") if name.strip()
]

app = FastAPI(
    title="LeadLens",
    version=__version__,
    description="Turns messy WhatsApp and email enquiries into clean, CRM-ready leads.",
)


class ExtractRequest(BaseModel):
    text: str = Field(min_length=1, max_length=8000, examples=[
        "Hi, this is Omar from Gulf Star Contracting LLC. Need 120 bags tile adhesive "
        "and 40 drums waterproofing for a villa in JVC, urgent. Call 050 123 4567"
    ])
    catalogue: list[str] | None = Field(default=None, description="Product names to look for; defaults to the server list")


class ExtractResponse(BaseModel):
    lead: Lead
    engine: str


class BatchRequest(BaseModel):
    texts: list[str] = Field(min_length=1, max_length=100)
    catalogue: list[str] | None = None


@app.get("/health")
def health() -> dict:
    config = LLMConfig()
    return {"status": "ok", "version": __version__, "llm": config.enabled, "model": config.model if config.enabled else None}


@app.post("/extract", response_model=ExtractResponse)
def extract(request: ExtractRequest) -> ExtractResponse:
    lead, engine = extract_lead(request.text, request.catalogue or DEFAULT_CATALOGUE)
    return ExtractResponse(lead=lead, engine=engine)


@app.post("/extract/batch", response_model=list[ExtractResponse])
def extract_batch(request: BatchRequest) -> list[ExtractResponse]:
    catalogue = request.catalogue or DEFAULT_CATALOGUE
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda t: extract_lead(t, catalogue), request.texts))
    return [ExtractResponse(lead=lead, engine=engine) for lead, engine in results]
