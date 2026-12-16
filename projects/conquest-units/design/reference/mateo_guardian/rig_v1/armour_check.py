"""Guardian rig v1 armour gate (blender -b guardian_rig_v1.blend --python armour_check.py -- <out.json>), clay-free numbers:
 shells  : every loose armour shell of gd_body (pauldron, vambraces, boot / knee shells, collar, soles) vs the main suit surface:
           max penetration (behind the nearest suit face, within 3 cm) of shell verts that were OUTSIDE at rest, per ROM pose;
 helm    : gd_helm + gd_helm_crest vs the collar shell at neck nod +-30, turn +-60 (and nod+turn): helm verts inside the collar
           (ray parity, closed shell) and min helm-collar distance;
 collar  : the collar's own number counts collar verts behind the suit's neck stub INSIDE the collar (hidden); judge it on the close-ups
 cuffs   : the vambrace cuff rims (lowest 10 mm of each vambrace shell) vs the glove surface: max rim-to-glove distance at
           wrist flex / ext / twist / elbow (a visible gap opens if it grows past the rest value)."""
import bpy, sys, json, math, numpy as np
from mathutils import Vector, Quaternion
from mathutils.bvhtree import BVHTree
OUT = sys.argv[sys.argv.index("--") + 1]
rig = bpy.data.objects["mateo_rig"]
for pb in rig.pose.bones: pb.rotation_mode = "QUATERNION"
q = lambda ax, d: Quaternion(ax, math.radians(d)); X, Y, Z = (1, 0, 0), (0, 1, 0), (0, 0, 1)
ROM = {"rest": {}, "shoulder_fwd90": {"upperarm_l": q(X, 90)}, "shoulder_back40": {"upperarm_l": q(X, -40)}, "shoulder_raise80": {"upperarm_l": q(Z, 80)},
       "elbow130": {"lowerarm_l": q(X, 130)}, "wrist_flex60": {"hand_l": q(X, 60)}, "wrist_ext50": {"hand_l": q(X, -50)},
       "forearm_twist60": {"lowerarm_twist_01_l": q(Y, 30), "hand_l": q(Y, 60)}, "forearm_twist-60": {"lowerarm_twist_01_l": q(Y, -30), "hand_l": q(Y, -60)},
       "hip_flex100": {"thigh_l": q(X, 100)}, "hip_ext25": {"thigh_l": q(X, -25)}, "hip_abd40": {"thigh_l": q(Z, 40)}, "knee120": {"calf_l": q(X, -120)},
       "spine_twist40": {"spine_01": q(Y, 13), "spine_02": q(Y, 13), "spine_03": q(Y, 14)}, "spine_bend40": {"spine_01": q(X, 13), "spine_02": q(X, 13), "spine_03": q(X, 14)},
       "neck_nod30": {"neck_01": q(X, 12), "head": q(X, 18)}, "neck_nod-30": {"neck_01": q(X, -12), "head": q(X, -18)},
       "neck_turn60": {"neck_01": q(Y, 25), "head": q(Y, 35)}, "neck_turn-60": {"neck_01": q(Y, -25), "head": q(Y, -35)},
       "nod30_turn60": {"neck_01": q(Y, 25) @ q(X, 12), "head": q(Y, 35) @ q(X, 18)}, "nod-30_turn-60": {"neck_01": q(Y, -25) @ q(X, -12), "head": q(Y, -35) @ q(X, -18)}}
body = bpy.data.objects["gd_body"]; me = body.data; nb = len(me.vertices)
E = np.empty(len(me.edges) * 2, np.int64); me.edges.foreach_get("vertices", E); E = E.reshape(-1, 2)
par = np.arange(nb)
def find(x):
    while par[x] != x: par[x] = par[par[x]]; x = par[x]
    return x
for a_, b_ in E:
    ra, rb = find(a_), find(b_)
    if ra != rb: par[ra] = rb
lab = np.array([find(i) for i in range(nb)]); u, c = np.unique(lab, return_counts=True); main = u[np.argmax(c)]
V0 = np.array([v.co[:] for v in me.vertices])
shells = {}
for k, n in zip(u, c):
    if k == main or n < 60: continue
    m = lab == k; cen = V0[m].mean(0)
    nm = ("collar" if cen[2] > 1.17 and abs(cen[0]) < 0.05 else "pauldron" if cen[2] > 1.08 else "vambrace" if cen[2] > 0.8 else "boot_knee" if cen[2] > 0.2 else "sole" if cen[2] < 0.2 else "piece")
    if nm == "vambrace" and n < 150: nm = "elbow_piece"
    key = "%s_%s" % (nm, "l" if cen[0] > 0.02 else "r" if cen[0] < -0.02 else "c")
    while key in shells: key += "+"
    shells[key] = np.where(m)[0]
me.calc_loop_triangles(); TRI = np.array([t.vertices[:] for t in me.loop_triangles]); tri_main = TRI[lab[TRI[:, 0]] == main]
def ev(o):
    dg = bpy.context.evaluated_depsgraph_get(); e = o.evaluated_get(dg); m = e.to_mesh(); m.calc_loop_triangles()
    Vv = [v.co.copy() for v in m.vertices]; T = [t.vertices[:] for t in m.loop_triangles]; e.to_mesh_clear(); return Vv, T
def signed(bvh, pts):
    out = np.full(len(pts), 1e9)
    for i, p in enumerate(pts):
        loc, nrm, idx, d = bvh.find_nearest(p, 0.05)
        if loc is not None: out[i] = -d if ((p - loc).dot(nrm) < 0 and d < 0.03) else d
    return out
def inside(bvh, p):
    n = 0; o = p.copy(); d = Vector((0.0123, 0.0217, 1.0)).normalized()
    for _ in range(50):
        loc, nrm, idx, dist = bvh.ray_cast(o, d)
        if loc is None: break
        n += 1; o = loc + d * 1e-5
    return n % 2 == 1
collar_idx = shells.get("collar_c"); helm = bpy.data.objects["gd_helm"]; crest = bpy.data.objects["gd_helm_crest"]; glv = bpy.data.objects["gd_gloves"]
vam = {s: shells["vambrace_" + s] for s in "lr" if "vambrace_" + s in shells}
rim = {s: idx[V0[idx, 2] < V0[idx, 2].min() + 0.010] for s, idx in vam.items()}
res = {"shells": {k: int(len(v)) for k, v in shells.items()}, "poses": {}}; REST = None
for pn, qs in ROM.items():
    for pb in rig.pose.bones: pb.rotation_quaternion = (1, 0, 0, 0)
    for b, qq in qs.items(): rig.pose.bones[b].rotation_quaternion = qq
    bpy.context.view_layer.update()
    BV, BT = ev(body); BVa = np.array([v[:] for v in BV]); bvh_main = BVHTree.FromPolygons(BV, tri_main.tolist())
    sd = {k: signed(bvh_main, [BV[i] for i in idx]) for k, idx in shells.items()}
    if REST is None: REST = sd
    r = {}
    for k in shells:
        ok = REST[k] > 0.001; pen = -np.minimum(sd[k][ok], 0)
        r[k] = {"max_pen_mm": round(float(pen.max()) * 1000, 1) if ok.any() else 0.0, "n_through": int((pen > 0.001).sum())}
    if pn.startswith(("neck", "nod", "rest")) and collar_idx is not None:
        ct = TRI[np.isin(TRI[:, 0], collar_idx) & np.isin(TRI[:, 1], collar_idx)]
        bvh_c = BVHTree.FromPolygons(BV, ct.tolist())
        HV, HT = ev(helm); CV, CT = ev(crest); hp = HV[::7] + CV[::3]
        n_in = sum(inside(bvh_c, p) for p in hp); dmin = min(bvh_c.find_nearest(p, 1.0)[3] for p in hp)
        r["helm_vs_collar"] = {"helm_pts_inside_collar": int(n_in), "sampled": len(hp), "min_dist_mm": round(dmin * 1000, 1)}
    if pn in ("rest", "wrist_flex60", "wrist_ext50", "forearm_twist60", "forearm_twist-60", "elbow130"):
        GV, GT = ev(glv); bvh_g = BVHTree.FromPolygons(GV, GT)
        r["cuff_rim_to_glove_max_mm"] = {s: round(max(bvh_g.find_nearest(BV[i], 1.0)[3] for i in idx) * 1000, 1) for s, idx in rim.items()}
    res["poses"][pn] = r
# summary
summ = {"shell_max_pen_mm": max((v["max_pen_mm"], p, k) for p, r in res["poses"].items() for k, v in r.items() if isinstance(v, dict) and "max_pen_mm" in v),
        "helm_inside_collar_max": max(r["helm_vs_collar"]["helm_pts_inside_collar"] for r in res["poses"].values() if "helm_vs_collar" in r),
        "helm_collar_min_mm": min(r["helm_vs_collar"]["min_dist_mm"] for r in res["poses"].values() if "helm_vs_collar" in r),
        "cuff_gap_max_mm": max(max(r["cuff_rim_to_glove_max_mm"].values()) for r in res["poses"].values() if "cuff_rim_to_glove_max_mm" in r),
        "cuff_gap_rest_mm": max(res["poses"]["rest"]["cuff_rim_to_glove_max_mm"].values())}
res["summary"] = summ
json.dump(res, open(OUT, "w"), indent=1); print("ARMOUR", json.dumps(summ))
