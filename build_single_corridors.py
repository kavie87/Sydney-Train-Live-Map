"""Build the one-stroke display overlay from the surveyed, multi-lane overlay.

The source remains untouched. Route membership and junctions are preserved;
only an explicitly reviewed shared running-road alternative can be folded.
"""
import argparse
from collections import defaultdict
from heapq import heappop, heappush
import json
from pathlib import Path

from build_corridors import ORDER, length_of, metres
from build_service_corridors import PROFILE_KEYS, canonical, parallels, split_collinear, trace_paths
from colours import colour_of

ROOT = Path(__file__).resolve().parent
# Both paths have the same actual junctions. Individual running roads have
# different bridge/layer tags on this corridor; the infrastructure remains
# visible independently. Validated against the existing surveyed route data.
SHARED_FORMATIONS = [
    ("T1", "BMT", (150.773646, -33.761862), (151.016335, -33.835486), 75, "Western shared formation"),
    # T9 terminates at Hornsby on a different platform approach. The CCN
    # running road is the reviewed common service stroke; its nearest existing
    # vertex is 28 m from the T9 endpoint (no invented connecting segment).
    ("CCN", "T9", (151.097872, -33.711657), (151.098666, -33.701448),
     35, "Hornsby shared approach", (151.098751, -33.701691)),
]


def key(code):
    return (ORDER.index(code) if code in ORDER else len(ORDER), code)


def edges_of(features):
    graph = defaultdict(dict)
    for i, f in enumerate(features):
        p = f["properties"]
        profile = tuple(str(p.get(k, "")) for k in PROFILE_KEYS)
        points = canonical(f["geometry"]["coordinates"])
        for a, b in zip(points, points[1:]):
            graph[tuple(sorted((a, b)))].setdefault(profile, set()).add(i)
    return split_collinear(graph)


def route_graph(graph, features, code):
    result = defaultdict(set)
    for (a, b), profiles in graph.items():
        if any(code in features[i]["properties"]["service_ids"]
               for ids in profiles.values() for i in ids):
            result[a].add(b)
            result[b].add(a)
    return result


def shortest(graph, start, end):
    distance = {start: 0}
    previous = {}
    queue = [(0, start)]
    while queue:
        cost, node = heappop(queue)
        if cost != distance[node]:
            continue
        if node == end:
            path = [node]
            while path[-1] != start:
                path.append(previous[path[-1]])
            return path[::-1]
        for nxt in sorted(graph.get(node, ())):
            score = cost + metres(node, nxt)
            if score < distance.get(nxt, float("inf")):
                distance[nxt] = score
                previous[nxt] = node
                heappush(queue, (score, nxt))
    raise ValueError(f"Missing shared-formation path: {start}–{end}")


def path_edges(path):
    return [tuple(sorted(pair)) for pair in zip(path, path[1:])]


def fold_formation(graph, features, rule):
    primary, secondary, start, end, gap, name, *terminal = rule
    ref_graph = route_graph(graph, features, primary)
    old_graph = route_graph(graph, features, secondary)
    old_end = terminal[0] if terminal else end
    if terminal and (len(old_graph.get(old_end, ())) != 1 or metres(end, old_end) > 30):
        raise ValueError(f"Reviewed terminal no longer matches: {name}")
    ref, old = shortest(ref_graph, start, end), shortest(old_graph, start, old_end)
    if not parallels(ref, old, gap):
        raise ValueError(f"Reviewed formation no longer aligns: {name}")
    before, after = set(path_edges(old)), set(path_edges(ref))
    # Only fold a single unbranched alternative. Do not delete other services
    # or detach a turnout on the old road, even if they are nearby.
    old_only = before - after
    members = set()
    for edge in old_only:
        for ids in graph[edge].values():
            for i in ids:
                if features[i]["properties"]["service_ids"] != [secondary]:
                    raise ValueError(f"Another route uses the reviewed alternative: {name}")
                members.add(i)
    if any(len(old_graph[p]) != 2 for p in old[1:-1] if p not in ref_graph):
        raise ValueError(f"Branch on reviewed alternative: {name}")
    if not old_only:
        return 0
    # All secondary source features must refer to the same route IDs, so no
    # variant can accidentally gain extra geography after the fold.
    if len({tuple(features[i]["properties"]["route_ids"]) for i in members}) != 1:
        raise ValueError(f"Multiple route variants on reviewed alternative: {name}")
    for edge in after - before:
        for ids in graph[edge].values():
            ids.update(members)
    for edge in old_only:
        del graph[edge]
    return length_of(old)


def build(data, formations=SHARED_FORMATIONS):
    features = data["features"]
    graph = edges_of(features)
    group_by_code = {f["properties"]["line"]: f["properties"]["group"] for f in features}
    folded = {rule[5]: round(fold_formation(graph, features, rule), 1) for rule in formations}
    # Reduce every same-profile atomic edge to precisely one membership set.
    # Group neighbouring identical sections into paths, keeping all profiles.
    sections = defaultdict(set)
    metadata = {}
    for edge, profiles in graph.items():
        for profile, ids in profiles.items():
            props = [features[i]["properties"] for i in sorted(ids)]
            codes = sorted({c for p in props for c in p["service_ids"]}, key=key)
            routes = sorted({r for p in props for r in p.get("route_ids", [])})
            primary = codes[0]
            choice = next((p for p in props if p["line"] == primary), props[0])
            groups = sorted({group_by_code.get(c, choice["group"]) for c in codes})
            signature = (profile, tuple(codes), tuple(routes), tuple(groups), min(p.get("dash", 0) for p in props))
            sections[signature].add(edge)
            metadata[signature] = {
                "line": primary, "name": choice["name"], "group": choice["group"],
                "groups": ",".join(groups), "variant": choice["variant"],
                "color": colour_of("T1" if primary == "BMT" else primary), "service_ids": codes,
                "routes": ",".join(codes), "route_ids": routes,
                "slot": 0, "display_slot": 0, "lane": 0, "lanes": 1,
                "dash": signature[-1], **dict(zip(PROFILE_KEYS, profile)),
            }
    out = []
    for signature, edges in sorted(sections.items()):
        for path in trace_paths(edges):
            out.append({"type": "Feature", "properties": metadata[signature],
                        "geometry": {"type": "LineString", "coordinates": canonical(path)}})
    return {"type": "FeatureCollection", "features": out}, folded


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / "public/service-corridors.geojson")
    parser.add_argument("--output", type=Path, default=ROOT / "public/single-corridors.geojson")
    args = parser.parse_args()
    data, folded = build(json.loads(args.source.read_bytes()))
    args.output.write_text(json.dumps(data, separators=(",", ":")) + "\n")
    print(f"{len(data['features'])} single-stroke features; reviewed formations: {folded}")


if __name__ == "__main__":
    main()
