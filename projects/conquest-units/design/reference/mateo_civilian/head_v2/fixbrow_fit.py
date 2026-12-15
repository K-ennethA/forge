"""Brow geometry fix v2 on g3u (artist 2026-12-15 "Fix brows first"): project the raised brow strips onto a smooth
forehead surface y = f(x, z) fitted (least squares, per side) to the skin around the brows. Only the brow faces' vertices
(+ a falloff ring) move, and only in depth (y); split seam vertices move together. Nothing else changes.
blender -b <in.blend> --python fixbrow_fit.py -- <out.blend>"""
import bpy, bmesh, sys, numpy as np
from mathutils import Vector
a = sys.argv[sys.argv.index("--") + 1:]; out = a[0]
o = [o for o in bpy.data.objects if o.type == "MESH"][0]; me = o.data; mw = o.matrix_world; M = np.array(mw)
tex = None
for n in o.active_material.node_tree.nodes:
    if n.type == "TEX_IMAGE" and n.outputs[0].links and n.outputs[0].links[0].to_socket.name == "Base Color": tex = n.image
W, H = tex.size; px = np.array(tex.pixels[:], dtype=np.float32).reshape(H, W, 4)
bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table(); uvl = bm.loops.layers.uv.active
Pl = np.array([v.co[:] for v in bm.verts]); Pw = Pl @ M[:3, :3].T + M[:3, 3]
core = set()
for f in bm.faces:
    c = mw @ f.calc_center_median()
    if not (0.006 < abs(c.x) < 0.095 and 0.181 < c.z < 0.218 and c.y < -0.05): continue
    u = sum((l[uvl].uv for l in f.loops), Vector((0, 0))) / len(f.loops)
    if px[int(u.y * (H - 1)) % H, int(u.x * (W - 1)) % W, :3].max() < 0.30: core.update(v.index for v in f.verts)
# position groups (split seams) + adjacency for the falloff rings
span = np.ptp(Pl, 0).max(); _, grp = np.unique(np.round(Pl / (span * 1e-6)).astype(np.int64), axis=0, return_inverse=True); grp = grp.ravel()
# core in world space: all verts within 1.2 mm (xz) of a core vert's footprint and in front -> includes the lip underside
C = Pw[list(core)]
wt = np.zeros(len(Pl))
front = (Pw[:, 1] < -0.05) & (Pw[:, 2] > 0.176) & (Pw[:, 2] < 0.225) & (np.abs(Pw[:, 0]) < 0.10)
cand = np.nonzero(front)[0]
from math import inf
dmin = np.full(len(cand), inf)
for k in range(0, len(C), 2000):
    blk = C[k:k + 2000, [0, 2]]
    d = np.sqrt(((Pw[cand][:, None, [0, 2]] - blk[None]) ** 2).sum(-1)).min(1); dmin = np.minimum(dmin, d)
R0, R1 = 0.0012, 0.0050   # full weight inside 1.2 mm of the brow footprint, falling to 0 at 5 mm
w = np.clip((R1 - dmin) / (R1 - R0), 0, 1); w = w * w * (3 - 2 * w); wt[cand] = w
Nw = np.array([v.normal[:] for v in bm.verts]) @ np.linalg.inv(M[:3, :3])
dall = np.full(len(Pl), inf); dall[cand] = dmin
sample = front & (dall > R1) & (dall < 0.010) & (Nw[:, 1] < -0.25 * np.linalg.norm(Nw, axis=1))
newy = Pw[:, 1].copy()
for side in (-1, 1):
    S = sample & (np.sign(Pw[:, 0]) == side); x, z, y = Pw[S, 0], Pw[S, 2], Pw[S, 1]
    def basis(x, z): return np.stack([np.ones_like(x), x, z, x * x, x * z, z * z, x ** 3, x * x * z, x * z * z, z ** 3], -1)
    keep = np.ones(len(x), bool)
    for it in range(6):   # robust: drop samples off the forehead sheet (eyeball, lid interior, the strip's own lip)
        coef, *_ = np.linalg.lstsq(basis(x[keep], z[keep]), y[keep], rcond=None)
        res = basis(x, z) @ coef - y; r = np.abs(res); keep = r < max(3 * np.median(r[keep]), 0.0004)
    print("BROW side", side, "samples", S.sum(), "kept", keep.sum(), "y range mm", np.round(np.percentile(y, [5, 50, 95]) * 1000, 1), "fit rms mm %.3f" % (np.sqrt((res[keep] ** 2).mean()) * 1000))
    T = (wt > 0) & (np.sign(Pw[:, 0]) == side)
    newy[T] = (1 - wt[T]) * Pw[T, 1] + wt[T] * (basis(Pw[T, 0], Pw[T, 2]) @ coef)
# groups move together: take the max-weight member's result
moved = np.nonzero(wt > 0)[0]
gbest = {}
for i in moved:
    g = grp[i]
    if g not in gbest or wt[i] > wt[gbest[g]]: gbest[g] = i
allm = np.nonzero(np.isin(grp, list(gbest)))[0]
Pw2 = Pw.copy()
for i in allm: Pw2[i, 1] = newy[gbest[grp[i]]]
dy = np.abs(Pw2[:, 1] - Pw[:, 1]); print("BROW moved", int((dy > 1e-6).sum()), "max mm %.2f mean(core) mm %.2f" % (dy.max() * 1000, dy[list(core)].mean() * 1000))
Minv = np.linalg.inv(M); Pl2 = Pw2 @ Minv[:3, :3].T + Minv[:3, 3]
for i in allm: bm.verts[i].co = Vector(Pl2[i])
bm.to_mesh(me); me.update(); bpy.ops.wm.save_as_mainfile(filepath=out)
