"""
dem_query.py
------------
Query elevation from Hong Kong DEM (Digital Elevation Model).
Automatically extracts hkdem.tif from hkdemtif.zip if not present.
"""
import os
import zipfile
import rasterio
from rasterio.sample import sample_gen

DEM_ZIP  = "hkdemtif.zip"
DEM_TIF  = "hkdem.tif"

# ── Auto-extract DEM from zip if tif not present ─────────
def ensure_dem():
    """Extract hkdem.tif from zip if it does not exist yet."""
    if not os.path.exists(DEM_TIF):
        if os.path.exists(DEM_ZIP):
            print(f"[DEM] Extracting {DEM_TIF} from {DEM_ZIP}...")
            with zipfile.ZipFile(DEM_ZIP, "r") as z:
                z.extractall(".")
            print(f"[DEM] Extraction complete.")
        else:
            print(f"[DEM] ERROR: {DEM_ZIP} not found!")

# Run extraction on import
ensure_dem()

# ── Load DEM once into memory ─────────────────────────────
_dem_src = None

def get_dem():
    """Open DEM raster (cached after first call)."""
    global _dem_src
    if _dem_src is None:
        _dem_src = rasterio.open(DEM_TIF)
    return _dem_src

# ── Query elevation at a lat/lng point ────────────────────
def get_elevation(lat, lng):
    """
    Return ground elevation in metres for a given coordinate.
    Falls back to 10m if point is outside HK bounds or data is invalid.
    """
    try:
        src    = get_dem()
        bounds = src.bounds
        # Check within HK bounds
        if not (bounds.left <= lng <= bounds.right and
                bounds.bottom <= lat <= bounds.top):
            return 10
        values = list(sample_gen(src, [(lng, lat)]))
        elev   = float(values[0][0])
        # Sanity check
        if elev < -100 or elev > 1000:
            return 10
        return round(elev, 1)
    except Exception as e:
        print(f"[DEM] Query error at ({lat}, {lng}): {e}")
        return 10

# ── Test ──────────────────────────────────────────────────
if __name__ == "__main__":
    test_points = [
        ("Central (sea level)",  22.282, 114.158),
        ("Mid-Levels",           22.280, 114.148),
        ("The Peak",             22.270, 114.145),
        ("Sha Tin",              22.379, 114.187),
        ("Tuen Mun",             22.391, 113.977),
    ]
    print("=== Elevation Query Test ===")
    for name, lat, lng in test_points:
        elev = get_elevation(lat, lng)
        print(f"  {name}: {elev} m")
