"""
main.py — FastAPI entry point for AEO Visibility Analyzer.

Endpoints:
  GET  /          → health check
  POST /analyze   → full AEO analysis
  GET  /models    → list supported LLM models
"""

from __future__ import annotations

import logging
import os
import sys
from logging.handlers import TimedRotatingFileHandler

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

# Ensure package root is on path when run from anywhere
sys.path.insert(0, os.path.dirname(__file__))

load_dotenv()

from graph import run_orchestrator
from models import AnalyzeResponse, FinalScore, InputSchema, RankedResult
from normalizer import find_rank
from scorer import compute_score, interpret_score
from intent_validator import validate_intent

# Centralized logging: console + file with 7-day rotation
log_format = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
handlers = [
    logging.StreamHandler(),  # Console
    TimedRotatingFileHandler(
        filename="aeo_analyzer.log",
        when="midnight",
        interval=1,
        backupCount=7,  # Keep 7 days
        encoding="utf-8",
    ),
]

logging.basicConfig(
    level=logging.INFO,
    format=log_format,
    handlers=handlers,
)

# Suppress noisy third-party library logs
logging.getLogger("ddgs.ddgs").setLevel(logging.WARNING)
logging.getLogger("primp").setLevel(logging.WARNING)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------

app = FastAPI(
    title="AEO Visibility Analyzer",
    description=(
        "Queries GPT, Claude, and Gemini to determine how visible your product "
        "is in AI-powered search recommendations."
    ),
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

SUPPORTED_MODELS = ["gpt", "claude", "gemini", "duckduckgo"]

# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.get("/", tags=["Health"])
def health_check():
    return {"status": "ok", "service": "AEO Visibility Analyzer"}


@app.get("/models", tags=["Info"])
def list_models():
    return {"models": SUPPORTED_MODELS}


@app.post("/analyze", response_model=AnalyzeResponse, tags=["Analysis"])
def analyze(data: InputSchema):
    """
    Run AEO analysis for the given query + target product.

    Steps:
    0. Validate query intent (must be product recommendation)
    1. Fan out to GPT, Claude, Gemini in parallel via LangGraph
    2. Normalize product names and extract ranks
    3. Compute composite AEO score
    4. Return structured response
    """
    logger.info("Analyze request: query=%r product=%r competitors=%r", data.query, data.product, data.competitors)

    is_valid, error_msg = validate_intent(data.query, data.product, mode="permissive", competitors=data.competitors)
    if not is_valid:
        logger.warning("Validation failed: %s", error_msg)
        raise HTTPException(
            status_code=400,
            detail={
                "error": "Invalid request",
                "message": error_msg,
                "hint": "Ensure query, product, and competitors are valid and coherent"
            }
        )

    try:
        model_outputs = run_orchestrator(data.query)
    except Exception as e:
        logger.exception("Orchestrator failed")
        raise HTTPException(status_code=500, detail=f"Orchestrator error: {e}")

    ranks: list[int | None] = []
    ranked_results: dict[str, RankedResult] = {}
    model_details: dict[str, list[dict]] = {}

    for model_name in SUPPORTED_MODELS:
        results = model_outputs.get(model_name, [])
        rank = find_rank(results, data.product)
        ranks.append(rank)

        ranked_results[model_name] = RankedResult(
            model=model_name,
            rank=rank,
            total_results=len(results),
        )
        model_details[model_name] = results

    scoring = compute_score(ranks)
    label, description = interpret_score(scoring.score)

    logger.info(
        "Analysis complete — visibility=%.1f%% avg_rank=%s score=%.1f (%s)",
        scoring.visibility,
        scoring.avg_rank,
        scoring.score,
        label,
    )

    return AnalyzeResponse(
        query=data.query,
        product=data.product,
        models=ranked_results,
        scoring=scoring,
        model_details=model_details,
    )


# ---------------------------------------------------------------------------
# Dev runner
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
