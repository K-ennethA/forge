"""Mateo assembly v1: body s11 (raw Pixal3D, 1.60 m) + the approved head b6 + hair h56h, placed by the SHEET's landmarks
(eyes z 1.394, chin z 1.275 -> head scale 1.08; neck centred on the body neck). The body's own head, hair and neck skin
above the T-shirt neckline are cut away (the hoodie / hood kept, by colour). The head's neck below the jaw tapers into the
body neck (the only head change: the seam). blender -b <body.blend> --python assemble.py -- <hair_clean.blend> <out.blend>"""
import bpy, bmesh, sys, numpy as np, mathutils
a = sys.argv[sys.argv.index("--") + 1:]; HAIRBLEND, OUT = a[0], a[1]
S, TY = 1.08, -0.014
EYE_Z_HEAD, EYE_Z = 0.165, 1.394
TZ = EYE_Z - EYE_Z_HEAD * S
Z_CUT, Z_ALL = 1.190, 1.300
body = [o for o in bpy.data.objects if o.type == "MESH"][0]; body.name = "mateo_body"
with bpy.data.libraries.load(HAIRBLEND) as (src, dst): dst.objects = [n for n in src.objects if n.startswith("mateo_")]
T = mathutils.Matrix.Translation((0, TY, TZ)) @ mathutils.Matrix.Diagonal((S, S, S, 1))
for o in dst.objects:
    bpy.context.scene.collection.objects.link(o); o.data = o.data.copy(); o.data.transform(T @ o.matrix_world); o.matrix_world = mathutils.Matrix()
head = bpy.data.objects["mateo_head"]
# neck taper: head verts below the jaw (head-frame z < 0.045) pulled toward the neck axis so the bottom ring sits inside the
# body neck (factor 0.82 at the cut -> 1 at z 0.045); the face is untouched
zc0, zc1 = TZ, TZ + 0.045 * S; cy = TY + 0.009 * S
n_t = 0
for v in head.data.vertices:
    z = v.co.z
    if z < zc1:
        t = max(0.0, (z - zc0) / (zc1 - zc0)); f = 0.93 + 0.07 * (t * t * (3 - 2 * t))
        v.co.x *= f; v.co.y = cy + (v.co.y - cy) * f; n_t += 1
        # extend the neck down 1.8 cm into the T-shirt collar (the bottom 2.2 cm of neck stretched), so the cut ring hides
        zb = TZ + 0.022 * S
        if z < zb: v.co.z = z - 0.018 * (1 - (z - zc0) / (zb - zc0))
head.data.update(); print("TAPER verts", n_t)
# cut the body's head / hair / neck skin
me = body.data; M = body.matrix_world
tex = [n.image for n in body.active_material.node_tree.nodes if n.type == "TEX_IMAGE" and n.outputs[0].links and n.outputs[0].links[0].to_socket.name == "Base Color"][0]
W, H = tex.size; px = np.array(tex.pixels[:], np.float32).reshape(H, W, 4)
bm = bmesh.new(); bm.from_mesh(me); bm.faces.ensure_lookup_table(); uvl = bm.loops.layers.uv.active
import math
HT = [(-150, 1.228), (-135, 1.252), (-120, 1.268), (-105, 1.274), (-90, 1.280), (-75, 1.279), (-60, 1.281), (-45, 1.281), (-30, 1.281),
      (-15, 1.282), (0, 1.281), (15, 1.283), (30, 1.282), (45, 1.281), (60, 1.278), (75, 1.277), (90, 1.273), (105, 1.269), (120, 1.251), (135, 1.228)]
def hood_top(c):   # measured navy zmax around the neck axis (0 deg = back); the front opening is left to the colour rule
    a = math.degrees(math.atan2(c.x, c.y + 0.005))
    if a < -150 or a > 135: return 9.0
    for (a0, z0), (a1, z1) in zip(HT, HT[1:]):
        if a0 <= a <= a1: return z0 + (z1 - z0) * (a - a0) / (a1 - a0)
    return 9.0
skin_keep = set(); kill = []; nk = {"above": 0, "skin": 0, "hair": 0}
for f in bm.faces:
    c = M @ f.calc_center_median()
    if c.z <= Z_CUT or abs(c.x) > 0.20: continue
    if c.z > Z_ALL: kill.append(f); nk["above"] += 1; continue
    u = sum((l[uvl].uv for l in f.loops), mathutils.Vector((0, 0))) / len(f.loops)
    r, g, b = px[int(u.y * (H - 1)) % H, int(u.x * (W - 1)) % W, :3]; mx = max(r, g, b); s = (mx - min(r, g, b)) / max(mx, 1e-6)
    if r > g > b and s > 0.25 and mx > 0.35: kill.append(f); nk["skin"] += 1
    elif c.z > hood_top(c) + 0.003: kill.append(f); nk["hair"] += 1
    elif mx > 0.45 and s < 0.3 and c.z > 1.231 and math.hypot(c.x, c.y + 0.005) < 0.105: kill.append(f); nk["sliver"] = nk.get("sliver", 0) + 1
# leftovers of the old neck hidden in / hugging the new neck (inside the head mesh, or within 2 mm of its surface)
from mathutils.bvhtree import BVHTree
hbm = bmesh.new(); hbm.from_mesh(head.data); hbvh = BVHTree.FromBMesh(hbm); ks = set(kill); nk["inside"] = 0
for f in bm.faces:
    if f in ks: continue
    c = M @ f.calc_center_median()
    if not (1.19 < c.z < 1.32 and abs(c.x) < 0.10 and abs(c.y + 0.005) < 0.10): continue
    hit = hbvh.find_nearest(c)
    if hit[0] is None: continue
    if (c - hit[0]).dot(hit[1]) < 0 or hit[3] < 0.002: kill.append(f); nk["inside"] += 1
hbm.free()
bmesh.ops.delete(bm, geom=kill, context="FACES"); bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
# the new neck's base flares out to the collar: each low neck vert is pushed outward (horizontally from the neck axis)
# until 1 mm short of the body surface it would hit (T-shirt collar / hood inside), full below z 1.222, none above 1.245;
# so the neck itself fills the collar opening (no old skin left visible)
bm.faces.ensure_lookup_table(); bbm = bm.copy(); bbm.transform(M); bbvh = BVHTree.FromBMesh(bbm)
# collar radius per degree at z 1.222 (ray from the neck axis), median over +-12 deg then mean over +-6 deg
O = mathutils.Vector((0, cy, 1.222)); RC = np.full(360, np.nan)
for i in range(360):
    t = math.radians(i); d = mathutils.Vector((math.sin(t), math.cos(t), 0)); hit = bbvh.ray_cast(O + d * 0.03, d, 0.10)
    if hit[0] is not None: RC[i] = (hit[0] - O).length
ok = ~np.isnan(RC); RCf = np.interp(np.arange(360), np.arange(720)[np.tile(ok, 2)] - 0, np.tile(RC[ok], 2)) if ok.sum() > 10 else RC
RCm = np.array([np.median(np.take(RCf, range(i - 12, i + 13), mode="wrap")) for i in range(360)])
RCs = np.array([np.mean(np.take(RCm, range(i - 6, i + 7), mode="wrap")) for i in range(360)])
print("COLLAR r min %.3f max %.3f (raw hits %d)" % (RCs.min(), RCs.max(), ok.sum()))
nfl = 0; pushes = []
for v in head.data.vertices:
    z = v.co.z
    if z > 1.245: continue
    k = 1.0 if z < 1.222 else (1.245 - z) / 0.023; k = k * k * (3 - 2 * k)
    dx, dy = v.co.x, v.co.y - cy; r0 = math.hypot(dx, dy)
    if r0 < 1e-4: continue
    ang = math.degrees(math.atan2(dx, dy)) % 360; i0 = int(ang) % 360; fr = ang - int(ang)
    R = RCs[i0] * (1 - fr) + RCs[(i0 + 1) % 360] * fr - 0.002
    if R > r0:
        push = min(R - r0, 0.03) * k; v.co.x += dx / r0 * push; v.co.y += dy / r0 * push; nfl += 1; pushes.append(push)
bbm.free(); head.data.update(); nk["flare"] = nfl; nk["flare_max_mm"] = round(max(pushes) * 1000, 1) if pushes else 0
bm.to_mesh(me); bm.free(); me.update(); print("CUT", nk, "body tris", sum(len(p.vertices) - 2 for p in me.polygons))
for o in bpy.data.objects:
    if o.type == "MESH": print("OBJ", o.name, [round(x, 3) for x in o.dimensions], "zmin %.3f zmax %.3f" % (min((o.matrix_world @ v.co).z for v in o.data.vertices), max((o.matrix_world @ v.co).z for v in o.data.vertices)))
bpy.ops.wm.save_as_mainfile(filepath=OUT)
