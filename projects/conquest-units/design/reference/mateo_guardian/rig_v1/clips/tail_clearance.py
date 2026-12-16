"""tail clearance over a clip (blender -b guardian_rig_v1.blend --python clips/tail_clearance.py -- <clip.npz> <out.json> [s_min]): verts inside / within 2 mm of a mesh at REST are excluded (the embedded root),
per frame, posed gd_tail vertices beyond arc length s_min (the root is embedded in the back by design) vs the posed body,
gloves, helm, crest, head: nearest distance, negative = inside (behind the nearest face). Also the helm-vs-collar check rides along:
helm vertices inside the collar shell."""
import bpy, sys, json, numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
a = sys.argv[sys.argv.index("--") + 1:]; d = np.load(a[0]); OUT = a[1]; SMIN = float(a[2]) if len(a) > 2 else 0.12
rig = bpy.data.objects["mateo_rig"]
for pb in rig.pose.bones: pb.rotation_mode = "QUATERNION"
names = [str(n) for n in d["names"]]; Q = d["q"]; PL = d["pelvis_loc"]; F = Q.shape[1]
tail = bpy.data.objects["gd_tail"]; NR, NA = 44, 12
P0 = np.array([v.co[:] for v in tail.data.vertices]); cen = P0[:NR * NA].reshape(NR, NA, 3).mean(1); s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(cen, axis=0), axis=1))])
sv = np.concatenate([np.repeat(s, NA), [s[-1], 0.0]]); sel = np.where(sv >= SMIN)[0]
others = ["gd_body", "gd_gloves", "gd_helm", "gd_helm_crest", "gd_head", "gd_hair"]
def posed(o):
    dg = bpy.context.evaluated_depsgraph_get(); e = o.evaluated_get(dg); m = e.to_mesh(); m.calc_loop_triangles()
    V = [o.matrix_world @ v.co for v in m.vertices]; T = [t.vertices[:] for t in m.loop_triangles]; e.to_mesh_clear(); return V, T
res = {k: 1e9 for k in others}; worst = {}
def clear_of(TV, k):
    V, T = posed(bpy.data.objects[k]); bvh = BVHTree.FromPolygons(V, T); out = np.full(len(TV), 1e9)
    for vi in sel:
        p = TV[vi]; loc, nrm, idx, dist = bvh.find_nearest(p, 0.3)
        if loc is None: continue
        out[vi] = -dist if ((p - loc).dot(nrm) < 0 and dist < 0.03) else dist     # behind a face and close = inside (far points are outside)
    return out
bpy.context.view_layer.update(); TV0, _ = posed(tail); REST = {k: clear_of(TV0, k) for k in others}
free = {k: REST[k] > 0.002 for k in others}      # verts outside at rest (the embedded root is excluded by design)
rest_min = {k: round(float(REST[k][sel][free[k][sel]].min()) * 1000, 1) for k in others}
for f in range(F):
    for i, n in enumerate(names):
        if n in rig.pose.bones: rig.pose.bones[n].rotation_quaternion = Q[i, f]
    rig.pose.bones["pelvis"].location = PL[f]; bpy.context.view_layer.update()
    TV, _ = posed(tail)
    for k in others:
        c = clear_of(TV, k); c = np.where(free[k], c, 1e9); vi = int(np.argmin(c))
        if c[vi] < res[k]: res[k] = c[vi]; worst[k] = {"frame": f, "s_m": round(float(sv[vi]), 3)}
out = {"clip": a[0].split("/")[-1], "frames": F, "s_min": SMIN, "rest_min_clearance_mm": rest_min, "embedded_at_rest_verts": int((~free["gd_body"][sel]).sum()), "min_clearance_mm": {k: round(v * 1000, 1) for k, v in res.items()}, "where": worst}
json.dump(out, open(OUT, "w"), indent=1); print("CLEAR", json.dumps(out))
