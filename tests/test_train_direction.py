import json
import subprocess
import unittest

from app_js import APP, NODE
from server import merge_vehicle_reports


def report(id, run, bearing, timestamp=10, source="Sydney Trains", physical=None):
    return {"id": id, "vehicleId": physical or id, "source": source,
            "run": run, "bearing": bearing, "timestamp": timestamp,
            "lon": 151.01, "lat": -33.83, "line": "T1", "tripId": run}


class DirectionTests(unittest.TestCase):
    def test_feed_duplicates_choose_freshest_one_bearing(self):
        result, = merge_vehicle_reports([
            report("A", "123A", 90, 20), report("B", "123A", 270, 10, "NSW TrainLink"),
            report("A", "124A", 90, 30)])
        self.assertEqual((result["run"], result["bearing"]), ("124A", 90))

    def test_distinct_trains_at_same_point_survive_with_opposing_bearings(self):
        results=merge_vehicle_reports([report("A","123A",90),report("B","123B",270)])
        self.assertEqual(len(results),2)
        self.assertEqual({v["bearing"] for v in results},{90,270})
        self.assertEqual(len({v["id"] for v in results}),2)

    def test_independent_modes_may_reuse_ids(self):
        result=merge_vehicle_reports([report("A","123A",90),report("A","123A",270,source="Metro")])
        self.assertEqual(len({v["id"] for v in result}),2)

    @unittest.skipUnless(NODE,"Node required")
    def test_frontend_one_feature_per_identity_and_no_invalid_arrow(self):
        script = """
const fs=require("fs"),vm=require("vm");
const {app,vehicles}=JSON.parse(fs.readFileSync(0,"utf8"));
const context=vm.createContext({URLSearchParams,URL,console,location:{search:""},
  localStorage:{getItem:()=>null},vehicles});
vm.runInContext(app.slice(0,app.lastIndexOf("main();")),context);
const result=vm.runInContext(`state.lines.add("T1");
state.vehicles=vehicles; trainCollection().features`,context);
console.log(JSON.stringify(result));
"""
        vehicles=[report("A","123A",90,20),report("A","123A",270,10),
                  report("B","123B",270),report("C","123C",None),report("D","123D",-10)]
        result=subprocess.run([NODE,"-e",script],input=json.dumps({"app":APP.read_text(),"vehicles":vehicles}),
            capture_output=True,encoding="utf-8",check=True)
        features=json.loads(result.stdout)
        self.assertEqual(len(features),4)
        self.assertEqual({f["id"]:f["properties"]["bearing"] for f in features},
                         {"A":90,"B":270,"C":-1,"D":-1})
        self.assertEqual({tuple(f["geometry"]["coordinates"]) for f in features},{(151.01,-33.83)})

if __name__=="__main__":
    unittest.main()
