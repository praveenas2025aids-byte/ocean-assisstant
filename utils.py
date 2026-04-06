"""
Shared utilities — 100% real ARGO data via IFREMER ERDDAP
No synthetic or fallback data.
"""

import streamlit as st

import requests
import numpy as np
import pandas as pd
from io import StringIO
from datetime import datetime, timedelta
from pymongo import MongoClient
from pymongo.errors import ConnectionFailure

ERDDAP_BASE = "https://www.ifremer.fr/erddap/tabledap/ArgoFloats.csv"
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
NOMINATIM_HEADERS = {"User-Agent": "ocean-argo-dashboard"}

# ── Correct bounding boxes per region/location ────────────────────────────────
REGION_BOUNDS = {
    "Atlantic": {
        "lat_min": -60, "lat_max": 60,
        "lon_min": -70, "lon_max": 20,
    },
    "Pacific": {
        "lat_min": -60, "lat_max": 60,
        "lon_min": 120, "lon_max": 180,
    },
    "Indian": {
        "lat_min": -40, "lat_max": 25,
        "lon_min":  20, "lon_max": 120,
    },
}

# Each named location has its own tight bounding box
LOCATION_BOUNDS = {
    "North Atlantic Gyre": {"lat_min": 20,  "lat_max": 40,  "lon_min": -60, "lon_max": -20},
    "Gulf Stream":         {"lat_min": 30,  "lat_max": 45,  "lon_min": -80, "lon_max": -50},
    "South Atlantic":      {"lat_min": -35, "lat_max": -5,  "lon_min": -40, "lon_max": -10},
    "North Pacific Gyre":  {"lat_min": 20,  "lat_max": 45,  "lon_min": 140, "lon_max": 180},
    "El Nino Region":      {"lat_min": -10, "lat_max": 10,  "lon_min": 140, "lon_max": 180},
    "South Pacific":       {"lat_min": -45, "lat_max": -15, "lon_min": 150, "lon_max": 180},
    "Arabian Sea":         {"lat_min":  5,  "lat_max": 25,  "lon_min":  50, "lon_max":  75},
    "Bay of Bengal":       {"lat_min":  5,  "lat_max": 22,  "lon_min":  80, "lon_max": 100},
    "Southern Indian Ocean":{"lat_min":-50, "lat_max":-25,  "lon_min":  40, "lon_max":  90},
}

DEPTH_LEVELS = {
    "Surface": (0,   10),
    "100m":    (90,  110),
    "500m":    (490, 510),
}

OCEAN_LOCATIONS = {
    "Atlantic": [
        {"name": "North Atlantic Gyre", "lat": 30.0,  "lon": -40.0},
        {"name": "Gulf Stream",         "lat": 38.0,  "lon": -65.0},
        {"name": "South Atlantic",      "lat": -20.0, "lon": -25.0},
    ],
    "Pacific": [
        {"name": "North Pacific Gyre",  "lat": 32.0,  "lon": 160.0},
        {"name": "El Nino Region",      "lat":  0.0,  "lon": 160.0},
        {"name": "South Pacific",       "lat": -30.0, "lon": 165.0},
    ],
    "Indian": [
        {"name": "Arabian Sea",          "lat": 15.0, "lon":  62.0},
        {"name": "Bay of Bengal",        "lat": 13.0, "lon":  90.0},
        {"name": "Southern Indian Ocean","lat":-37.0, "lon":  65.0},
    ],
}

TRAFFIC_MAP = {"Atlantic": 72.4, "Pacific": 58.1, "Indian": 64.7}
BIO_MAP     = {"Atlantic": 76.2, "Pacific": 81.5, "Indian": 69.3}

# ── MongoDB ───────────────────────────────────────────────────────────────────
def get_db():
    try:
        client = MongoClient("mongodb://localhost:27017/", serverSelectionTimeoutMS=3000)
        client.admin.command("ping")
        return client["argo_ocean_db"]["queries"]
    except ConnectionFailure:
        return None

def save_query(query: str, filters: dict):
    col = get_db()
    if col is None:
        return False
    col.insert_one({"query": query, "filters": filters, "timestamp": datetime.utcnow()})
    return True

def get_recent_queries(n: int = 5):
    col = get_db()
    if col is None:
        return []
    return list(col.find({}, {"_id": 0}).sort("timestamp", -1).limit(n))

# ── Core ERDDAP fetch ─────────────────────────────────────────────────────────
def _erddap_fetch(
    lat_min, lat_max, lon_min, lon_max,
    date_from: datetime, date_to: datetime,
    depth_min: float, depth_max: float,
    max_rows: int = 300,  # ⚡ reduced default for speed
) -> pd.DataFrame:
    """
    Fetch real ARGO data from IFREMER ERDDAP with retries.
    """
    url = (
        f"{ERDDAP_BASE}"
        f"?latitude,longitude,time,temp,psal"
        f"&latitude>={lat_min}&latitude<={lat_max}"
        f"&longitude>={lon_min}&longitude<={lon_max}"
        f"&time>={date_from.strftime('%Y-%m-%d')}"
        f"&time<={date_to.strftime('%Y-%m-%d')}"
        f"&pres>={depth_min}&pres<={depth_max}"
        f"&temp!=NaN&psal!=NaN"
        f'&orderBy("time")'
        f"&distinct()"
    )

    last_error = None
    for attempt in range(3):  # retry up to 3 times
        try:
            resp = requests.get(url, timeout=60)
            if resp.status_code != 200:
                raise RuntimeError(f"ERDDAP error {resp.status_code}: {resp.text[:200]}")

            lines = resp.text.strip().split("\n")
            if len(lines) < 3:
                raise RuntimeError("No ARGO data found for the selected filters.")

            csv_text = "\n".join([lines[0]] + lines[2:])
            df = pd.read_csv(StringIO(csv_text))
            df.columns = [c.strip() for c in df.columns]

            df["time"] = pd.to_datetime(df["time"], utc=True, errors="coerce")
            df["temp"] = pd.to_numeric(df["temp"], errors="coerce")
            df["psal"] = pd.to_numeric(df["psal"], errors="coerce")
            df = df.dropna(subset=["temp", "psal", "time"])

            if df.empty:
                raise RuntimeError("No valid ARGO measurements found.")

            if len(df) > max_rows:
                # ⚡ downsample evenly instead of random sample for reproducibility
                step = max(1, len(df) // max_rows)
                df = df.iloc[::step].head(max_rows)

            print(f"[ARGO] fetched {len(df)} rows ({lat_min},{lat_max},{lon_min},{lon_max}) depth={depth_min}-{depth_max}")
            return df.reset_index(drop=True)

        except RuntimeError:
            raise
        except Exception as e:
            last_error = e
            continue  # retry

    raise RuntimeError(f"Failed after 3 attempts: {last_error}")


# ── Public API ────────────────────────────────────────────────────────────────
@st.cache_data(ttl=600, show_spinner=False)
def fetch_argo_data(
    region: str,
    depth: str,
    dataset: str,
    date_from: datetime = None,
    date_to: datetime = None,
) -> pd.DataFrame:
    """
    Fetch real ARGO time-series for a region/depth/dataset.
    Returns DataFrame: date, value  (daily mean)
    Raises RuntimeError if no data.
    ⚡ Cached for 10 min — re-fetches only when inputs change.
    """
    if date_from is None:
        date_from = datetime.today() - timedelta(days=14)  # ⚡ 14 days default (was 30)
    if date_to is None:
        date_to = datetime.today()

    b = REGION_BOUNDS[region]
    d_min, d_max = DEPTH_LEVELS[depth]
    col = "temp" if dataset == "Temperature" else "psal"

    # ⚡ Use a tighter lat/lon slice (±20° around region center) to reduce data
    lat_center = (b["lat_min"] + b["lat_max"]) / 2
    lon_center = (b["lon_min"] + b["lon_max"]) / 2
    lat_min = max(b["lat_min"], lat_center - 20)
    lat_max = min(b["lat_max"], lat_center + 20)
    lon_min = max(b["lon_min"], lon_center - 20)
    lon_max = min(b["lon_max"], lon_center + 20)

    raw = _erddap_fetch(
        lat_min, lat_max, lon_min, lon_max,
        date_from, date_to,
        d_min, d_max,
        max_rows=300,  # ⚡ capped at 300 rows
    )

    raw["date"] = raw["time"].dt.normalize()
    df = raw.groupby("date")[col].mean().reset_index()
    df = df.rename(columns={col: "value"})
    return df.sort_values("date").reset_index(drop=True)


@st.cache_data(ttl=600, show_spinner=False)
def fetch_location_data(
    location_name: str,
    depth: str,
    date_from: datetime,
    date_to: datetime,
) -> dict:
    """
    Fetch real ARGO data for a specific named location.
    Returns dict with avg_temp, avg_sal, lat, lon, count.
    Raises RuntimeError if no data.
    ⚡ Cached for 10 min.
    """
    b = LOCATION_BOUNDS[location_name]
    d_min, d_max = DEPTH_LEVELS[depth]

    raw = _erddap_fetch(
        b["lat_min"], b["lat_max"],
        b["lon_min"], b["lon_max"],
        date_from, date_to,
        d_min, d_max,
        max_rows=150,  # ⚡ reduced from 200
    )

    return {
        "avg_temp": round(raw["temp"].mean(), 2),
        "avg_sal":  round(raw["psal"].mean(), 2),
        "lat":      round(raw["latitude"].mean(), 3),
        "lon":      round(raw["longitude"].mean(), 3),
        "count":    len(raw),
    }


@st.cache_data(ttl=600, show_spinner=False)
def fetch_depth_profile(
    region: str,
    dataset: str,
    date_from: datetime,
    date_to: datetime,
) -> pd.DataFrame:
    """
    Fetch real ARGO depth profile (0–500m). ⚡ Reduced from 2000m for speed.
    Returns DataFrame: depth, value
    ⚡ Cached for 10 min.
    """
    b   = REGION_BOUNDS[region]
    col = "temp" if dataset == "Temperature" else "psal"

    # ⚡ Tight lat/lon slice + depth capped at 500m (was 2000m)
    lat_center = (b["lat_min"] + b["lat_max"]) / 2
    lon_center = (b["lon_min"] + b["lon_max"]) / 2

    url = (
        f"{ERDDAP_BASE}"
        f"?pres,{col}"
        f"&latitude>={lat_center - 15}&latitude<={lat_center + 15}"
        f"&longitude>={lon_center - 15}&longitude<={lon_center + 15}"
        f"&time>={date_from.strftime('%Y-%m-%d')}"
        f"&time<={date_to.strftime('%Y-%m-%d')}"
        f"&pres>=0&pres<=500"
        f"&{col}!=NaN"
        f'&orderBy("pres")'
    )

    last_error = None
    for attempt in range(3):
        try:
            resp = requests.get(url, timeout=60)
            if resp.status_code != 200:
                raise RuntimeError(f"ERDDAP error {resp.status_code}")

            lines = resp.text.strip().split("\n")
            if len(lines) < 3:
                raise RuntimeError("No depth profile data found.")

            csv_text = "\n".join([lines[0]] + lines[2:])
            df = pd.read_csv(StringIO(csv_text))
            df.columns = [c.strip() for c in df.columns]
            df["pres"] = pd.to_numeric(df["pres"], errors="coerce")
            df[col]    = pd.to_numeric(df[col],    errors="coerce")
            df = df.dropna()

            if df.empty:
                raise RuntimeError("No depth profile data found.")

            df["depth_bin"] = (df["pres"] // 50) * 50
            df = df.groupby("depth_bin")[col].mean().reset_index()
            df = df.rename(columns={"depth_bin": "depth", col: "value"})
            return df.sort_values("depth").reset_index(drop=True)

        except RuntimeError:
            raise
        except Exception as e:
            last_error = e
            continue

    raise RuntimeError(f"Depth profile fetch failed after 3 attempts: {last_error}")


# ── Known location keyword map ───────────────────────────────────────────────
KNOWN_LOCATIONS = {
    # Atlantic
    "north atlantic":      {"lat": 40.0,  "lon": -40.0, "lat_min": 20,  "lat_max": 60,  "lon_min": -70, "lon_max": -10},
    "south atlantic":      {"lat": -20.0, "lon": -20.0, "lat_min": -50, "lat_max": 0,   "lon_min": -50, "lon_max": 20},
    "atlantic":            {"lat": 20.0,  "lon": -35.0, "lat_min": -60, "lat_max": 60,  "lon_min": -70, "lon_max": 20},
    "gulf of mexico":      {"lat": 25.0,  "lon": -90.0, "lat_min": 18,  "lat_max": 31,  "lon_min": -98, "lon_max": -80},
    "caribbean":           {"lat": 15.0,  "lon": -75.0, "lat_min": 10,  "lat_max": 25,  "lon_min": -88, "lon_max": -60},
    "mediterranean":       {"lat": 35.0,  "lon": 18.0,  "lat_min": 30,  "lat_max": 46,  "lon_min": -6,  "lon_max": 42},
    # Pacific
    "north pacific":       {"lat": 40.0,  "lon": 160.0, "lat_min": 20,  "lat_max": 60,  "lon_min": 120, "lon_max": 180},
    "south pacific":       {"lat": -30.0, "lon": 170.0, "lat_min": -60, "lat_max": 0,   "lon_min": 140, "lon_max": 180},
    "pacific":             {"lat": 10.0,  "lon": 160.0, "lat_min": -60, "lat_max": 60,  "lon_min": 120, "lon_max": 180},
    "south china sea":     {"lat": 12.0,  "lon": 114.0, "lat_min": 0,   "lat_max": 25,  "lon_min": 100, "lon_max": 125},
    "coral sea":           {"lat": -18.0, "lon": 155.0, "lat_min": -30, "lat_max": -10, "lon_min": 142, "lon_max": 170},
    "tasman sea":          {"lat": -40.0, "lon": 158.0, "lat_min": -50, "lat_max": -30, "lon_min": 148, "lon_max": 175},
    "bering sea":          {"lat": 58.0,  "lon": -175.0,"lat_min": 50,  "lat_max": 66,  "lon_min": 160, "lon_max": 180},
    "el nino":             {"lat": 0.0,   "lon": 160.0, "lat_min": -10, "lat_max": 10,  "lon_min": 140, "lon_max": 180},
    # Indian
    "indian":              {"lat": -5.0,  "lon": 75.0,  "lat_min": -40, "lat_max": 25,  "lon_min": 20,  "lon_max": 120},
    "bay of bengal":       {"lat": 13.0,  "lon": 88.0,  "lat_min": 5,   "lat_max": 22,  "lon_min": 80,  "lon_max": 100},
    "arabian sea":         {"lat": 15.0,  "lon": 62.0,  "lat_min": 5,   "lat_max": 25,  "lon_min": 50,  "lon_max": 75},
    "red sea":             {"lat": 20.0,  "lon": 38.0,  "lat_min": 12,  "lat_max": 30,  "lon_min": 32,  "lon_max": 44},
    "persian gulf":        {"lat": 26.0,  "lon": 52.0,  "lat_min": 22,  "lat_max": 30,  "lon_min": 48,  "lon_max": 57},
    "andaman sea":         {"lat": 11.0,  "lon": 96.0,  "lat_min": 5,   "lat_max": 18,  "lon_min": 92,  "lon_max": 100},
    # Southern
    "southern ocean":      {"lat": -55.0, "lon": 0.0,   "lat_min": -70, "lat_max": -40, "lon_min": -180,"lon_max": 180},
    "antarctic":           {"lat": -65.0, "lon": 0.0,   "lat_min": -75, "lat_max": -55, "lon_min": -180,"lon_max": 180},
    # Arctic
    "arctic":              {"lat": 80.0,  "lon": 0.0,   "lat_min": 65,  "lat_max": 90,  "lon_min": -180,"lon_max": 180},
    "north sea":           {"lat": 56.0,  "lon": 3.0,   "lat_min": 50,  "lat_max": 62,  "lon_min": -5,  "lon_max": 12},
    "norwegian sea":       {"lat": 68.0,  "lon": 2.0,   "lat_min": 60,  "lat_max": 75,  "lon_min": -10, "lon_max": 20},
}


def search_location_to_coordinates(location_name: str) -> dict:
    """
    Convert any ocean/sea/location name to lat/lon bounding box.
    1. Checks known locations dictionary first (instant, no API)
    2. Falls back to Nominatim geocoding API
    """
    import re

    # Clean natural language input
    clean = location_name.strip().lower()
    patterns = [
        r"(?:show|display|get|fetch|find|search|give|tell)\s+(?:me\s+)?(?:temperature|salinity|data|info|information|map|floats?)?\s*(?:in|for|near|at|of|around)?\s*",
        r"^(?:in|for|near|at|of|around)\s+(?:the\s+)?",
        r"\s+(?:data|temperature|salinity|map|info|ocean|sea)$",
    ]
    for p in patterns:
        clean = re.sub(p, "", clean, flags=re.IGNORECASE).strip()

    if not clean:
        clean = location_name.strip().lower()

    # Step 1 — check known locations (handles partial matches too)
    for key, bounds in KNOWN_LOCATIONS.items():
        if key in clean or clean in key:
            return {
                "name":    key.title(),
                "lat":     bounds["lat"],
                "lon":     bounds["lon"],
                "lat_min": bounds["lat_min"],
                "lat_max": bounds["lat_max"],
                "lon_min": bounds["lon_min"],
                "lon_max": bounds["lon_max"],
            }

    # Step 2 — Nominatim geocoding for unknown locations
    try:
        resp = requests.get(
            NOMINATIM_URL,
            params={"q": clean, "format": "json", "limit": 1},
            headers=NOMINATIM_HEADERS,
            timeout=10,
        )
        if resp.status_code == 200 and resp.json():
            result = resp.json()[0]
            bbox   = result.get("boundingbox", [])
            lat    = float(result["lat"])
            lon    = float(result["lon"])

            if len(bbox) == 4:
                lat_min, lat_max = float(bbox[0]), float(bbox[1])
                lon_min, lon_max = float(bbox[2]), float(bbox[3])
            else:
                lat_min, lat_max = lat - 5, lat + 5
                lon_min, lon_max = lon - 5, lon + 5

            if (lat_max - lat_min) < 5:
                lat_min -= 2.5; lat_max += 2.5
            if (lon_max - lon_min) < 5:
                lon_min -= 2.5; lon_max += 2.5

            return {
                "name":    result.get("display_name", clean).split(",")[0],
                "lat":     lat,  "lon":     lon,
                "lat_min": round(lat_min, 4), "lat_max": round(lat_max, 4),
                "lon_min": round(lon_min, 4), "lon_max": round(lon_max, 4),
            }
    except Exception:
        pass

    raise RuntimeError(
        f"Location '{clean}' not found. "
        f"Try: Bay of Bengal, Arabian Sea, North Pacific, Gulf of Mexico, Southern Ocean, etc."
    )


@st.cache_data(ttl=600, show_spinner=False)
def fetch_argo_by_coordinates(
    lat_min: float, lat_max: float,
    lon_min: float, lon_max: float,
    date_from: datetime, date_to: datetime,
    depth_min: float = 0, depth_max: float = 10,
    max_rows: int = 200,  # ⚡ reduced from 300
) -> pd.DataFrame:
    """
    Fetch real ARGO float data for any bounding box worldwide.
    Returns DataFrame: latitude, longitude, time, temp, psal
    Raises RuntimeError if no data found.
    ⚡ Cached for 10 min.
    """
    raw = _erddap_fetch(
        lat_min, lat_max, lon_min, lon_max,
        date_from, date_to,
        depth_min, depth_max,
        max_rows=max_rows,
    )
    return raw



    return {"Temperature": "°C", "Salinity": "PSU"}.get(dataset, "")


def get_unit(dataset: str) -> str:
    return {"Temperature": "°C", "Salinity": "PSU"}.get(dataset, "")


def detect_ocean(query: str):
    q = query.lower()
    if "indian"   in q: return "Indian"
    if "pacific"  in q: return "Pacific"
    if "atlantic" in q: return "Atlantic"
    return None


# ── Shared CSS ────────────────────────────────────────────────────────────────
DARK_CSS = """
<style>
html, body, [data-testid="stAppViewContainer"] {
    background-color:#0a0e1a; color:#e0e0e0;
    font-family:'Segoe UI',sans-serif;
}
[data-testid="stSidebar"] {
    background-color:#0d1117;
    border-right:1px solid #1e2a3a;
}
[data-testid="stSidebar"] * { color:#c9d1d9 !important; }
.section-title {
    font-size:1rem; font-weight:600; color:#00ff9d;
    border-left:3px solid #00ff9d; padding-left:10px;
    margin:18px 0 10px 0; text-transform:uppercase; letter-spacing:1px;
}
.metric-card {
    background:linear-gradient(135deg,#0d1117 60%,#0a1628);
    border:1px solid #1e2a3a; border-radius:14px;
    padding:20px 22px; box-shadow:0 4px 24px #00ff9d18;
    transition:transform .2s,box-shadow .2s; min-height:130px;
}
.metric-card:hover { transform:translateY(-3px); box-shadow:0 8px 32px #00ff9d30; }
.metric-icon  { font-size:1.8rem; margin-bottom:6px; }
.metric-label { font-size:0.78rem; color:#8b949e; text-transform:uppercase; letter-spacing:1px; }
.metric-value { font-size:1.8rem; font-weight:700; color:#00ff9d; margin:4px 0; }
.metric-delta { font-size:0.78rem; color:#58a6ff; }
.insight-card {
    background:linear-gradient(135deg,#0d1117,#0a1628);
    border:1px solid #1e2a3a; border-radius:12px;
    padding:16px; margin-bottom:12px;
}
.insight-card h4 { color:#00ff9d; margin:0 0 6px 0; font-size:0.9rem; }
.insight-card p  { color:#8b949e; font-size:0.82rem; margin:0; line-height:1.5; }
[data-testid="stTextInput"] input {
    background-color:#161b22 !important; color:#e0e0e0 !important;
    border:1px solid #30363d !important; border-radius:8px !important;
}
hr { border-color:#1e2a3a; }
::-webkit-scrollbar { width:6px; }
::-webkit-scrollbar-track { background:#0d1117; }
::-webkit-scrollbar-thumb { background:#00ff9d55; border-radius:4px; }
</style>
"""

PLOT_LAYOUT = dict(
    paper_bgcolor="#0d1117", plot_bgcolor="#0d1117",
    font=dict(color="#c9d1d9", size=11),
    margin=dict(l=40, r=20, t=40, b=40),
    xaxis=dict(gridcolor="#1e2a3a", showgrid=True, zeroline=False),
    yaxis=dict(gridcolor="#1e2a3a", showgrid=True, zeroline=False),
)
