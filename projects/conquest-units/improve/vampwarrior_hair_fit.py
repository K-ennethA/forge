"""vampwarrior_hair_fit.py -- <raw_hair.glb> <imgreg.json> <out_prefix>
Register a raw Pixal3D hair mesh onto the LOCKED head in the assembled v10 frame (uniform scale + translation, no rotation):
1. initial: the hair's bbox -> the hair silhouette's world bbox read from the hair-only sheets (imgreg.json, known cameras);
2. refine: grid search (scale, dx, dy, dz), score = hair-in-head share + uncovered-scalp share (scalp samples with no hair
   within GAP) + a small hair-in-body/cape share. The hair geometry itself is untouched.
Writes <out_prefix>_fit.json (matrix + metrics) and <out_prefix>_reg.glb (the hair in the v10 frame, textured)."""
import bpy, sys, os, json, math, itertools
import numpy as np, mathutils
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vampwarrior_hair_common import *

raw, regf, pref = sys.argv[sys.argv.index("--") + 1:]
IR = json.load(open(regf))
bpy.ops.wm.read_factory_settings(use_empty=True)
v10 = bl_import(V10)
head = [o for o in v10 if "head" in o.name][0]; body = [o for o in v10 if "body" in o.name][0]; cape = [o for o in v10 if "cape" in o.name][0]
hbvh, hbm = bl_bvh([head]); bbvh, _ = bl_bvh([body]); cbvh, _ = bl_bvh([cape])
hair = bl_import(raw)
for o in hair:
    bl_bake_world(o)
if len(hair) > 1:
    bpy.ops.object.select_all(action="DESELECT")
    for o in hair: o.select_set(True)
    bpy.context.view_layer.objects.active = hair[0]; bpy.ops.object.join()
hair = hair[0]; hair.name = "vw_hair"
HV = np.array([v.co[:] for v in hair.data.vertices])
rawbvh, _ = bl_bvh([hair])
lo, hi = HV.min(0), HV.max(0)
print("RAW bbox", lo.round(4).tolist(), hi.round(4).tolist(), "verts", len(HV), "tris", sum(len(p.vertices) - 2 for p in hair.data.polygons))

# 1. initial from the sheets
s0 = (IR["z_top"] - IR["z_bot"]) / (hi[2] - lo[2])
t0 = np.array([(IR["x0"] + IR["x1"]) / 2 - s0 * (lo[0] + hi[0]) / 2,
               (IR["y0"] + IR["y1"]) / 2 - s0 * (lo[1] + hi[1]) / 2,
               IR["z_top"] - s0 * hi[2]])
print("INIT s", s0, "t", t0.round(4).tolist(), "xy ratio check", ((hi[0] - lo[0]) * s0) / (IR["x1"] - IR["x0"]), ((hi[1] - lo[1]) * s0) / (IR["y1"] - IR["y0"]))

# scalp samples: head verts on the cranium (above the brows) and the back of the skull, not the face or ears
HW = np.array([head.matrix_world @ v.co for v in head.data.vertices])
HN = np.array([(head.matrix_world.to_3x3() @ v.normal).normalized() for v in head.data.vertices])
ztop = HW[:, 2].max()
scalp = ((HW[:, 2] > ztop - 0.030) | ((HW[:, 1] > 0.0) & (HW[:, 2] > ztop - 0.085) & (np.abs(HW[:, 0]) < 0.036))) & (HN[:, 1] > -0.35)
SC = HW[scalp][::max(1, scalp.sum() // 2500)]
rng = np.random.default_rng(0)
HS = HV[rng.choice(len(HV), min(6000, len(HV)), replace=False)]
GAP = 0.004


def inside(bvh, P, tol):
    n = 0
    for p in P:
        r = bvh.find_nearest(mathutils.Vector(p))
        if r[0] is not None and (mathutils.Vector(p) - r[0]).dot(r[1]) < -tol and (mathutils.Vector(p) - r[0]).length < 0.03:
            n += 1
    return n / len(P)


def uncovered(s, t):
    n = 0; gaps = []
    for p in SC:
        q = (p - t) / s
        r = rawbvh.find_nearest(mathutils.Vector(q))
        d = (r[3] * s) if r[0] is not None else 1.0
        gaps.append(d); n += d > GAP
    return n / len(SC), float(np.percentile(gaps, 90))


def score(s, t):
    W = HS * s + t
    ph = inside(hbvh, W, 0.0008)
    un, g90 = uncovered(s, t)
    return 3.0 * ph + un, dict(head_in=ph, scalp_uncovered=un, scalp_gap_p90=g90)


best = None
for it, (fs, step) in enumerate(((0.06, 0.006), (0.02, 0.002))):
    c_s, c_t = (s0, t0) if best is None else (best[1], best[2])
    for f in (np.linspace(1 - fs, 1 + fs, 5)):
        s = c_s * f
        for dx, dy, dz in itertools.product((-step, 0, step) if it else (0,), np.linspace(-2 * step, 2 * step, 5), np.linspace(-2 * step, 2 * step, 5)):
            t = c_t + np.array([dx, dy, dz]) + (hi * c_s + c_t - hi * s - c_t) * np.array([0, 0, 1]) * 0  # scale about origin
            # keep the crown top fixed while scaling: z top stays at c_t + hi*c_s
            t = t.copy(); t[2] = (c_t[2] + hi[2] * c_s) - hi[2] * s + dz
            sc_, m = score(s, t)
            if best is None or sc_ < best[0]:
                best = (sc_, s, t, m)
    print("ITER", it, best[0], best[1], best[2].round(4).tolist(), best[3], flush=True)

sc_, s, t, m = best
W = HV * s + t
m["body_in"] = inside(bbvh, W[::20], 0.001)
m["cape_in"] = inside(cbvh, W[::20], 0.001)
M = mathutils.Matrix.Translation(mathutils.Vector(t.tolist())) @ mathutils.Matrix.Scale(s, 4)
hair.data.transform(M)
res = dict(raw=raw, matrix=[list(r) for r in M], scale=s, t=t.tolist(), init=dict(s=s0, t=t0.tolist()), metrics=m,
           bbox=[W.min(0).tolist(), W.max(0).tolist()], verts=len(HV), tris=sum(len(p.vertices) - 2 for p in hair.data.polygons))
jdump(res, pref + "_fit.json")
for o in list(bpy.data.objects):
    if o is not hair:
        bpy.data.objects.remove(o, do_unlink=True)
bpy.ops.export_scene.gltf(filepath=pref + "_reg.glb", export_format="GLB", use_selection=False)
print("FIT", json.dumps(res))
