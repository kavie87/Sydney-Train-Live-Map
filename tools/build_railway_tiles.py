"""Build a map display cache from the NSW Spatial Services Railway layer.

Requires GDAL's ogr2ogr tool with MVT support. The original extract is not
altered; only operational records are rendered into the local map tiles.
"""
import argparse
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

URL = "https://portal.spatial.nsw.gov.au/server/rest/services/NSW_Transport_Theme_multiCRS/FeatureServer/7/query"
FIELDS = "OBJECTID,classsubtype,operationalstatus,railwayname,railontype"


def query(**params):
    with urlopen(URL + "?" + urlencode(params), timeout=90) as response:
        result = json.load(response)
    if "error" in result:
        raise RuntimeError(result["error"])
    return result


def extract():
    ids = sorted(query(f="json", where="1=1", returnIdsOnly="true")["objectIds"])
    features = []
    for offset in range(0, len(ids), 1000):
        page = query(f="geojson", where="1=1", resultOffset=offset, resultRecordCount=1000,
                     orderByFields="OBJECTID ASC", outFields=FIELDS, outSR=4326,
                     returnGeometry="true", geometryPrecision=6)["features"]
        if [f["properties"]["OBJECTID"] for f in page] != ids[offset:offset + 1000]:
            raise RuntimeError("Railway source changed during extraction: retry")
        features.extend(page)
    return {"type": "FeatureCollection", "features": features}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, help="Original source GeoJSON; omit to query service")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--date", required=True, help="Actual extraction date (YYYY-MM-DD)")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Output already exists; choose a new path and replace only after validation")
    source = json.loads(args.source.read_text()) if args.source else extract()
    source_bytes = json.dumps(source, separators=(",", ":")).encode()
    features = source["features"]
    ids = [f["properties"]["OBJECTID"] for f in features]
    if not ids or len(set(ids)) != len(ids) or any(f["geometry"]["type"] != "LineString" for f in features):
        raise RuntimeError("Unexpected railway extract")
    active = [f for f in features if f["properties"]["operationalstatus"] == 1]
    print(f"Source: {len(features)} features SHA-256 {hashlib.sha256(source_bytes).hexdigest()}")
    print(f"Operational: {len(active)} features")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        selected = Path(tmp) / "operational.geojson"
        selected.write_text(json.dumps({"type": "FeatureCollection", "features": active}, separators=(",", ":")))
        subprocess.run([
            "ogr2ogr", "-f", "MVT", str(args.output.resolve()), str(selected), "-nln", "rail",
            "-select", "OBJECTID,classsubtype,operationalstatus,railontype",
            "-dsco", "FORMAT=MBTILES", "-dsco", "MINZOOM=0", "-dsco", "MAXZOOM=14",
            "-dsco", "NAME=NSW Railway infrastructure",
            "-dsco", f"DESCRIPTION=Map display of NSW Spatial Services Railway source, extraction {args.date}",
            "-dsco", "SIMPLIFICATION=0.5", "-dsco", "SIMPLIFICATION_MAX_ZOOM=0.1",
            "-dsco", "MAX_SIZE=3000000", "-dsco", "MAX_FEATURES=100000",
            "-dsco", "EXTENT=8192", "-dsco", "BUFFER=128", "-dsco", "COMPRESS=YES",
        ], check=True)
    print("MBTiles SHA-256", hashlib.sha256(args.output.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
