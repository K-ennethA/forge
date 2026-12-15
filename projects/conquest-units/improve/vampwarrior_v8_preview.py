# vampwarrior v8 quick preview (Blender, factory): npz meshes -> workbench ortho stills.
#   blender -b --factory-startup --python vampwarrior_v8_preview.py -- <out_prefix> <views csv> <res> <mesh.npz>[@key|@*] ...
# Each npz has V (n,3), F (m,3|4 int) and optionally FCOL (m,3 floats 0..1) -> flat colour per face, else clay.
# views: front, back, side (her left, viewed from +x), side_r, q34 (3/4 from her front-left), top_head, closeup_neck
import bpy, sys, os, math
import numpy as np
from mathutils import Vector, Euler

a = sys.argv[sys.argv.index("--") + 1:]
out, views, res = a[0], a[1].split(","), int(a[2])
items = a[3:]
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
lo, hi = np.array([1e9] * 3), np.array([-1e9] * 3)
for it in items:
    p, _, pref = it.partition("@")
    Z = np.load(p, allow_pickle=True)
    keys = [pref] if pref else [""]
    if pref == "*":
        keys = sorted({k[:-2] for k in Z.files if k.endswith("_V")})
    for k in keys:
        kV, kF, kC = (k + "_V", k + "_F", k + "_FCOL") if k else ("V", "F", "FCOL")
        V = Z[kV]; F = Z[kF]
        me = bpy.data.meshes.new(k or os.path.basename(p))
        me.from_pydata(V.tolist(), [], [list(map(int, f)) for f in F])
        me.update()
        if kC in Z.files:
            col = me.color_attributes.new("col", "FLOAT_COLOR", "CORNER")
            fc = np.asarray(Z[kC], np.float32)
            lt = np.array([len(f) for f in F])
            cc = np.repeat(fc, lt, axis=0)
            cc = np.concatenate([cc, np.ones((len(cc), 1), np.float32)], 1)
            col.data.foreach_set("color", cc.ravel()); me.color_attributes.active_color = col
        ob = bpy.data.objects.new(me.name, me); sc.collection.objects.link(ob)
        for poly in me.polygons:
            poly.use_smooth = True
        lo = np.minimum(lo, V.min(0)); hi = np.maximum(hi, V.max(0))
sc.render.engine = "BLENDER_WORKBENCH"
sh = sc.display.shading
sh.light = "STUDIO"; sh.color_type = "VERTEX" if any(len(o.data.color_attributes) for o in sc.objects if o.type == "MESH") else "SINGLE"
sh.single_color = (0.72, 0.72, 0.72)
sh.show_cavity = True; sh.cavity_type = "WORLD"
sc.display.render_aa = "8"
sc.render.resolution_x = res; sc.render.resolution_y = res
sc.render.film_transparent = False
sc.world = bpy.data.worlds.new("w"); sc.world.color = (0.16, 0.16, 0.16)
sc.view_settings.view_transform = "Standard"
cam_d = bpy.data.cameras.new("cam"); cam_d.type = "ORTHO"
cam = bpy.data.objects.new("cam", cam_d); sc.collection.objects.link(cam); sc.camera = cam
c = (lo + hi) / 2; H = float((hi - lo).max()) * 1.06
DIRS = {"front": (0, -1, 0), "back": (0, 1, 0), "side": (1, 0, 0), "side_r": (-1, 0, 0),
        "q34": (math.sin(math.radians(35)), -math.cos(math.radians(35)), 0)}
for v in views:
    zoom = None
    if v.startswith("neck_"):           # neck close-up: neck_front / neck_side / neck_back / neck_q34
        d = DIRS[v[5:]]; zoom = "neck"
    else:
        d = DIRS[v]
    d = Vector(d).normalized()
    if zoom == "neck":
        zc = lo[2] + 0.86 * (hi[2] - lo[2]); tgt = Vector((c[0], c[1], zc)); cam_d.ortho_scale = 0.22 * (hi[2] - lo[2])
    else:
        tgt = Vector(c.tolist()); cam_d.ortho_scale = H
    cam.location = tgt + d * 50.0
    cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
    cam_d.clip_end = 200.0
    sc.render.filepath = "%s_%s.png" % (out, v)
    bpy.ops.render.render(write_still=True)
print("PREVIEW done", out)
