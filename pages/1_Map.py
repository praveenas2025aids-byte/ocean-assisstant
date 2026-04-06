"""
Map Dashboard — Real ARGO float data with global location search
⚡ Optimized: button-gated fetches, session_state caching, marker limit
"""

import streamlit as st
import folium
import pandas as pd
from streamlit_folium import st_folium
from datetime import datetime, timedelta
from utils import (
    DARK_CSS, OCEAN_LOCATIONS, TRAFFIC_MAP, BIO_MAP, DEPTH_LEVELS,
    fetch_location_data, fetch_argo_by_coordinates,
    search_location_to_coordinates, save_query, detect_ocean,
)

st.set_page_config(page_title="Ocean Map", page_icon="🗺️", layout="wide")
st.markdown(DARK_CSS, unsafe_allow_html=True)

# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("## 🗺️ Map Filters")
    st.markdown("---")
    region    = st.selectbox("🌍 Region", ["Atlantic", "Pacific", "Indian"])
    depth     = st.selectbox("🔽 Depth",  ["Surface", "100m", "500m"])
    date_from = st.date_input("📅 From", value=datetime.today() - timedelta(days=14))  # ⚡ 14 days default
    date_to   = st.date_input("📅 To",   value=datetime.today())
    st.markdown("---")
    st.markdown("<small style='color:#8b949e'>Search bar overrides region filter for global queries.</small>", unsafe_allow_html=True)
    st.markdown("---")
    if st.button("🏠 Home"):     st.switch_page("app.py")
    if st.button("📊 Graphs"):   st.switch_page("pages/2_Graph.py")
    if st.button("🤖 Insights"): st.switch_page("pages/3_Insights.py")

# ── Header ────────────────────────────────────────────────────────────────────
st.markdown("""
<div style="background:linear-gradient(90deg,#0d1117,#0a1628);
            border-bottom:1px solid #00ff9d33;padding:16px 24px;
            border-radius:12px;margin-bottom:20px;">
  <span style="font-size:1.5rem;font-weight:700;color:#00ff9d">🗺️ Ocean Map Dashboard</span>
  <span style="font-size:0.8rem;color:#8b949e;margin-left:16px">Real ARGO float data · Global Search · IFREMER ERDDAP</span>
</div>
""", unsafe_allow_html=True)

# ── Search Bar ────────────────────────────────────────────────────────────────
search = st.text_input(
    "",
    placeholder="🔍  Search any ocean/sea — e.g. Bay of Bengal, Arabian Sea, Gulf of Mexico, Southern Ocean…",
    label_visibility="collapsed",
    key="map_search_input",
)

st.markdown("---")

d_from     = datetime.combine(date_from, datetime.min.time())
d_to       = datetime.combine(date_to,   datetime.min.time())
d_min, d_max = DEPTH_LEVELS[depth]

# ── Build a cache key to detect filter changes ────────────────────────────────
current_key = f"{region}|{depth}|{date_from}|{date_to}|{search}"

# ── SEARCH MODE ───────────────────────────────────────────────────────────────
if search:
    detected = detect_ocean(search)
    if detected:
        region = detected

    # ⚡ Only re-fetch when search/filters actually changed
    if st.session_state.get("map_search_key") != current_key:
        geo_result   = None
        search_df    = None
        search_error = None

        with st.spinner(f"🔍 Searching for '{search}'…"):
            try:
                geo_result = search_location_to_coordinates(search)
            except RuntimeError as e:
                search_error = str(e)

        if geo_result and not search_error:
            with st.spinner(f"📡 Fetching real ARGO data near {geo_result['name']}…"):
                try:
                    search_df = fetch_argo_by_coordinates(
                        geo_result["lat_min"], geo_result["lat_max"],
                        geo_result["lon_min"], geo_result["lon_max"],
                        d_from, d_to,
                        depth_min=d_min, depth_max=d_max,
                    )
                    save_query(search, {
                        "page": "Map", "location": geo_result["name"],
                        "lat": geo_result["lat"], "lon": geo_result["lon"],
                        "depth": depth,
                    })
                except RuntimeError:
                    search_df = None

        # ⚡ Store in session_state so re-runs don't re-fetch
        st.session_state["map_search_key"]    = current_key
        st.session_state["map_geo_result"]    = geo_result
        st.session_state["map_search_df"]     = search_df
        st.session_state["map_search_error"]  = search_error
    else:
        geo_result   = st.session_state.get("map_geo_result")
        search_df    = st.session_state.get("map_search_df")
        search_error = st.session_state.get("map_search_error")

    if search_error:
        st.error(f"❌ {search_error}")
    elif geo_result:
        st.info(f"📍 Showing results for: **{geo_result['name']}**  |  Center: {geo_result['lat']:.3f}°N, {geo_result['lon']:.3f}°E")

        if search_df is not None and not search_df.empty:
            print(f"[MAP search] {len(search_df)} rows before marker limit")
            avg_temp  = round(search_df["temp"].mean(), 2)
            avg_sal   = round(search_df["psal"].mean(), 2)
            n_records = len(search_df)

            float_positions = search_df.groupby(["latitude", "longitude"]).agg(
                avg_temp=("temp", "mean"),
                avg_sal=("psal",  "mean"),
                count=("temp",    "count"),
            ).reset_index()

            n_floats = len(float_positions)
            st.success(f"✅ Found **{n_records} real ARGO measurements** from **{n_floats} float positions**")

            c1, c2, c3, c4 = st.columns(4)
            for col, icon, label, val, delta in [
                (c1, "🌡️", "Avg Temperature",  f"{avg_temp} °C",   f"{depth}"),
                (c2, "🧂", "Avg Salinity",      f"{avg_sal} PSU",   f"{depth}"),
                (c3, "📡", "ARGO Records",      f"{n_records}",     "Real measurements"),
                (c4, "🌊", "Float Positions",   f"{n_floats}",      "Unique locations"),
            ]:
                with col:
                    st.markdown(f"""
                    <div class="metric-card">
                        <div class="metric-icon">{icon}</div>
                        <div class="metric-label">{label}</div>
                        <div class="metric-value">{val}</div>
                        <div class="metric-delta">{delta}</div>
                    </div>""", unsafe_allow_html=True)

            st.markdown("<br>", unsafe_allow_html=True)
            st.markdown('<div class="section-title">🌐 Real ARGO Float Positions</div>', unsafe_allow_html=True)

            m = folium.Map(
                location=[geo_result["lat"], geo_result["lon"]],
                zoom_start=6, tiles="CartoDB dark_matter",
            )
            folium.Marker(
                location=[geo_result["lat"], geo_result["lon"]],
                icon=folium.DivIcon(html=f"""
                    <div style="color:#ff9d00;font-size:11px;font-weight:bold;
                                background:#0d1117dd;padding:4px 10px;border-radius:6px;
                                border:1px solid #ff9d0055;white-space:nowrap;">
                        🔎 {search}
                    </div>"""),
            ).add_to(m)

            # ⚡ Limit to 50 markers max
            plot_positions = float_positions.head(50)
            print(f"[MAP search] rendering {len(plot_positions)} markers (capped at 50)")
            for _, row in plot_positions.iterrows():
                folium.CircleMarker(
                    location=[row["latitude"], row["longitude"]],
                    radius=8, color="#00ff9d", fill=True,
                    fill_color="#00ff9d", fill_opacity=0.6,
                    popup=folium.Popup(
                        f"""<div style='font-family:sans-serif;min-width:180px'>
                        <b style='color:#00aa66'>ARGO Float</b><br>
                        📍 {row['latitude']:.3f}°N, {row['longitude']:.3f}°E<br>
                        🌡️ Avg Temp: <b>{row['avg_temp']:.2f}°C</b><br>
                        🧂 Avg Salinity: <b>{row['avg_sal']:.2f} PSU</b><br>
                        📡 Records: <b>{int(row['count'])}</b><br>
                        📅 {date_from} → {date_to}
                        </div>""",
                        max_width=260,
                    ),
                    tooltip=f"🌡️ {row['avg_temp']:.2f}°C  🧂 {row['avg_sal']:.2f} PSU",
                ).add_to(m)

            st_folium(m, width="100%", height=520, key=f"search_{current_key}")

            st.markdown("---")
            st.markdown('<div class="section-title">📋 Real ARGO Float Data</div>', unsafe_allow_html=True)
            display_df = float_positions.rename(columns={
                "latitude":  "Latitude (°N)",
                "longitude": "Longitude (°E)",
                "avg_temp":  "Avg Temp (°C)",
                "avg_sal":   "Avg Salinity (PSU)",
                "count":     "Records",
            })
            display_df["Avg Temp (°C)"]      = display_df["Avg Temp (°C)"].round(3)
            display_df["Avg Salinity (PSU)"] = display_df["Avg Salinity (PSU)"].round(3)
            st.dataframe(display_df, use_container_width=True, hide_index=True)

        else:
            st.warning(f"⚠️ No ARGO floats found near **{geo_result['name']}** in the selected date range and depth.")
            st.info("💡 Try: wider date range (60–90 days), Surface depth, or a different nearby location.")
            m = folium.Map(location=[geo_result["lat"], geo_result["lon"]], zoom_start=5, tiles="CartoDB dark_matter")
            folium.Marker(
                location=[geo_result["lat"], geo_result["lon"]],
                icon=folium.DivIcon(html=f"""
                    <div style="color:#ff9d00;font-size:11px;font-weight:bold;
                                background:#0d1117dd;padding:4px 10px;border-radius:6px;
                                border:1px solid #ff9d0055;white-space:nowrap;">
                        🔎 {search} (No ARGO data)
                    </div>"""),
            ).add_to(m)
            st_folium(m, width="100%", height=400, key=f"empty_{current_key}")

# ── REGION MODE ───────────────────────────────────────────────────────────────
else:
    locations = OCEAN_LOCATIONS[region]

    # ⚡ Only re-fetch when region/depth/dates changed
    if st.session_state.get("map_region_key") != current_key:
        st.session_state["map_region_key"]     = None   # clear until loaded
        st.session_state["map_loc_results"]    = {}

    load_clicked = st.button("📡 Load ARGO Data", type="primary", use_container_width=False)

    if load_clicked or st.session_state.get("map_region_key") == current_key:
        if load_clicked or not st.session_state.get("map_loc_results"):
            loc_results = {}
            with st.spinner(f"Fetching real ARGO data for {region} locations…"):
                for loc in locations:
                    try:
                        loc_results[loc["name"]] = fetch_location_data(loc["name"], depth, d_from, d_to)
                    except RuntimeError:
                        loc_results[loc["name"]] = None
            # ⚡ Cache in session_state
            st.session_state["map_loc_results"] = loc_results
            st.session_state["map_region_key"]  = current_key
        else:
            loc_results = st.session_state["map_loc_results"]

        fetched = [v for v in loc_results.values() if v is not None]

        if fetched:
            import numpy as np
            avg_t  = round(np.mean([v["avg_temp"] for v in fetched]), 2)
            avg_s  = round(np.mean([v["avg_sal"]  for v in fetched]), 2)
            total  = sum(v["count"] for v in fetched)
            st.success(f"✅ Real ARGO data fetched for {len(fetched)}/{len(locations)} locations")

            c1, c2, c3, c4 = st.columns(4)
            for col, icon, label, val, delta in [
                (c1, "🌡️", "Avg Temperature",   f"{avg_t} °C",             f"{region}/{depth}"),
                (c2, "🧂", "Avg Salinity",       f"{avg_s} PSU",            f"{region}/{depth}"),
                (c3, "📡", "ARGO Measurements",  f"{total}",                "Real float records"),
                (c4, "🐠", "Biodiversity Score", f"{BIO_MAP[region]}/100",  "Health index"),
            ]:
                with col:
                    st.markdown(f"""
                    <div class="metric-card">
                        <div class="metric-icon">{icon}</div>
                        <div class="metric-label">{label}</div>
                        <div class="metric-value">{val}</div>
                        <div class="metric-delta">{delta}</div>
                    </div>""", unsafe_allow_html=True)

            st.markdown("<br>", unsafe_allow_html=True)
        else:
            st.warning("⚠️ No ARGO data found. Try a wider date range.")

        # Map
        st.markdown('<div class="section-title">🌐 Real ARGO Float Map</div>', unsafe_allow_html=True)
        region_centers = {"Atlantic": [20.0, -35.0], "Pacific": [10.0, 160.0], "Indian": [-5.0, 75.0]}
        m = folium.Map(location=region_centers[region], zoom_start=4, tiles="CartoDB dark_matter")

        for loc in locations:
            name = loc["name"]
            data = loc_results.get(name)
            if data:
                folium.CircleMarker(
                    location=[data["lat"], data["lon"]],
                    radius=12, color="#00ff9d", fill=True,
                    fill_color="#00ff9d", fill_opacity=0.6,
                    popup=folium.Popup(
                        f"""<div style='font-family:sans-serif;min-width:200px'>
                        <b style='color:#00aa66'>{name}</b><br>
                        🌡️ Avg Temp: <b>{data['avg_temp']}°C</b><br>
                        🧂 Avg Salinity: <b>{data['avg_sal']} PSU</b><br>
                        📡 Records: <b>{data['count']}</b><br>
                        📍 {data['lat']}°N, {data['lon']}°E
                        </div>""",
                        max_width=260,
                    ),
                    tooltip=f"📍 {name} — {data['avg_temp']}°C · {data['avg_sal']} PSU",
                ).add_to(m)
                folium.Marker(
                    location=[data["lat"], data["lon"]],
                    icon=folium.DivIcon(html=f"""
                        <div style="color:#00ff9d;font-size:10px;font-weight:bold;
                                    background:#0d1117dd;padding:3px 8px;border-radius:6px;
                                    border:1px solid #00ff9d55;white-space:nowrap;">
                            📍 {name}
                        </div>"""),
                ).add_to(m)
            else:
                folium.CircleMarker(
                    location=[loc["lat"], loc["lon"]],
                    radius=7, color="#555", fill=True,
                    fill_color="#333", fill_opacity=0.5,
                    tooltip=f"⚠️ {name} — No data",
                ).add_to(m)

        # Dim other regions
        from utils import OCEAN_LOCATIONS as ALL_LOCS
        for r, locs in ALL_LOCS.items():
            if r != region:
                for loc in locs:
                    folium.CircleMarker(
                        location=[loc["lat"], loc["lon"]],
                        radius=4, color="#30363d", fill=True,
                        fill_color="#30363d", fill_opacity=0.3,
                        tooltip=loc["name"],
                    ).add_to(m)

        st_folium(m, width="100%", height=540, key=f"region_{current_key}")

        # Table
        st.markdown("---")
        st.markdown(f'<div class="section-title">📋 {region} — Real ARGO Measurements</div>', unsafe_allow_html=True)
        rows = []
        for loc in locations:
            name = loc["name"]
            data = loc_results.get(name)
            rows.append({
                "Location":           name,
                "Real Lat (°N)":      data["lat"]      if data else "N/A",
                "Real Lon (°E)":      data["lon"]      if data else "N/A",
                "Avg Temp (°C)":      data["avg_temp"] if data else "No data",
                "Avg Salinity (PSU)": data["avg_sal"]  if data else "No data",
                "ARGO Records":       data["count"]    if data else 0,
                "Depth":              depth,
            })
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
    else:
        st.info("👆 Click **Load ARGO Data** to fetch real float measurements for the selected region.")

st.markdown("""
<div style="text-align:center;color:#30363d;font-size:0.75rem;padding:20px 0 10px 0;">
    🌊 Real ARGO Data · IFREMER ERDDAP · Global Search · AI-Powered Ocean Data System
</div>
""", unsafe_allow_html=True)
