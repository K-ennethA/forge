"""Brow geometry fix on g3u (artist 2026-12-15 "Fix brows first"): flatten the raised brow strips into the brow ridge.
Only vertices of the brow faces (dark texels in the brow box, above the eyelid line) + a 4-ring falloff move: weighted Laplacian
smoothing pulls the strip down to the surrounding surface. Nothing else on the face changes.
blender -b <in.blend> --python fixbrow_geo.py -- <out.blend> [iters=25]"""
import bpy, bmesh, sys, numpy as np
from mathutils import Vector
a = sys.argv[sys.argv.index("--") + 1:]; out = a[0]; IT = int(a[1]) if len(a) > 1 else 25
o = [o for o in bpy.data.objects if o.type == "MESH"][0]; me = o.data; mw = o.matrix_world; mwi = mw.inverted()
tex = None
for n in o.active_material.node_tree.nodes:
    if n.type == "TEX_IMAGE" and n.outputs[0].links and n.outputs[0].links[0].to_socket.name == "Base Color": tex = n.image
W, H = tex.size; px = np.array(tex.pixels[:], dtype=np.float32).reshape(H, W, 4)
bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table(); bm.faces.ensure_lookup_table()
uvl = bm.loops.layers.uv.active
core = set()
for f in bm.faces:
    c = mw @ f.calc_center_median()
    if not (0.006 < abs(c.x) < 0.095 and 0.181 < c.z < 0.218 and c.y < -0.05): continue
    u = sum((l[uvl].uv for l in f.loops), Vector((0, 0))) / len(f.loops)
    col = px[int(u.y * (H - 1)) % H, int(u.x * (W - 1)) % W, :3]
    if col.max() < 0.30:
        for v in f.verts: core.add(v.index)
# weld the brow region's split seams first (merge by distance, 0.3 mm), so the smoothed surface shades as one sheet
sc = mw.to_scale()[0]
reg = [v for v in bm.verts if (lambda c: 0.002 < abs(c.x) < 0.10 and 0.176 < c.z < 0.222 and c.y < -0.04)(mw @ v.co)]
nb0 = len(bm.verts)
if "weld" in a[2:]: bmesh.ops.remove_doubles(bm, verts=reg, dist=0.0003 / sc)
bm.verts.ensure_lookup_table(); bm.faces.ensure_lookup_table(); print("BROW welded", nb0 - len(bm.verts), "verts")
core = set()
for f in bm.faces:
    c = mw @ f.calc_center_median()
    if not (0.006 < abs(c.x) < 0.095 and 0.181 < c.z < 0.218 and c.y < -0.05): continue
    u = sum((l[uvl].uv for l in f.loops), Vector((0, 0))) / len(f.loops)
    col = px[int(u.y * (H - 1)) % H, int(u.x * (W - 1)) % W, :3]
    if col.max() < 0.30:
        for v in f.verts: core.add(v.index)
wt = {i: 1.0 for i in core}; ring = set(core); RINGS = 4
for r in range(1, RINGS + 1):
    nxt = set()
    for i in ring:
        for e in bm.verts[i].link_edges:
            j = e.other_vert(bm.verts[i]).index
            if j not in wt: nxt.add(j)
    for j in nxt: wt[j] = 1.0 - r / (RINGS + 1)
    ring = nxt
P = np.array([v.co[:] for v in bm.verts]); P0 = P.copy()
# weld split seam verts logically: one group per position; adjacency over groups
span = np.ptp(P, 0).max(); key = np.round(P / (span * 1e-6)).astype(np.int64)
_, grp = np.unique(key, axis=0, return_inverse=True); grp = grp.ravel(); G = grp.max() + 1
gw = np.zeros(G)
for i, x in wt.items(): gw[grp[i]] = max(gw[grp[i]], x)
gidx = np.nonzero(gw)[0]
gnb = {g: set() for g in gidx}
for i in wt:
    g = grp[i]
    for e in bm.verts[i].link_edges: gnb[g].add(grp[e.other_vert(bm.verts[i]).index])
for g in gidx: gnb[g].discard(g)
# any member of a group that touches the region must be found: collect all members of the region groups
members = {}
for i in range(len(P)):
    g = grp[i]
    if gw[g] > 0: members.setdefault(g, []).append(i)
for g, ms in members.items():
    for i in ms:
        for e in bm.verts[i].link_edges: gnb[g].add(grp[e.other_vert(bm.verts[i]).index])
    gnb[g].discard(g)
GP = np.zeros((G, 3)); np.add.at(GP, grp, P); GP /= np.bincount(grp, minlength=G)[:, None]
nbl = [np.array(sorted(gnb[g])) for g in gidx]; w = gw[gidx]
for _ in range(IT):
    L = np.array([GP[nb].mean(0) for nb in nbl]) - GP[gidx]
    GP[gidx] += 0.5 * w[:, None] * L
idx = np.array([i for g in gidx for i in members[g]])
P[idx] = GP[grp[idx]]
w = gw[grp[idx]]
d = np.linalg.norm((P - P0)[idx], axis=1) * mw.to_scale()[0]
print("BROW core verts", len(core), "moved verts", len(idx), "max move mm %.2f mean core mm %.2f" % (d.max() * 1000, d[w == 1].mean() * 1000))
for i in idx: bm.verts[i].co = Vector(P[i])
bm.to_mesh(me); me.update()
vg = o.vertex_groups.new(name="brow_fix"); 
for i in idx: vg.add([int(i)], float(gw[grp[i]]), "REPLACE")
bpy.ops.wm.save_as_mainfile(filepath=out)
