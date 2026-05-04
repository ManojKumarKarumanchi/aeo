# AEO Visibility Analyzer

**AI Engine Optimization (AEO)** — discover how GPT, Claude, and Gemini rank
your product when customers ask AI assistants for recommendations.

---

## Architecture

```
User Input
   ↓
FastAPI  /analyze
   ↓
LangGraph Orchestrator  (parallel fan-out)
   ├── GPT Agent        (OpenAI gpt-4o-mini)
   ├── Claude Agent     (Anthropic claude-haiku)
   └── Gemini Agent     (Google gemini-1.5-flash)
   ↓  (merge via Annotated state reducer)
Normalizer  (multi-pass fuzzy matching)
   ↓
Scoring Engine  (visibility × 0.6 + rank_score × 0.4)
   ↓
AnalyzeResponse (Pydantic-validated JSON)
```

---

## Setup

```bash
pip install -r requirements.txt

cp .env.example .env
# Edit .env and add your API keys
```

---

## Running

### Demo mode (no API keys)
```bash
# Streamlit UI
MOCK_AGENTS=1 streamlit run streamlit_app.py

# FastAPI
MOCK_AGENTS=1 uvicorn main:app --reload
```

### Live mode (real LLMs)
```bash
# Streamlit UI
streamlit run streamlit_app.py

# FastAPI
uvicorn main:app --reload
```

---

## Tests

```bash
# Run full TDD suite (66 tests, no API keys needed)
MOCK_AGENTS=1 pytest tests/ -v

# Run with coverage
MOCK_AGENTS=1 pytest tests/ -v --tb=short
```

Test layers:
- **Unit** — models (Pydantic), normalizer, scorer
- **Integration** — agents (mock), LangGraph orchestrator (mock), FastAPI endpoints
- **Edge cases** — empty inputs, broken JSON, partial name matching, all models missing product

---

## API

### `POST /analyze`
```json
{
  "query": "best magnesium supplement for seniors",
  "product": "XYZ Magnesium Capsules",
  "competitors": ["ABC Magnesium", "DEF Magnesium"]
}
```

**Response:**
```json
{
  "query": "best magnesium supplement for seniors",
  "product": "XYZ Magnesium Capsules",
  "models": {
    "gpt":    {"model": "gpt",    "rank": 2, "total_results": 5},
    "claude": {"model": "claude", "rank": null, "total_results": 5},
    "gemini": {"model": "gemini", "rank": 3, "total_results": 5}
  },
  "scoring": {
    "visibility": 66.67,
    "avg_rank": 2.5,
    "score": 58.33
  },
  "model_details": { "gpt": [...], "claude": [...], "gemini": [...] }
}
```

---

## Scoring Formula

```
visibility  = (models_found / total_models) × 100
rank_score  = (max_rank − avg_rank) / (max_rank − 1) × 100
score       = visibility × 0.6 + rank_score × 0.4
```

| Score | Label     |
|-------|-----------|
| 80+   | 🏆 Excellent |
| 60–79 | ✅ Good    |
| 40–59 | ⚠️ Fair    |
| 1–39  | 🔴 Poor    |
| 0     | ❌ Invisible |

---

## Project Structure

```
aeo_analyzer/
├── models.py          # Pydantic I/O contracts
├── agents.py          # GPT / Claude / Gemini callouts + mock
├── graph.py           # LangGraph parallel orchestrator
├── normalizer.py      # Multi-pass product name matching
├── scorer.py          # AEO scoring engine
├── main.py            # FastAPI app
├── streamlit_app.py   # Streamlit UI
├── requirements.txt
├── .env.example
└── tests/
    └── test_all.py    # 66 TDD tests
```
