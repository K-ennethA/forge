"""humanoid_rig_audit.py (Blender, background) -- <rig blend> <rig name> <out prefix> [markers|rom|both]
The joint audit for kit rigs (memory: audit joints before clips; review front AND side):
  markers : the rest mesh in see-through clay with a red sphere on every deform joint (bone heads; tips of end bones), front + side
  rom     : range-of-motion close-ups in clay (left side; local X = flexion on every limb, Y = twist, Z = abduction on the arm):
            shoulder fwd 90 / back 40 / raise 80, elbow 130, wrist flex 60 / ext 50, hip flex 100 / ext 25 / abduct 40,
            knee 120, spine twist 40 (spread over 3 bones), spine bend fwd 40, neck turn 60, nod 30; each from the side + 3/4.
Workbench clay is for SHAPE only (looks are judged in astra_lookdev.py)."""
import bpy, sys, math
from mathutils import Vector, Quaternion
a = sys.argv[sys.argv.index("--") + 1:]
BLEND, RIG, PRE = a[0], a[1], a[2]; MODE = a[3] if len(a) > 3 else "both"
bpy.ops.wm.open_mainfile(filepath=BLEND)
rig = bpy.data.objects[RIG]; sc = bpy.context.scene
sc.render.engine = "BLENDER_WORKBENCH"; sh = sc.display.shading
sh.light = "STUDIO"; sh.color_type = "SINGLE"; sh.single_color = (0.75, 0.75, 0.75); sh.show_cavity = True
sh.background_type = "VIEWPORT"; sh.background_color = (0.40, 0.40, 0.42)
cam = bpy.data.objects.new("audit_cam", bpy.data.cameras.new("audit_cam")); sc.collection.objects.link(cam); sc.camera = cam
cam.data.clip_start = 0.01
meshes = [o for o in bpy.data.objects if o.type == "MESH" and o.parent == rig]
for pb in rig.pose.bones: pb.rotation_mode = "QUATERNION"
def shoot(path, c, az, el, dist, lens=60, res=(640, 760)):
    sc.render.resolution_x, sc.render.resolution_y = res
    d = Vector((math.sin(math.radians(az)), -math.cos(math.radians(az)), math.tan(math.radians(el)))).normalized()
    cam.data.lens = lens; cam.location = Vector(c) + d * dist
    cam.rotation_euler = (Vector(c) - cam.location).to_track_quat("-Z", "Y").to_euler()
    sc.render.filepath = path; bpy.ops.render.render(write_still=True)
if MODE in ("markers", "both"):
    sh.show_xray = True; sh.xray_alpha = 0.45; sh.color_type = "OBJECT"
    for o in meshes: o.color = (0.8, 0.8, 0.8, 1)
    mat_pts = []
    for b in rig.data.bones:
        if not b.use_deform or b.name == "root": continue
        pts = [b.head_local] + ([b.tail_local] if not b.children else [])
        for p in pts:
            bpy.ops.mesh.primitive_uv_sphere_add(radius=0.009 if b.name.startswith(("fingers", "thumb", "string", "hair")) else 0.014, location=rig.matrix_world @ p, segments=12, ring_count=8)
            s_ = bpy.context.active_object; s_.color = (1, 0.1, 0.1, 1) if "_" in b.name or b.name in ("pelvis", "head") else (1, 0.6, 0, 1)
            if b.name.startswith(("hood", "string", "hair")): s_.color = (0.1, 0.5, 1, 1)
    zmax = max((o.matrix_world @ Vector(bb)).z for o in meshes for bb in o.bound_box)
    for vn, az in (("front", 0), ("side", 90)):
        shoot("%s_markers_%s.png" % (PRE, vn), (0, 0, zmax / 2), az, 0, 3.3, lens=50, res=(900, 1100))
    for vn, az, c in (("armF", 0, (0.25, 0, 1.0)), ("armS", 90, (0.25, 0, 1.0)), ("legS", 90, (0.08, 0, 0.45)), ("neckS", 90, (0, 0, 1.25)), ("handF", 0, (0.40, 0, 0.76)), ("torsoS", 90, (0, 0, 0.95))):
        shoot("%s_markers_%s.png" % (PRE, vn), c, az, 0, {"handF": 0.5, "legS": 2.0, "torsoS": 1.6}.get(vn, 1.1), lens=60, res=(700, 800))
    for o in list(bpy.data.objects):
        if o.name.startswith("Sphere"): bpy.data.objects.remove(o, do_unlink=True)
    sh.show_xray = False; sh.color_type = "SINGLE"
if MODE in ("rom", "both"):
    q = lambda ax, d: Quaternion(ax, math.radians(d))
    X, Y, Z = (1, 0, 0), (0, 1, 0), (0, 0, 1)
    P = {"rest": ({}, "hand"), "shoulder_fwd90": ({"upperarm_l": q(X, 90)}, "arm"), "shoulder_back40": ({"upperarm_l": q(X, -40)}, "arm"),
         "shoulder_raise80": ({"upperarm_l": q(Z, 80)}, "armF"), "elbow130": ({"lowerarm_l": q(X, 130)}, "arm"),
         "wrist_flex60": ({"hand_l": q(X, 60)}, "hand"), "wrist_ext50": ({"hand_l": q(X, -50)}, "hand"),
         "hip_flex100": ({"thigh_l": q(X, 100)}, "leg"), "hip_ext25": ({"thigh_l": q(X, -25)}, "leg"),
         "hip_abd40": ({"thigh_l": q(Z, 40)}, "legF"), "knee120": ({"calf_l": q(X, -120)}, "leg"),
         "spine_twist40": ({"spine_01": q(Y, 13), "spine_02": q(Y, 13), "spine_03": q(Y, 14)}, "torso"),
         "spine_bend40": ({"spine_01": q(X, 13), "spine_02": q(X, 13), "spine_03": q(X, 14)}, "torso"),
         "neck_turn60": ({"neck_01": q(Y, 25), "head": q(Y, 35)}, "neck"), "neck_nod30": ({"neck_01": q(X, 12), "head": q(X, 18)}, "neck"),
         "chains_swing": ({b.name: q(X, 25) for b in rig.pose.bones if b.name.endswith("_0") and b.name.startswith(("hood", "string", "hair"))}, "neck")}
    CAM = {"arm": ((0.2, 0, 1.05), [("side", 90), ("f34", 40)], 1.3), "armF": ((0.25, 0, 1.10), [("front", 0), ("f34", 40)], 1.3),
           "hand": ((0.40, 0, 0.78), [("side", 90), ("f34", 40)], 0.6), "leg": ((0.08, 0, 0.62), [("side", 90), ("f34", 40)], 1.8),
           "legF": ((0.1, 0, 0.60), [("front", 0), ("f34", 40)], 1.8), "torso": ((0, 0, 1.0), [("side", 90), ("f34", 40)], 2.0),
           "neck": ((0, 0, 1.30), [("side", 90), ("f34", 40)], 0.9)}
    for name, (qs, cv) in P.items():
        for pb in rig.pose.bones: pb.rotation_quaternion = (1, 0, 0, 0)
        for b, qq in qs.items(): rig.pose.bones[b].rotation_quaternion = qq
        bpy.context.view_layer.update()
        c, views, dist = CAM[cv]
        for vn, az in views: shoot("%s_%s_%s.png" % (PRE, name, vn), c, az, 5, dist)
print("AUDIT_DONE")
