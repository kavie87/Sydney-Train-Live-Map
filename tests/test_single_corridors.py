import json
from collections import defaultdict
from pathlib import Path
import unittest

from build_single_corridors import build, edges_of, route_graph
from audit_network import components
from build_corridors import length_of

ROOT = Path(__file__).resolve().parents[1]


def feature(code, points, layer="0"):
    return {"type": "Feature", "properties": {
        "line": code, "service_ids": [code], "routes": code, "route_ids": [code],
        "name": code, "group": "Sydney Trains", "variant": code, "dash": 0,
        "rail_layer": layer, "rail_tunnel": "no", "rail_bridge": "no", "rail_usage": "main",
    }, "geometry": {"type": "LineString", "coordinates": points}}


class SingleCorridorsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = json.loads((ROOT / "public/service-corridors.geojson").read_bytes())
        cls.new = json.loads((ROOT / "public/single-corridors.geojson").read_bytes())

    def test_partial_reversed_overlap_one_stroke_and_real_branch(self):
        a,b,c,d,e = [(151+x,-34) for x in (0,.001,.002,.003,.004)]
        branch=(151.002,-34.001)
        data, _ = build({"features": [feature("T1", [a,c,d]), feature("BMT", [e,d,c,b]),
                                      feature("T2", [b,c,branch])]}, formations=[])
        g = edges_of(data["features"])
        for profiles in g.values():
            self.assertTrue(all(len(ids) == 1 for ids in profiles.values()))
        shared = [f for f in data["features"] if f["properties"]["service_ids"] == ["T1","T2","BMT"]]
        self.assertEqual(len(shared), 1)
        self.assertEqual(shared[0]["properties"]["color"], "#F99D1C")
        self.assertEqual(shared[0]["properties"]["route_ids"], ["BMT","T1","T2"])
        self.assertIn(branch, route_graph(g,data["features"],"T2"))

    def test_grade_separation_is_not_merged(self):
        a,b = (151,-34),(151.002,-34)
        data, _ = build({"features":[feature("T1",[a,b],"0"),feature("T4",[a,b],"-1")]},formations=[])
        self.assertEqual(len(data["features"]),2)

    def test_statewide_reproducible_one_edge_per_profile(self):
        data, folds = build(self.old)
        self.assertEqual(json.dumps(data),json.dumps(self.new))
        self.assertGreater(folds["Western shared formation"],26000)
        self.assertGreater(folds["Hornsby shared approach"],1100)
        g = edges_of(self.new["features"])
        self.assertTrue(all(len(ids)==1 for profiles in g.values() for ids in profiles.values()))
        self.assertTrue(all(f["properties"]["slot"]==0 for f in self.new["features"]))

    def test_all_service_and_route_ids_survive_and_no_new_components(self):
        def members(fs,k):return {value for f in fs for value in f["properties"][k]}
        old,new = self.old["features"],self.new["features"]
        for k in ("service_ids","route_ids"):
            self.assertEqual(members(old,k),members(new,k))
        og,ng=edges_of(old),edges_of(new)
        for code in members(old,"service_ids"):
            with self.subTest(code=code):
                a,b=route_graph(og,old,code),route_graph(ng,new,code)
                self.assertLessEqual(len(list(components(b))),len(list(components(a))))
                # Any geometry change is restricted to the explicitly
                # reviewed services, with less than 1% route-length change.
                def length(g):return sum(length_of((u,v)) for u in g for v in g[u] if u<v)
                self.assertLess(abs(length(a)-length(b))/length(a), .01)
                if code not in {"BMT","T9"}:
                    self.assertEqual(a,b)

    def test_granville_shared_gold_stroke(self):
        # Cross-section through the screenshot's north–south railway near Duck Creek.
        latitude=-33.8305
        def crossing(fs):
            hits=[]
            for f in fs:
                if not {"T1","BMT"}&set(f["properties"]["service_ids"]):continue
                for a,b in zip(f["geometry"]["coordinates"],f["geometry"]["coordinates"][1:]):
                    if min(a[1],b[1])<=latitude<max(a[1],b[1]):
                        x=a[0]+(latitude-a[1])*(b[0]-a[0])/(b[1]-a[1])
                        if 151.007<x<151.011:hits.append(f["properties"]["service_ids"])
            return hits
        self.assertGreater(len(crossing(self.old["features"])),1)
        self.assertEqual(len(crossing(self.new["features"])),1)
        self.assertTrue({"T1","BMT"}<=set(crossing(self.new["features"])[0]))

if __name__ == "__main__":
    unittest.main()
