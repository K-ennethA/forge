"""vampwarrior_rig_v1d_rom.py (Blender, background) -- <rig blend> <out prefix> : per-joint range-of-motion close-ups in
clay (cape / hair / sword hidden so the joint shows): shoulder +-40 fwd / back, elbow 120, hip flex 90 / extend -20,
knee 120 (left side; local X = flexion on every limb, knee flexion = -X) -> <prefix>_<pose>_<view>.png"""
import sys, math
sys.path.insert(0, "C:/Users/kenne/OneDrive/Desktop/git/forge/projects/conquest-units/improve")
import bpy
from mathutils import Quaternion, Vector
import vampwarrior_rig_lib as L
a = sys.argv[sys.argv.index("--") + 1:]
bpy.ops.wm.open_mainfile(filepath=a[0]); PRE = a[1]
rig = bpy.data.objects["vampwarrior_rig"]
for o in bpy.data.objects:
    if o.type == "MESH":
        o.hide_render = o.name not in ("vw_body", "vw_head")
for pb in rig.pose.bones:
    pb.rotation_mode = "QUATERNION"
qx = lambda d: Quaternion((1, 0, 0), math.radians(d))
POSES = {"shoulder_fwd40": {"upperarm_l": qx(40)}, "shoulder_back40": {"upperarm_l": qx(-40)},
         "elbow120": {"lowerarm_l": qx(120)}, "hip_flex90": {"thigh_l": qx(90)}, "hip_ext20": {"thigh_l": qx(-20)},
         "knee120": {"calf_l": qx(-120)}}
sc, cam = L.setup_render((560, 640))
sc.display.shading.color_type = "SINGLE"; sc.display.shading.single_color = (0.72, 0.72, 0.72)
sc.display.shading.show_cavity = True
for name, qs in POSES.items():
    for pb in rig.pose.bones:
        pb.rotation_quaternion = (1, 0, 0, 0)
    for b, q in qs.items():
        rig.pose.bones[b].rotation_quaternion = q
    bpy.context.view_layer.update()
    shoulder = name.startswith(("shoulder", "elbow"))
    c = Vector((0.2, 0.03, 1.40)) if shoulder else Vector((0.1, -0.05, 0.95))
    for vn, az in (("side", 90), ("f34", 40)):
        d = Vector((math.sin(math.radians(az)), -math.cos(math.radians(az)), 0.05)).normalized()
        cam.data.lens = 70
        cam.location = c + d * (1.5 if shoulder else 2.0)
        cam.rotation_euler = (c - cam.location).to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = "%s_%s_%s.png" % (PRE, name, vn)
        bpy.ops.render.render(write_still=True)
print("ROM_DONE")
