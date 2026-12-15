# vampwarrior v8 deformation smoke test (Blender, factory; the game_engine rig, NOT a final rig):
#   blender -b <v8_forms.blend> --factory-startup --python vampwarrior_v8_deform.py -- <out_dir>
# Poses: arms raised overhead, spell thrust (arm forward), elbow 120, wrist twist 60, torso twist 30, run (knee 90),
# head turn 60. Per pose: edge stretch p99 / max on the skin and on every piece; armour-vs-skin and armour-vs-armour
# triangle intersections (BVH overlap; the rest-pose count is reported as the baseline); the neck band (stretch +
# skin self-intersections near the head join). Clay stills per pose (front + 3/4) -> a contact sheet (compose step).
import bpy, sys, os, json, math
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vampwarrior_v8_cfg as C

out = sys.argv[sys.argv.index("--") + 1]
os.makedirs(out, exist_ok=True)
sc = bpy.context.scene
arm = bpy.data.objects["vampwarrior_rig"]
meshes = [o for o in sc.objects if o.type == "MESH"]
ZB = np.load(os.path.join(C.WORK, "body.npz"))
TPL = ZB["TPL"]


def rot_world(bname, axis, deg):
    """rotate a pose bone about its head by deg around a WORLD axis (applied on top of the current pose)."""
    pb = arm.pose.bones[bname]
    bpy.context.view_layer.update()
    M = arm.matrix_world.inverted() @ Matrix.Rotation(math.radians(deg), 4, Vector(axis)) @ arm.matrix_world
    h = pb.head.copy()
    pb.matrix = Matrix.Translation(h) @ M.to_3x3().to_4x4() @ Matrix.Translation(-h) @ pb.matrix
    bpy.context.view_layer.update()


def rot_local(bname, axis_local, deg):
    """rotate about an axis in the bone's own rest frame (x / y = bone axis / z)."""
    pb = arm.pose.bones[bname]
    pb.rotation_mode = "QUATERNION"
    q = pb.rotation_quaternion.copy()
    from mathutils import Quaternion
    pb.rotation_quaternion = q @ Quaternion(Vector(axis_local), math.radians(deg))
    bpy.context.view_layer.update()


def bone_dir(b):
    pb = arm.pose.bones[b]
    return (pb.tail - pb.head).normalized()


def reset():
    for pb in arm.pose.bones:
        pb.matrix_basis = Matrix.Identity(4)
    bpy.context.view_layer.update()


def pose_arms_overhead():
    for s, sg in (("l", 1), ("r", -1)):
        rot_world("upperarm_" + s, (0, 1, 0), -sg * 125)       # A-pose (47 below) -> ~78 above horizontal
        rot_world("clavicle_" + s, (0, 1, 0), -sg * 15)


def pose_spell_thrust():
    # right arm thrust forward at shoulder height, palm out; left arm slightly forward
    d = bone_dir("upperarm_r")
    tgt = Vector((0, -1, 0))
    ax = d.cross(tgt); ang = math.degrees(d.angle(tgt))
    rot_world("upperarm_r", ax, ang)
    rot_world("lowerarm_r", bone_dir("upperarm_r").cross(bone_dir("lowerarm_r")) if bone_dir("upperarm_r").cross(bone_dir("lowerarm_r")).length > 1e-4 else (1, 0, 0),
              -math.degrees(bone_dir("upperarm_r").angle(bone_dir("lowerarm_r"))))
    rot_world("hand_r", (1, 0, 0), -70)
    rot_world("upperarm_l", (1, 0, 0), -35)


def pose_elbow120():
    for s in "lr":
        ua, la = bone_dir("upperarm_" + s), bone_dir("lowerarm_" + s)
        cur = math.degrees(ua.angle(la))
        # bend forward in the arm's plane with the forward axis
        ax = ua.cross(Vector((0, -1, 0))).normalized()
        rot_world("lowerarm_" + s, ax, 120 - cur)


def pose_wrist_twist():
    for s in "lr":
        rot_world("hand_" + s, bone_dir("lowerarm_" + s), 60)


def pose_torso_twist():
    for b, d in (("spine_01", 8), ("spine_02", 10), ("spine_03", 12)):
        rot_world(b, (0, 0, 1), d)


def pose_run():
    rot_world("thigh_l", (1, 0, 0), -60)                         # left thigh forward
    rot_world("calf_l", (1, 0, 0), 90)                           # knee 90
    rot_world("thigh_r", (1, 0, 0), 20)                          # right leg back
    rot_world("calf_r", (1, 0, 0), 30)
    rot_world("upperarm_r", (1, 0, 0), -30); rot_world("upperarm_l", (1, 0, 0), 25)


def pose_head_turn():
    rot_world("neck_01", (0, 0, 1), 25)
    rot_world("head", (0, 0, 1), 35)


POSES = [("rest", lambda: None), ("arms_overhead", pose_arms_overhead), ("spell_thrust", pose_spell_thrust),
         ("elbow_120", pose_elbow120), ("wrist_twist_60", pose_wrist_twist), ("torso_twist_30", pose_torso_twist),
         ("run_knee_90", pose_run), ("head_turn_60", pose_head_turn)]


def evaluated(o):
    dg = bpy.context.evaluated_depsgraph_get()
    e = o.evaluated_get(dg); m = e.to_mesh()
    co = np.empty(len(m.vertices) * 3); m.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
    mw = np.array(o.matrix_world); co = co @ mw[:3, :3].T + mw[:3, 3]
    e.to_mesh_clear()
    return co


EDGES, TRIS = {}, {}
for o in meshes:
    me = o.data
    E = np.array([e.vertices[:] for e in me.edges])
    EDGES[o.name] = E
    T = []
    for p in me.polygons:
        v = list(p.vertices)
        for k in range(1, len(v) - 1):
            T.append([v[0], v[k], v[k + 1]])
    TRIS[o.name] = T
reset()
REST = {o.name: evaluated(o) for o in meshes}
skin = "skin"
neck_v = (TPL[:, 2] > 5.3) & (TPL[:, 2] < 6.3) & (np.abs(TPL[:, 0]) < 0.75)   # the neck column (not the trapezius)
neck_tris = [t for t in TRIS[skin] if neck_v[t].all()]
pieces = [o.name for o in meshes if o.name not in ("skin",) and not o.name.startswith("eye")]


def bvh(name, P):
    return BVHTree.FromPolygons(P.tolist(), TRIS[name])


def count_overlap(b1, b2):
    return len(b1.overlap(b2))


rep = {"poses": {}}
cam_d = bpy.data.cameras.new("cam"); cam_d.type = "ORTHO"
cam = bpy.data.objects.new("cam", cam_d); sc.collection.objects.link(cam); sc.camera = cam
sc.render.engine = "BLENDER_WORKBENCH"
sh = sc.display.shading; sh.light = "STUDIO"; sh.color_type = "SINGLE"; sh.single_color = (0.74, 0.72, 0.70)
sh.show_cavity = True; sh.cavity_type = "WORLD"
sc.render.resolution_x = 700; sc.render.resolution_y = 900
sc.world = bpy.data.worlds.new("w"); sc.world.color = (0.2, 0.2, 0.21)
sc.view_settings.view_transform = "Standard"
for pname, fn in POSES:
    reset(); fn()
    P = {o.name: evaluated(o) for o in meshes}
    r = {"stretch": {}, "armour_vs_skin": {}, "armour_vs_armour": {}}
    for o in meshes:
        E = EDGES[o.name]
        if len(E) == 0:
            continue
        l0 = np.linalg.norm(REST[o.name][E[:, 0]] - REST[o.name][E[:, 1]], axis=1)
        l1 = np.linalg.norm(P[o.name][E[:, 0]] - P[o.name][E[:, 1]], axis=1)
        st = np.maximum(l1 / np.maximum(l0, 1e-9), l0 / np.maximum(l1, 1e-9))
        r["stretch"][o.name] = {"p99": round(float(np.percentile(st, 99)), 3), "max": round(float(st.max()), 3)}
    bs = bvh(skin, P[skin])
    BV = {n: bvh(n, P[n]) for n in pieces}
    for n in pieces:
        r["armour_vs_skin"][n] = count_overlap(BV[n], bs)
    for i, a in enumerate(pieces):
        for b in pieces[i + 1:]:
            c = count_overlap(BV[a], BV[b])
            if c:
                r["armour_vs_armour"][a + "|" + b] = c
    # the neck band
    nb = BVHTree.FromPolygons(P[skin].tolist(), neck_tris)
    pairs = nb.overlap(nb)
    selfx = 0
    for i, j in pairs:
        if not set(neck_tris[i]) & set(neck_tris[j]):
            selfx += 1
    Esk = EDGES[skin]; m = neck_v[Esk[:, 0]] & neck_v[Esk[:, 1]]
    l0 = np.linalg.norm(REST[skin][Esk[m, 0]] - REST[skin][Esk[m, 1]], axis=1)
    l1 = np.linalg.norm(P[skin][Esk[m, 0]] - P[skin][Esk[m, 1]], axis=1)
    st = np.maximum(l1 / l0, l0 / l1)
    r["neck"] = {"stretch_p99": round(float(np.percentile(st, 99)), 3), "stretch_max": round(float(st.max()), 3),
                 "self_intersections": int(selfx // 2)}
    rep["poses"][pname] = r
    # stills
    allP = np.vstack(list(P.values())); lo, hi = allP.min(0), allP.max(0); c = (lo + hi) / 2
    cam_d.ortho_scale = max(float(hi[2] - lo[2]), float(hi[0] - lo[0]) * 1.3) * 1.08
    for v, d in (("front", Vector((0, -1, 0))), ("q34", Vector((math.sin(math.radians(35)), -math.cos(math.radians(35)), 0)))):
        cam.location = Vector(c.tolist()) + d * 100; cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
        cam_d.clip_end = 400
        sc.render.filepath = os.path.join(out, "pose_%s_%s.png" % (pname, v))
        bpy.ops.render.render(write_still=True)
    print("POSE", pname, json.dumps({"skin": r["stretch"].get(skin), "neck": r["neck"],
                                      "avs": sum(r["armour_vs_skin"].values()), "ava": sum(r["armour_vs_armour"].values())}))
json.dump(rep, open(os.path.join(out, "deform_report.json"), "w"), indent=1)
print("DEFORM done")
