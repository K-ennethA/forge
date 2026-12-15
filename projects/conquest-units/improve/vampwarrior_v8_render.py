# vampwarrior v8 renders (Blender, factory): the assembled blend -> workbench ortho stills.
#   blender -b <blend> --factory-startup --python vampwarrior_v8_render.py -- <out_prefix> <mode> <views csv> [res]
# mode: clay | flat (palette material colours) | wire (clay + dark wireframe) ; views: front, side (her left), back,
#   q34 (3/4 front-left), side_r, neck_front, neck_side, neck_q34, neck_back (neck/collar close-ups)
# The camera frames the whole model (same ortho scale for every view) so views compare 1:1.
import bpy, sys, math
import numpy as np
from mathutils import Vector

a = sys.argv[sys.argv.index("--") + 1:]
out, mode, views = a[0], a[1], a[2].split(",")
res = int(a[3]) if len(a) > 3 else 1200
hide = a[4].split("=", 1)[1].split(",") if len(a) > 4 and a[4].startswith("hide=") else []
sc = bpy.context.scene
for o in list(sc.objects):                       # hide=<prefix,..>: e.g. the collar, to inspect the neck join itself
    if o.type == "MESH" and any(o.name.startswith(h) for h in hide):
        bpy.data.objects.remove(o)
obs = [o for o in sc.objects if o.type == "MESH"]
dg = bpy.context.evaluated_depsgraph_get()
P = []
for o in obs:
    e = o.evaluated_get(dg); m = e.to_mesh()
    mw = np.array(o.matrix_world)
    co = np.empty(len(m.vertices) * 3); m.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
    P.append(co @ mw[:3, :3].T + mw[:3, 3]); e.to_mesh_clear()
P = np.vstack(P)
lo, hi = P.min(0), P.max(0)
sc.render.engine = "BLENDER_WORKBENCH"
sh = sc.display.shading
sh.light = "STUDIO"
sh.show_cavity = True; sh.cavity_type = "BOTH"; sh.cavity_ridge_factor = 0.6; sh.cavity_valley_factor = 0.8
sh.show_object_outline = mode != "clay"
sh.object_outline_color = (0.05, 0.05, 0.05)
if mode == "clay":
    sh.color_type = "SINGLE"; sh.single_color = (0.74, 0.72, 0.70)
else:
    sh.color_type = "MATERIAL"
if mode == "wire":
    sh.color_type = "SINGLE"; sh.single_color = (0.78, 0.77, 0.75)
    wm = bpy.data.materials.new("wire"); wm.diffuse_color = (0.05, 0.05, 0.06, 1)
    for o in obs:
        c = o.copy(); c.data = o.data.copy(); sc.collection.objects.link(c)
        mo = c.modifiers.new("wf", "WIREFRAME"); mo.thickness = 0.004; mo.use_replace = True
        # wire copy draws dark via object colour
        c.color = (0.04, 0.04, 0.05, 1)
    sh.color_type = "OBJECT"
    for o in obs:
        o.color = (0.78, 0.77, 0.75, 1)
sc.display.render_aa = "16"
sc.render.resolution_x = res; sc.render.resolution_y = res
sc.world = bpy.data.worlds.new("w"); sc.world.color = (0.20, 0.20, 0.21)
sc.view_settings.view_transform = "Standard"
cam_d = bpy.data.cameras.new("cam"); cam_d.type = "ORTHO"; cam_d.clip_end = 400
cam = bpy.data.objects.new("cam", cam_d); sc.collection.objects.link(cam); sc.camera = cam
c = (lo + hi) / 2
H = float(hi[2] - lo[2]) * 1.05
DIRS = {"front": (0, -1, 0), "back": (0, 1, 0), "side": (1, 0, 0), "side_r": (-1, 0, 0),
        "q34": (math.sin(math.radians(35)), -math.cos(math.radians(35)), 0),
        "q34b": (math.sin(math.radians(145)), -math.cos(math.radians(145)), 0)}
for v in views:
    if v.startswith("z-"):              # z-<dir>-<zfrac>-<sfrac>: a zoom (centre height fraction, ortho fraction)
        _, dn, zf, sf = v.split("-")
        d = Vector(DIRS[dn]).normalized()
        tgt = Vector((0.0, float(c[1]), lo[2] + float(zf) * (hi[2] - lo[2]))); cam_d.ortho_scale = float(sf) * H
    elif v.startswith("neck_"):
        d = Vector(DIRS[v[5:]]).normalized()
        tgt = Vector((0.0, float(c[1]), lo[2] + 0.84 * (hi[2] - lo[2]))); cam_d.ortho_scale = 0.26 * H
    else:
        d = Vector(DIRS[v]).normalized()
        tgt = Vector((0.0, float(c[1]), float(c[2]))); cam_d.ortho_scale = H
    cam.location = tgt + d * 100.0
    cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
    sc.render.filepath = "%s_%s_%s.png" % (out, mode, v)
    bpy.ops.render.render(write_still=True)
print("RENDER done", out, mode, views)
