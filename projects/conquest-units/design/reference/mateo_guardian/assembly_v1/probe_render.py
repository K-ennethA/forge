"""Cheap close-up probe (EEVEE, studio-like 3-point lights as astra_lookdev, not Workbench).
blender -b <blend> --python probe_render.py -- <out_prefix> <tx,ty,tz> <half_height_m> <az,el;az,el;...> [clay] [hide=obj,obj]"""
import bpy, sys, math
from mathutils import Vector
a = sys.argv[sys.argv.index("--") + 1:]; OUT = a[0]; T = Vector([float(x) for x in a[1].split(",")]); HH = float(a[2])
VIEWS = [tuple(float(x) for x in v.split(",")) for v in a[3].split(";")]; CLAY = "clay" in a[4:]
for x in a[4:]:
    if x.startswith("hide="):
        for n in x[5:].split(","):
            if n in bpy.data.objects: bpy.data.objects[n].hide_render = True
sc = bpy.context.scene; sc.render.engine = "BLENDER_EEVEE"; sc.render.resolution_x = sc.render.resolution_y = 800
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
cd = bpy.data.cameras.new("pc"); cam = bpy.data.objects.new("pc", cd); sc.collection.objects.link(cam); sc.camera = cam; cd.lens = 85
for i, (az, el) in enumerate(VIEWS):
    d = HH / math.tan(math.atan(18 / 85)); cam.location = T + dirv(az, el) * d; look(cam, T)
    sc.render.filepath = "%s_%d.png" % (OUT, i); bpy.ops.render.render(write_still=True)
