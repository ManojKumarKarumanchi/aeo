"""
streamlit_app.py — AEO Visibility Analyzer UI

Run:
  MOCK_AGENTS=1 streamlit run streamlit_app.py     # demo mode (no API keys)
  streamlit run streamlit_app.py                   # real mode (needs .env)

The UI directly imports and calls the backend logic — no HTTP needed.
"""

from __future__ import annotations

import logging
import os
import sys
import time
from logging.handlers import TimedRotatingFileHandler

import streamlit as st

sys.path.insert(0, os.path.dirname(__file__))

# Configure logging BEFORE any imports that use logger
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
    force=True,  # Override any existing config
)

# Suppress noisy third-party library logs
logging.getLogger("ddgs.ddgs").setLevel(logging.WARNING)
logging.getLogger("primp").setLevel(logging.WARNING)

logger = logging.getLogger(__name__)

# ── Page config (must be first Streamlit call) ────────────────────────────────
st.set_page_config(
    page_title="AEO Visibility Analyzer",
    page_icon="🔍",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ── Custom CSS ─────────────────────────────────────────────────────────────────
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Space+Mono:ital,wght@0,400;0,700;1,400&family=Syne:wght@400;600;700;800&display=swap');

:root {
    --bg:         #080c14;
    --surface:    #0d1521;
    --surface2:   #111d2e;
    --border:     #1a2f4a;
    --accent:     #00d4ff;
    --accent2:    #ff6b35;
    --accent3:    #a855f7;
    --success:    #00ff9f;
    --warn:       #ffd60a;
    --danger:     #ff4444;
    --text:       #e8f4fd;
    --muted:      #6b8cad;
}

html, body, .stApp {
    background-color: var(--bg) !important;
    color: var(--text);
    font-family: 'Syne', sans-serif;
}

/* Hide streamlit chrome */
#MainMenu, footer, header { visibility: hidden; }
.block-container { padding: 2rem 3rem !important; max-width: 1200px; }

/* ── Hero ── */
.hero {
    text-align: center;
    padding: 3rem 0 2rem;
    position: relative;
}
.hero-badge {
    display: inline-block;
    background: linear-gradient(135deg, rgba(0,212,255,0.15), rgba(168,85,247,0.15));
    border: 1px solid rgba(0,212,255,0.3);
    border-radius: 100px;
    padding: 6px 18px;
    font-family: 'Space Mono', monospace;
    font-size: 11px;
    letter-spacing: 2px;
    color: var(--accent);
    margin-bottom: 1.5rem;
    text-transform: uppercase;
}
.hero-title {
    font-size: 3.2rem;
    font-weight: 800;
    line-height: 1.1;
    background: linear-gradient(135deg, var(--accent), var(--accent3), var(--accent2));
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    background-clip: text;
    margin-bottom: 0.75rem;
}
.hero-subtitle {
    color: var(--muted);
    font-size: 1.05rem;
    font-weight: 400;
    max-width: 520px;
    margin: 0 auto 2rem;
    line-height: 1.6;
}

/* ── Input card ── */
.input-card {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 16px;
    padding: 2rem;
    margin-bottom: 2rem;
}

/* ── Streamlit input overrides ── */
.stTextInput input, .stTextArea textarea {
    background: var(--surface2) !important;
    border: 1px solid var(--border) !important;
    border-radius: 10px !important;
    color: var(--text) !important;
    font-family: 'Space Mono', monospace !important;
    font-size: 13px !important;
}
.stTextInput input:focus, .stTextArea textarea:focus {
    border-color: var(--accent) !important;
    box-shadow: 0 0 0 2px rgba(0,212,255,0.15) !important;
}
label, .stTextInput label, .stTextArea label {
    color: var(--muted) !important;
    font-size: 12px !important;
    font-family: 'Space Mono', monospace !important;
    letter-spacing: 1px !important;
    text-transform: uppercase !important;
}

/* ── Button ── */
.stButton > button {
    width: 100%;
    background: linear-gradient(135deg, var(--accent), var(--accent3)) !important;
    color: #000 !important;
    font-family: 'Space Mono', monospace !important;
    font-weight: 700 !important;
    font-size: 13px !important;
    letter-spacing: 2px !important;
    text-transform: uppercase !important;
    border: none !important;
    border-radius: 10px !important;
    padding: 0.75rem 2rem !important;
    cursor: pointer !important;
    transition: all 0.2s ease !important;
}
.stButton > button:hover {
    transform: translateY(-2px) !important;
    box-shadow: 0 8px 30px rgba(0,212,255,0.35) !important;
}

/* ── Score ring ── */
.score-section {
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 3rem;
    padding: 2.5rem;
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 16px;
    margin-bottom: 2rem;
}
.score-ring-wrap { text-align: center; }
.score-ring-label {
    font-family: 'Space Mono', monospace;
    font-size: 11px;
    color: var(--muted);
    letter-spacing: 2px;
    text-transform: uppercase;
    margin-bottom: 0.5rem;
}
.score-number {
    font-size: 5rem;
    font-weight: 800;
    line-height: 1;
}
.score-sub {
    font-family: 'Space Mono', monospace;
    font-size: 12px;
    color: var(--muted);
    margin-top: 0.4rem;
}
.stat-block { text-align: center; }
.stat-value {
    font-size: 2.2rem;
    font-weight: 700;
    font-family: 'Space Mono', monospace;
}
.stat-label {
    font-size: 11px;
    color: var(--muted);
    letter-spacing: 1.5px;
    text-transform: uppercase;
    font-family: 'Space Mono', monospace;
    margin-top: 4px;
}

/* ── Model cards ── */
.model-grid {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 1.25rem;
    margin-bottom: 2rem;
}
.model-card {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 1.5rem;
    position: relative;
    overflow: hidden;
}
.model-card::before {
    content: '';
    position: absolute;
    top: 0; left: 0; right: 0;
    height: 3px;
}
.model-card.gpt::before   { background: linear-gradient(90deg, #10a37f, #00ff9f); }
.model-card.claude::before { background: linear-gradient(90deg, #cc785c, #ff6b35); }
.model-card.gemini::before { background: linear-gradient(90deg, #4285f4, #a855f7); }
.model-card.ddg::before    { background: linear-gradient(90deg, #de5833, #ff6f61); }

.model-name {
    font-family: 'Space Mono', monospace;
    font-size: 11px;
    letter-spacing: 2px;
    text-transform: uppercase;
    color: var(--muted);
    margin-bottom: 0.75rem;
}
.model-rank {
    font-size: 3rem;
    font-weight: 800;
    line-height: 1;
    font-family: 'Space Mono', monospace;
}
.model-rank.found  { color: var(--success); }
.model-rank.missed { color: var(--muted); }
.model-rank-label {
    font-size: 11px;
    color: var(--muted);
    letter-spacing: 1px;
    margin-top: 4px;
    font-family: 'Space Mono', monospace;
}

/* ── Ranked list table ── */
.ranked-table {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 14px;
    overflow: hidden;
    margin-bottom: 2rem;
}
.ranked-table-header {
    display: grid;
    grid-template-columns: 60px 1fr 100px;
    padding: 0.75rem 1.25rem;
    background: var(--surface2);
    border-bottom: 1px solid var(--border);
    font-family: 'Space Mono', monospace;
    font-size: 10px;
    letter-spacing: 2px;
    text-transform: uppercase;
    color: var(--muted);
}
.ranked-row {
    display: grid;
    grid-template-columns: 60px 1fr 100px;
    padding: 0.85rem 1.25rem;
    border-bottom: 1px solid rgba(26,47,74,0.5);
    align-items: center;
    transition: background 0.15s;
}
.ranked-row:last-child { border-bottom: none; }
.ranked-row:hover { background: rgba(0,212,255,0.04); }
.ranked-row.target-row { background: rgba(0,212,255,0.07); border-left: 3px solid var(--accent); }
.rank-badge {
    font-family: 'Space Mono', monospace;
    font-size: 13px;
    font-weight: 700;
    color: var(--accent);
}
.product-name-cell { font-size: 13px; font-weight: 500; }
.product-name-cell.target { color: var(--accent); font-weight: 700; }
.product-name-cell a {
    color: inherit;
    text-decoration: underline;
    text-decoration-color: var(--accent);
    transition: all 0.2s ease;
}
.product-name-cell a:hover {
    color: var(--accent);
    text-decoration-color: var(--accent);
}
.model-tag {
    font-family: 'Space Mono', monospace;
    font-size: 10px;
    padding: 3px 10px;
    border-radius: 100px;
    text-align: center;
    border: 1px solid;
}
.model-tag.gpt    { color: #10a37f; border-color: rgba(16,163,127,0.4); background: rgba(16,163,127,0.1); }
.model-tag.claude { color: #cc785c; border-color: rgba(204,120,92,0.4); background: rgba(204,120,92,0.1); }
.model-tag.gemini { color: #4285f4; border-color: rgba(66,133,244,0.4); background: rgba(66,133,244,0.1); }
.model-tag.ddg    { color: #de5833; border-color: rgba(222,88,51,0.4); background: rgba(222,88,51,0.1); }

/* ── Section heading ── */
.section-heading {
    font-family: 'Space Mono', monospace;
    font-size: 11px;
    letter-spacing: 3px;
    text-transform: uppercase;
    color: var(--muted);
    margin: 2rem 0 1rem;
    display: flex;
    align-items: center;
    gap: 12px;
}
.section-heading::after {
    content: '';
    flex: 1;
    height: 1px;
    background: var(--border);
}

/* ── Mode toggle ── */
.mode-pill {
    display: inline-block;
    font-family: 'Space Mono', monospace;
    font-size: 10px;
    padding: 4px 12px;
    border-radius: 100px;
    letter-spacing: 1px;
}
.mode-mock { background: rgba(255,214,10,0.15); border: 1px solid rgba(255,214,10,0.4); color: var(--warn); }
.mode-live { background: rgba(0,255,159,0.15); border: 1px solid rgba(0,255,159,0.4); color: var(--success); }

/* ── Progress bar overrides ── */
.stProgress > div > div { background: linear-gradient(90deg, var(--accent), var(--accent3)) !important; border-radius: 4px !important; }

/* ── Selectbox ── */
.stSelectbox select {
    background: var(--surface2) !important;
    color: var(--text) !important;
    border-color: var(--border) !important;
}
</style>
""", unsafe_allow_html=True)

# ── Imports after env setup ────────────────────────────────────────────────────
from dotenv import load_dotenv
load_dotenv()

from graph import run_orchestrator
from models import InputSchema
from normalizer import find_rank, is_match
from scorer import compute_score, interpret_score
from intent_validator import validate_intent, get_example_queries

# ── Helpers ──────────────────────────────────────────────────────────────────

MOCK_MODE = os.getenv("MOCK_AGENTS", "0") == "1"

MODEL_META = {
    "gpt":        {"label": "GPT-4o-mini",        "icon": "🟢", "class": "gpt"},
    "claude":     {"label": "Claude Haiku",       "icon": "🟠", "class": "claude"},
    "gemini":     {"label": "Gemini 1.5 Flash",   "icon": "🔵", "class": "gemini"},
    "duckduckgo": {"label": "DuckDuckGo",         "icon": "🔍", "class": "ddg"},
}

def score_color(score: float) -> str:
    if score >= 80: return "#00ff9f"
    if score >= 60: return "#00d4ff"
    if score >= 40: return "#ffd60a"
    if score > 0:   return "#ff6b35"
    return "#6b8cad"

def score_gradient(score: float) -> str:
    if score >= 80: return "linear-gradient(135deg, #00ff9f, #00d4ff)"
    if score >= 60: return "linear-gradient(135deg, #00d4ff, #a855f7)"
    if score >= 40: return "linear-gradient(135deg, #ffd60a, #ff6b35)"
    return "linear-gradient(135deg, #ff4444, #ff6b35)"

# ── Hero ──────────────────────────────────────────────────────────────────────

mode_html = '<span class="mode-pill mode-mock">⚠ DEMO MODE</span>' if MOCK_MODE else '<span class="mode-pill mode-live">● LIVE</span>'

st.markdown(f"""
<div class="hero">
    <div class="hero-badge">AI Engine Optimization</div>
    <div class="hero-title">AEO Visibility Analyzer</div>
    <div class="hero-subtitle">
        Discover how GPT, Claude, and Gemini rank your product
        when customers ask AI for recommendations.
    </div>
    {mode_html}
</div>
""", unsafe_allow_html=True)

# ── Input form ────────────────────────────────────────────────────────────────

st.markdown('<div class="section-heading">Query Parameters</div>', unsafe_allow_html=True)

col1, col2 = st.columns([3, 2])
with col1:
    query = st.text_input(
        "Search Query",
        value="best diabetic supplement for seniors",
        placeholder="e.g. best protein powder for muscle building",
        help="Product recommendation query (e.g., 'best X for Y', 'top Z', 'compare A and B')",
    )
with col2:
    product = st.text_input(
        "Your Product",
        value="Nature Made Diabetes Health Pack",
        placeholder="e.g. MyBrand Protein Plus",
        help="Exact product name to track across AI models",
    )

competitors_raw = st.text_input(
    "Competitors (comma-separated, optional)",
    value="",
    placeholder="Competitor A, Competitor B",
)

run_btn = st.button("Run AEO Analysis", use_container_width=True)

with st.expander("Example Queries", expanded=False):
    st.markdown("**Valid product recommendation queries:**")
    for example in get_example_queries()[:4]:
        st.markdown(f"- {example}")
    st.markdown("\n**Note:** Queries must be product recommendations. Factual questions, coding queries, and math problems are not supported.")

# ── Analysis ──────────────────────────────────────────────────────────────────

if run_btn:
    with st.spinner("Analyzing..."):
        # Show immediate feedback
        status_placeholder = st.empty()
        status_placeholder.info("🔄 Starting analysis...")

        competitors = [c.strip() for c in competitors_raw.split(",") if c.strip()] if competitors_raw else []

        status_placeholder.info("🔄 Validating request...")
        is_valid, error_msg = validate_intent(query, product, mode="permissive", competitors=competitors)

        if not is_valid:
            st.error(error_msg)
            st.info("**Tip:** Ensure query, product, and competitors align. Product must match query category.")
            st.stop()

        try:
            validated = InputSchema(query=query, product=product, competitors=competitors)
        except Exception as e:
            st.error(f"❌ Input validation error: {e}")
            st.stop()

        # Clear initial status and show progress
        status_placeholder.empty()

        # Progress
        progress_bar = st.progress(0, text="Initializing parallel LLM queries…")
        status = st.empty()
        t0 = time.time()
        logger.info("Starting analysis: query=%r product=%r", validated.query, validated.product)
        status.markdown("🔄 Querying GPT · Claude · Gemini · DuckDuckGo in parallel…")
        progress_bar.progress(20, text="Querying LLMs…")

        model_outputs = run_orchestrator(validated.query)
        logger.info("Orchestrator complete: %d models responded", len(model_outputs))
        progress_bar.progress(70, text="Normalizing & ranking…")

        # Compute ranks
        ranks = []
        ranked_results = {}
        for model_name in ["gpt", "claude", "gemini", "duckduckgo"]:
            results = model_outputs.get(model_name, [])
            rank = find_rank(results, validated.product)
            ranks.append(rank)
            ranked_results[model_name] = {"rank": rank, "results": results}
            logger.info("Model %s: returned %d results, rank=%s", model_name, len(results), rank)

        scoring = compute_score(ranks)
        label, description = interpret_score(scoring.score)
        elapsed = time.time() - t0

        logger.info(
            "Analysis complete: visibility=%.1f%% avg_rank=%s score=%.1f (%s) elapsed=%.1fs",
            scoring.visibility, scoring.avg_rank, scoring.score, label, elapsed
        )

        progress_bar.progress(100, text="Done!")
        time.sleep(0.3)

        progress_bar.empty()
        status.empty()

        # ── Score Section ─────────────────────────────────────────────────────────
        col_score = score_color(scoring.score)
        grad = score_gradient(scoring.score)

        st.markdown('<div class="section-heading">Analysis Results</div>', unsafe_allow_html=True)

        st.markdown(f"""
        <div class="score-section">
            <div class="score-ring-wrap">
                <div class="score-ring-label">AEO Score</div>
                <div class="score-number" style="background:{grad};-webkit-background-clip:text;-webkit-text-fill-color:transparent;background-clip:text;">
                    {int(scoring.score)}
                </div>
                <div class="score-sub">{label}</div>
            </div>
            <div style="width:1px;height:80px;background:var(--border);"></div>
            <div class="stat-block">
                <div class="stat-value" style="color:var(--accent);">{scoring.visibility:.0f}%</div>
                <div class="stat-label">Visibility</div>
            </div>
            <div style="width:1px;height:80px;background:var(--border);"></div>
            <div class="stat-block">
                <div class="stat-value" style="color:var(--accent3);">#{int(scoring.avg_rank) if scoring.avg_rank else "—"}</div>
                <div class="stat-label">Avg Rank</div>
            </div>
            <div style="width:1px;height:80px;background:var(--border);"></div>
            <div class="stat-block">
                <div class="stat-value" style="color:var(--muted);">{elapsed:.1f}s</div>
                <div class="stat-label">Response Time</div>
            </div>
        </div>
        """, unsafe_allow_html=True)

        # Interpretation
        st.info(f"**{label}** — {description}", icon="💡")

        # ── SEO vs AEO Comparison ─────────────────────────────────────────────────
        st.markdown('<div class="section-heading">SEO vs AEO Analysis</div>', unsafe_allow_html=True)

        # Split AI models vs Traditional search
        ai_models = ["gpt", "claude", "gemini"]
        ai_ranks = [ranked_results[m]["rank"] for m in ai_models]
        seo_ranks = [ranked_results["duckduckgo"]["rank"]]

        ai_scoring = compute_score(ai_ranks)
        seo_scoring = compute_score(seo_ranks)

        col_seo_aeo = st.columns(2)
        with col_seo_aeo[0]:
            st.markdown(f"""
            <div style="background:var(--surface);border:1px solid var(--border);border-radius:14px;padding:1.5rem;">
                <div style="font-family:'Space Mono',monospace;font-size:11px;letter-spacing:2px;text-transform:uppercase;color:var(--muted);margin-bottom:0.75rem;">
                    🤖 AEO Score (AI Search)
                </div>
                <div style="font-size:3rem;font-weight:800;color:{score_color(ai_scoring.score)};">
                    {int(ai_scoring.score)}
                </div>
                <div style="font-size:11px;color:var(--muted);margin-top:4px;">
                    Visibility in AI assistants (GPT, Claude, Gemini)
                </div>
            </div>
            """, unsafe_allow_html=True)

        with col_seo_aeo[1]:
            st.markdown(f"""
            <div style="background:var(--surface);border:1px solid var(--border);border-radius:14px;padding:1.5rem;">
                <div style="font-family:'Space Mono',monospace;font-size:11px;letter-spacing:2px;text-transform:uppercase;color:var(--muted);margin-bottom:0.75rem;">
                    🔍 SEO Score (Traditional Search)
                </div>
                <div style="font-size:3rem;font-weight:800;color:{score_color(seo_scoring.score)};">
                    {int(seo_scoring.score)}
                </div>
                <div style="font-size:11px;color:var(--muted);margin-top:4px;">
                    Visibility in web search (DuckDuckGo)
                </div>
            </div>
            """, unsafe_allow_html=True)

        # Gap analysis
        gap = seo_scoring.score - ai_scoring.score

        # Special case: both invisible
        if ai_scoring.score == 0 and seo_scoring.score == 0:
            st.error("❌ **Invisible Everywhere**: Your product is not recommended by AI assistants OR traditional search. Critical optimization needed for both SEO and AEO.")
        elif abs(gap) > 20:
            if gap > 0:
                gap_msg = f"⚠️ **SEO/AEO Gap Detected**: Your product ranks well in traditional search (+{gap:.0f} points) but is underperforming in AI recommendations. Consider optimizing for AI-powered search."
                st.warning(gap_msg)
            else:
                gap_msg = f"⚠️ **Reverse Gap**: Your product appears in AI search (+{abs(gap):.0f} points) but is weak in traditional search. Strengthen your SEO strategy."
                st.warning(gap_msg)
        else:
            st.success("✅ **Balanced Performance**: Your product has consistent visibility across both traditional and AI-powered search channels.")

        # ── Per-model cards ───────────────────────────────────────────────────────
        st.markdown('<div class="section-heading">Per-Model Rankings</div>', unsafe_allow_html=True)

        card_cols = st.columns(4)
        for i, model_name in enumerate(["gpt", "claude", "gemini", "duckduckgo"]):
            meta = MODEL_META[model_name]
            rank = ranked_results[model_name]["rank"]
            total = len(ranked_results[model_name]["results"])

            rank_display = f"#{rank}" if rank else "N/A"
            rank_class   = "found" if rank else "missed"
            rank_sub     = f"out of {total} results" if rank else "not mentioned"

            with card_cols[i]:
                st.markdown(f"""
                <div class="model-card {meta['class']}">
                    <div class="model-name">{meta['icon']} {meta['label']}</div>
                    <div class="model-rank {rank_class}">{rank_display}</div>
                    <div class="model-rank-label">{rank_sub}</div>
                </div>
                """, unsafe_allow_html=True)

        # ── Full ranked lists ─────────────────────────────────────────────────────
        st.markdown('<div class="section-heading">Detailed Ranked Lists</div>', unsafe_allow_html=True)

        tab_labels = [f"{MODEL_META[m]['icon']} {MODEL_META[m]['label']}" for m in ["gpt", "claude", "gemini", "duckduckgo"]]
        tabs = st.tabs(tab_labels)

        for i, model_name in enumerate(["gpt", "claude", "gemini", "duckduckgo"]):
            with tabs[i]:
                results = ranked_results[model_name]["results"]
                meta = MODEL_META[model_name]

                if not results:
                    st.warning(f"No results returned by {meta['label']}")
                    continue

                # Header
                st.markdown(f"""
                <div class="ranked-table">
                    <div class="ranked-table-header">
                        <span>Rank</span><span>Product</span><span>Model</span>
                    </div>
                """, unsafe_allow_html=True)

                rows_html = ""
                for item in sorted(results, key=lambda x: x["rank"]):
                    is_target = is_match(validated.product, item["product_name"])
                    row_class = "ranked-row target-row" if is_target else "ranked-row"
                    name_class = "product-name-cell target" if is_target else "product-name-cell"
                    target_star = " ★" if is_target else ""

                    # Make product name clickable if source_url exists (from DuckDuckGo)
                    source_url = item.get("source_url", "")
                    if source_url:
                        product_display = f'<a href="{source_url}" target="_blank" style="color:inherit;text-decoration:underline;text-decoration-color:var(--accent);">{item["product_name"]}</a>'
                    else:
                        product_display = item["product_name"]

                    rows_html += f"""
                    <div class="{row_class}">
                        <span class="rank-badge">#{item['rank']}</span>
                        <span class="{name_class}">{product_display}{target_star}</span>
                        <span class="model-tag {meta['class']}">{meta['label']}</span>
                    </div>
                    """

                st.markdown(rows_html + "</div>", unsafe_allow_html=True)

                # Reason popover (expandable)
                with st.expander("View LLM reasoning"):
                    for item in sorted(results, key=lambda x: x["rank"]):
                        is_target = is_match(validated.product, item["product_name"])
                        prefix = "⭐ " if is_target else f"#{item['rank']} "
                        st.markdown(f"**{prefix}{item['product_name']}**: {item.get('reason', 'No reason given')}")

        # ── JSON output ───────────────────────────────────────────────────────────
        st.markdown('<div class="section-heading">Raw JSON Output</div>', unsafe_allow_html=True)
        with st.expander("View API response JSON"):
            import json
            output = {
                "query": validated.query,
                "product": validated.product,
                "models": {m: {"rank": ranked_results[m]["rank"]} for m in ["gpt", "claude", "gemini", "duckduckgo"]},
                "visibility": scoring.visibility,
                "avg_rank": scoring.avg_rank,
                "score": scoring.score,
            }
            st.code(json.dumps(output, indent=2), language="json")

# ── Footer ────────────────────────────────────────────────────────────────────
st.markdown("""
<div style="text-align:center;padding:3rem 0 1rem;color:#2a3f5a;font-family:'Space Mono',monospace;font-size:11px;letter-spacing:1px;">
    AEO VISIBILITY ANALYZER · LANGGRAPH + PYDANTIC + FASTAPI
</div>
""", unsafe_allow_html=True)
