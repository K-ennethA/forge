"""metrics vs the civilian v2b (service python -P): met_cmp.py <guardian metrics.json> [civ metrics.json]
bad area (crushed / stretched / flipped tris, mm^2) per ROM pose: Guardian body+gloves vs civilian mt_body; head copies separately."""
import json, sys
G = json.load(open(sys.argv[1])); Cf = sys.argv[2] if len(sys.argv) > 2 else "../../mateo_civilian/rig_v1/work/metrics_v2final.json"; Cv = json.load(open(Cf))
out = {}
for p in G:
    g = sum(G[p][k]["bad_area_mm2"] for k in G[p] if k in ("gd_body", "gd_gloves")); c = Cv[p]["mt_body"]["bad_area_mm2"]
    out[p] = {"guardian_mm2": round(g, 1), "civ_mm2": c, "ratio": round(g / c, 2) if c > 0 else None, "flag_worse_25pct": bool(g > 1.25 * c + 5),
              "g_z": [G[p][k]["bad_z_range"] for k in ("gd_body", "gd_gloves")], "head_g": G[p].get("gd_head", {}).get("bad_area_mm2"), "head_c": Cv[p].get("mt_head", {}).get("bad_area_mm2"),
              "tail": G[p].get("gd_tail", {}).get("bad_area_mm2")}
for p, r in out.items(): print("%-16s G %8.1f  C %8.1f  ratio %s %s  head %s/%s tail %s  z %s" % (p, r["guardian_mm2"], r["civ_mm2"], r["ratio"], "WORSE" if r["flag_worse_25pct"] else "", r["head_g"], r["head_c"], r["tail"], r["g_z"]))
json.dump(out, open(sys.argv[1].replace(".json", "_vs_civ.json"), "w"), indent=1)
