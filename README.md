# AEO Visibility Analyzer

**AI Engine Optimization (AEO)** — discover how GPT, Claude, Gemini, and traditional search rank your product when customers ask for recommendations.

**Live Demo**: Run `MOCK_AGENTS=1 streamlit run streamlit_app.py` (no API keys needed)


---

## Architecture Overview

```mermaid
graph TB
    User[User Browser] --> UI[Streamlit UI]
    UI --> Validator[Intent Validator<br/>LLM-based]
    Validator --> Orchestrator[LangGraph Orchestrator<br/>Parallel Execution]
    
    Orchestrator --> GPT[GPT Agent<br/>Azure OpenAI]
    Orchestrator --> Claude[Claude Agent<br/>AWS Bedrock]
    Orchestrator --> Gemini[Gemini Agent<br/>Google GenAI]
    Orchestrator --> DDG[DuckDuckGo Agent<br/>LangChain Wrapper]
    
    GPT --> Merge[State Reducer<br/>Merge Results]
    Claude --> Merge
    Gemini --> Merge
    DDG --> Merge
    
    Merge --> Normalizer[Normalizer<br/>3-Pass Fuzzy Matching]
    Normalizer --> Scorer[Scoring Engine<br/>visibility × 0.6 + rank × 0.4]
    Scorer --> Results[Results Display<br/>Score Cards + Rankings]
    Results --> User
    
    style UI fill:#0d1521,stroke:#00d4ff,color:#e8f4fd
    style Orchestrator fill:#111d2e,stroke:#a855f7,color:#e8f4fd
    style Scorer fill:#0d1521,stroke:#00ff9f,color:#e8f4fd
    style Results fill:#111d2e,stroke:#ffd60a,color:#e8f4fd
```

---

## Analysis Flow (Sequence Diagram)

```mermaid
sequenceDiagram
    participant User
    participant UI as Streamlit UI
    participant Validator as Intent Validator
    participant Graph as LangGraph
    participant GPT as GPT Agent
    participant Claude as Claude Agent
    participant Gemini as Gemini Agent
    participant DDG as DuckDuckGo
    participant Normalizer
    participant Scorer
    
    User->>UI: Enter query + product
    User->>UI: Click "Analyze"
    
    UI->>UI: Show spinner
    UI->>Validator: Validate intent
    Validator->>Validator: LLM checks query/product coherence
    Validator-->>UI: Valid ✓
    
    UI->>Graph: Start parallel orchestration
    
    par Parallel LLM Queries
        Graph->>GPT: Query for recommendations
        GPT-->>Graph: [Product1, Product2, ...]
        
        Graph->>Claude: Query for recommendations
        Claude-->>Graph: [Product1, Product2, ...]
        
        Graph->>Gemini: Query for recommendations
        Gemini-->>Graph: [Product1, Product2, ...]
        
        Graph->>DDG: Search query
        DDG-->>Graph: [Result1, Result2, ...]
    end
    
    Graph-->>UI: Merged results
    
    UI->>Normalizer: Find product rank in each model
    loop For each model
        Normalizer->>Normalizer: 3-pass matching<br/>(exact → substring → token overlap)
        Normalizer-->>UI: Rank or None
    end
    
    UI->>Scorer: Compute AEO score
    Scorer->>Scorer: visibility = found / total
    Scorer->>Scorer: rank_score = (5 - avg) / 4
    Scorer->>Scorer: score = vis × 0.6 + rank × 0.4
    Scorer-->>UI: Final score (0-100)
    
    UI->>UI: Stop spinner
    UI->>User: Display results
```

---

## Scoring Logic Explained

### Formula

```
visibility  = (models_found / total_models) × 100
rank_score  = (max_rank - avg_rank) / (max_rank - 1) × 100
final_score = visibility × 0.6 + rank_score × 0.4
```

### Step-by-Step Example

**Scenario:** Product "Optimum Nutrition Whey" analyzed across 4 models

| Model | Rank | Found? |
|-------|------|--------|
| GPT | #1 | ✓ |
| Claude | #2 | ✓ |
| Gemini | #3 | ✓ |
| DuckDuckGo | Not found | ✗ |

**Step 1: Calculate Visibility**
```
models_found = 3 (GPT, Claude, Gemini)
total_models = 4
visibility = (3 / 4) × 100 = 75.0%
```

**Step 2: Calculate Average Rank**
```
ranks = [1, 2, 3]  (excluding DuckDuckGo)
avg_rank = (1 + 2 + 3) / 3 = 2.0
```

**Step 3: Calculate Rank Score**
```
max_rank = 5  (top 5 recommendations)
rank_score = (5 - 2.0) / (5 - 1) × 100
rank_score = (3.0 / 4.0) × 100 = 75.0
```

**Step 4: Calculate Final Score**
```
final_score = visibility × 0.6 + rank_score × 0.4
final_score = 75.0 × 0.6 + 75.0 × 0.4
final_score = 45.0 + 30.0 = 75.0
```

**Result:** 75.0 → ✅ Good

---

## Score Interpretation

| Score | Label | Meaning | Action |
|-------|-------|---------|--------|
| 80-100 | 🏆 Excellent | Top recommendation across models | Maintain position |
| 60-79 | ✅ Good | Appears but not always #1 | Optimize content |
| 40-59 | ⚠️ Fair | Inconsistent mentions | Improve visibility |
| 1-39 | 🔴 Poor | Rarely surfaces | Major AEO work needed |
| 0 | ❌ Invisible | Not recommended | Critical issue |

---

## Normalization (3-Pass Fuzzy Matching)

How product names are matched when LLMs return variations:

```mermaid
graph LR
    Input[Product: Optimum Nutrition Whey] --> P1[Pass 1: Exact Match]
    P1 -->|Match?| Found1[✓ Found]
    P1 -->|No| P2[Pass 2: Substring Match]
    P2 -->|Contains?| Found2[✓ Found]
    P2 -->|No| P3[Pass 3: Token Overlap]
    P3 -->|Jaccard ≥ 60%?| Found3[✓ Found]
    P3 -->|No| NotFound[✗ Not Found]
    
    style Found1 fill:#00ff9f,stroke:#000,color:#000
    style Found2 fill:#00ff9f,stroke:#000,color:#000
    style Found3 fill:#00ff9f,stroke:#000,color:#000
    style NotFound fill:#ff4444,stroke:#000,color:#fff
```

**Examples:**

| Target Product | LLM Returns | Pass | Match? |
|----------------|-------------|------|--------|
| Optimum Nutrition Whey | Optimum Nutrition Whey | 1 (Exact) | ✓ |
| Optimum Nutrition Whey | Optimum Nutrition Gold Standard Whey | 2 (Substring) | ✓ |
| Optimum Nutrition Whey | ON Whey Protein | 3 (Token 66%) | ✓ |
| Optimum Nutrition Whey | MyProtein Impact | 3 (Token 0%) | ✗ |

---

## Setup

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure API Keys

```bash
cp .env.example .env
```

Edit `.env` with your credentials:

```bash
# Azure OpenAI (GPT)
AZURE_AI_PROJECT_ENDPOINT=https://your-endpoint.openai.azure.com/
AZURE_API_KEY=your-azure-api-key
AZURE_AI_MODEL_DEPLOYMENT_NAME=your-deployment-name
AZURE_API_VERSION=2025-04-01-preview

# AWS Bedrock (Claude)
AWS_ACCESS_KEY_ID=your-aws-access-key
AWS_SECRET_ACCESS_KEY=your-aws-secret-key
CLAUDE_MODEL_ID=anthropic.claude-3-5-sonnet-20241022-v2:0
AWS_REGION=us-east-1

# Google Gemini
GOOGLE_API_KEY=your-google-api-key
GOOGLE_GEMINI_MODEL=gemini-2.5-flash

# Mock Mode (optional)
MOCK_AGENTS=0
```

**Note:** All environment variables are required. No hardcoded defaults.

---

## Running

### Demo Mode (No API Keys)

```bash
MOCK_AGENTS=1 streamlit run streamlit_app.py
```

Visit **http://localhost:8501**

Mock mode returns pre-defined results for testing without API costs.

### Live Mode (Real LLMs)

```bash
streamlit run streamlit_app.py
```

Visit **http://localhost:8501**

Logs appear in:
- **Terminal** (stdout)
- **aeo_analyzer.log** (7-day rotation)

---

## Example Analysis

**Input:**
- Query: `best protein powder for muscle building`
- Product: `Optimum Nutrition Gold Standard Whey`

**Output:**

```
AEO Score: 85.0 🏆 Excellent
├─ Visibility: 100.0% (4/4 models)
├─ Avg Rank: #1.5
└─ Response Time: 8.2s

Per-Model Rankings:
├─ 🟢 GPT:         #1 / 5
├─ 🟠 Claude:      #2 / 5
├─ 🔵 Gemini:      #1 / 5
└─ 🔍 DuckDuckGo:  #2 / 5

SEO vs AEO:
├─ AEO Score (AI):   90.0
└─ SEO Score (Web):  75.0
```

---

## Project Structure

```
aeo/
├── streamlit_app.py       # Main Streamlit UI (run this!)
├── main.py                # Optional FastAPI REST API
├── agents.py              # GPT / Claude / Gemini / DuckDuckGo agents
├── graph.py               # LangGraph parallel orchestrator
├── normalizer.py          # 3-pass fuzzy product matching
├── scorer.py              # AEO scoring engine
├── intent_validator.py    # LLM-based query validation
├── models.py              # Pydantic data contracts
├── requirements.txt       # Python dependencies
├── .env.example           # Environment variables template
├── aeo_analyzer.log       # Auto-generated logs (7-day rotation)

```

---

## Testing

### Run Test Suite

```bash
# Run all tests (no API keys needed)
MOCK_AGENTS=1 pytest tests/ -v

# Run with output
MOCK_AGENTS=1 pytest tests/ -v --tb=short
```

**Test Coverage:**
- ✓ Unit tests (Pydantic models, normalizer, scorer)
- ✓ Integration tests (agents, orchestrator, API endpoints)
- ✓ Edge cases (empty inputs, malformed JSON, partial matches)

---

## Optional: FastAPI REST API

For programmatic access (mobile apps, webhooks, automation):

```bash
uvicorn main:app --reload --port 8000
```

### Example Request

```bash
curl -X POST http://localhost:8000/analyze \
  -H "Content-Type: application/json" \
  -d '{
    "query": "best magnesium supplement for seniors",
    "product": "Nature Made Magnesium",
    "competitors": ["Pure Encapsulations", "Thorne"]
  }'
```

### Example Response

```json
{
  "query": "best magnesium supplement for seniors",
  "product": "Nature Made Magnesium",
  "models": {
    "gpt": {"rank": 1, "total_results": 5},
    "claude": {"rank": 2, "total_results": 5},
    "gemini": {"rank": 1, "total_results": 5},
    "duckduckgo": {"rank": null, "total_results": 5}
  },
  "scoring": {
    "score": 85.0,
    "visibility": 75.0,
    "avg_rank": 1.33
  },
  "model_details": {
    "gpt": [...],
    "claude": [...],
    "gemini": [...],
    "duckduckgo": [...]
  }
}
```

---

## Features

### Intent Validation
- LLM-powered query validation (no hardcoded regex)
- Accepts spelling variations ("Hersheleys" → valid)
- Rejects gibberish ("asdfghjkl" → invalid)
- Validates query-product-competitor coherence

### Parallel Execution
- LangGraph orchestrates 4 agents simultaneously
- 3× faster than sequential (20s vs 60s)
- Thread-safe state management

### Fuzzy Matching
- 3-pass algorithm (exact → substring → token overlap)
- Handles brand variations ("ON" ↔ "Optimum Nutrition")
- 60% Jaccard similarity threshold

### SEO vs AEO Comparison
- Track traditional search (DuckDuckGo) vs AI search (GPT/Claude/Gemini)
- Identify gaps between SEO and AEO performance
- Clickable source links for DuckDuckGo results

### Logging
- 7-day rotating file logs (`aeo_analyzer.log`)
- Console + file output
- Suppressed noisy third-party library logs

---

## Performance

| Metric | Value |
|--------|-------|
| Parallel Execution | 4 models simultaneously |
| Avg Response Time | 8-12 seconds |
| Cost per Analysis | ~$0.05 (GPT + Claude + Gemini) |
| Validation Latency | ~500ms (LLM intent check) |
| Cache Hit Rate | N/A (no caching yet) |

---

## Future Enhancements

- [ ] Add caching for LLM responses
- [ ] Support for Perplexity AI
- [ ] Historical tracking (score over time)
- [ ] Batch analysis (multiple products)
- [ ] Export to PDF/CSV
- [ ] Competitor benchmarking dashboard

---

## License

MIT License

---

**Built with:** LangGraph · Pydantic · FastAPI · Streamlit · Azure OpenAI · AWS Bedrock · Google GenAI · LangChain
