"""Sheet-framed orthographic views (front / side from his left / back) at the sheet's pixel scale (826 px = 1.60 m,
floor at row 846, 887 px tall) with the probe's studio lights. blender -b <blend> --python show_render.py -- <out_prefix> [clay]"""
import bpy, sys, math
from mathutils import Vector
a = sys.argv[sys.argv.index("--") + 1:]; OUT = a[0]; CLAY = "clay" in a[1:]
PPM = 826 / 1.60; W, H = 440, 887; ZC = (846 - H / 2) / PPM
sc = bpy.context.scene; sc.render.engine = "BLENDER_EEVEE"; sc.render.resolution_x = W; sc.render.resolution_y = H
sc.view_settings.view_transform = "AgX"; sc.view_settings.exposure = -0.5
w = bpy.data.worlds.new("pw"); sc.world = w; w.use_nodes = True; w.node_tree.nodes["Background"].inputs[0].default_value = (0.18, 0.18, 0.18, 1)
def dirv(az, el): a_, e_ = math.radians(az), math.radians(el); return Vector((math.sin(a_) * math.cos(e_), -math.cos(a_) * math.cos(e_), math.sin(e_)))
def look(o, t): o.rotation_euler = (t - o.location).to_track_quat("-Z", "Y").to_euler()
for n, e, az, el, s in (("k", 260, 35, 30, 1.5), ("f", 55, -50, 10, 2.0), ("r", 220, 160, 35, 1.0)):
    d = bpy.data.lights.new(n, "AREA"); d.energy = e; d.size = s; o = bpy.data.objects.new(n, d); sc.collection.objects.link(o); o.location = Vector((0, 0, 0.9)) + dirv(az, el) * 3; look(o, Vector((0, 0, 0.9)))
if CLAY:
    m = bpy.data.materials.new("clay"); m.use_nodes = True; m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.5, 0.5, 0.5, 1)
    for o in sc.objects:
        if o.type == "MESH":
            for s_ in o.material_slots: s_.material = m
cd = bpy.data.cameras.new("pc"); cd.type = "ORTHO"; cd.ortho_scale = H / PPM; cam = bpy.data.objects.new("pc", cd); sc.collection.objects.link(cam); sc.camera = cam
for name, az in (("front", 0), ("side", 90), ("back", 180)):
    T = Vector((0, 0, ZC)); cam.location = T + dirv(az, 0) * 4; look(cam, T)
    sc.render.filepath = "%s_%s.png" % (OUT, name); bpy.ops.render.render(write_still=True)
