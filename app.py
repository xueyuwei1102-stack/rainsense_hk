"""
app.py - RainSense HK Production Server
Uses real HKO nowcast rainfall grid + wind station IDW interpolation
Data is cached for 12 minutes (matching HKO nowcast update frequency)
"""
from flask import Flask, render_template, jsonify, request
from hko_data import get_rainfall, get_wind, get_wind_at_point
from wdr_model import calculate_wdr_alert
from dem_query import get_elevation
import requests
import time

app = Flask(__name__)

# ── Cache settings ───────────────────────────────────────
CACHE_TTL = 12 * 60  # 12 minutes in seconds

_cache = {
    "rainfall":   {"data": None, "timestamp": 0},
    "wind":       {"data": None, "timestamp": 0},
}

def get_cached_rainfall():
    """Return cached rainfall data, refresh if older than 12 minutes."""
    now = time.time()
    if _cache["rainfall"]["data"] is None or \
       now - _cache["rainfall"]["timestamp"] > CACHE_TTL:
        print("[CACHE] Refreshing rainfall data...")
        _cache["rainfall"]["data"]      = get_rainfall()
        _cache["rainfall"]["timestamp"] = now
    return _cache["rainfall"]["data"]

def get_cached_wind():
    """Return cached wind data, refresh if older than 12 minutes."""
    now = time.time()
    if _cache["wind"]["data"] is None or \
       now - _cache["wind"]["timestamp"] > CACHE_TTL:
        print("[CACHE] Refreshing wind data...")
        _cache["wind"]["data"]      = get_wind()
        _cache["wind"]["timestamp"] = now
    return _cache["wind"]["data"]

# ── Geocoding ────────────────────────────────────────────
def geocode(address):
    """Convert address string to lat/lng using OpenStreetMap Nominatim."""
    url     = "https://nominatim.openstreetmap.org/search"
    params  = {"q": address + " Hong Kong", "format": "json", "limit": 1}
    headers = {"User-Agent": "RainSenseHK/1.0"}
    try:
        r = requests.get(url, params=params, headers=headers, timeout=10)
        results = r.json()
        if results:
            return float(results[0]["lat"]), float(results[0]["lon"]), \
                   results[0]["display_name"]
        return None
    except:
        return None

# ── Find nearest grid point rainfall ────────────────────
def nearest_rain(lat, lng, points):
    """Return rainfall value at the closest grid point to given lat/lng."""
    best, best_dist = None, 9999
    for p in points:
        d = ((p["lat"] - lat)**2 + (p["lng"] - lng)**2) ** 0.5
        if d < best_dist:
            best_dist = d
            best = p
    return best["rainfall"] if best else 0.0

# ── Routes ───────────────────────────────────────────────
@app.route("/")
def index():
    return render_template("index.html")

@app.route("/api/wind")
def api_wind():
    """Return all wind station observations."""
    return jsonify(get_cached_wind())

@app.route("/api/rainfall_grid")
def api_rainfall_grid():
    """Return nowcast rainfall grid for all 4 time steps."""
    result = get_cached_rainfall()
    if not result["times"]:
        return jsonify({
            "times": [], "current": [], "t30": [], "t60": [], "t90": []
        })
    times = result["times"]
    data  = result["data"]
    return jsonify({
        "times":   times,
        "current": data.get(times[0], []) if len(times) > 0 else [],
        "t30":     data.get(times[1], []) if len(times) > 1 else [],
        "t60":     data.get(times[2], []) if len(times) > 2 else [],
        "t90":     data.get(times[3], []) if len(times) > 3 else [],
    })

@app.route("/api/geocode")
def api_geocode():
    """Geocode an address string to lat/lng coordinates."""
    address = request.args.get("q", "")
    result  = geocode(address)
    if result:
        lat, lng, name = result
        return jsonify({
            "lat":       lat,
            "lng":       lng,
            "name":      name,
            "elevation": get_elevation(lat, lng)
        })
    return jsonify({"error": "Address not found"}), 404

@app.route("/api/alert", methods=["POST"])
def api_alert():
    """
    Calculate WDR risk for a given location and building.
    mode = "now"      -> use current nowcast rainfall
    mode = "forecast" -> find first future time step with rain
    """
    data          = request.json
    lat           = float(data.get("lat",           22.283))
    lng           = float(data.get("lng",           114.158))
    floor         = int(data.get("floor",           1))
    window_facing = float(data.get("window_facing", 0))
    mode          = data.get("mode",                "now")

    # Get IDW interpolated wind at user location
    wind_stations = get_cached_wind()
    wind          = get_wind_at_point(lat, lng, wind_stations)

    # Get nowcast rainfall
    rain_result = get_cached_rainfall()
    times       = rain_result["times"]
    rain_data   = rain_result["data"]

    if mode == "now":
        pts           = rain_data.get(times[0], []) if times else []
        rainfall      = nearest_rain(lat, lng, pts)
        arrival_mins  = None
        forecast_time = "Now / 現在"

    else:
        # Find first future time step with meaningful rain
        rainfall      = 0
        arrival_mins  = None
        forecast_time = "No rain forecast / 未來無降雨"
        for i, t in enumerate(times[1:], 1):
            pts = rain_data.get(t, [])
            rf  = nearest_rain(lat, lng, pts)
            if rf > 0.5:
                rainfall      = rf
                arrival_mins  = i * 30
                forecast_time = f"In {arrival_mins} min / {arrival_mins}分鐘後"
                break

    building_elev = get_elevation(lat, lng)

    result = calculate_wdr_alert(
        wind_dir_deg      = wind["direction_deg"],
        wind_speed_ms     = wind["speed_ms"],
        window_facing_deg = window_facing,
        rainfall_mmh      = rainfall,
        station_elev_m    = 66,
        building_elev_m   = building_elev,
        floor             = floor
    )

    result["wind_direction"] = wind["direction"]
    result["wind_speed_kmh"] = wind["speed_kmh"]
    result["rainfall_mmh"]   = round(rainfall, 2)
    result["building_elev"]  = building_elev
    result["floor"]          = floor
    result["arrival_mins"]   = arrival_mins
    result["forecast_time"]  = forecast_time

    return jsonify(result)

@app.route("/api/cache_status")
def cache_status():
    """Show current cache age for debugging."""
    now = time.time()
    return jsonify({
        "rainfall_age_sec": round(now - _cache["rainfall"]["timestamp"]),
        "wind_age_sec":     round(now - _cache["wind"]["timestamp"]),
        "cache_ttl_sec":    CACHE_TTL,
    })

if __name__ == "__main__":
    app.run(debug=True)
