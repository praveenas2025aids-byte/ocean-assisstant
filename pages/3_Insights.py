"""
Insights Dashboard — Real ARGO Ocean Insights
⚡ Optimized: session_state caching, button-gated region comparison, reuse fetched data
"""

import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from datetime import datetime, timedelta
from utils import (
    DARK_CSS, PLOT_LAYOUT, TRAFFIC_MAP, BIO_MAP,
    fetch_argo_data, save_query, detect_ocean, get_unit
)

st.set_page_config(page_title="Ocean Insights", page_icon="🤖", layout="wide")
st.markdown(DARK_CSS, unsafe_allow_html=True)

# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("## 🤖 Insight Filters")
    st.markdown("---")
    region    = st.selectbox("🌍 Region",  ["Atlantic", "Pacific", "Indian"])
    depth     = st.selectbox("🔽 Depth",   ["Surface", "100m", "500m"])
    date_from = st.date_input("📅 From", value=datetime.today() - timedelta(days=14))  # ⚡ 14 days default
    date_to   = st.date_input("📅 To",   value=datetime.today())
    st.markdown("---")
    if st.button("🏠 Home"):     st.switch_page("app.py")
    if st.button("🗺️ Map"):     st.switch_page("pages/1_Map.py")
    if st.button("📊 Graphs"):   st.switch_page("pages/2_Graph.py")

# ── Header ────────────────────────────────────────────────────────────────────
st.markdown("""
<div style="background:linear-gradient(90deg,#0d1117,#0a1628);
            border-bottom:1px solid #00ff9d33;padding:16px 24px;
            border-radius:12px;margin-bottom:20px;">
  <span style="font-size:1.5rem;font-weight:700;color:#00ff9d">🤖 Ocean Insights Dashboard</span>
  <span style="font-size:0.8rem;color:#8b949e;margin-left:16px">AI analysis on real ARGO float data</span>
</div>
""", unsafe_allow_html=True)

search = st.text_input("", placeholder="🔍  e.g. 'Show insights for Atlantic Ocean'", label_visibility="collapsed")
if search:
    detected = detect_ocean(search)
    if detected:
        region = detected
        st.info(f"🌍 Switched to **{region} Ocean**")
    save_query(search, {"page": "Insights", "region": region, "depth": depth})

st.markdown("---")

d_from = datetime.combine(date_from, datetime.min.time())
d_to   = datetime.combine(date_to,   datetime.min.time())

# ⚡ Cache key — only re-fetch when inputs change
insight_key = f"{region}|{depth}|{date_from}|{date_to}"

# ── Fetch real data (cached via session_state + @st.cache_data in utils) ──────
if st.session_state.get("insight_key") != insight_key:
    avg_temp = avg_sal = None
    temp_df  = sal_df  = None

    with st.spinner("Fetching real ARGO data…"):
        try:
            temp_df  = fetch_argo_data(region, depth, "Temperature", d_from, d_to)
            avg_temp = round(temp_df["value"].mean(), 2)
            print(f"[INSIGHTS] temp: {len(temp_df)} records, avg={avg_temp}")
        except RuntimeError as e:
            st.warning(f"⚠️ Temperature: {e}")
        try:
            sal_df  = fetch_argo_data(region, depth, "Salinity", d_from, d_to)
            avg_sal = round(sal_df["value"].mean(), 2)
            print(f"[INSIGHTS] sal: {len(sal_df)} records, avg={avg_sal}")
        except RuntimeError as e:
            st.warning(f"⚠️ Salinity: {e}")

    st.session_state["insight_key"]     = insight_key
    st.session_state["insight_temp_df"] = temp_df
    st.session_state["insight_sal_df"]  = sal_df
    st.session_state["insight_avg_temp"]= avg_temp
    st.session_state["insight_avg_sal"] = avg_sal
else:
    temp_df  = st.session_state.get("insight_temp_df")
    sal_df   = st.session_state.get("insight_sal_df")
    avg_temp = st.session_state.get("insight_avg_temp")
    avg_sal  = st.session_state.get("insight_avg_sal")

if avg_temp is not None or avg_sal is not None:
    st.success("✅ Showing **real ARGO float data** from IFREMER ERDDAP")

# ── Metric Cards ──────────────────────────────────────────────────────────────
st.markdown('<div class="section-title">📊 Live Ocean Metrics</div>', unsafe_allow_html=True)
c1, c2, c3, c4 = st.columns(4)
for col, icon, label, val, delta in [
    (c1, "🌡️", "Avg Temperature",   f"{avg_temp} °C"  if avg_temp is not None else "No data", f"{region}/{depth}"),
    (c2, "🧂", "Avg Salinity",       f"{avg_sal} PSU"  if avg_sal  is not None else "No data", f"{region}/{depth}"),
    (c3, "🚢", "Marine Traffic",     f"{TRAFFIC_MAP[region]}%",  "Vessel density"),
    (c4, "🐠", "Biodiversity Score", f"{BIO_MAP[region]}/100",   "Health index"),
]:
    with col:
        st.markdown(f"""
        <div class="metric-card">
            <div class="metric-icon">{icon}</div>
            <div class="metric-label">{label}</div>
            <div class="metric-value">{val}</div>
            <div class="metric-delta">{delta}</div>
        </div>""", unsafe_allow_html=True)

st.markdown("<br>")
st.markdown("---")

# ── Insight Cards + Charts ────────────────────────────────────────────────────
col_ins, col_charts = st.columns([1.2, 1])

with col_ins:
    st.markdown('<div class="section-title">💡 AI-Generated Insights</div>', unsafe_allow_html=True)

    if avg_temp is not None:
        temp_status = "above" if avg_temp > 25 else "within"
        st.markdown(f"""
        <div class="insight-card">
            <h4>🌡️ Temperature Analysis</h4>
            <p>Real ARGO floats recorded <b>{avg_temp}°C</b> in <b>{region}</b> at <b>{depth}</b>
            ({date_from} → {date_to}).<br>
            {"⚠️ Above 25°C — marine heatwave risk. Coral bleaching possible."
             if temp_status == "above"
             else "✅ Within normal range. No thermal anomaly detected."}</p>
        </div>""", unsafe_allow_html=True)
    else:
        st.markdown("""
        <div class="insight-card">
            <h4>🌡️ Temperature Analysis</h4>
            <p>❌ No temperature data available. Try a wider date range.</p>
        </div>""", unsafe_allow_html=True)

    if avg_sal is not None:
        sal_status = "elevated" if avg_sal > 36 else "normal"
        st.markdown(f"""
        <div class="insight-card">
            <h4>🧂 Salinity Analysis</h4>
            <p>Real ARGO floats recorded <b>{avg_sal} PSU</b> in <b>{region}</b>.<br>
            {"⚠️ Elevated — may affect marine species distribution."
             if sal_status == "elevated"
             else "✅ Normal salinity range. Marine life unaffected."}</p>
        </div>""", unsafe_allow_html=True)
    else:
        st.markdown("""
        <div class="insight-card">
            <h4>🧂 Salinity Analysis</h4>
            <p>❌ No salinity data available. Try a wider date range.</p>
        </div>""", unsafe_allow_html=True)

    st.markdown(f"""
    <div class="insight-card">
        <h4>🐠 Biodiversity & Traffic</h4>
        <p>Biodiversity score: <b>{BIO_MAP[region]}/100</b> —
        {"✅ Healthy." if BIO_MAP[region] >= 75 else "⚠️ Monitoring recommended."}<br>
        Marine traffic density: <b>{TRAFFIC_MAP[region]}%</b>.</p>
    </div>""", unsafe_allow_html=True)

with col_charts:
    st.markdown('<div class="section-title">📈 Real Data Charts</div>', unsafe_allow_html=True)
    for ds, df_plot, color in [
        ("Temperature", temp_df, "#00ff9d"),
        ("Salinity",    sal_df,  "#58a6ff"),
    ]:
        if df_plot is not None and not df_plot.empty:
            unit = get_unit(ds)
            fig  = go.Figure()
            fig.add_trace(go.Scatter(
                x=df_plot["date"], y=df_plot["value"],
                mode="lines+markers",
                line=dict(color=color, width=2, shape="spline", smoothing=1.2),
                marker=dict(color=color, size=4),
                fill="tozeroy",
                fillcolor=f"rgba({int(color[1:3],16)},{int(color[3:5],16)},{int(color[5:7],16)},0.07)",
                hovertemplate=f"%{{x|%b %d}}<br>{ds}: %{{y:.3f}} {unit}<extra></extra>",
            ))
            chart_layout = {**PLOT_LAYOUT}
            chart_layout["margin"] = dict(l=30, r=10, t=35, b=25)
            chart_layout["xaxis"] = dict(gridcolor="#1e2a3a", tickfont=dict(size=8))
            chart_layout["yaxis"] = dict(gridcolor="#1e2a3a", tickfont=dict(size=8))
            fig.update_layout(
                **chart_layout,
                height=185, showlegend=False,
                title=dict(text=f"{ds} — {region} ({depth})", font=dict(color=color, size=11)),
            )
            st.plotly_chart(fig, use_container_width=True)

st.markdown("---")

# ── Region Comparison Table ───────────────────────────────────────────────────
st.markdown('<div class="section-title">🌍 Region Comparison (Real ARGO Data)</div>', unsafe_allow_html=True)

comp_key = f"ins_comp|{depth}|{date_from}|{date_to}"

# ⚡ Gate behind button — avoids 4 extra API calls on every rerun
if st.button("🌍 Load Region Comparison", type="secondary"):
    rows = []
    with st.spinner("Fetching comparison data for all regions…"):
        for r in ["Atlantic", "Pacific", "Indian"]:
            row = {"Region": r, "Depth": depth}
            try:
                t = fetch_argo_data(r, depth, "Temperature", d_from, d_to)
                row["Avg Temp (°C)"] = round(t["value"].mean(), 2)
            except RuntimeError:
                row["Avg Temp (°C)"] = "No data"
            try:
                s = fetch_argo_data(r, depth, "Salinity", d_from, d_to)
                row["Avg Salinity (PSU)"] = round(s["value"].mean(), 2)
            except RuntimeError:
                row["Avg Salinity (PSU)"] = "No data"
            row["Marine Traffic (%)"]  = TRAFFIC_MAP[r]
            row["Biodiversity Score"]  = BIO_MAP[r]
            rows.append(row)
    st.session_state["ins_comp_key"]  = comp_key
    st.session_state["ins_comp_rows"] = rows

if st.session_state.get("ins_comp_key") == comp_key and st.session_state.get("ins_comp_rows"):
    st.dataframe(pd.DataFrame(st.session_state["ins_comp_rows"]), use_container_width=True, hide_index=True)
else:
    st.info("👆 Click **Load Region Comparison** to compare all 3 ocean regions.")

st.markdown("""
<div style="text-align:center;color:#30363d;font-size:0.75rem;padding:20px 0 10px 0;">
    🤖 Real ARGO Data · IFREMER ERDDAP · AI-Powered Ocean Data System
</div>
""", unsafe_allow_html=True)
