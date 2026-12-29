"""One display stroke per colour family on a surveyed section, not per section.

Reuse the reviewed RC.2 family alignments and the original parallel-lane
renderer. No new geometry, and no absorption of different-coloured services.
"""
import argparse
from collections import defaultdict
import json
from pathlib import Path

from build_single_corridors import edges_of, fold_formation, SHARED_FORMATIONS
from build_service_corridors import Service, emit
from colours import colour_of

ROOT = Path(__file__).resolve().parent


def family_colour(code):
    return colour_of("T1" if code == "BMT" else code)


class FamilyService(Service):
    @property
    def color(self):
        return family_colour(self.code)


def services_for(features, relations):
    """Recover service identities without assigning another family's route IDs."""
    owners = {variant["route_id"]: code for code, variants in relations.items()
              for variant in variants}
    info = {f["properties"]["line"]: f["properties"] for f in features}
    result = []
    for f in features:
        p = f["properties"]
        codes = p["service_ids"]
        if len({family_colour(c) for c in codes}) != 1:
            raise ValueError("Source stroke contains multiple colour families")
        by_code = defaultdict(list)
        for route in p.get("route_ids", []):
            # All members in the input share a family. A route without an
            # explicit owner remains on the original primary service.
            owner = owners.get(route, p["line"])
            if owner not in codes:
                owner = p["line"]
            by_code[owner].append(route)
        members = set()
        for code in codes:
            meta = info.get(code, p)
            for route in by_code.get(code) or [""]:
                # Stable variant identity helps successive fragments coalesce.
                members.add(FamilyService(code, route, route or code,
                    meta["name"] if meta["line"] == code else code,
                    meta["group"], int(p.get("dash", 0))))
        result.append(members)
    return result, info


def build(data, formations=SHARED_FORMATIONS, relations=None):
    features = data["features"]
    graph = edges_of(features)
    folded = {rule[5]: round(fold_formation(graph, features, rule), 1) for rule in formations}
    members, info = services_for(features, relations or {})
    # Preserve the explicit Olympic Park loop partition. The remaining
    # profiles keep their actual grade/usage distinctions on every edge.
    graphs = {False: defaultdict(dict), True: defaultdict(dict)}
    for edge, profiles in graph.items():
        for profile, ids in profiles.items():
            for i in ids:
                loop = bool(features[i]["properties"].get("loop"))
                graphs[loop][edge].setdefault(profile, set()).update(members[i])
    out = []
    for loop, g in graphs.items():
        for f in emit(g, loop):
            p = f["properties"]
            p["groups"] = ",".join(sorted({info.get(c, p)["group"] for c in p["service_ids"]}))
            # emit uses the variant for continuity, but the popup should
            # continue to show the familiar service name.
            p["variant"] = info.get(p["line"], p)["variant"]
            out.append(f)
    return {"type": "FeatureCollection", "features": out}, folded


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / "public/service-corridors.geojson")
    parser.add_argument("--output", type=Path, default=ROOT / "public/family-corridors.geojson")
    args = parser.parse_args()
    relations = json.loads((ROOT / "data/visual-rail-relations.json").read_bytes())
    data, folded = build(json.loads(args.source.read_bytes()), relations=relations)
    args.output.write_text(json.dumps(data, separators=(",", ":")) + "\n")
    print(f"{len(data['features'])} colour-family strokes; reviewed formations: {folded}")


if __name__ == "__main__":
    main()
