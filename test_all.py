"""
tests/test_all.py — Full TDD test suite for AEO Visibility Analyzer.

Run with:
  cd aeo_analyzer
  MOCK_AGENTS=1 pytest tests/ -v

Test layers:
  1. Unit — models, normalizer, scorer (no I/O)
  2. Integration — agents (mock), graph orchestrator (mock), API endpoint (mock)
  3. Edge cases — empty inputs, bad JSON, all models missing product, etc.
"""

from __future__ import annotations

import json
import os
import sys

import pytest

# Ensure package root is importable
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

# Force mock agents so tests never hit real APIs
os.environ["MOCK_AGENTS"] = "1"

# ============================================================================
# 1. MODEL VALIDATION TESTS
# ============================================================================

class TestInputSchema:
    def test_valid_input(self):
        from models import InputSchema
        s = InputSchema(query="best magnesium for seniors", product="XYZ Magnesium Capsules")
        assert s.query == "best magnesium for seniors"
        assert s.competitors == []

    def test_blank_query_rejected(self):
        from pydantic import ValidationError
        from models import InputSchema
        with pytest.raises(ValidationError):
            InputSchema(query="   ", product="X")

    def test_blank_product_rejected(self):
        from pydantic import ValidationError
        from models import InputSchema
        with pytest.raises(ValidationError):
            InputSchema(query="best supplement", product="")

    def test_competitors_deduplicated(self):
        from models import InputSchema
        s = InputSchema(
            query="best supplement query",
            product="product name",
            competitors=["ABC", "abc", "ABC", "DEF"],
        )
        # 'ABC' and 'abc' deduplicate; DEF stays
        assert len(s.competitors) == 2

    def test_query_stripped(self):
        from models import InputSchema
        s = InputSchema(query="  best supplement  ", product="X")
        assert s.query == "best supplement"


class TestProductItem:
    def test_valid_item(self):
        from models import ProductItem
        item = ProductItem(rank=1, product_name="XYZ Mag", reason="good")
        assert item.rank == 1

    def test_rank_below_1_rejected(self):
        from pydantic import ValidationError
        from models import ProductItem
        with pytest.raises(ValidationError):
            ProductItem(rank=0, product_name="X", reason="")

    def test_rank_above_10_rejected(self):
        from pydantic import ValidationError
        from models import ProductItem
        with pytest.raises(ValidationError):
            ProductItem(rank=11, product_name="X", reason="")

    def test_blank_product_name_rejected(self):
        from pydantic import ValidationError
        from models import ProductItem
        with pytest.raises(ValidationError):
            ProductItem(rank=1, product_name="   ", reason="")


class TestModelResponse:
    def test_valid_response(self):
        from models import ModelResponse, ProductItem
        mr = ModelResponse(
            model="gpt",
            results=[
                ProductItem(rank=1, product_name="A", reason="r"),
                ProductItem(rank=2, product_name="B", reason="r"),
            ],
        )
        assert len(mr.results) == 2

    def test_duplicate_ranks_rejected(self):
        from pydantic import ValidationError
        from models import ModelResponse, ProductItem
        with pytest.raises(ValidationError):
            ModelResponse(
                model="gpt",
                results=[
                    ProductItem(rank=1, product_name="A", reason=""),
                    ProductItem(rank=1, product_name="B", reason=""),
                ],
            )

    def test_results_sorted_by_rank(self):
        from models import ModelResponse, ProductItem
        mr = ModelResponse(
            model="gpt",
            results=[
                ProductItem(rank=3, product_name="C", reason=""),
                ProductItem(rank=1, product_name="A", reason=""),
                ProductItem(rank=2, product_name="B", reason=""),
            ],
        )
        assert [r.rank for r in mr.results] == [1, 2, 3]


class TestFinalScore:
    def test_score_clamped_at_100(self):
        from models import FinalScore
        s = FinalScore(visibility=200.0, avg_rank=1.0, score=150.0)
        assert s.visibility == 100.0
        assert s.score == 100.0

    def test_score_clamped_at_0(self):
        from models import FinalScore
        s = FinalScore(visibility=-5.0, avg_rank=None, score=-10.0)
        assert s.visibility == 0.0
        assert s.score == 0.0


# ============================================================================
# 2. NORMALIZER TESTS
# ============================================================================

class TestNormalize:
    def test_basic_normalization(self):
        from normalizer import normalize
        assert normalize("XYZ Magnesium Capsules!") == "xyz magnesium capsules"

    def test_accent_stripping(self):
        from normalizer import normalize
        assert normalize("Café Supplement") == "cafe supplement"

    def test_hyphen_removal(self):
        from normalizer import normalize
        # Hyphens become spaces (not deleted), so "Natur-E" → "natur e"
        assert normalize("Natur-E Vitamin") == "natur e vitamin"

    def test_collapse_whitespace(self):
        from normalizer import normalize
        assert normalize("  A   B   C  ") == "a b c"


class TestIsMatch:
    def test_exact_match(self):
        from normalizer import is_match
        assert is_match("xyz magnesium capsules", "xyz magnesium capsules")

    def test_case_insensitive(self):
        from normalizer import is_match
        assert is_match("XYZ Magnesium Capsules", "xyz magnesium capsules")

    def test_partial_match_target_in_candidate(self):
        from normalizer import is_match
        # Target shorter than candidate
        assert is_match("XYZ Magnesium", "XYZ Magnesium Capsules 200mg")

    def test_partial_match_candidate_in_target(self):
        from normalizer import is_match
        assert is_match("XYZ Magnesium Capsules 200mg", "XYZ Magnesium")

    def test_no_match_different_brands(self):
        from normalizer import is_match
        assert not is_match("ABC Calcium Supplement", "XYZ Magnesium Capsules")

    def test_token_overlap_match(self):
        from normalizer import is_match
        # "Magnesium XYZ" should match "XYZ Magnesium" (same tokens)
        assert is_match("XYZ Magnesium Capsules", "Magnesium XYZ Capsules")

    def test_no_match_empty_strings(self):
        from normalizer import is_match
        assert not is_match("", "XYZ Magnesium")
        assert not is_match("XYZ Magnesium", "")


class TestFindRank:
    def _sample_results(self):
        return [
            {"rank": 1, "product_name": "NatureMade Magnesium", "reason": ""},
            {"rank": 2, "product_name": "XYZ Magnesium Capsules", "reason": ""},
            {"rank": 3, "product_name": "ABC Supplement", "reason": ""},
        ]

    def test_exact_product_found(self):
        from normalizer import find_rank
        r = find_rank(self._sample_results(), "XYZ Magnesium Capsules")
        assert r == 2

    def test_partial_product_found(self):
        from normalizer import find_rank
        # Looking for just "XYZ Magnesium" — should still find rank 2
        r = find_rank(self._sample_results(), "XYZ Magnesium")
        assert r == 2

    def test_product_not_found_returns_none(self):
        from normalizer import find_rank
        r = find_rank(self._sample_results(), "Thorne Magnesium")
        assert r is None

    def test_empty_results_returns_none(self):
        from normalizer import find_rank
        assert find_rank([], "XYZ Magnesium") is None

    def test_empty_target_returns_none(self):
        from normalizer import find_rank
        assert find_rank(self._sample_results(), "") is None


# ============================================================================
# 3. SCORER TESTS
# ============================================================================

class TestComputeScore:
    def test_all_models_found_rank1(self):
        from scorer import compute_score
        fs = compute_score([1, 1, 1])
        assert fs.visibility == 100.0
        assert fs.avg_rank == 1.0
        assert fs.score == 100.0

    def test_no_model_found(self):
        from scorer import compute_score
        fs = compute_score([None, None, None])
        assert fs.visibility == 0.0
        assert fs.avg_rank is None
        assert fs.score == 0.0

    def test_partial_visibility(self):
        from scorer import compute_score
        # 2 out of 3 found
        fs = compute_score([2, None, 3])
        assert fs.visibility == pytest.approx(66.67, abs=0.1)
        assert fs.avg_rank == pytest.approx(2.5, abs=0.01)

    def test_visibility_weight_applied(self):
        from scorer import compute_score
        # 1/3 found at rank 1 → visibility=33.33, rank_score=100
        fs = compute_score([1, None, None])
        expected_score = 33.33 * 0.6 + 100.0 * 0.4
        assert fs.score == pytest.approx(expected_score, abs=0.5)

    def test_empty_ranks_returns_zero(self):
        from scorer import compute_score
        fs = compute_score([])
        assert fs.score == 0.0

    def test_score_never_exceeds_100(self):
        from scorer import compute_score
        fs = compute_score([1, 1, 1, 1, 1])
        assert fs.score <= 100.0

    def test_worse_rank_produces_lower_score(self):
        from scorer import compute_score
        good = compute_score([1, 1, 1])
        bad = compute_score([5, 5, 5])
        assert good.score > bad.score


class TestInterpretScore:
    def test_excellent(self):
        from scorer import interpret_score
        label, _ = interpret_score(85.0)
        assert "Excellent" in label

    def test_invisible(self):
        from scorer import interpret_score
        label, _ = interpret_score(0.0)
        assert "Invisible" in label

    def test_poor(self):
        from scorer import interpret_score
        label, _ = interpret_score(20.0)
        assert "Poor" in label


# ============================================================================
# 4. AGENT TESTS (mock)
# ============================================================================

class TestAgents:
    def test_call_mock_returns_list(self):
        from agents import call_mock
        results = call_mock("gpt", "best supplement")
        assert isinstance(results, list)
        assert len(results) == 5

    def test_call_mock_with_product_rank(self):
        from agents import call_mock
        results = call_mock("gpt", "best supplement", product_rank=2)
        rank2 = next((r for r in results if r["rank"] == 2), None)
        assert rank2 is not None
        assert "xyz magnesium" in rank2["product_name"].lower()

    def test_mock_ranks_are_unique(self):
        from agents import call_mock
        results = call_mock("gpt", "q")
        ranks = [r["rank"] for r in results]
        assert len(ranks) == len(set(ranks))

    def test_get_agents_returns_three(self):
        from agents import get_agents
        agents = get_agents()
        assert set(agents.keys()) == {"gpt", "claude", "gemini"}


class TestJsonParsing:
    def test_clean_json_parsed(self):
        from agents import _extract_json_array
        text = '[{"rank": 1, "product_name": "X", "reason": "good"}]'
        result = _extract_json_array(text)
        assert result[0]["rank"] == 1

    def test_markdown_fence_stripped(self):
        from agents import _extract_json_array
        text = '```json\n[{"rank": 1, "product_name": "X", "reason": ""}]\n```'
        result = _extract_json_array(text)
        assert len(result) == 1

    def test_trailing_comma_repaired(self):
        from agents import _extract_json_array
        text = '[{"rank": 1, "product_name": "X", "reason": "",}]'
        result = _extract_json_array(text)
        assert result[0]["product_name"] == "X"

    def test_prose_before_array_handled(self):
        from agents import _extract_json_array
        text = 'Here are my recommendations:\n[{"rank": 1, "product_name": "Y", "reason": "top"}]'
        result = _extract_json_array(text)
        assert result[0]["product_name"] == "Y"

    def test_no_array_raises(self):
        from agents import _extract_json_array
        with pytest.raises(ValueError):
            _extract_json_array("No JSON here at all.")


# ============================================================================
# 5. GRAPH ORCHESTRATOR TESTS (mock)
# ============================================================================

class TestOrchestrator:
    def test_run_returns_three_models(self):
        from graph import run_orchestrator
        output = run_orchestrator("best magnesium for seniors")
        assert set(output.keys()) == {"gpt", "claude", "gemini"}

    def test_each_model_has_results(self):
        from graph import run_orchestrator
        output = run_orchestrator("best magnesium for seniors")
        for model, results in output.items():
            assert isinstance(results, list), f"{model} should return a list"

    def test_gpt_mock_returns_5_items(self):
        from graph import run_orchestrator
        output = run_orchestrator("q")
        assert len(output["gpt"]) == 5

    def test_claude_mock_no_target_product(self):
        """Mock Claude returns no XYZ Magnesium — find_rank should return None."""
        from graph import run_orchestrator
        from normalizer import find_rank
        output = run_orchestrator("q")
        rank = find_rank(output["claude"], "XYZ Magnesium Capsules")
        assert rank is None


# ============================================================================
# 6. FASTAPI INTEGRATION TESTS (mock)
# ============================================================================

class TestAPI:
    @pytest.fixture
    def client(self):
        from fastapi.testclient import TestClient
        from main import app
        return TestClient(app)

    def test_health_check(self, client):
        r = client.get("/")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"

    def test_list_models(self, client):
        r = client.get("/models")
        assert r.status_code == 200
        assert "gpt" in r.json()["models"]

    def test_analyze_valid_request(self, client):
        payload = {
            "query": "best magnesium supplement for seniors",
            "product": "XYZ Magnesium Capsules",
            "competitors": ["ABC Magnesium", "DEF Magnesium"],
        }
        r = client.post("/analyze", json=payload)
        assert r.status_code == 200
        data = r.json()
        assert "models" in data
        assert "scoring" in data
        assert "visibility" in data["scoring"]
        assert "score" in data["scoring"]

    def test_analyze_response_has_all_models(self, client):
        r = client.post("/analyze", json={"query": "best supplement", "product": "XYZ Magnesium Capsules"})
        assert r.status_code == 200
        models = r.json()["models"]
        assert set(models.keys()) == {"gpt", "claude", "gemini"}

    def test_analyze_claude_rank_null(self, client):
        """Mock Claude doesn't include XYZ Magnesium → rank should be null."""
        r = client.post("/analyze", json={"query": "best supplement", "product": "XYZ Magnesium Capsules"})
        assert r.status_code == 200
        data = r.json()
        assert data["models"]["claude"]["rank"] is None

    def test_analyze_gpt_rank_not_null(self, client):
        """Mock GPT puts XYZ Magnesium at rank 2."""
        r = client.post("/analyze", json={"query": "best supplement", "product": "XYZ Magnesium Capsules"})
        assert r.status_code == 200
        data = r.json()
        assert data["models"]["gpt"]["rank"] == 2

    def test_analyze_visibility_correct(self, client):
        """2 out of 3 mocks find the product → visibility ≈ 66.67%."""
        r = client.post("/analyze", json={"query": "best supplement", "product": "XYZ Magnesium Capsules"})
        assert r.status_code == 200
        vis = r.json()["scoring"]["visibility"]
        assert abs(vis - 66.67) < 1.0

    def test_analyze_blank_query_rejected(self, client):
        r = client.post("/analyze", json={"query": "  ", "product": "X"})
        assert r.status_code == 422

    def test_analyze_blank_product_rejected(self, client):
        r = client.post("/analyze", json={"query": "best supplement", "product": ""})
        assert r.status_code == 422

    def test_analyze_missing_query_rejected(self, client):
        r = client.post("/analyze", json={"product": "XYZ"})
        assert r.status_code == 422

    def test_analyze_score_between_0_and_100(self, client):
        r = client.post("/analyze", json={"query": "best supplement", "product": "XYZ Magnesium Capsules"})
        assert r.status_code == 200
        score = r.json()["scoring"]["score"]
        assert 0 <= score <= 100

    def test_product_not_found_anywhere(self, client):
        """A product that no mock LLM returns → visibility=0, score=0."""
        r = client.post("/analyze", json={"query": "best supplement", "product": "Totally Unknown Brand XYZ123"})
        assert r.status_code == 200
        data = r.json()
        assert data["scoring"]["visibility"] == 0.0
        assert data["scoring"]["score"] == 0.0
        for model_data in data["models"].values():
            assert model_data["rank"] is None

    def test_model_details_present(self, client):
        r = client.post("/analyze", json={"query": "best supplement", "product": "XYZ Magnesium Capsules"})
        assert r.status_code == 200
        details = r.json().get("model_details", {})
        assert "gpt" in details
        assert isinstance(details["gpt"], list)
