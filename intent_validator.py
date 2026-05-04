"""LLM-based query intent validation for AEO analysis."""

from __future__ import annotations

import json
import logging
import os
import re
from typing import Literal

logger = logging.getLogger(__name__)


INTENT_CLASSIFICATION_PROMPT = """Classify if this AEO analysis request is valid.

AEO analysis queries AI assistants for product recommendations and checks visibility.

Analyze:
1. Query: Is this a product recommendation question?
2. Product: Is this a plausible product name? (Allow typos/variations of real brands)
3. Competitors: Are these plausible competitor products (if provided)?
4. Coherence: Do query, product, and competitors align?

IMPORTANT: Accept spelling variations and typos of real product names (e.g., "Hersheleys" for "Hershey's").
REJECT: Random gibberish (e.g., "asdfghjkl", "hi hello xyz"), completely unrelated products, or nonsense words.

Valid examples:
Query: best protein powder for muscle building
Product: Optimum Nutrition Whey
Competitors: Dymatize ISO100, MyProtein Impact
→ Valid (all align)

Query: best protein powder
Product: Hersheleys protein powder
→ Valid (typo of Hershey's, but recognizable brand)

Query: top laptops for students
Product: Dell XPS 13
Competitors: MacBook Air, HP Pavilion
→ Valid (all align)

Invalid examples:
Query: best protein powder
Product: iPhone 15
→ Invalid (product mismatch)

Query: what is Python
Product: Python Book
→ Invalid (not product recommendation)

Query: best laptops
Product: asdfghjkl
→ Invalid (gibberish, not real product)

Query: best supplements
Product: hi hello
→ Invalid (nonsense words, not product name)

User Input:
Query: {query}
Product: {product}
Competitors: {competitors}

Respond with ONLY valid JSON:
{{
  "is_valid": true/false,
  "query_valid": true/false,
  "product_valid": true/false,
  "competitors_valid": true/false,
  "coherent": true/false,
  "reason": "brief explanation",
  "confidence": 0.0-1.0
}}"""


def classify_intent_with_llm(query: str, product: str, competitors: list[str]) -> tuple[bool, str, float]:
    """Use GPT to classify intent for query, product, and competitors."""
    try:
        from openai import AzureOpenAI

        endpoint = os.getenv("AZURE_AI_PROJECT_ENDPOINT")
        api_key = os.getenv("AZURE_API_KEY")
        deployment = os.getenv("AZURE_AI_MODEL_DEPLOYMENT_NAME")
        api_version = os.getenv("AZURE_API_VERSION")

        if not endpoint or not api_key or not deployment or not api_version:
            logger.warning("Azure OpenAI not configured, skipping LLM validation")
            return True, "LLM validation skipped", 0.5

        client = AzureOpenAI(
            azure_endpoint=endpoint,
            api_key=api_key,
            api_version=api_version,
        )

        competitors_str = ", ".join(competitors) if competitors else "None"

        response = client.chat.completions.create(
            model=deployment,
            messages=[{
                "role": "user",
                "content": INTENT_CLASSIFICATION_PROMPT.format(
                    query=query,
                    product=product,
                    competitors=competitors_str
                )
            }],
            temperature=0.0,
            max_completion_tokens=200,
        )

        result = json.loads(response.choices[0].message.content or "{}")

        is_valid = result.get("is_valid", False)
        reason = result.get("reason", "No reason provided")
        confidence = result.get("confidence", 0.5)

        logger.info(
            "Intent: valid=%s query_valid=%s product_valid=%s coherent=%s confidence=%.2f",
            is_valid,
            result.get("query_valid"),
            result.get("product_valid"),
            result.get("coherent"),
            confidence
        )

        return is_valid, reason, confidence

    except json.JSONDecodeError as e:
        logger.error("Failed to parse LLM response: %s", e)
        return True, "Classification error", 0.5

    except Exception as e:
        logger.error("LLM classification failed: %s", e)
        return True, "Classification unavailable", 0.5


def validate_format(query: str, product: str) -> tuple[bool, str | None]:
    """Validate query and product format."""
    if len(query.strip()) < 10:
        return False, "Query too short. Minimum 10 characters required."

    if len(query.strip()) > 300:
        return False, "Query too long. Maximum 300 characters allowed."

    if len(product.strip()) < 2:
        return False, "Product name too short. Provide full product name."

    if len(product.strip()) > 150:
        return False, "Product name too long. Maximum 150 characters allowed."

    special_char_ratio = len(re.findall(r'[^a-zA-Z0-9\s\-,.]', query)) / max(len(query), 1)
    if special_char_ratio > 0.3:
        return False, "Too many special characters. Use natural language."

    if re.search(r'(.)\1{10,}', query):
        return False, "Suspicious repeated characters detected."

    return True, None


def validate_intent(
    query: str,
    product: str,
    mode: Literal["strict", "permissive"] = "permissive",
    competitors: list[str] | None = None
) -> tuple[bool, str | None]:
    """Validate query, product, and competitors using LLM classification.

    Args:
        query: User search query
        product: Product name to track
        mode: strict (confidence >= 0.8) or permissive (>= 0.5)
        competitors: Optional list of competitor products

    Returns:
        (is_valid, error_message) tuple
    """
    competitors = competitors or []

    is_valid_format, format_error = validate_format(query, product)
    if not is_valid_format:
        return False, format_error

    is_valid, reason, confidence = classify_intent_with_llm(query, product, competitors)

    confidence_threshold = 0.8 if mode == "strict" else 0.5

    if not is_valid:
        logger.warning("Validation failed: %s (confidence=%.2f)", reason, confidence)
        return False, (
            f"Invalid request: {reason}\n\n"
            "Ensure:\n"
            "- Query asks for product recommendations\n"
            "- Product name is real and plausible\n"
            "- Product aligns with query category\n\n"
            "Example:\n"
            "Query: best protein powder for muscle building\n"
            "Product: Optimum Nutrition Whey\n"
            "Competitors: Dymatize ISO100, MyProtein Impact"
        )

    if confidence < confidence_threshold:
        logger.warning("Low confidence: %.2f < %.2f", confidence, confidence_threshold)
        if mode == "strict":
            return False, (
                f"Low confidence validation (confidence: {confidence:.0%})\n\n"
                "Please verify:\n"
                "- Query is a product recommendation question\n"
                "- Product name is spelled correctly\n"
                "- Product matches query category"
            )

    return True, None


EXAMPLE_QUERIES = [
    "best magnesium supplement for seniors",
    "top protein powder for muscle building",
    "which laptop should I buy for coding",
    "compare noise cancelling headphones",
    "most popular running shoes for marathons",
    "affordable skincare products for dry skin",
    "highest rated coffee maker under $100",
    "good diabetic supplements for elderly",
]


def get_example_queries() -> list[str]:
    """Return valid example queries for UI."""
    return EXAMPLE_QUERIES


if __name__ == "__main__":
    test_cases = [
        ("best protein powder for muscle building", True),
        ("what is Python programming", False),
        ("compare laptops for students", True),
        ("calculate 2 + 2", False),
        ("top air purifiers for allergies", True),
    ]

    print("Testing LLM Intent Validation:")
    for query, expected in test_cases:
        is_valid, error = validate_intent(query, "Test Product")
        status = "PASS" if is_valid == expected else "FAIL"
        print(f"{status}: {query} (valid={is_valid})")
        if error:
            print(f"  Error: {error[:80]}")
