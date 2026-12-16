"""quick clay stills (blender -b <blend> --python clay_quick.py -- <out prefix> [views csv] [res]): Workbench clay, ortho-ish
long lens, front / side / back / q34 of the whole figure. Shape check only."""
import bpy, sys, math
from mathutils import Vector
a = sys.argv[sys.argv.index("--") + 1:]; PRE = a[0]; VIEWS = (a[1] if len(a) > 1 else "front,side").split(","); RES = int(a[2]) if len(a) > 2 else 700
sc = bpy.context.scene; sc.render.engine = "BLENDER_WORKBENCH"; sh = sc.display.shading
sh.light = "STUDIO"; sh.color_type = "SINGLE"; sh.single_color = (0.75, 0.75, 0.75); sh.show_cavity = True
sh.background_type = "VIEWPORT"; sh.background_color = (0.4, 0.4, 0.42)
cam = bpy.data.objects.new("qc", bpy.data.cameras.new("qc")); sc.collection.objects.link(cam); sc.camera = cam
sc.render.resolution_x = int(RES * 0.6); sc.render.resolution_y = RES
AZ = {"front": 0, "side": 90, "back": 180, "q34": 35, "sideR": -90}
for v in VIEWS:
    az = math.radians(AZ[v]); c = Vector((0, 0, 0.8)); d = Vector((math.sin(az), -math.cos(az), 0.03)).normalized()
    cam.data.lens = 120; cam.location = c + d * 9.0; cam.rotation_euler = (c - cam.location).to_track_quat("-Z", "Y").to_euler()
    sc.render.filepath = "%s_%s.png" % (PRE, v); bpy.ops.render.render(write_still=True)
