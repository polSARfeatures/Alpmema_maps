"""Tests for prepare_data.py, using a tiny synthetic site ("Testland/T_1")."""
import json
import re
from pathlib import Path

import geopandas as gpd
import numpy as np
import pytest
from shapely.geometry import box

from prepare_data import SEQUENTIAL_MAPS, build_all, site_id_from_path, write_colormaps


@pytest.fixture
def tiny_data(tmp_path):
    data = tmp_path / "data"
    (data / "Testland" / "timeseries").mkdir(parents=True)
    x0, y0 = 600000, 5250000
    geoms = [box(x0 + i * 200, y0, x0 + i * 200 + 100, y0 + 100) for i in range(3)]
    gdf = gpd.GeoDataFrame(
        {
            "Grass_type": ["Simple_grassland"] * 3,
            "count": [np.nan, 2.0, 0.0],
            "integral": [np.nan, 123.456, 0.0],
            "date": [None, np.array(["2023-07-09", "2023-08-01"], dtype=object), None],
            "activity": ["Insufficient data", "Intense management", "No activity"],
            "Oct_NDVI": [np.nan, 0.5, 0.6],
            "Opt_score": [np.nan, 0.1, 0.2],
            "bio_ratio": [np.nan, 0.912345, 0.99],
            "Management": ["Insufficient data", "Managed", "Managed"],
            "Pred_class": ["Insufficient data", "Managed Simple_grassland", "Managed Complex_grassland"],
        },
        geometry=geoms,
        crs="EPSG:25832",
        index=pd_index(["T_1_0", "T_1_1", "T_1_2"]),
    )
    gdf.to_parquet(data / "Testland" / "T_1_management_activities.parquet")
    (data / "Testland" / "timeseries" / "T_1_NDVI.csv").write_text(
        ",T_1_0,T_1_1,T_1_2\n2023-01-01 00:00:00,0.1,0.2,0.3\n"
    )
    out = tmp_path / "web" / "data"
    manifest = build_all(data, out)
    gj = json.loads((out / "Testland" / "T_1.geojson").read_text())
    return {"out": out, "manifest": manifest, "geojson": gj, "source": gdf}


def pd_index(values):
    import pandas as pd
    return pd.Index(values, name="pol_id")


def by_id(gj):
    return {f["properties"]["pol_id"]: f for f in gj["features"]}


def all_coords(gj):
    for f in gj["features"]:
        for ring in f["geometry"]["coordinates"]:
            yield from ring


def test_site_id():
    assert site_id_from_path(Path("data/A/sites_3_4_management_activities.parquet")) == "sites_3_4"


def test_drops_insufficient(tiny_data):
    assert sorted(by_id(tiny_data["geojson"])) == ["T_1_1", "T_1_2"]


def test_properties_exact(tiny_data):
    feats = by_id(tiny_data["geojson"])
    for f in feats.values():
        assert set(f["properties"]) == {"pol_id", "count", "integral", "bio_ratio", "activity", "date"}
    p1 = feats["T_1_1"]["properties"]
    assert p1["date"] == ["2023-07-09", "2023-08-01"]
    assert p1["count"] == 2 and isinstance(p1["count"], int)
    assert p1["integral"] == 123.5
    assert p1["bio_ratio"] == 0.9123
    assert feats["T_1_2"]["properties"]["date"] == []


def test_wgs84_and_rounded(tiny_data):
    raw = (tiny_data["out"] / "Testland" / "T_1.geojson").read_text()
    for lon, lat in all_coords(tiny_data["geojson"]):
        assert 0 < lon < 20 and 40 < lat < 60
    assert not re.search(r"\d+\.\d{7,}", raw.split('"properties"')[0])
    for f in tiny_data["geojson"]["features"]:
        for ring in f["geometry"]["coordinates"]:
            for c in ring:
                for v in c:
                    assert round(v, 6) == v


def test_simplify_keeps_shape(tiny_data):
    back = gpd.read_file(tiny_data["out"] / "Testland" / "T_1.geojson").to_crs(25832)
    orig = tiny_data["source"].loc[["T_1_1", "T_1_2"]].area.values
    assert np.allclose(sorted(back.area.values), sorted(orig), rtol=0.01)


def test_manifest(tiny_data):
    m = tiny_data["manifest"]
    on_disk = json.loads((tiny_data["out"] / "sites.json").read_text())
    assert on_disk == m
    [entry] = m["countries"]["Testland"]
    assert entry["id"] == "T_1"
    assert entry["geojson"] == "Testland/T_1.geojson"
    assert entry["csv"] == "Testland/T_1_NDVI.csv"
    assert entry["n_polygons"] == 2
    w, s, e, n = entry["bbox"]
    assert w < e and s < n
    assert set(entry["ranges"]) == {"integral", "bio_ratio"}
    lo, hi = entry["ranges"]["integral"]
    assert lo <= hi
    assert (tiny_data["out"] / "Testland" / "T_1_NDVI.csv").exists()


def test_colormaps(tmp_path):
    p = tmp_path / "colormaps.js"
    write_colormaps(p)
    text = p.read_text()
    assert text.startswith("const COLORMAPS =")
    cm = json.loads(text[len("const COLORMAPS ="):text.index(";")])
    assert list(cm["maps"]) == SEQUENTIAL_MAPS
    assert SEQUENTIAL_MAPS == ["acton", "bamako", "batlow", "batlowK", "batlowW", "bilbao", "buda", "davos",
                               "devon", "glasgow", "grayC", "hawaii", "imola", "lajolla", "lapaz", "lipari",
                               "navia", "nuuk", "oslo", "tokyo", "turku"]
    assert cm["default"] == "lipari"
    assert cm["activity_order"] == ["No activity", "Diffuse management", "Intense management"]
    for stops in cm["maps"].values():
        assert len(stops) == 11
        assert all(re.fullmatch(r"#[0-9a-f]{6}", h) for h in stops)
