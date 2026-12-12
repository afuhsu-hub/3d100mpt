#!/usr/bin/env python3
"""Pre-fetch OpenStreetMap hiking trail geometries around all 100 Minor Peaks into data/trails_geo.json."""
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PEAKS_PATH = ROOT / "data" / "peaks.json"
OUT_PATH = ROOT / "data" / "trails_geo.json"
OVERPASS_URL = "https://overpass-api.de/api/interpreter"


def fetch_peak_trails(lat: float, lon: float, radius_m: int = 2000) -> dict:
    query = f"""
    [out:json][timeout:25];
    (
      way["highway"~"^(path|footway|track|steps)$"](around:{radius_m},{lat},{lon});
      relation["route"="hiking"](around:{radius_m + 500},{lat},{lon});
    );
    out body;
    >;
    out skel qt;
    """
    data = urllib.parse.urlencode({"data": query}).encode("utf-8")
    req = urllib.request.Request(OVERPASS_URL, data=data, headers={"User-Agent": "100MPT-TrailFetcher/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        osm = json.loads(resp.read().decode("utf-8"))

    nodes = {el["id"]: (el["lon"], el["lat"]) for el in osm.get("elements", []) if el["type"] == "node"}
    features = []
    for el in osm.get("elements", []):
        if el["type"] == "way" and "nodes" in el:
            coords = [nodes[nid] for nid in el["nodes"] if nid in nodes]
            if len(coords) >= 2:
                tags = el.get("tags", {})
                features.append({
                    "type": "Feature",
                    "properties": {
                        "name": tags.get("name", ""),
                        "highway": tags.get("highway", "path"),
                        "sac_scale": tags.get("sac_scale", ""),
                    },
                    "geometry": {"type": "LineString", "coordinates": coords},
                })
    return {"type": "FeatureCollection", "features": features}


def main():
    peaks = json.loads(PEAKS_PATH.read_text(encoding="utf-8"))
    result = {}
    if OUT_PATH.exists():
        try:
            result = json.loads(OUT_PATH.read_text(encoding="utf-8"))
        except Exception:
            result = {}

    for idx, p in enumerate(peaks, 1):
        code = p["code"]
        if code in result and result[code].get("features"):
            print(f"[{idx}/{len(peaks)}] Skip cached {code} {p['name']}")
            continue
        try:
            fc = fetch_peak_trails(p["lat"], p["lon"])
            result[code] = fc
            print(f"[{idx}/{len(peaks)}] Fetched {code} {p['name']}: {len(fc['features'])} trail segments")
        except Exception as exc:
            print(f"[{idx}/{len(peaks)}] Failed {code} {p['name']}: {exc}")
        time.sleep(1.2)

    OUT_PATH.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    print(f"Saved {len(result)} peaks to {OUT_PATH}")


if __name__ == "__main__":
    main()
