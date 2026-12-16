"""Guardian assembly v1, stage 3 (tail): blender -b asm_stage2.blend --python tail.py -- <out.blend>
gd_tail: a clean tapered tube with a pointed tip on the sheet's curve (control points read from the sheet's back view for x,
the side view for y, z shared; side y registered on the model's lower-back surface: sheet back edge x_px 903 at z 0.95 =
model back y 0.062). Root embedded in the lower back at the belt (pelvis / spine_01 height), curling up beside his LEFT
shoulder to above shoulder height, tip hooking forward-down. Quads, 12 around, 44 rings (loops for a bone chain), UV u
around / v along. Material gd_tail: saturated jade (sheet tail colour), smooth, faint emission (energy tail)."""
import bpy, bmesh, sys, os, json, math
import numpy as np
from mathutils import Vector

OUT = sys.argv[sys.argv.index("--") + 1]; HERE = os.path.dirname(os.path.abspath(OUT))
SC = json.load(open(os.path.join(HERE, "sheet_colours.json")))
CP = [(0.000, 0.030, 0.872), (0.000, 0.072, 0.884), (0.034, 0.108, 0.953), (0.097, 0.152, 1.025), (0.168, 0.208, 1.081),
      (0.218, 0.246, 1.145), (0.244, 0.260, 1.206), (0.228, 0.244, 1.257), (0.182, 0.210, 1.273), (0.142, 0.172, 1.257),
      (0.122, 0.150, 1.232)]
P = [Vector(p) for p in CP]
def catmull(ps, n_per=24):
    out = []; ps = [ps[0] + (ps[0] - ps[1])] + ps + [ps[-1] + (ps[-1] - ps[-2])]
    for i in range(1, len(ps) - 2):
        p0, p1, p2, p3 = ps[i - 1], ps[i], ps[i + 1], ps[i + 2]
        for k in range(n_per):
            t = k / n_per; t2, t3 = t * t, t * t * t
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 + (-p0 + 3 * p1 - 3 * p2 + p3) * t3))
    out.append(ps[-2]); return out
dense = catmull(P); L = np.cumsum([0] + [(dense[i + 1] - dense[i]).length for i in range(len(dense) - 1)]); TOT = L[-1]
def at(s):
    d = s * TOT; i = min(np.searchsorted(L, d) - 1, len(dense) - 2); i = max(i, 0); f = (d - L[i]) / max(L[i + 1] - L[i], 1e-9)
    return dense[i].lerp(dense[i + 1], f)
NR, NA = 44, 12
def radius(s):
    r = 0.0280 * (1 - 0.25 * s)                  # thick, gentle taper, blunt rounded tip
    if s > 0.93: r *= math.sqrt(max(0.0, 1 - ((s - 0.93) / 0.07) ** 2))
    if s < 0.04: r *= 0.75 + 0.25 * math.sin(s / 0.04 * math.pi / 2)
    return max(r, 0.0)
ss = [i / NR for i in range(NR + 1)]; pts = [at(s) for s in ss]
tans = [(pts[min(i + 1, NR)] - pts[max(i - 1, 0)]).normalized() for i in range(NR + 1)]
nrm = tans[0].cross(Vector((1, 0, 0))).normalized(); frames = []
for t in tans:          # parallel transport
    nrm = (nrm - t * nrm.dot(t)).normalized(); frames.append((nrm.copy(), t.cross(nrm).normalized()))
bm = bmesh.new(); uvl = bm.loops.layers.uv.new("UVMap"); rings = []
for i, s in enumerate(ss[:-1]):
    n, b = frames[i]; r = radius(s)
    rings.append([bm.verts.new(pts[i] + (n * math.cos(2 * math.pi * k / NA) + b * math.sin(2 * math.pi * k / NA)) * r) for k in range(NA)])
tip = bm.verts.new(pts[-1])
root = bm.verts.new(pts[0] - tans[0] * 0.012)
for i in range(len(rings) - 1):
    for k in range(NA):
        k2 = (k + 1) % NA; f = bm.faces.new((rings[i][k], rings[i][k2], rings[i + 1][k2], rings[i + 1][k]))
        for lp, (u, v) in zip(f.loops, ((k, i), (k + 1, i), (k + 1, i + 1), (k, i + 1))): lp[uvl].uv = (u / NA, v / NR)
for k in range(NA):
    k2 = (k + 1) % NA; bm.faces.new((rings[-1][k], rings[-1][k2], tip)); bm.faces.new((rings[0][k2], rings[0][k], root))
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
me = bpy.data.meshes.new("gd_tail"); bm.to_mesh(me); bm.free()
for p in me.polygons: p.use_smooth = True
m = bpy.data.materials.new("gd_tail"); m.use_nodes = True; pr = m.node_tree.nodes["Principled BSDF"]
def lin(h): c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]; return tuple((x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4) for x in c) + (1,)
pr.inputs["Base Color"].default_value = lin("#1F8A45"); pr.inputs["Roughness"].default_value = 0.45
pr.inputs["Emission Color"].default_value = lin("#1F8A45"); pr.inputs["Emission Strength"].default_value = 0.05
me.materials.append(m)
o = bpy.data.objects.new("gd_tail", me); bpy.context.scene.collection.objects.link(o)
# report: root depth inside the body, clearance to the body / shoulder along the tail
from mathutils.bvhtree import BVHTree
body = bpy.data.objects["gd_body"]; bb = bmesh.new(); bb.from_mesh(body.data); bvh = BVHTree.FromBMesh(bb)
cl = []
for i, s in enumerate(ss):
    hit = bvh.find_nearest(pts[i]); cl.append(round((hit[3] - radius(s)) * 1000, 1) if hit[0] else None)
rep = {"length_m": round(TOT, 3), "rings": NR, "verts": len(me.vertices), "faces": len(me.polygons), "top_z": round(max(p.z for p in pts), 3),
       "surface_clearance_mm_along": cl[::4], "root": [round(x, 3) for x in pts[0]]}
json.dump(rep, open(os.path.join(HERE, "log_tail.json"), "w"), indent=1); print("TAIL", json.dumps(rep))
bpy.ops.wm.save_as_mainfile(filepath=OUT, compress=True)
