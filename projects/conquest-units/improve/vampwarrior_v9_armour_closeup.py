# vampwarrior v9 armour proof close-ups (Blender, factory; workbench ortho): the SAME fixed world cameras on any blend
# (v8 and v9 compare 1:1): chest / right gauntlet / right boot, clay + flat palette colours.
#   blender -b <blend> --factory-startup --python vampwarrior_v9_armour_closeup.py -- <out_prefix> [res] [pose]
# pose (optional): a vampwarrior_v8_deform pose name to render posed close-ups (elbow_120, run_knee_90, ...)
import bpy, sys, math, os
import numpy as np
from mathutils import Vector

a = sys.argv[sys.argv.index("--") + 1:]
out = a[0]; res = int(a[1]) if len(a) > 1 else 900
sc = bpy.context.scene
sc.render.engine = "BLENDER_WORKBENCH"
sh = sc.display.shading
sh.light = "STUDIO"
sh.show_cavity = True; sh.cavity_type = "BOTH"; sh.cavity_ridge_factor = 0.6; sh.cavity_valley_factor = 0.8
sh.object_outline_color = (0.05, 0.05, 0.05)
sc.display.render_aa = "16"
sc.render.resolution_x = res; sc.render.resolution_y = res
sc.world = bpy.data.worlds.new("w"); sc.world.color = (0.20, 0.20, 0.21)
sc.view_settings.view_transform = "Standard"
cam_d = bpy.data.cameras.new("cam"); cam_d.type = "ORTHO"; cam_d.clip_end = 400
cam = bpy.data.objects.new("cam", cam_d); sc.collection.objects.link(cam); sc.camera = cam


def d(az, el=0.0):
    """camera direction (from target toward camera): az 0 = front (-y), + toward her left (+x)."""
    az, el = math.radians(az), math.radians(el)
    return Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)))


# fixed shots (target, direction, ortho scale)
SHOTS = {
    "chest_front": ((0.0, -0.1, 5.82), d(0), 1.75),
    "chest_q34": ((0.0, -0.1, 5.82), d(-35), 1.75),       # 3/4 from her right (the built side)
    "chest_side": ((0.0, -0.1, 5.82), d(-90), 1.75),
    "chest_low": ((0.0, -0.1, 5.72), d(-20, -25), 1.75),  # from below: the bust undersides / tips
    "gauntlet_out": ((-1.72, -0.40, 5.33), d(-120, 15), 1.25),   # outside / back of the forearm (elbow point)
    "gauntlet_front": ((-1.72, -0.40, 5.33), d(-20, 5), 1.25),
    "boot_front": ((-0.66, -0.15, 1.95), d(0), 4.2),
    "boot_side": ((-0.66, -0.15, 1.95), d(-90), 4.2),
    "boot_q34": ((-0.66, -0.15, 1.95), d(-35), 4.2),
    "knee_q34": ((-0.62, -0.15, 2.55), d(-30, 5), 1.5),
    "foot_q34": ((-0.74, -0.30, 0.50), d(-40, 15), 1.5),
}
pose = a[2] if len(a) > 2 else None
if pose:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    arm = bpy.data.objects["vampwarrior_rig"]
    import importlib.util
    # reuse the v8 deform pose functions without running its report (exec the defs only)
    src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "vampwarrior_v8_deform.py")).read()
    defs = src[src.index("def rot_world"):src.index("POSES = [")]
    g = {"bpy": bpy, "math": math, "Matrix": __import__("mathutils").Matrix, "Vector": Vector, "arm": arm, "np": np}
    exec(defs, g)
    g["reset"](); g["pose_" + {"elbow_120": "elbow120", "run_knee_90": "run", "arms_overhead": "arms_overhead",
                               "spell_thrust": "spell_thrust", "wrist_twist_60": "wrist_twist",
                               "torso_twist_30": "torso_twist"}[pose]]()
    bpy.context.view_layer.update()
    PS = {"elbow_120": ["gauntlet_out", "gauntlet_front"], "run_knee_90": ["knee_side_l", "boot_side_l"],
          "arms_overhead": ["chest_front", "chest_q34"], "spell_thrust": ["gauntlet_front", "gauntlet_out"],
          "wrist_twist_60": ["gauntlet_out"], "torso_twist_30": ["chest_front", "chest_q34"]}[pose]
    # posed limb positions: re-target on the evaluated bones
    pb = arm.pose.bones
    if pose in ("elbow_120", "spell_thrust", "wrist_twist_60"):
        c = (pb["lowerarm_r"].head + pb["hand_r"].head) / 2
        for k in ("gauntlet_out", "gauntlet_front"):
            t, dd, s = SHOTS[k]; SHOTS[k] = (tuple(c), dd, 1.6)
    if pose == "run_knee_90":
        c = pb["calf_l"].head
        SHOTS["knee_side_l"] = (tuple(c), d(90), 2.2)
        SHOTS["boot_side_l"] = (tuple(c - Vector((0, 0, 0.6))), d(60, 10), 3.6)
    shots = PS
else:
    shots = list(SHOTS)
for mode in ("clay", "flat"):
    sh.show_object_outline = mode != "clay"
    if mode == "clay":
        sh.color_type = "SINGLE"; sh.single_color = (0.74, 0.72, 0.70)
    else:
        sh.color_type = "MATERIAL"
    for k in shots:
        t, dd, s = SHOTS[k]
        cam_d.ortho_scale = s
        cam.location = Vector(t) + dd.normalized() * 50.0
        cam.rotation_euler = (-dd).to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = "%s_%s_%s%s.png" % (out, mode, k, ("_" + pose) if pose else "")
        bpy.ops.render.render(write_still=True)
print("CLOSEUP done", out, pose)
