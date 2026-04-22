import math

# ── Facade exposure classification ──────────────────────
def get_facade_exposure(wind_dir_deg, window_facing_deg):
    diff = abs(wind_dir_deg - window_facing_deg) % 360
    delta = min(diff, 360 - diff)
    if delta <= 60:
        return "Directly Exposed", delta
    elif delta <= 90:
        return "Marginally Exposed", delta
    else:
        return "Sheltered", delta

# ── Terrain-corrected floor-level wind speed ─────────────
def get_floor_wind_speed(station_speed_ms, station_elev_m,
                         building_elev_m, floor):
    alpha = 0.33
    h_real = building_elev_m + floor * 3.0
    h_ref  = station_elev_m + 10.0
    h_real = min(h_real, 500)
    h_ref  = min(h_ref,  500)
    if h_ref <= 0:
        return station_speed_ms
    v = station_speed_ms * ((h_real / h_ref) ** alpha)
    return round(v, 2)

# ── WDR intensity ────────────────────────────────────────
def get_wdr(wind_speed_ms, rainfall_mmh):
    if rainfall_mmh <= 0 or wind_speed_ms <= 0:
        return 0.0
    wdr = 0.222 * wind_speed_ms * (rainfall_mmh ** 0.88)
    return round(wdr, 2)

# ── Alert level ──────────────────────────────────────────
def get_alert(wdr_value):
    if wdr_value >= 30:
        return "RED",    "Close windows immediately"
    elif wdr_value >= 15:
        return "AMBER",  "Retrieve laundry & close windows promptly"
    elif wdr_value >= 5:
        return "YELLOW", "Monitor conditions"
    else:
        return "NONE",   "No risk currently"

# ── Main calculation ─────────────────────────────────────
def calculate_wdr_alert(wind_dir_deg, wind_speed_ms,
                        window_facing_deg, rainfall_mmh,
                        station_elev_m, building_elev_m, floor):

    exposure, delta = get_facade_exposure(wind_dir_deg, window_facing_deg)

    if exposure == "Sheltered":
        return {
            "exposure": exposure,
            "delta_deg": round(delta, 1),
            "floor_wind_ms": 0,
            "wdr": 0,
            "alert": "NONE",
            "action": "Window is sheltered from wind"
        }

    floor_wind = get_floor_wind_speed(wind_speed_ms, station_elev_m,
                                      building_elev_m, floor)
    wdr = get_wdr(floor_wind, rainfall_mmh)
    alert, action = get_alert(wdr)

    return {
        "exposure": exposure,
        "delta_deg": round(delta, 1),
        "floor_wind_ms": floor_wind,
        "wdr": wdr,
        "alert": alert,
        "action": action
    }

# ── Test ─────────────────────────────────────────────────
if __name__ == "__main__":
    result = calculate_wdr_alert(
        wind_dir_deg     = 135,   # Southeast wind
        wind_speed_ms    = 6.94,  # ~25 km/h
        window_facing_deg= 135,   # Southeast facing window
        rainfall_mmh     = 20.0,  # 20mm/h rainfall
        station_elev_m   = 66,    # Station elevation
        building_elev_m  = 150,   # Building ground elevation
        floor            = 20     # Floor number
    )
    print("=== WDR Calculation Result ===")
    for k, v in result.items():
        print(f"  {k}: {v}")