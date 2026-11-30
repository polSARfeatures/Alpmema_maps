"""
prepare_data.py — turn the raw results into small, web-friendly files.

Why this script exists
----------------------
Browsers can't easily read GeoParquet files in UTM coordinates, and the raw
files are large. So we convert them ONCE, here in Python, and the website
then only has to load plain GeoJSON in longitude/latitude (EPSG:4326).

What it does, for every  data/<Country>/<site>_management_activities.parquet :
  1. drops polygons with Pred_class == "Insufficient data" (no results)
  2. simplifies shapes by SIMPLIFY_M metres (still in UTM, so the unit is metres)
  3. reprojects to EPSG:4326 and rounds coordinates to 6 decimals (~10 cm)
  4. keeps only the columns the website uses (KEEP)
  5. writes  web/data/<Country>/<site>.geojson  and copies the NDVI csv next to it
Then it writes:
  - web/data/sites.json : the list of countries/sites the dropdowns are built from
  - colormaps.js        : cmcrameri colours as hex codes, so the site needs no Python

Run it again whenever your results change:   python prepare_data.py
"""
import json
import shutil
from pathlib import Path

import geopandas as gpd
import numpy as np
import shapely
from cmcrameri import cm
from matplotlib.colors import to_hex

# --- Settings you may want to change -------------------------------------
SIMPLIFY_M = 2  # simplification tolerance in metres (1–2 m keeps shapes faithful)
KEEP = ["count", "integral", "bio_ratio", "activity", "date"]
SUFFIX = "_management_activities.parquet"

# Colour maps offered in the website's "Colour map" menu: all cmcrameri
# *sequential* maps (low -> high). Diverging and cyclic maps are left out:
# they suggest a midpoint or a wrap-around our data doesn't have.
SEQUENTIAL_MAPS = [
    "acton", "bamako", "batlow", "batlowK", "batlowW", "bilbao", "buda", "davos",
    "devon", "glasgow", "grayC", "hawaii", "imola", "lajolla", "lapaz", "lipari",
    "navia", "nuuk", "oslo", "tokyo", "turku",
]
DEFAULT_MAP = "lipari"
# The extreme 5% at each end is trimmed: near-black vanishes on satellite
# imagery, near-white on the street map.
CMAP_RANGE = (0.05, 0.95)
# Management activity, from least to most intense (sets the colour order).
ACTIVITY_ORDER = ["No activity", "Diffuse management", "Intense management"]


def site_id_from_path(parquet_path: Path) -> str:
    """'AUT_1_management_activities.parquet' -> 'AUT_1'."""
    return Path(parquet_path).name.removesuffix(SUFFIX)


def _clean(value, decimals=None):
    """Make a pandas/numpy value JSON-friendly (NaN -> None)."""
    if value is None:
        return None
    if isinstance(value, float) and np.isnan(value):
        return None
    if isinstance(value, (np.floating, float)):
        return round(float(value), decimals) if decimals is not None else float(value)
    return value


def _feature(pol_id, row) -> dict:
    """One GeoJSON feature with exactly the properties the website uses."""
    dates = row["date"]
    count = _clean(row["count"])
    return {
        "type": "Feature",
        "properties": {
            "pol_id": str(pol_id),
            "count": int(count) if count is not None else None,
            "integral": _clean(row["integral"], 1),
            "bio_ratio": _clean(row["bio_ratio"], 4),
            "activity": row["activity"],
            "date": [str(d) for d in dates] if dates is not None else [],
        },
        "geometry": shapely.geometry.mapping(row.geometry),
    }


def _p2_p98(values) -> list:
    """2nd and 98th percentile: a robust default range for the colour scale."""
    values = np.asarray(values, dtype=float)
    values = values[~np.isnan(values)]
    if values.size == 0:
        return [0.0, 1.0]
    lo, hi = np.percentile(values, [2, 98])
    if lo == hi:  # avoid an empty range
        hi = lo + 1
    return [round(float(lo), 4), round(float(hi), 4)]


def convert_site(parquet_path: Path, out_dir: Path, tolerance: float = SIMPLIFY_M) -> dict:
    parquet_path = Path(parquet_path)
    country = parquet_path.parent.name
    site = site_id_from_path(parquet_path)

    gdf = gpd.read_parquet(parquet_path)
    gdf = gdf[gdf["Pred_class"] != "Insufficient data"]                 # 1. filter
    gdf = gdf.set_geometry(gdf.simplify(tolerance, preserve_topology=True))  # 2. simplify (metres)
    gdf = gdf.to_crs(4326)                                               # 3. reproject
    gdf = gdf.set_geometry(shapely.transform(gdf.geometry.values, lambda xy: np.round(xy, 6)))

    features = [_feature(pol_id, row) for pol_id, row in gdf[KEEP + ["geometry"]].iterrows()]

    (out_dir / country).mkdir(parents=True, exist_ok=True)
    geojson_rel = f"{country}/{site}.geojson"
    csv_rel = f"{country}/{site}_NDVI.csv"
    with open(out_dir / geojson_rel, "w") as f:
        json.dump({"type": "FeatureCollection", "features": features}, f, separators=(",", ":"))
    shutil.copyfile(parquet_path.parent / "timeseries" / f"{site}_NDVI.csv", out_dir / csv_rel)

    return {
        "id": site,
        "geojson": geojson_rel,
        "csv": csv_rel,
        "bbox": [round(float(v), 6) for v in gdf.total_bounds],
        "n_polygons": len(features),
        "ranges": {"integral": _p2_p98(gdf["integral"]), "bio_ratio": _p2_p98(gdf["bio_ratio"])},
    }


def build_all(data_dir: Path, out_dir: Path) -> dict:
    data_dir, out_dir = Path(data_dir), Path(out_dir)
    countries = {}
    for parquet in sorted(data_dir.glob(f"*/*{SUFFIX}")):
        entry = convert_site(parquet, out_dir)
        countries.setdefault(parquet.parent.name, []).append(entry)
        size_mb = (out_dir / entry["geojson"]).stat().st_size / 1e6
        print(f"{parquet.parent.name}/{entry['id']}: {entry['n_polygons']} polygons, {size_mb:.1f} MB")
    manifest = {"countries": {c: sorted(s, key=lambda e: e["id"]) for c, s in sorted(countries.items())}}
    out_dir.mkdir(parents=True, exist_ok=True)
    with open(out_dir / "sites.json", "w") as f:
        json.dump(manifest, f, indent=1)
    return manifest


def write_colormaps(path: Path) -> None:
    lo, hi = CMAP_RANGE
    positions = np.linspace(lo, hi, 11)  # 11 colour stops per map
    colours = {
        "default": DEFAULT_MAP,
        "activity_order": ACTIVITY_ORDER,
        "maps": {name: [to_hex(getattr(cm, name)(x)) for x in positions] for name in SEQUENTIAL_MAPS},
    }
    Path(path).write_text(
        "const COLORMAPS = " + json.dumps(colours, indent=1) + ";\n"
        "// Generated by prepare_data.py from cmcrameri colour maps — edit there, not here.\n"
    )


if __name__ == "__main__":
    build_all(Path("data"), Path("web/data"))
    write_colormaps(Path("colormaps.js"))
    print("Wrote colormaps.js")
