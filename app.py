"""
Home Page — AI-Powered Ocean Data System
"""

import streamlit as st
from utils import DARK_CSS, get_recent_queries
from datetime import datetime

st.set_page_config(
    page_title="AI Ocean Data System",
    page_icon="🌊",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(DARK_CSS, unsafe_allow_html=True)
st.markdown("""
<style>
.home-hero {
    text-align:center;
    padding:60px 20px 30px 20px;
}
.home-hero h1 {
    font-size:3rem; font-weight:800;
    background:linear-gradient(90deg,#00ff9d,#00aaff);
    -webkit-background-clip:text; -webkit-text-fill-color:transparent;
    margin-bottom:10px;
}
.home-hero p {
    color:#8b949e; font-size:1.1rem; margin-bottom:40px;
}
.nav-card {
    background:linear-gradient(135deg,#0d1117,#0a1628);
    border:1px solid #1e2a3a; border-radius:18px;
    padding:36px 24px; text-align:center;
    box-shadow:0 4px 32px #00ff9d12;
    transition:transform .25s, box-shadow .25s, border-color .25s;
    cursor:pointer; height:100%;
}
.nav-card:hover {
    transform:translateY(-6px);
    box-shadow:0 12px 40px #00ff9d30;
    border-color:#00ff9d66;
}
.nav-icon  { font-size:3rem; margin-bottom:14px; }
.nav-title { font-size:1.3rem; font-weight:700; color:#00ff9d; margin-bottom:8px; }
.nav-desc  { font-size:0.85rem; color:#8b949e; line-height:1.6; }
.stat-bar {
    display:flex; justify-content:center; gap:40px;
    padding:30px 0; flex-wrap:wrap;
}
.stat-item { text-align:center; }
.stat-value { font-size:2rem; font-weight:700; color:#00ff9d; }
.stat-label { font-size:0.78rem; color:#8b949e; text-transform:uppercase; letter-spacing:1px; }
</style>
""", unsafe_allow_html=True)

# ── Hero ──────────────────────────────────────────────────────────────────────
st.markdown("""
<div class="home-hero">
    <h1>🌊 AI-Powered Ocean Data System</h1>
    <p>Explore real-time ARGO ocean intelligence — temperature, salinity, oxygen, maps & forecasts</p>
</div>
""", unsafe_allow_html=True)

# ── Stats Bar ─────────────────────────────────────────────────────────────────
st.markdown("""
<div class="stat-bar">
    <div class="stat-item"><div class="stat-value">3</div><div class="stat-label">Ocean Regions</div></div>
    <div class="stat-item"><div class="stat-value">3</div><div class="stat-label">Depth Levels</div></div>
    <div class="stat-item"><div class="stat-value">3</div><div class="stat-label">Parameters</div></div>
    <div class="stat-item"><div class="stat-value">7</div><div class="stat-label">Day Forecast</div></div>
</div>
""", unsafe_allow_html=True)

st.markdown("---")

# ── Navigation Cards ──────────────────────────────────────────────────────────
c1, c2, c3 = st.columns(3)

with c1:
    st.markdown("""
    <div class="nav-card">
        <div class="nav-icon">🗺️</div>
        <div class="nav-title">Ocean Map</div>
        <div class="nav-desc">Interactive map with ocean location markers,
        temperature & salinity popups, and region-based filtering.</div>
    </div>
    """, unsafe_allow_html=True)
    st.markdown("<br>", unsafe_allow_html=True)
    if st.button("Go to Map 🌍", use_container_width=True, key="btn_map"):
        st.switch_page("pages/1_Map.py")

with c2:
    st.markdown("""
    <div class="nav-card">
        <div class="nav-icon">📊</div>
        <div class="nav-title">Data Graphs</div>
        <div class="nav-desc">Time-series charts, depth profiles, heatmaps,
        and 7-day forecasts for temperature, salinity & oxygen.</div>
    </div>
    """, unsafe_allow_html=True)
    st.markdown("<br>", unsafe_allow_html=True)
    if st.button("Go to Graphs 📈", use_container_width=True, key="btn_graph"):
        st.switch_page("pages/2_Graph.py")

with c3:
    st.markdown("""
    <div class="nav-card">
        <div class="nav-icon">🤖</div>
        <div class="nav-title">AI Insights</div>
        <div class="nav-desc">AI-generated ocean health insights, anomaly detection,
        metric cards, and region comparison analysis.</div>
    </div>
    """, unsafe_allow_html=True)
    st.markdown("<br>", unsafe_allow_html=True)
    if st.button("Go to Insights 🤖", use_container_width=True, key="btn_insights"):
        st.switch_page("pages/3_Insights.py")

st.markdown("---")

# ── Recent Queries ────────────────────────────────────────────────────────────
st.markdown('<div class="section-title">📋 Recent Queries</div>', unsafe_allow_html=True)
recent = get_recent_queries(5)
if recent:
    cols = st.columns(len(recent))
    for col, doc in zip(cols, recent):
        ts = doc.get("timestamp", "")
        ts_str = ts.strftime("%b %d %H:%M") if isinstance(ts, datetime) else str(ts)
        f = doc.get("filters", {})
        with col:
            st.markdown(f"""
            <div class="insight-card">
                <h4>🕐 {ts_str}</h4>
                <p>📌 {doc.get('query','—')}<br>
                🌍 {f.get('region','—')} | 🔽 {f.get('depth','—')} | 📊 {f.get('dataset','—')}</p>
            </div>
            """, unsafe_allow_html=True)
else:
    st.markdown("<p style='color:#8b949e'>No queries yet. Start exploring!</p>", unsafe_allow_html=True)

# ── Footer ────────────────────────────────────────────────────────────────────
st.markdown("""
<div style="text-align:center;color:#30363d;font-size:0.75rem;padding:30px 0 10px 0;">
    🌊 AI-Powered Ocean Data System &nbsp;|&nbsp; Streamlit · Plotly · ARGO-style Data · MongoDB
</div>
""", unsafe_allow_html=True)
