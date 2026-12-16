"""Guardian clips vs the LOCKED civilian clips (service python -P, cwd rig_v1): body bones (every bone of the locked body clip that
is not a secondary chain) byte-identical; hair chains vs the locked secondary; tail bones present. -> clips/check_vs_locked.json"""
import json, numpy as np
L = "../../mateo_civilian/clips_v1/locked/"; out = {}
for g, b, s in (("idle_v5_g1", "idle_v5", "idle_v5_s1"), ("walk_v3_g1", "walk_v3", "walk_v3_s1"), ("run_v5_g1", "run_v5", "run_v5_s2")):
    G = np.load("clips/work/%s.npz" % g); Bd = np.load(L + b + ".npz"); S = np.load(L + "secondary/" + s + ".npz")
    gq = {str(n): G["q"][i] for i, n in enumerate(G["names"])}; bq = {str(n): Bd["q"][i] for i, n in enumerate(Bd["names"])}; sq = {str(n): S["q"][i] for i, n in enumerate(S["names"])}
    chains = ("hood", "string", "hair", "tail")
    body = [n for n in bq if not n.startswith(chains)]
    out[g] = {"body_bones": len(body), "body_max_abs_diff": float(max(np.abs(gq[n] - bq[n]).max() for n in body)),
              "pelvis_loc_max_abs_diff": float(np.abs(G["pelvis_loc"] - Bd["pelvis_loc"]).max()), "travel_equal": bool(np.array_equal(G["travel"], Bd["travel"])),
              "hair_max_abs_diff_vs_locked_secondary": float(max(np.abs(gq[n] - sq[n]).max() for n in sq if n.startswith("hair"))),
              "hood_strings_at_rest": bool(all(np.allclose(gq[n], [1, 0, 0, 0]) for n in gq if n.startswith(("hood", "string")))),
              "tail_bones": sorted(n for n in gq if n.startswith("tail")), "frames": int(G["q"].shape[1])}
json.dump(out, open("clips/check_vs_locked.json", "w"), indent=1); print(json.dumps(out, indent=1))
