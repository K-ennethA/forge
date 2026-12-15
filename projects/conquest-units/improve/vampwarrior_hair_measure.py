"""vampwarrior_hair_measure.py -- <hair.glb> <out.json> [extra.glb ...]
Rest-pose numbers for a hair part in the v10 frame (with the assembled v10 head / body / cape):
- penetration: hair verts inside the head / body / cape (signed distance < -0.3 mm to the nearest surface, within 3 cm), max depth;
- bald gaps: cranium scalp samples (above the brow band and the back of the skull, not the face or ears) from which a ray
  along the scalp normal escapes without hitting hair (or an extra part such as the inner cap) = visible scalp;
- floating: per scalp sample the distance to the nearest hair surface (p50 / p90; the crown layer thickness);
- tris, open edges, loose parts."""
import bpy, bmesh, sys, os, json
import numpy as np, mathutils
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vampwarrior_hair_common import *

a = sys.argv[sys.argv.index("--") + 1:]
src, outp = a[0], a[1]; extra = a[2:]
bpy.ops.wm.read_factory_settings(use_empty=True)
v10 = bl_import(V10)
head = [o for o in v10 if "head" in o.name][0]; body = [o for o in v10 if "body" in o.name][0]; cape = [o for o in v10 if "cape" in o.name][0]
hair = bl_import(src)
ex = [o for g in extra for o in bl_import(g)]
hb, hbm = bl_bvh(hair); cov, _ = bl_bvh(hair + ex)
bmesh.ops.remove_doubles(hbm, verts=hbm.verts, dist=1e-6); hbm.verts.index_update(); hbm.edges.index_update()
R = {"src": src, "extra": extra}
P = np.concatenate([np.array([o.matrix_world @ v.co for v in o.data.vertices]) for o in hair])
R["tris"] = int(sum(len(p.vertices) - 2 for o in hair for p in o.data.polygons))
R["open_edges"] = int(sum(1 for e in hbm.edges if len(e.link_faces) == 1))
R["loose_parts"] = int(len(set()) if False else 0)
# loose parts via union-find on bm
parent = list(range(len(hbm.verts)))
def find(x):
    while parent[x] != x:
        parent[x] = parent[parent[x]]; x = parent[x]
    return x
for e in hbm.edges:
    i, j = find(e.verts[0].index), find(e.verts[1].index)
    if i != j: parent[i] = j
R["loose_parts"] = len(set(find(v.index) for v in hbm.verts))
pen = {}
# head: nearest-surface signed distance (closed skull); body + cape: the finish's union exit test along its exit-direction field
hbvh0, _ = bl_bvh([head]); n = 0; mx = 0.0
for p in P:
    r = hbvh0.find_nearest(mathutils.Vector(p))
    if r[0] is None or r[3] > 0.03: continue
    sd = (mathutils.Vector(p) - r[0]).dot(r[1])
    if sd < -0.0003: n += 1; mx = max(mx, -sd)
pen["head"] = dict(verts_inside=n, share=n / len(P), max_depth=mx, max_depth_pct_body_h=100 * mx / 0.986)
union, _ = bl_bvh([body, cape]); Z_SH, Y_MID = 0.335, -0.005
def ss(a, b, x):
    t = min(1.0, max(0.0, (x - a) / (b - a))); return t * t * (3 - 2 * t)
n = 0; mx = 0.0
for p in P:
    wx = ss(Z_SH - 0.05, Z_SH + 0.01, p[2]); wz = 0.7 * ss(Z_SH - 0.02, Z_SH + 0.04, p[2])
    hh = mathutils.Vector((p[0] * wx, p[1] - Y_MID, 0.0)); hh = hh.normalized() if hh.length > 1e-6 else mathutils.Vector((0, 1, 0))
    d = (hh * (1 - wz) + mathutils.Vector((0, 0, 1)) * wz).normalized(); v = mathutils.Vector(p)
    h = union.ray_cast(v + d * 3.0, -d, 6.0)[0]
    if h is not None and (h - v).dot(d) > 0.0003: n += 1; mx = max(mx, (h - v).dot(d))
pen["body_cape"] = dict(verts_inside=n, share=n / len(P), max_depth=mx, max_depth_pct_body_h=100 * mx / 0.986)
# plain nearest-surface check against the body alone too (collar / shoulders)
bb, _ = bl_bvh([body]); n = 0; mx = 0.0
for p in P:
    r = bb.find_nearest(mathutils.Vector(p))
    if r[0] is None or r[3] > 0.03: continue
    sd = (mathutils.Vector(p) - r[0]).dot(r[1])
    if sd < -0.0003: n += 1; mx = max(mx, -sd)
pen["body_nearest"] = dict(verts_inside=n, share=n / len(P), max_depth=mx)
R["penetration"] = pen
HW = np.array([head.matrix_world @ v.co for v in head.data.vertices])
HN = np.array([(head.matrix_world.to_3x3() @ v.normal).normalized() for v in head.data.vertices])
ztop = HW[:, 2].max(); hc = (HW.min(0) + HW.max(0)) / 2
crown = (HW[:, 2] > ztop - 0.030) & ~((HW[:, 1] < hc[1] - 0.025) & (HW[:, 2] < ztop - 0.012))   # top of the skull minus the forehead strip
back = (HW[:, 1] > hc[1] + 0.015) & (HW[:, 2] > ztop - 0.085) & (np.abs(HW[:, 0]) < 0.034)
sel = (crown | back) & (HN[:, 1] > -0.35)
S = HW[sel]; SN = HN[sel]
vis = 0; gaps = []; VIS = []
for p, n in zip(S, SN):
    o = mathutils.Vector(p) + mathutils.Vector(n) * 1e-4
    if cov.ray_cast(o, mathutils.Vector(n), 2.0)[0] is None: vis += 1; VIS.append([round(float(x), 4) for x in p])
    gaps.append(hb.find_nearest(mathutils.Vector(p))[3])
R["scalp_visible_points"] = VIS
R["scalp"] = dict(samples=int(len(S)), visible_scalp_share=vis / len(S), gap_p50=float(np.percentile(gaps, 50)), gap_p90=float(np.percentile(gaps, 90)),
                  gap_p90_pct_head_h=100 * float(np.percentile(gaps, 90)) / float(HW[:, 2].max() - HW[:, 2].min()))
jdump(R, outp)
print("MEASURE", json.dumps(R))
