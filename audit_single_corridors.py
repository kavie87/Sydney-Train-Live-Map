"""Report shared-edge and default-colour-family overlap for all service members."""
import json
from pathlib import Path
from build_single_corridors import edges_of, route_graph
from audit_service_corridors import audit
from audit_network import components
from audit_service_terminals import check_terminals
from build_corridors import length_of
from colours import colour_of

ROOT=Path(__file__).resolve().parent


def main():
    original=json.loads((ROOT/"public/service-corridors.geojson").read_bytes())
    revised=json.loads((ROOT/"public/single-corridors.geojson").read_bytes())
    old,new=original["features"],revised["features"]
    before,after=edges_of(old),edges_of(new)
    family=[]
    for f in new:
        p=f["properties"]
        groups={}
        for code in p["service_ids"]:
            color=colour_of("T1" if code=="BMT" else code)
            groups.setdefault(color,[]).append(code)
        for color,codes in groups.items():
            family.append({**f,"properties":{**p,"line":codes[0],"routes":",".join(codes),"color":color}})
    def coincident(g):
        return sum(len(ids)>1 for ps in g.values() for ids in ps.values())
    def codes(fs):
        return {c for f in fs for c in f["properties"]["service_ids"]}
    def route_stats(graph,fs,code):
        g=route_graph(graph,fs,code)
        return {"components":len(list(components(g))),
                "km":round(sum(length_of((a,b)) for a,ns in g.items() for b in ns if a<b)/1000,3)}
    stops=json.loads((ROOT/"data/stops.json").read_bytes())
    relations=json.loads((ROOT/"data/visual-rail-relations.json").read_bytes())
    prior=check_terminals(original,stops,relations)
    current=check_terminals(revised,stops,relations)
    print(json.dumps({"source_features":len(old),"display_features":len(new),
          "coincident_edges_before":coincident(before),"coincident_edges_after":coincident(after),
          "services":{code:{"before":route_stats(before,old,code),"after":route_stats(after,new,code)}
                      for code in sorted(codes(old)|codes(new))},
          "family_parallel_review":audit({"features":family}),
          "terminal_distances_before":prior,"terminal_distances_after":current},indent=2))


if __name__=="__main__":
    main()
