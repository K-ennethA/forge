"""vampwarrior_v10_capeprobe.py -- <spec.json> : diagnose where the cape sits inside the body (no edits).
spec: {"body": glb, "cape": glb, "out": abs dir, "H": .., "z0": .., "frame": frame.json}
Writes <out>/probe.json (clusters of inside cape verts: size, centroid/H, depth, bbox) + renders of the cape alone coloured
red = inside the body, orange = within 0.003 H, grey beyond; and the body + cape with the body in wire-ish dark grey."""
import bpy, bmesh, sys, os, json, math, numpy as np, mathutils
from mathutils.bvhtree import BVHTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vampwarrior_v10_common import import_glb
SP = json.load(open(sys.argv[sys.argv.index("--") + 1]))
H = SP["H"]; Z0 = SP["z0"]; OUT = SP["out"]; os.makedirs(OUT, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
bodies = import_glb(SP["body"])
bb = bmesh.new()
for o in bodies:
    t = bmesh.new(); t.from_mesh(o.data); t.transform(o.matrix_world); m = bpy.data.meshes.new("t"); t.to_mesh(m); bb.from_mesh(m); t.free()
bmesh.ops.remove_doubles(bb, verts=bb.verts, dist=1e-6); bb.normal_update()
bt = BVHTree.FromBMesh(bb)
cape = import_glb(SP["cape"])[0]
cape.data.transform(cape.matrix_world); cape.matrix_world.identity(); me = cape.data
V = np.empty(len(me.vertices) * 3); me.vertices.foreach_get("co", V); V = V.reshape(-1, 3)
DIRS = [mathutils.Vector(d).normalized() for d in ((0, 0, 1), (0.3, 0.2, 1), (1, 0.1, 0.05), (-1, 0.1, 0.05), (0.1, 1, 0.05), (0.1, -1, 0.05), (0.2, 0.1, -1))]


def parity(p):
    odd = 0
    for d in DIRS:
        o = mathutils.Vector(p); n = 0
        for _ in range(64):
            h = bt.ray_cast(o, d, 10.0)
            if h[0] is None:
                break
            n += 1; o = h[0] + d * 1e-6
        odd += n % 2
    return odd * 2 > len(DIRS)


sd = np.empty(len(V))
for i, p in enumerate(V):
    loc, n, idx, d = bt.find_nearest(mathutils.Vector(p)); s = (mathutils.Vector(p) - loc).dot(n)
    if s < 0 and not parity(p):
        s = 1
    sd[i] = d if s >= 0 else -d
ins = sd < 0
# clusters over cape edges
E = np.array([e.vertices[:] for e in me.edges])
par = np.arange(len(V))


def find(a):
    while par[a] != a:
        par[a] = par[par[a]]; a = par[a]
    return a


for a, b in E[ins[E[:, 0]] & ins[E[:, 1]]]:
    ra, rb = find(a), find(b)
    if ra != rb:
        par[ra] = rb
idx = np.nonzero(ins)[0]
roots = np.array([find(i) for i in idx])
cl = []
for r in np.unique(roots):
    m = idx[roots == r]; P = V[m]
    cl.append({"n": int(len(m)), "c_over_H": [round(float(P[:, 0].mean() / H), 3), round(float(P[:, 1].mean() / H), 3), round(float((P[:, 2].mean() - Z0) / H), 3)],
               "lo": [round(float(P[:, k].min() / H if k < 2 else (P[:, k].min() - Z0) / H), 3) for k in range(3)],
               "hi": [round(float(P[:, k].max() / H if k < 2 else (P[:, k].max() - Z0) / H), 3) for k in range(3)],
               "min_sd_over_H": round(float(sd[m].min() / H), 4)})
cl.sort(key=lambda c: -c["n"])
REP = {"n_cape": int(len(V)), "inside": int(ins.sum()), "below_0.003H": int((sd < 0.003 * H).sum()), "min_sd_over_H": float(sd.min() / H),
       "n_clusters": len(cl), "clusters": cl[:40]}
json.dump(REP, open(OUT + "/probe.json", "w"), indent=1)
print("PROBE", json.dumps({k: v for k, v in REP.items() if k != "clusters"}), json.dumps(cl[:12]))
np.save(OUT + "/sd.npy", sd)
# renders
col = np.tile([0.6, 0.6, 0.6, 1.0], (len(V), 1)); col[sd < 0.003 * H, :3] = (1, 0.5, 0); col[ins, :3] = (1, 0, 0)
at = me.color_attributes.new("heat", "FLOAT_COLOR", "POINT"); at.data.foreach_set("color", col.astype(np.float32).ravel()); me.color_attributes.active_color = at
for o in bodies:
    ca = o.data.color_attributes.new("heat", "FLOAT_COLOR", "POINT"); ca.data.foreach_set("color", np.tile([0.2, 0.25, 0.4, 1.0], len(o.data.vertices)).astype(np.float32))
    o.data.color_attributes.active_color = ca
sc = bpy.context.scene; sc.render.engine = "BLENDER_WORKBENCH"; sc.render.resolution_x = sc.render.resolution_y = 900
shd = sc.display.shading; shd.light = "STUDIO"; shd.color_type = "VERTEX"
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam; cam.data.lens = 70; cam.data.clip_start = 0.001
FR = json.load(open(SP["frame"])); blo, bhi = FR["body_lo"], FR["body_hi"]; BH = bhi[2] - blo[2]
VIEWS = SP.get("views", [["front", 0, 0.05, [0.5, 0.5, 0.72], 0.2], ["back", 180, 0.05, [0.5, 0.5, 0.72], 0.2], ["sideL", 90, 0.05, [0.5, 0.5, 0.72], 0.2],
                         ["sideR", -90, 0.05, [0.5, 0.5, 0.72], 0.2], ["top", 180, 1.2, [0.5, 0.5, 0.75], 0.2], ["below", 0, -1.2, [0.5, 0.5, 0.7], 0.2]])
for mode in ("cape", "both"):
    for o in bodies:
        o.hide_render = (mode == "cape")
    for name, az, el, c, rr in VIEWS:
        a = math.radians(az); d = mathutils.Vector((math.sin(a), -math.cos(a), el))
        ctr = mathutils.Vector([blo[i] + c[i] * (bhi[i] - blo[i]) for i in range(3)]); R = rr * BH
        cam.location = ctr + d.normalized() * R * 2.4; cam.rotation_euler = (ctr - cam.location).to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = "%s/%s_%s.png" % (OUT, mode, name); bpy.ops.render.render(write_still=True)
print("PROBE_DONE")
