"""
Graph Dashboard — Real ARGO Ocean Data Visualization
⚡ Optimized: session_state caching, cached comparison, button-gated region compare
"""

import streamlit as st
import plotly.graph_objects as go
from datetime import datetime, timedelta
from utils import (
    DARK_CSS, PLOT_LAYOUT,
    fetch_argo_data, fetch_depth_profile,
    save_query, detect_ocean, get_unit
)

st.set_page_config(page_title="Ocean Graphs", page_icon="📊", layout="wide")
st.markdown(DARK_CSS, unsafe_allow_html=True)

# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("## 📊 Graph Filters")
    st.markdown("---")
    region  = st.selectbox("🌍 Region",  ["Atlantic", "Pacific", "Indian"])
    depth   = st.selectbox("🔽 Depth",   ["Surface", "100m", "500m"])
    dataset = st.selectbox("📊 Dataset", ["Temperature", "Salinity"])
    st.markdown("---")
    date_from = st.date_input("📅 From", value=datetime.today() - timedelta(days=14))  # ⚡ 14 days default
    date_to   = st.date_input("📅 To",   value=datetime.today())
    st.markdown("---")
    if st.button("🏠 Home"):     st.switch_page("app.py")
    if st.button("🗺️ Map"):     st.switch_page("pages/1_Map.py")
    if st.button("🤖 Insights"): st.switch_page("pages/3_Insights.py")

# ── Header ────────────────────────────────────────────────────────────────────
st.markdown("""
<div style="background:linear-gradient(90deg,#0d1117,#0a1628);
            border-bottom:1px solid #00ff9d33;padding:16px 24px;
            border-radius:12px;margin-bottom:20px;">
  <span style="font-size:1.5rem;font-weight:700;color:#00ff9d">📊 Ocean Data Visualization</span>
  <span style="font-size:0.8rem;color:#8b949e;margin-left:16px">Real ARGO float data · IFREMER ERDDAP</span>
</div>
""", unsafe_allow_html=True)

search = st.text_input("", placeholder="🔍  e.g. 'Show temperature for Atlantic Ocean'", label_visibility="collapsed")
if search:
    detected = detect_ocean(search)
    if detected:
        region = detected
        st.info(f"🌍 Switched to **{region} Ocean**")
    save_query(search, {"page": "Graph", "region": region, "depth": depth, "dataset": dataset})

st.markdown("---")

unit   = get_unit(dataset)
d_from = datetime.combine(date_from, datetime.min.time())
d_to   = datetime.combine(date_to,   datetime.min.time())

# ⚡ Cache key — only re-fetch when inputs change
ts_key    = f"{region}|{depth}|{dataset}|{date_from}|{date_to}"
depth_key = f"{region}|{dataset}|{date_from}|{date_to}"

# ── Time Series ───────────────────────────────────────────────────────────────
st.markdown(f'<div class="section-title">📈 {dataset} over Time — {region} / {depth}</div>', unsafe_allow_html=True)

# ⚡ Use session_state to avoid re-fetching on unrelated reruns
if st.session_state.get("graph_ts_key") != ts_key:
    with st.spinner(f"Fetching real ARGO {dataset} data…"):
        try:
            df = fetch_argo_data(region, depth, dataset, d_from, d_to)
            st.session_state["graph_ts_key"] = ts_key
            st.session_state["graph_ts_df"]  = df
            st.session_state["graph_ts_err"] = None
            print(f"[GRAPH ts] {len(df)} daily records for {region}/{depth}/{dataset}")
        except RuntimeError as e:
            st.session_state["graph_ts_key"] = ts_key
            st.session_state["graph_ts_df"]  = None
            st.session_state["graph_ts_err"] = str(e)
else:
    df        = st.session_state.get("graph_ts_df")
    ts_error  = st.session_state.get("graph_ts_err")

df       = st.session_state.get("graph_ts_df")
ts_error = st.session_state.get("graph_ts_err")

if ts_error:
    st.error(f"❌ {ts_error}")
    st.info("💡 Try a wider date range (e.g. last 60 days) or a different region.")
elif df is not None and not df.empty:
    col_chart, col_stats = st.columns([3, 1])
    with col_chart:
        fig = go.Figure()
        fig.add_trace(go.Scatter(
            x=df["date"], y=df["value"],
            mode="lines+markers",
            line=dict(color="#00ff9d", width=2.5, shape="spline", smoothing=1.3),
            marker=dict(size=5, color="#00ff9d"),
            fill="tozeroy", fillcolor="rgba(0,255,157,0.07)",
            hovertemplate=f"%{{x|%b %d %Y}}<br>{dataset}: %{{y:.3f}} {unit}<extra></extra>",
        ))
        fig.update_layout(
            **PLOT_LAYOUT, height=360,
            title=dict(text=f"Real ARGO — {region} {dataset} at {depth}", font=dict(color="#00ff9d", size=14)),
            xaxis_title="Date", yaxis_title=f"{dataset} ({unit})", showlegend=False,
        )
        st.plotly_chart(fig, use_container_width=True)
        st.success(f"✅ **{len(df)} daily records** from real ARGO floats")

    with col_stats:
        for icon, label, val in [
            ("📊", f"Mean {dataset}", f"{df['value'].mean():.3f} {unit}"),
            ("🔺", "Maximum",         f"{df['value'].max():.3f} {unit}"),
            ("🔻", "Minimum",         f"{df['value'].min():.3f} {unit}"),
            ("📉", "Std Dev",         f"{df['value'].std():.3f} {unit}"),
        ]:
            st.markdown(f"""
            <div class="metric-card" style="margin-bottom:10px;min-height:90px">
                <div class="metric-icon" style="font-size:1.2rem">{icon}</div>
                <div class="metric-label">{label}</div>
                <div class="metric-value" style="font-size:1.2rem">{val}</div>
            </div>""", unsafe_allow_html=True)

st.markdown("---")

# ── Depth Profile ─────────────────────────────────────────────────────────────
st.markdown(f'<div class="section-title">🔽 {dataset} Depth Profile — {region} (0–500m)</div>', unsafe_allow_html=True)

# ⚡ session_state for depth profile
if st.session_state.get("graph_depth_key") != depth_key:
    with st.spinner("Fetching real ARGO depth profile…"):
        try:
            df_depth = fetch_depth_profile(region, dataset, d_from, d_to)
            st.session_state["graph_depth_key"] = depth_key
            st.session_state["graph_depth_df"]  = df_depth
            st.session_state["graph_depth_err"] = None
            print(f"[GRAPH depth] {len(df_depth)} depth bins for {region}/{dataset}")
        except RuntimeError as e:
            st.session_state["graph_depth_key"] = depth_key
            st.session_state["graph_depth_df"]  = None
            st.session_state["graph_depth_err"] = str(e)

df_depth    = st.session_state.get("graph_depth_df")
depth_error = st.session_state.get("graph_depth_err")

if depth_error:
    st.error(f"❌ Depth profile: {depth_error}")
elif df_depth is not None and not df_depth.empty:
    fig_depth = go.Figure()
    fig_depth.add_trace(go.Scatter(
        x=df_depth["value"], y=df_depth["depth"],
        mode="lines+markers",
        line=dict(color="#58a6ff", width=2.5, shape="spline", smoothing=1.2),
        marker=dict(size=5, color="#58a6ff"),
        fill="tozerox", fillcolor="rgba(88,166,255,0.07)",
        hovertemplate=f"{dataset}: %{{x:.3f}} {unit}<br>Depth: %{{y:.0f}} m<extra></extra>",
    ))
    depth_layout = {**PLOT_LAYOUT}
    depth_layout["yaxis"] = dict(autorange="reversed", gridcolor="#1e2a3a")
    fig_depth.update_layout(
        **depth_layout, height=420,
        title=dict(text=f"Real ARGO — {dataset} vs Depth ({region}, 0–500m)", font=dict(color="#00ff9d", size=13)),
        xaxis_title=f"{dataset} ({unit})",
        yaxis_title="Depth (m)",
        showlegend=False,
    )
    st.plotly_chart(fig_depth, use_container_width=True)

st.markdown("---")

# ── Region Comparison ─────────────────────────────────────────────────────────
st.markdown(f'<div class="section-title">📊 {dataset} — All Regions at {depth}</div>', unsafe_allow_html=True)

comp_key = f"comp|{depth}|{dataset}|{date_from}|{date_to}"

# ⚡ Gate behind button — only fetch when user explicitly requests
if st.button("📊 Load Region Comparison", type="secondary"):
    comp_vals, comp_labels, comp_regions = [], [], []
    with st.spinner("Fetching comparison data…"):
        for r in ["Atlantic", "Pacific", "Indian"]:
            try:
                df_r = fetch_argo_data(r, depth, dataset, d_from, d_to)
                mean = round(df_r["value"].mean(), 3)
                comp_vals.append(mean)
                comp_labels.append(f"{mean} {unit}")
                comp_regions.append(r)
            except RuntimeError:
                pass
    st.session_state["comp_key"]     = comp_key
    st.session_state["comp_vals"]    = comp_vals
    st.session_state["comp_labels"]  = comp_labels
    st.session_state["comp_regions"] = comp_regions

# Show cached comparison if available and filters unchanged
if st.session_state.get("comp_key") == comp_key and st.session_state.get("comp_vals"):
    comp_vals    = st.session_state["comp_vals"]
    comp_labels  = st.session_state["comp_labels"]
    comp_regions = st.session_state["comp_regions"]

    fig_bar = go.Figure(go.Bar(
        x=comp_regions, y=comp_vals,
        marker=dict(
            color=comp_vals,
            colorscale=[[0, "#0a1628"], [0.5, "#00aaff"], [1, "#00ff9d"]],
            showscale=False,
        ),
        text=comp_labels,
        textposition="outside", textfont=dict(color="#00ff9d"),
        hovertemplate="%{x}<br>%{y:.3f}<extra></extra>",
    ))
    fig_bar.update_layout(
        **PLOT_LAYOUT, height=300,
        title=dict(text=f"Real ARGO — {dataset} at {depth} across Regions", font=dict(color="#00ff9d", size=13)),
        yaxis_title=f"{dataset} ({unit})", showlegend=False,
    )
    st.plotly_chart(fig_bar, use_container_width=True)
else:
    st.info("👆 Click **Load Region Comparison** to compare all 3 ocean regions.")

st.markdown("""
<div style="text-align:center;color:#30363d;font-size:0.75rem;padding:20px 0 10px 0;">
    📊 Real ARGO Data · IFREMER ERDDAP · AI-Powered Ocean Data System
</div>
""", unsafe_allow_html=True)
