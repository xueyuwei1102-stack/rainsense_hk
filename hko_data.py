"""
hko_data.py
-----------
Fetch real-time meteorological data from Hong Kong Observatory (HKO).

Data sources:
  - Gridded rainfall nowcast: ZIP file from HKO CSDI dataset
  - Wind speed/direction: CSV file from HKO regional weather service
"""
import requests
import csv
import io
import zipfile
import numpy as np

RAIN_ZIP_URL = "https://data.weather.gov.hk/weatherAPI/hko_data/csdi/dataset/gridded_rainfall_nowcast.zip"
WIND_CSV_URL = "https://data.weather.gov.hk/weatherAPI/hko_data/regional-weather/latest_10min_wind.csv"

# Wind station coordinates lookup table
STATION_COORDS = {
    "Central Pier":          (22.287, 114.160),
    "Chek Lap Kok":          (22.308, 113.915),
    "Cheung Chau":           (22.207, 114.028),
    "Cheung Chau Beach":     (22.208, 114.030),
    "Green Island":          (22.285, 114.065),
    "Hong Kong Sea School":  (22.265, 114.208),
    "Kai Tak":               (22.330, 114.215),
    "King's Park":           (22.312, 114.172),
    "Lamma Island":          (22.210, 114.123),
    "Peng Chau":             (22.285, 114.038),
    "Sai Wan Ho":            (22.283, 114.225),
    "Sha Lo Wan":            (22.315, 113.862),
    "Tap Mun":               (22.471, 114.361),
    "Tsim Bei Tsui":         (22.472, 113.998),
    "Hong Kong Observatory": (22.302, 114.174),
    "Waglan Island":         (22.183, 114.303),
    "Tate's Cairn":          (22.352, 114.215),
    "Stanley":               (22.218, 114.219),
    "Wetland Park":          (22.467, 114.004),
    "Shui Pin Wai":          (22.458, 114.017),
    "Ta Kwu Ling":           (22.527, 114.156),
    "Sai Kung":              (22.381, 114.271),
    "Tseung Kwan O":         (22.316, 114.257),
    "Sha Tin":               (22.379, 114.187),
    "Tuen Mun":              (22.391, 113.977),
    "Tsing Yi":              (22.339, 114.106),
    "Shek Kong":             (22.437, 114.084),
    "Tai Po":                (22.451, 114.164),
}

# Wind direction compass text to degrees
WIND_DIR_DEG = {
    "North": 0,    "NNE": 22.5,  "Northeast": 45,  "ENE": 67.5,
    "East":  90,   "ESE": 112.5, "Southeast": 135, "SSE": 157.5,
    "South": 180,  "SSW": 202.5, "Southwest": 225, "WSW": 247.5,
    "West":  270,  "WNW": 292.5, "Northwest": 315, "NNW": 337.5,
    "Calm": 0, "Variable": 0,
}

def deg_to_direction(deg):
    """Convert wind direction in degrees to 16-point compass text."""
    directions = [
        "North", "NNE", "Northeast", "ENE",
        "East",  "ESE", "Southeast", "SSE",
        "South", "SSW", "Southwest", "WSW",
        "West",  "WNW", "Northwest", "NNW"
    ]
    idx = round(deg / 22.5) % 16
    return directions[idx]


# ── 1. Gridded nowcast rainfall ──────────────────────────
def get_rainfall():
    """
    Fetch gridded rainfall nowcast data from HKO ZIP file.

    Returns:
        dict: {
            "times": ["HH:MM", ...],   # sorted time steps
            "data":  {
                "HH:MM": [{"lat": float, "lng": float, "rainfall": float}, ...]
            }
        }
    """
    headers = {"User-Agent": "RainSenseHK/1.0"}
    try:
        resp = requests.get(RAIN_ZIP_URL, headers=headers, timeout=60)
        resp.raise_for_status()
        z = zipfile.ZipFile(io.BytesIO(resp.content))

        with z.open("gridded_rainfall_nowcast.csv") as f:
            text_file = io.TextIOWrapper(f, encoding="utf-8-sig")
            reader    = csv.DictReader(text_file)
            fields    = reader.fieldnames

            # Detect multilingual field names dynamically
            rain_field = [x for x in fields if "Half-hourly"          in x][0]
            lat_field  = [x for x in fields if "Latitude"             in x][0]
            lng_field  = [x for x in fields if "Longitude"            in x][0]
            hr_field   = [x for x in fields if "Ending Time (Hour)"   in x][0]
            min_field  = [x for x in fields if "Ending Time (Minute)" in x][0]

            time_groups = {}
            for row in reader:
                try:
                    lat      = float(row[lat_field])
                    lng      = float(row[lng_field])
                    rainfall = float(row[rain_field])
                    hour     = row[hr_field].strip().zfill(2)
                    minute   = row[min_field].strip().zfill(2)
                    key      = f"{hour}:{minute}"
                    if key not in time_groups:
                        time_groups[key] = []
                    time_groups[key].append({
                        "lat":      lat,
                        "lng":      lng,
                        "rainfall": rainfall
                    })
                except:
                    continue

        sorted_times = sorted(time_groups.keys())
        return {"times": sorted_times, "data": time_groups}

    except Exception as e:
        print(f"[HKO] Rainfall fetch error: {e}")
        return {"times": [], "data": {}}


# ── 2. Wind speed and direction from CSV ─────────────────
def get_wind():
    """
    Fetch latest 10-minute wind data from HKO CSV.

    Returns:
        list of dict: [{
            "station": str,
            "direction": str,
            "direction_deg": float,
            "speed_kmh": float,
            "speed_ms": float,
            "lat": float,
            "lng": float
        }, ...]
    """
    try:
        r = requests.get(WIND_CSV_URL, timeout=10)
        r.encoding = "utf-8"
        reader = csv.DictReader(io.StringIO(r.text))
        winds  = []
        for row in reader:
            try:
                name      = row["Automatic Weather Station"].strip()
                direction = row["10-Minute Mean Wind Direction(Compass points)"].strip()
                speed_str = row["10-Minute Mean Speed(km/hour)"].strip()
                speed     = 0.0 if speed_str in ("", "Calm", "N/A") \
                            else float(speed_str)
                coords = STATION_COORDS.get(name)
                if not coords:
                    continue
                winds.append({
                    "station":       name,
                    "direction":     direction,
                    "direction_deg": WIND_DIR_DEG.get(direction, 0),
                    "speed_kmh":     speed,
                    "speed_ms":      round(speed / 3.6, 2),
                    "lat":           coords[0],
                    "lng":           coords[1]
                })
            except:
                continue
        return winds

    except Exception as e:
        print(f"[HKO] Wind fetch error: {e}")
        return []


# ── 3. IDW interpolated wind at any point ────────────────
def get_wind_at_point(target_lat, target_lng, wind_stations=None):
    """
    Compute IDW (p=2) interpolated wind at a target location.

    Args:
        target_lat: latitude of target point
        target_lng: longitude of target point
        wind_stations: pre-fetched wind list (optional, avoids extra API call)

    Returns:
        dict: {
            "direction": str,
            "direction_deg": float,
            "speed_kmh": float,
            "speed_ms": float
        }
    """
    # Use provided stations or fetch fresh
    winds = wind_stations if wind_stations is not None else get_wind()

    if not winds:
        return {
            "direction":     "Calm",
            "direction_deg": 0,
            "speed_kmh":     0,
            "speed_ms":      0
        }

    lats   = np.array([w["lat"]           for w in winds])
    lngs   = np.array([w["lng"]           for w in winds])
    speeds = np.array([w["speed_kmh"]     for w in winds])
    dirs   = np.array([w["direction_deg"] for w in winds])

    dists = np.sqrt((lats - target_lat)**2 + (lngs - target_lng)**2)

    # Use nearest station directly if very close
    if dists.min() < 0.01:
        return winds[int(dists.argmin())]

    # IDW p=2 interpolation
    weights    = 1.0 / (dists ** 2)
    spd_interp = float(np.sum(weights * speeds) / np.sum(weights))
    dir_interp = float(np.sum(weights * dirs)   / np.sum(weights))

    return {
        "direction":     deg_to_direction(dir_interp),
        "direction_deg": round(dir_interp, 1),
        "speed_kmh":     round(spd_interp, 1),
        "speed_ms":      round(spd_interp / 3.6, 2)
    }


# ── Test ─────────────────────────────────────────────────
if __name__ == "__main__":
    print("=== Rainfall Nowcast ===")
    result = get_rainfall()
    print(f"Time steps: {result['times']}")
    if result["times"]:
        t0 = result["times"][0]
        print(f"Grid points at {t0}: {len(result['data'][t0])}")
        print("Sample:", result["data"][t0][:2])

    print("\n=== Wind Stations ===")
    winds = get_wind()
    for w in winds[:3]:
        print(w)

    print("\n=== Wind IDW at HKU (22.283, 114.137) ===")
    w = get_wind_at_point(22.283, 114.137)
    print(w)
