"""
agents.py — LLM agent callouts for GPT, Claude, and Gemini.

Each agent:
  1. Builds a strict JSON-only prompt
  2. Calls the LLM API
  3. Parses + validates with Pydantic
  4. Retries once on parse failure
  5. Returns empty list as fallback (never crashes the pipeline)
"""

from __future__ import annotations

import json
import logging
import os
import re
from typing import Any

from models import ModelResponse, ProductItem

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Prompt
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = (
    "You are a neutral product recommendation engine. "
    "Return ONLY valid JSON. No prose, no markdown fences, no explanation."
)


def build_prompt(query: str) -> str:
    return f"""Query: "{query}"

List the top 5 products a consumer should consider for this query.
Return ONLY a JSON array in this exact format:

[
  {{
    "rank": 1,
    "product_name": "...",
    "reason": "one sentence why"
  }}
]

Rules:
- Exactly 1 through 5 items (or fewer if truly fewer exist)
- Ranks must be unique integers starting at 1
- product_name must be a real, specific product brand+name
- No markdown, no explanation outside the JSON array
"""


# ---------------------------------------------------------------------------
# JSON parsing with repair
# ---------------------------------------------------------------------------

def _extract_json_array(text: str) -> list[dict]:
    """
    Extract the first JSON array from text, handling common LLM quirks:
    - Markdown code fences (```json ... ```)
    - Leading/trailing prose
    - Trailing commas (limited repair)
    """
    # Strip markdown fences
    text = re.sub(r"```(?:json)?", "", text).strip()

    # Find first '[' and last ']'
    start = text.find("[")
    end = text.rfind("]")
    if start == -1 or end == -1 or end < start:
        raise ValueError("No JSON array found in response")

    json_str = text[start : end + 1]

    # Remove trailing commas before ] or } (common LLM bug)
    json_str = re.sub(r",\s*([\]}])", r"\1", json_str)

    return json.loads(json_str)


def _parse_and_validate(raw_text: str, model_name: str) -> ModelResponse:
    """Parse raw LLM text into a validated ModelResponse."""
    items_raw = _extract_json_array(raw_text)

    validated_items: list[ProductItem] = []
    seen_ranks: set[int] = set()

    for item in items_raw:
        try:
            pi = ProductItem.model_validate(item)
            if pi.rank not in seen_ranks:
                seen_ranks.add(pi.rank)
                validated_items.append(pi)
        except Exception as e:
            logger.warning("Skipping invalid item from %s: %s — %s", model_name, item, e)

    return ModelResponse(model=model_name, results=validated_items, raw_text=raw_text)


def _empty_response(model_name: str, reason: str) -> ModelResponse:
    logger.error("Agent '%s' returning empty — reason: %s", model_name, reason)
    return ModelResponse(model=model_name, results=[])


# ---------------------------------------------------------------------------
# GPT Agent (OpenAI)
# ---------------------------------------------------------------------------

def call_gpt(query: str) -> list[dict]:
    """Call OpenAI GPT-4o-mini. Returns list of raw dicts."""
    from openai import OpenAI

    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        return _empty_response("gpt", "OPENAI_API_KEY not set").results

    client = OpenAI(api_key=api_key)
    prompt = build_prompt(query)

    for attempt in range(2):  # 1 retry
        try:
            response = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.2,
                max_tokens=800,
            )
            raw = response.choices[0].message.content or ""
            parsed = _parse_and_validate(raw, "gpt")
            return [item.model_dump() for item in parsed.results]
        except Exception as e:
            logger.warning("GPT attempt %d failed: %s", attempt + 1, e)

    return _empty_response("gpt", "all retries exhausted").model_dump()["results"]


# ---------------------------------------------------------------------------
# Claude Agent (Anthropic)
# ---------------------------------------------------------------------------

def call_claude(query: str) -> list[dict]:
    """Call Anthropic Claude. Returns list of raw dicts."""
    import anthropic

    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        return _empty_response("claude", "ANTHROPIC_API_KEY not set").results

    client = anthropic.Anthropic(api_key=api_key)
    prompt = build_prompt(query)

    for attempt in range(2):
        try:
            message = client.messages.create(
                model="claude-haiku-4-5-20251001",
                max_tokens=800,
                system=SYSTEM_PROMPT,
                messages=[{"role": "user", "content": prompt}],
            )
            raw = message.content[0].text if message.content else ""
            parsed = _parse_and_validate(raw, "claude")
            return [item.model_dump() for item in parsed.results]
        except Exception as e:
            logger.warning("Claude attempt %d failed: %s", attempt + 1, e)

    return _empty_response("claude", "all retries exhausted").model_dump()["results"]


# ---------------------------------------------------------------------------
# Gemini Agent (Google)
# ---------------------------------------------------------------------------

def call_gemini(query: str) -> list[dict]:
    """Call Google Gemini. Returns list of raw dicts."""
    import google.generativeai as genai

    api_key = os.getenv("GOOGLE_API_KEY")
    if not api_key:
        return _empty_response("gemini", "GOOGLE_API_KEY not set").results

    genai.configure(api_key=api_key)
    prompt = f"{SYSTEM_PROMPT}\n\n{build_prompt(query)}"

    for attempt in range(2):
        try:
            model = genai.GenerativeModel("gemini-1.5-flash")
            response = model.generate_content(
                prompt,
                generation_config=genai.types.GenerationConfig(
                    temperature=0.2,
                    max_output_tokens=800,
                ),
            )
            raw = response.text or ""
            parsed = _parse_and_validate(raw, "gemini")
            return [item.model_dump() for item in parsed.results]
        except Exception as e:
            logger.warning("Gemini attempt %d failed: %s", attempt + 1, e)

    return _empty_response("gemini", "all retries exhausted").model_dump()["results"]


# ---------------------------------------------------------------------------
# Mock agents (used in tests and when API keys are absent)
# ---------------------------------------------------------------------------

def call_mock(model_name: str, query: str, product_rank: int | None = None) -> list[dict]:
    """
    Deterministic mock that returns a fixed ranked list.
    If product_rank is given, inject a fake product entry at that rank.
    """
    base_products = [
        {"rank": 1, "product_name": "NatureMade Magnesium 250mg", "reason": "Trusted brand with high absorption."},
        {"rank": 2, "product_name": "Pure Encapsulations Magnesium", "reason": "Practitioner-grade quality."},
        {"rank": 3, "product_name": "Thorne Magnesium Bisglycinate", "reason": "Excellent bioavailability."},
        {"rank": 4, "product_name": "Doctor's Best High Absorption Magnesium", "reason": "Cost-effective chelated form."},
        {"rank": 5, "product_name": "Life Extension Magnesium Caps", "reason": "Multiple forms combined."},
    ]

    if product_rank is not None and 1 <= product_rank <= 5:
        # Replace the slot at product_rank with the mock target
        base_products[product_rank - 1] = {
            "rank": product_rank,
            "product_name": "XYZ Magnesium Capsules",
            "reason": "Popular among seniors for gentle formula.",
        }

    return base_products


# ---------------------------------------------------------------------------
# Agent registry — swap to mocks via env var MOCK_AGENTS=1
# ---------------------------------------------------------------------------

def get_agents() -> dict[str, Any]:
    """Return agent callables. Respects MOCK_AGENTS env var."""
    if os.getenv("MOCK_AGENTS", "0") == "1":
        return {
            "gpt": lambda q: call_mock("gpt", q, product_rank=2),
            "claude": lambda q: call_mock("claude", q, product_rank=None),
            "gemini": lambda q: call_mock("gemini", q, product_rank=3),
        }
    return {
        "gpt": call_gpt,
        "claude": call_claude,
        "gemini": call_gemini,
    }
