"""vampwarrior_rig_v1e_rom.py (Blender, background) -- <rig blend> <out prefix> : hip-flex 60 / 90 close-ups in clay
(cape / hair / sword hidden). If the rig has hip_helper_l it is keyed like a clip would (share of the thigh rotation)."""
import sys, math
sys.path.insert(0, "C:/Users/kenne/OneDrive/Desktop/git/forge/projects/conquest-units/improve")
import bpy
from mathutils import Quaternion, Vector
import vampwarrior_rig_v1e_common as C
a = sys.argv[sys.argv.index("--") + 1:]
bpy.ops.wm.open_mainfile(filepath=a[0]); PRE = a[1]
rig = bpy.data.objects["vampwarrior_rig"]; sc = bpy.context.scene
for o in bpy.data.objects:
    if o.type == "MESH":
        o.hide_render = o.name not in ("vw_body", "vw_head")
for pb in rig.pose.bones:
    pb.rotation_mode = "QUATERNION"
def share(flex):
    lo, hi, mx = C.HELPER_FLEX
    t = min(1, max(0, (flex - lo) / (hi - lo))); return mx * t * t * (3 - 2 * t)
sc.render.engine = "BLENDER_WORKBENCH"; sc.render.resolution_x, sc.render.resolution_y = 600, 640
sh = sc.display.shading; sh.light = "STUDIO"; sh.color_type = "SINGLE"; sh.single_color = (0.72, 0.72, 0.72)
sh.show_cavity = True; sh.background_type = "WORLD"
w = sc.world or bpy.data.worlds.new("w"); sc.world = w; w.color = (0.42, 0.42, 0.42)
cam = bpy.data.objects.new("c", bpy.data.cameras.new("c")); sc.collection.objects.link(cam); sc.camera = cam; cam.data.lens = 70
for flex in (60, 90):
    for pb in rig.pose.bones:
        pb.rotation_quaternion = (1, 0, 0, 0)
    q = Quaternion((1, 0, 0), math.radians(flex))
    rig.pose.bones["thigh_l"].rotation_quaternion = q
    if "hip_helper_l" in rig.pose.bones:
        rig.pose.bones["hip_helper_l"].rotation_quaternion = Quaternion((1, 0, 0), 0).slerp(q, share(flex))
    bpy.context.view_layer.update()
    c = Vector((0.12, -0.02, 1.05))
    for vn, az, el in (("side", 90, 0.05), ("f34", 40, 0.1), ("b34", 140, 0.1)):
        d = Vector((math.sin(math.radians(az)), -math.cos(math.radians(az)), el)).normalized()
        cam.location = c + d * 1.7
        cam.rotation_euler = (c - cam.location).to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = "%s_flex%d_%s.png" % (PRE, flex, vn)
        bpy.ops.render.render(write_still=True)
print("ROM2_DONE")
