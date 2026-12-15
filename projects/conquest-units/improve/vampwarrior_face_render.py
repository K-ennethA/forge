# vampwarrior face v3 step 5 (Blender): renders of <tag>_rigged.blend.
#   blender -b <blend> --factory-startup --python vampwarrior_face_render.py -- <outdir> <tag> <set> [res]
#   set: clay (workbench 0/35/90 + face front), tex (EEVEE 0/35/90 + face front), poses (blink + jaw 15 deg + look,
#        face framing, textured + clay), all
import bpy, sys, os, math
import numpy as np
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index("--") + 1:]
OUT, TAG, SET = argv[0], argv[1], argv[2]
RES = int(argv[3]) if len(argv) > 3 else 900
os.makedirs(OUT, exist_ok=True)
sc = bpy.context.scene
head = bpy.data.objects["head"]; arm = bpy.data.objects["head_rig"]
V = np.array([v.co for v in head.data.vertices])
eyes = [bpy.data.objects["eye.L"], bpy.data.objects["eye.R"]]
ec = np.array([np.array([v.co for v in e.data.vertices]).mean(0) for e in eyes])
sp = abs(ec[0, 0] - ec[1, 0]); ez = ec[:, 2].mean()
top = V[:, 2].max()
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
cam.data.type = "ORTHO"; cam.data.clip_end = 100
sc.render.resolution_x = sc.render.resolution_y = RES
FR = {"head": (np.array([0.0, 0.0, ez - 0.55 * sp]), 3.9 * sp),          # crown .. below the chin
      "face": (np.array([0.0, 0.0, ez - 0.55 * sp]), 2.35 * sp)}
# EEVEE light rig (sun key upper-left-front, soft fill, rim) + neutral world; Standard view (no tone-map colour shift)
for nm, en, rot in (("key", 3.2, (50, 0, -35)), ("fill", 1.1, (65, 0, 140)), ("rim", 1.2, (65, 0, 200))):
    ld = bpy.data.lights.new(nm, "SUN"); ld.energy = en; L = bpy.data.objects.new(nm, ld); sc.collection.objects.link(L)
    L.rotation_euler = [math.radians(a) for a in rot]; ld.angle = math.radians(10)
sc.world = bpy.data.worlds.new("w"); sc.world.use_nodes = True
bg = sc.world.node_tree.nodes["Background"]; bg.inputs[0].default_value = (0.30, 0.30, 0.32, 1); bg.inputs[1].default_value = 0.7
sc.view_settings.view_transform = "Standard"


def set_keys(**kv):
    if head.data.shape_keys:
        for kb in head.data.shape_keys.key_blocks[1:]:
            kb.value = kv.get(kb.name, 0.0)


def set_pose(jaw=0.0, look=(0.0, 0.0)):
    for pb in arm.pose.bones:
        pb.matrix_basis = Matrix.Identity(4)
    bpy.context.view_layer.update()
    if jaw:
        pb = arm.pose.bones["jaw"]; h = pb.bone.head_local
        M = Matrix.Translation(h) @ Matrix.Rotation(math.radians(jaw), 4, "X") @ Matrix.Translation(-h)
        pb.matrix = M @ pb.bone.matrix_local
    if look != (0.0, 0.0):
        for nm in ("eye.L", "eye.R"):
            pb = arm.pose.bones[nm]; h = pb.bone.head_local
            M = Matrix.Translation(h) @ Matrix.Rotation(math.radians(look[0]), 4, "Z") @ \
                Matrix.Rotation(math.radians(look[1]), 4, "X") @ Matrix.Translation(-h)
            pb.matrix = M @ pb.bone.matrix_local
    bpy.context.view_layer.update()


def shot(name, angle, frame, mode):
    c, scale = FR[frame]
    a = math.radians(angle)
    cam.location = Vector(c) + Vector((3.0 * math.sin(a), -3.0 * math.cos(a), 0.0)) * sp * 10
    cam.rotation_euler = (math.radians(90), 0, a); cam.data.ortho_scale = scale
    if mode == "clay":
        sc.render.engine = "BLENDER_WORKBENCH"
        sh = sc.display.shading; sh.light = "STUDIO"; sh.color_type = "SINGLE"; sh.single_color = (0.78, 0.76, 0.75)
        sh.show_cavity = False; sh.background_type = "VIEWPORT"; sh.background_color = (0.10, 0.10, 0.11)
    else:
        sc.render.engine = "BLENDER_EEVEE"
    sc.render.filepath = os.path.join(OUT, "%s_%s.png" % (TAG, name))
    bpy.ops.render.render(write_still=True)
    print("RENDERED", sc.render.filepath, flush=True)


set_keys(); set_pose()
if SET in ("clay", "all"):
    for ang in (0, 35, 90):
        shot("c%d" % ang, ang, "head", "clay")
    shot("cface", 0, "face", "clay")
if SET in ("tex", "all"):
    for ang in (0, 35, 90):
        shot("t%d" % ang, ang, "head", "tex")
    shot("tface", 0, "face", "tex")
if SET in ("poses", "all"):
    set_keys(blink_L=1.0, blink_R=1.0); shot("blink_t", 0, "face", "tex"); shot("blink_c", 0, "face", "clay")
    shot("blink_t35", 35, "face", "tex")
    set_keys(blink_L=1.0); shot("blinkL_t", 0, "face", "tex")
    set_keys(); set_pose(jaw=15.0); shot("jaw_t", 0, "face", "tex"); shot("jaw_c", 0, "face", "clay")
    shot("jaw_t35", 35, "face", "tex")
    set_pose(look=(18.0, 0.0)); shot("look_t", 0, "face", "tex")
    set_pose()
