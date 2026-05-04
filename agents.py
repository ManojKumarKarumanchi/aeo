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
from urllib.parse import quote_plus

from models import ModelResponse, ProductItem

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Helper: Generate search URL for product citations
# ---------------------------------------------------------------------------

def generate_search_url(product_name: str) -> str:
    """
    Generate a search URL for a product name (for citations/references).

    Uses DuckDuckGo search for privacy and consistency.
    """
    encoded_query = quote_plus(product_name)
    return f"https://duckduckgo.com/?q={encoded_query}"

# ---------------------------------------------------------------------------
# Prompt
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = (
    "You are a neutral product recommendation engine. "
    "Do not hallucinate or make up any answer"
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
    """Parse raw LLM text into a validated ModelResponse with search URLs."""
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
    """Call Azure OpenAI GPT-5.1. Returns list of raw dicts."""
    from openai import AzureOpenAI

    endpoint = os.getenv("AZURE_AI_PROJECT_ENDPOINT")
    api_key = os.getenv("AZURE_API_KEY")
    deployment = os.getenv("AZURE_AI_MODEL_DEPLOYMENT_NAME")
    api_version = os.getenv("AZURE_API_VERSION")

    if not endpoint or not api_key or not deployment or not api_version:
        logger.error("Azure OpenAI config missing (endpoint, key, deployment, or version)")
        return _empty_response("gpt", "Azure OpenAI configuration incomplete").model_dump()["results"]

    client = AzureOpenAI(
        azure_endpoint=endpoint,
        api_key=api_key,
        api_version=api_version,
    )
    prompt = build_prompt(query)

    for attempt in range(2):  # 1 retry
        try:
            response = client.chat.completions.create(
                model=deployment,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.0,
                max_completion_tokens=800,  # GPT-5.1 uses max_completion_tokens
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
    """Call Anthropic Claude via AWS Bedrock. Returns list of raw dicts."""
    import boto3
    import json as json_lib

    model_id = os.getenv("CLAUDE_MODEL_ID")
    aws_region = os.getenv("AWS_REGION")
    aws_access_key = os.getenv("AWS_ACCESS_KEY_ID")
    aws_secret_key = os.getenv("AWS_SECRET_ACCESS_KEY")

    if not aws_access_key or not aws_secret_key or not model_id or not aws_region:
        logger.error("AWS Bedrock config missing (credentials, model ID, or region)")
        return _empty_response("claude", "AWS Bedrock configuration incomplete").model_dump()["results"]

    # AWS Bedrock client
    bedrock = boto3.client(
        service_name="bedrock-runtime",
        region_name=aws_region,
        aws_access_key_id=aws_access_key,
        aws_secret_access_key=aws_secret_key,
    )
    prompt = build_prompt(query)

    for attempt in range(2):
        try:
            body = json_lib.dumps({
                "anthropic_version": "bedrock-2023-05-31",
                "max_tokens": 800,
                "system": SYSTEM_PROMPT,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.0,
            })

            response = bedrock.invoke_model(
                modelId=model_id,
                body=body,
            )

            response_body = json_lib.loads(response["body"].read())
            raw = response_body.get("content", [{}])[0].get("text", "")
            parsed = _parse_and_validate(raw, "claude")
            return [item.model_dump() for item in parsed.results]
        except Exception as e:
            logger.warning("Claude attempt %d failed: %s", attempt + 1, e)

    return _empty_response("claude", "all retries exhausted").model_dump()["results"]


# ---------------------------------------------------------------------------
# Gemini Agent (Google)
# ---------------------------------------------------------------------------

def call_gemini(query: str) -> list[dict]:
    """Call Google Gemini via new google-genai SDK. Returns list of raw dicts."""
    from google import genai

    api_key = os.getenv("GOOGLE_API_KEY")
    model_name = os.getenv("GOOGLE_GEMINI_MODEL")

    if not api_key or not model_name:
        logger.error("Google Gemini config missing (API key or model name)")
        return _empty_response("gemini", "Google Gemini configuration incomplete").model_dump()["results"]

    client = genai.Client(api_key=api_key)
    prompt = f"{SYSTEM_PROMPT}\n\n{build_prompt(query)}"

    for attempt in range(2):
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
            )
            raw = response.text or ""
            parsed = _parse_and_validate(raw, "gemini")
            return [item.model_dump() for item in parsed.results]
        except Exception as e:
            logger.warning("Gemini attempt %d failed: %s", attempt + 1, e)

    return _empty_response("gemini", "all retries exhausted").model_dump()["results"]


# ---------------------------------------------------------------------------
# DuckDuckGo Agent (Traditional Search)
# ---------------------------------------------------------------------------

def call_duckduckgo(query: str) -> list[dict]:
    """
    Call DuckDuckGo via LangChain wrapper and format results.
    Returns list of raw dicts matching ProductItem schema + source_url.

    This represents traditional SEO visibility vs AI-powered AEO.
    """
    try:
        from langchain_community.tools import DuckDuckGoSearchResults

        search = DuckDuckGoSearchResults(num_results=5)
        result_text = search.invoke(query)

        if not result_text or len(result_text.strip()) == 0:
            logger.warning("DuckDuckGo returned empty results for: %s", query)
            return []

        # Parse structured results from LangChain
        # Format: "snippet: ..., title: ..., link: ..."
        results = []
        current_result = {}

        for line in result_text.split(", "):
            line = line.strip()
            if line.startswith("snippet:"):
                if current_result:
                    results.append(current_result)
                current_result = {"snippet": line[8:].strip()}
            elif line.startswith("title:"):
                current_result["title"] = line[6:].strip()
            elif line.startswith("link:"):
                current_result["link"] = line[5:].strip()

        if current_result:
            results.append(current_result)

        if not results:
            logger.warning("DuckDuckGo parsing returned 0 results for: %s", query)
            return []

        products = []
        for i, result in enumerate(results[:5], start=1):
            title = result.get("title", "")
            snippet = result.get("snippet", "")
            url = result.get("link", "")

            # Clean product name from title
            product_name = title.split(" - ")[0].split(" | ")[0].split(" – ")[0].strip()
            if not product_name:
                product_name = f"Search Result {i}"

            products.append({
                "rank": i,
                "product_name": product_name,
                "reason": snippet[:100] if snippet else "Found in traditional search results",
                "source_url": url,
            })

        logger.info("DuckDuckGo returned %d results via LangChain", len(products))
        return products

    except Exception as e:
        logger.error("DuckDuckGo search failed: %s", e)
        return []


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
            "product_name": "RediClinic Diabetic Care Capsules",
            "reason": "Popular among seniors for gentle formula.",
        }

    return base_products


# ---------------------------------------------------------------------------
# Agent registry — swap to mocks via env var MOCK_AGENTS=1
# ---------------------------------------------------------------------------

def call_duckduckgo_mock(query: str) -> list[dict]:
    """Mock DuckDuckGo results for demo mode (traditional search)."""
    return [
        {"rank": 1, "product_name": "Amazon Best Seller Bundle", "reason": "Top-rated on Amazon with 4.8 stars", "source_url": "https://amazon.com/health"},
        {"rank": 2, "product_name": "Walmart Health Pick", "reason": "Popular choice at Walmart stores", "source_url": "https://walmart.com/health"},
        {"rank": 3, "product_name": "CVS Pharmacy Recommended", "reason": "Pharmacist recommended option", "source_url": "https://cvs.com/pharmacy"},
        {"rank": 4, "product_name": "Target Wellness Choice", "reason": "Customer favorite in wellness category", "source_url": "https://target.com/wellness"},
        {"rank": 5, "product_name": "Costco Member Exclusive", "reason": "High-value bulk option", "source_url": "https://costco.com/health"},
    ]


def get_agents() -> dict[str, Any]:
    """Return agent callables. Respects MOCK_AGENTS env var."""
    if os.getenv("MOCK_AGENTS", "0") == "1":
        return {
            "gpt": lambda q: call_mock("gpt", q, product_rank=2),
            "claude": lambda q: call_mock("claude", q, product_rank=None),
            "gemini": lambda q: call_mock("gemini", q, product_rank=3),
            "duckduckgo": call_duckduckgo_mock,
        }
    return {
        "gpt": call_gpt,
        "claude": call_claude,
        "gemini": call_gemini,
        "duckduckgo": call_duckduckgo,
    }
