"""
simulate_rain.py - Run this to simulate rainy day scenario
"""
from flask import Flask, render_template, jsonify, request
from hko_data import get_wind, get_wind_at_point
from wdr_model import calculate_wdr_alert
from dem_query import get_elevation
import requests, csv

app = Flask(__name__)

# ── Load simulated rainfall from CSV ────────────────────
def load_simulated_rainfall(amplify=50):
    time_data = {}
    with open("Gridded_rainfall_nowcast (3).csv", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            t   = row["Ending Date and Time (in Hong Kong Time)"]
            lat = float(row["Latitude (degree)"])
            lng = float(row["Longitude (degree)"])
            rf  = float(row["Half-hourly Nowcast Accumulated Rainfall (mm)"])
            if 22.1 <= lat <= 22.6 and 113.8 <= lng <= 114.5:
                if t not in time_data:
                    time_data[t] = []
                time_data[t].append({
                    "lat": lat,
                    "lng": lng,
                    "rainfall": round(rf * amplify, 2)
                })
    return time_data

SIMULATED = load_simulated_rainfall(amplify=50)
TIMES     = sorted(SIMULATED.keys())
print(f"Loaded {len(TIMES)} time steps: {TIMES}")

def geocode(address):
    url = "https://nominatim.openstreetmap.org/search"
    params = {"q": address + " Hong Kong", "format": "json", "limit": 1}
    headers = {"User-Agent": "RainSenseHK/1.0"}
    try:
        r = requests.get(url, params=params, headers=headers, timeout=10)
        results = r.json()
        if results:
            return float(results[0]["lat"]), float(results[0]["lon"]), results[0]["display_name"]
        return None
    except:
        return None

def nearest_rain(lat, lng, points):
    best, best_dist = None, 9999
    for p in points:
        d = ((p["lat"]-lat)**2 + (p["lng"]-lng)**2)**0.5
        if d < best_dist:
            best_dist = d
            best = p
    return best["rainfall"] if best else 0.0

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/api/wind")
def api_wind():
    return jsonify(get_wind())

@app.route("/api/rainfall_grid")
def api_rainfall_grid():
    # Always return current time step for map display
    return jsonify({
        "times":   TIMES,
        "current": SIMULATED.get(TIMES[0], []) if len(TIMES) > 0 else [],
        "t30":     SIMULATED.get(TIMES[1], []) if len(TIMES) > 1 else [],
        "t60":     SIMULATED.get(TIMES[2], []) if len(TIMES) > 2 else [],
        "t90":     SIMULATED.get(TIMES[3], []) if len(TIMES) > 3 else [],
    })

@app.route("/api/geocode")
def api_geocode():
    address = request.args.get("q", "")
    result = geocode(address)
    if result:
        lat, lng, name = result
        return jsonify({"lat": lat, "lng": lng, "name": name,
                        "elevation": get_elevation(lat, lng)})
    return jsonify({"error": "Not found"}), 404

@app.route("/api/alert", methods=["POST"])
def api_alert():
    data          = request.json
    lat           = float(data.get("lat", 22.283))
    lng           = float(data.get("lng", 114.158))
    floor         = int(data.get("floor", 1))
    window_facing = float(data.get("window_facing", 0))
    mode          = data.get("mode", "now")  # "now" or "forecast"

    wind = get_wind_at_point(lat, lng)

    if mode == "now":
        # Use current time step
        pts           = SIMULATED.get(TIMES[0], [])
        rainfall      = nearest_rain(lat, lng, pts)
        arrival_mins  = None
        forecast_time = "Now / 現在"
    else:
        # Find first future time step with rain > 0.5mm
        rainfall      = 0
        arrival_mins  = None
        forecast_time = "No rain forecast / 未來無降雨"
        for i, t in enumerate(TIMES[1:], 1):
            pts = SIMULATED.get(t, [])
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

if __name__ == "__main__":
    app.run(debug=True)