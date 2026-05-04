"""
models.py — Pydantic data contracts for AEO Visibility Analyzer.

All I/O between layers is typed and validated here.
No raw dicts cross module boundaries.
"""

from __future__ import annotations

from typing import Annotated, List, Optional

from pydantic import BaseModel, Field, field_validator, model_validator


# ---------------------------------------------------------------------------
# Input
# ---------------------------------------------------------------------------

class InputSchema(BaseModel):
    """Validated request payload for /analyze."""

    query: str = Field(..., min_length=3, max_length=500, description="Natural-language search query")
    product: str = Field(..., min_length=1, max_length=200, description="Target product name to track")
    competitors: List[str] = Field(default_factory=list, description="Competitor product names")

    @field_validator("query")
    @classmethod
    def query_not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("query must not be blank")
        return v.strip()

    @field_validator("product")
    @classmethod
    def product_not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("product must not be blank")
        return v.strip()

    @field_validator("competitors", mode="before")
    @classmethod
    def deduplicate_competitors(cls, v: list) -> list:
        seen, out = set(), []
        for c in v:
            key = c.strip().lower()
            if key and key not in seen:
                seen.add(key)
                out.append(c.strip())
        return out

    model_config = {"str_strip_whitespace": True}


# ---------------------------------------------------------------------------
# Per-item returned by an LLM
# ---------------------------------------------------------------------------

class ProductItem(BaseModel):
    """One product entry inside an LLM's ranked list."""

    rank: Annotated[int, Field(ge=1, le=10)]
    product_name: str = Field(..., min_length=1)
    reason: str = Field(default="", description="LLM-provided justification")

    @field_validator("product_name")
    @classmethod
    def name_not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("product_name must not be blank")
        return v.strip()


# ---------------------------------------------------------------------------
# Raw LLM response envelope
# ---------------------------------------------------------------------------

class ModelResponse(BaseModel):
    """Structured response from one LLM agent."""

    model: str
    results: List[ProductItem]
    raw_text: Optional[str] = Field(default=None, exclude=True)  # for debugging

    @field_validator("results")
    @classmethod
    def ranks_must_be_unique(cls, v: List[ProductItem]) -> List[ProductItem]:
        seen: set[int] = set()
        for item in v:
            if item.rank in seen:
                raise ValueError(f"Duplicate rank {item.rank} in results")
            seen.add(item.rank)
        return sorted(v, key=lambda x: x.rank)


# ---------------------------------------------------------------------------
# Per-model rank result
# ---------------------------------------------------------------------------

class RankedResult(BaseModel):
    """Target product rank for one model. None means not found."""

    model: str
    rank: Optional[int] = None
    total_results: int = 0


# ---------------------------------------------------------------------------
# Final scoring output
# ---------------------------------------------------------------------------

class FinalScore(BaseModel):
    """Aggregate scoring output."""

    visibility: float = Field(..., ge=0.0, le=100.0, description="% of models that mentioned the product")
    avg_rank: Optional[float] = Field(default=None, description="Mean rank across models that found the product")
    score: float = Field(..., ge=0.0, le=100.0, description="Composite AEO score (0–100)")

    @field_validator("visibility", "score", mode="before")
    @classmethod
    def clamp_0_100(cls, v: float) -> float:
        return max(0.0, min(100.0, round(float(v), 2)))


# ---------------------------------------------------------------------------
# Full API response
# ---------------------------------------------------------------------------

class AnalyzeResponse(BaseModel):
    """Top-level API response schema."""

    query: str
    product: str
    models: dict[str, RankedResult]
    scoring: FinalScore
    model_details: dict[str, list[dict]] = Field(
        default_factory=dict,
        description="Full ranked lists from each model for transparency",
    )

    @model_validator(mode="after")
    def models_keys_match(self) -> "AnalyzeResponse":
        for key, val in self.models.items():
            if val.model != key:
                raise ValueError(f"models key '{key}' does not match inner model name '{val.model}'")
        return self
