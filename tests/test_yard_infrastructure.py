"""Verify the original Rossmore extract and statewide map tile overlay."""
import json
import unittest
import math
import sqlite3
import gzip
from collections import defaultdict
from pathlib import Path

from test_physical_rail import NODE, run

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "public/infrastructure/rossmore.geojson"


class RossmoreDataTests(unittest.TestCase):
    def test_original_source_features_and_coordinates(self):
        features = json.loads(DATA.read_text())["features"]
        self.assertEqual(len(features), 56)
        self.assertEqual(len({f["id"] for f in features}), 56)
        coords = [c for f in features for c in f["geometry"]["coordinates"]]
        self.assertEqual(len(coords), 495)
        # Coordinate total checked against the original published query.
        checksum = sum(round(x * 1e6) + round(y * 1e6) for x, y in coords) % 2147483647
        self.assertEqual(checksum, 2006104913)
        self.assertTrue(all(f["geometry"]["type"] == "LineString" for f in features))
        self.assertTrue(all(f["id"] == f["properties"]["OBJECTID"] for f in features))

    def test_existing_tracks_connect_yard_to_station(self):
        graph = defaultdict(set)
        for f in json.loads(DATA.read_text())["features"]:
            coords = f["geometry"]["coordinates"]
            a, b = tuple(coords[0]), tuple(coords[-1])
            graph[a].add(b)
            graph[b].add(a)
        # Follow only supplied track endpoints. No synthetic connection.
        start = min(graph, key=lambda p: p[0])
        self.assertLess(start[0], 150.784)
        visited = {start}
        queue = [start]
        while queue:
            for p in graph[queue.pop()]:
                if p not in visited:
                    visited.add(p)
                    queue.append(p)
        self.assertTrue(any(p[0] > 150.808 for p in visited))


@unittest.skipUnless(NODE, "needs Node.js")
class InfrastructureLayerTests(unittest.TestCase):
    def test_vector_source_beneath_service_routes_at_all_zoom_levels(self):
        result = run("""(() => {
          const calls = [];
          map = {addSource:(id,spec)=>calls.push({id,spec}),
                 addLayer:(spec,before)=>calls.push({spec,before})};
          state.basemap = "dark";
          addPhysicalInfrastructure("labels");
          return calls;
        })()""", None)
        self.assertEqual(result[0]["id"], "nsw-rail-infrastructure")
        source = result[0]["spec"]
        self.assertEqual(source["type"], "vector")
        self.assertEqual(source["minzoom"], 0)
        self.assertEqual(source["maxzoom"], 14)
        self.assertTrue(source["tiles"][0].endswith("/20261229-v1/{z}/{x}/{y}.pbf"))
        self.assertIn("DCS Spatial Services", source["attribution"])
        layer = result[1]["spec"]
        self.assertEqual(layer["source-layer"], "rail")
        self.assertNotIn("minzoom", layer)
        self.assertNotIn("maxzoom", layer)
        self.assertEqual(layer["filter"], ["==", ["get", "operationalstatus"], 1])
        self.assertEqual(layer["paint"]["line-color"], "#a1a1aa")
        self.assertEqual(result[1]["before"], "labels")
        self.assertTrue(all(v > 0 for v in layer["paint"]["line-opacity"][4::2]))

    def test_all_themes_use_visible_rail_paint(self):
        for theme, colour in (("streets", "#64748b"), ("light", "#64748b"), ("dark", "#a1a1aa")):
            result = run("""
                state.basemap=input;
                physicalRailPaint(state.basemap==="dark")
            """, theme)
            self.assertEqual(result["line-color"], colour)
            self.assertGreater(min(result["line-opacity"][4::2]), 0)
            self.assertGreater(min(result["line-width"][4::2]), 0)


class StatewideTilesTests(unittest.TestCase):
    DB = ROOT / "data/railways.mbtiles"

    @staticmethod
    def xyz(z, lon, lat):
        n = 2**z
        return int((lon + 180) / 360 * n), int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)

    def test_database_has_all_native_zooms_and_operational_source(self):
        with sqlite3.connect(self.DB) as db:
            self.assertEqual(db.execute("PRAGMA quick_check").fetchone()[0], "ok")
            metadata = dict(db.execute("SELECT name,value FROM metadata"))
            self.assertEqual(metadata["format"], "pbf")
            self.assertEqual(metadata["minzoom"], "0")
            self.assertEqual(metadata["maxzoom"], "14")
            layers = json.loads(metadata["json"])
            self.assertEqual(layers["vector_layers"][0]["id"], "rail")
            stats = layers["tilestats"]["layers"][0]
            self.assertEqual(stats["count"], 11855)
            status = next(a for a in stats["attributes"] if a["attribute"] == "operationalstatus")
            self.assertEqual(status["values"], [1])
            self.assertEqual([r[0] for r in db.execute("SELECT DISTINCT zoom_level FROM tiles ORDER BY zoom_level")], list(range(15)))
            self.assertLess(db.execute("SELECT max(length(tile_data)) FROM tiles").fetchone()[0], 100000)

    def test_actual_rail_areas_have_tiles_at_every_native_zoom(self):
        areas = [(151.048775, -33.8890515), (150.7933345, -33.9522065),
                 (151.194073, -33.8974365), (151.1002395, -33.6964175),
                 (151.7458025, -32.9177405), (149.583623, -33.4251165)]
        with sqlite3.connect(self.DB) as db:
            for lon, lat in areas:
                for z in range(15):
                    x, y = self.xyz(z, lon, lat)
                    with self.subTest(lon=lon, lat=lat, z=z):
                        row = db.execute("SELECT tile_data FROM tiles WHERE zoom_level=? AND tile_column=? AND tile_row=?",
                                         (z, x, 2**z-1-y)).fetchone()
                        self.assertIsNotNone(row)
                        self.assertTrue(gzip.decompress(row[0]))


if __name__ == "__main__":
    unittest.main()
