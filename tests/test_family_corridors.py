"""Different colours must stay side by side; same families share a stroke."""
from collections import Counter
import json
from pathlib import Path
import unittest

from build_family_corridors import build, family_colour
from build_single_corridors import edges_of, fold_formation, SHARED_FORMATIONS
from test_single_corridors import feature

ROOT = Path(__file__).resolve().parents[1]


def memberships(features, graph):
    return {(edge, profile): (
        {c for i in ids for c in features[i]["properties"]["service_ids"]},
        {r for i in ids for r in features[i]["properties"]["route_ids"]},
    ) for edge, profiles in graph.items() for profile, ids in profiles.items()}


class FamilyCorridorsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = json.loads((ROOT / "public/service-corridors.geojson").read_bytes())
        cls.new = json.loads((ROOT / "public/family-corridors.geojson").read_bytes())
        cls.rc2 = json.loads((ROOT / "public/single-corridors.geojson").read_bytes())
        cls.relations = json.loads((ROOT / "data/visual-rail-relations.json").read_bytes())

    def test_two_colours_with_exact_overlap_are_two_strokes(self):
        a, b, c = (151,-34), (151.001,-34), (151.002,-34)
        data, _ = build({"features": [feature("T2",[a,b,c]),feature("T5",[c,a])]}, formations=[])
        self.assertEqual(len(data["features"]),2)
        self.assertEqual({f["properties"]["color"] for f in data["features"]},{"#0098CD","#C42490"})
        self.assertEqual({f["properties"]["display_slot"] for f in data["features"]},{-.5,.5})

    def test_family_shares_one_stroke_but_next_colour_stays_parallel(self):
        a,b,c,d = [(151+x,-34) for x in (0,.001,.002,.003)]
        data,_ = build({"features":[feature("T1",[a,b,c]),feature("BMT",[d,c,b]),
                                    feature("T2",[a,b,c,d]),feature("T5",[b,c])]},formations=[])
        fs=data["features"]
        graph=edges_of(fs)
        ids={i for p in graph[tuple(sorted((b,c)))].values() for i in p}
        members={tuple(fs[i]["properties"]["service_ids"]) for i in ids}
        self.assertEqual(members,{("T1","BMT"),("T2",),("T5",)})
        self.assertEqual({fs[i]["properties"]["display_slot"] for i in ids},{-1,0,1})

    def test_reproducible_and_no_changes_to_rc2_route_membership(self):
        data,_=build(self.old,relations=self.relations)
        self.assertEqual(json.dumps(data),json.dumps(self.new))
        new,rc2=self.new["features"],self.rc2["features"]
        self.assertEqual(memberships(new,edges_of(new)),memberships(rc2,edges_of(rc2)))

    def test_all_statewide_edges_one_stroke_per_family_and_unique_lane(self):
        features=self.new["features"]
        graph=edges_of(features)
        multiple=0
        for edge, profiles in graph.items():
            for ids in profiles.values():
                colours=Counter(features[i]["properties"]["color"] for i in ids)
                self.assertTrue(all(n==1 for n in colours.values()))
                self.assertEqual(len({features[i]["properties"]["display_slot"] for i in ids}),len(ids))
                if len(ids)>1:multiple+=1
                for i in ids:
                    p=features[i]["properties"]
                    self.assertEqual({family_colour(c) for c in p["service_ids"]},{p["color"]})
        self.assertEqual(multiple,3492)

    def test_reviewed_granville_gold_remains_one_stroke(self):
        latitude=-33.8305
        hits=[]
        for f in self.new["features"]:
            if not {"T1","BMT"}&set(f["properties"]["service_ids"]):continue
            for a,b in zip(f["geometry"]["coordinates"],f["geometry"]["coordinates"][1:]):
                if min(a[1],b[1])<=latitude<max(a[1],b[1]):
                    x=a[0]+(latitude-a[1])*(b[0]-a[0])/(b[1]-a[1])
                    if 151.007<x<151.011:hits.append(f["properties"]["service_ids"])
        self.assertEqual(hits,[["T1","BMT"]])


if __name__=="__main__":
    unittest.main()
