"""Proof for a humanoid control rig (humanoid_control_rig.py): poses driven ONLY through the animator controls,
numeric gates, a lossless bake back to the game bones, and clay renders.

    blender -b <ctrl blend> --python humanoid_control_rig_test.py -- <game rig> <ctrl rig> <out prefix> <report.json>

Gates: feet stay planted under the IK (crouch / punch / FK arm), knees fold forward, the IK hand reaches its target,
and baking the control-rig poses to keys on the game bones (constraints muted) reproduces every bone and vertex.
"""
import bpy, sys, json, math
from mathutils import Vector, Matrix, Quaternion

a = sys.argv[sys.argv.index("--") + 1:]
game = bpy.data.objects[a[0]]; ctrl = bpy.data.objects[a[1]]; PRE = a[2]; REP = a[3]
sc = bpy.context.scene; P = ctrl.pose.bones; G = game.pose.bones
meshes = [o for o in bpy.data.objects if o.type == "MESH" and o.parent == game]
body = max(meshes, key=lambda o: len(o.data.vertices))
for pb in P:
    if "IK_Stretch" in pb.keys():
        pb["IK_Stretch"] = 0.0   # game bones must not scale
upd = bpy.context.view_layer.update


def gw(n):
    return game.matrix_world @ G[n].matrix


def reset():
    for pb in P:
        pb.location = (0, 0, 0); pb.rotation_quaternion = (1, 0, 0, 0); pb.rotation_euler = (0, 0, 0); pb.scale = (1, 1, 1)
        if "IK_FK" in pb.keys():
            pb["IK_FK"] = 0.0
    upd()


def move(n, d=(0, 0, 0), rot=None, about=None):
    """Move control n by d (armature space) and rotate it by rot=(axis, deg) about its head (or `about`)."""
    pb = P[n]; M = pb.matrix.copy()
    if rot:
        piv = Vector(about) if about else M.to_translation()
        R = Matrix.Translation(piv) @ Matrix.Rotation(math.radians(rot[1]), 4, Vector(rot[0])) @ Matrix.Translation(-piv)
        M = R @ M
    M = Matrix.Translation(Vector(d)) @ M
    pb.matrix = M; upd()


def local_rot(n, axis, deg):
    pb = P[n]; q = Quaternion(Vector(axis), math.radians(deg))
    if pb.rotation_mode == "QUATERNION":
        pb.rotation_quaternion = q @ pb.rotation_quaternion
    else:
        pb.rotation_euler = (q @ pb.rotation_euler.to_quaternion()).to_euler(pb.rotation_mode)
    upd()


rest_feet = {s: gw("foot_" + s).to_translation() for s in "lr"}
rest_heel = {s: gw("foot_" + s).to_translation().z for s in "lr"}
rep = {}


def knee_fold(s):
    hip = gw("thigh_" + s).to_translation(); k = gw("calf_" + s).to_translation(); an = gw("foot_" + s).to_translation()
    t = (k - hip).dot(an - hip) / (an - hip).length_squared; line = hip + (an - hip) * t
    return (k - line).dot(Vector((0, -1, 0)))   # > 0 = knee in front of the hip-ankle line


def plant_err():
    return max((gw("foot_" + s).to_translation() - rest_feet[s]).length for s in "lr")


# ---- pick the heel-roll sign that lifts the heel
reset(); local_rot("foot_heel_ik.L", (1, 0, 0), 30); up_pos = gw("foot_l").to_translation().z - rest_heel["l"]
ROLL = 1 if up_pos > 0 else -1


def p_crouch():
    move("torso", (0, 0.03, -0.24)); move("chest", rot=((1, 0, 0), -12))


def p_punch():
    move("chest", rot=((0, 0, 1), -20)); move("hand_ik.L", d=Vector((0.12, -0.37, 1.16)) - P["hand_ik.L"].matrix.to_translation())
    h = P["hand_ik.L"].matrix; fdir = (Vector((0.12, -0.37, 1.16)) - P["upperarm_ik.L"].matrix.to_translation()).normalized()
    q = h.to_3x3().col[1].normalized().rotation_difference(fdir); move("hand_ik.L", rot=(q.axis, math.degrees(q.angle)))
    move("hand_ik.R", d=(0.02, -0.06, 0.25))


def p_tiptoe():
    local_rot("foot_heel_ik.L", (1, 0, 0), ROLL * 40); local_rot("foot_heel_ik.R", (1, 0, 0), ROLL * 40)
    move("torso", (0, 0, 0.05))


def p_lunge():
    move("foot_ik.R", (0, -0.42, 0)); move("foot_ik.L", (0, 0.30, 0.0)); local_rot("foot_heel_ik.L", (1, 0, 0), ROLL * 35)
    move("torso", (0, -0.06, -0.20))


def p_fkarm():
    P["upperarm_parent.R"]["IK_FK"] = 1.0; upd()
    move("upperarm_fk.R", rot=((1, 0, 0), -90)); local_rot("lowerarm_fk.R", (1, 0, 0), 60)
    P["upperarm_parent.L"]["IK_FK"] = 1.0; upd(); move("upperarm_fk.L", rot=((0, 1, 0), -70))
    for sd in "LR":   # fists through the finger masters
        for f in [b.name for b in P if b.name.endswith("_master." + sd)]:
            local_rot(f, (1, 0, 0), 85 if f.startswith("fingers") else 40)
    for sd in "LR":   # straight wrists: the FK hand follows the forearm line
        lo = P["lowerarm_fk." + sd].matrix.to_3x3().col[1]; hd = P["hand_fk." + sd].matrix.to_3x3().col[1]
        q = hd.rotation_difference(lo); move("hand_fk." + sd, rot=(q.axis, math.degrees(q.angle)))


def p_twist():
    move("chest", rot=((0, 0, 1), 30)); move("hips", rot=((0, 0, 1), -10)); move("head", rot=((0, 0, 1), -40)); local_rot("head", (1, 0, 0), 15)
    for n, d in (("hood_0", 25), ("string_l_0", 20), ("string_r_0", -15), ("hair_back_C_0", 15)):
        if n in P:
            local_rot(n, (1, 0, 0), d)


POSES = [("crouch", p_crouch), ("punch", p_punch), ("tiptoe", p_tiptoe), ("lunge", p_lunge), ("fk_arm", p_fkarm), ("twist", p_twist)]
ctrl_names = [pb.name for pb in P if not pb.name.startswith(("ORG-", "MCH-", "DEF-", "GAME-", "VIS"))]
ref = {}
for f, (name, fn) in enumerate(POSES, start=1):
    sc.frame_set(f); reset(); fn()   # frame first: frame_set replays earlier keys over the pose
    for n in ctrl_names:
        pb = P[n]
        pb.keyframe_insert("location", frame=f); pb.keyframe_insert("rotation_quaternion" if pb.rotation_mode == "QUATERNION" else "rotation_euler", frame=f)
        pb.keyframe_insert("scale", frame=f)
        for k in ("IK_FK", "IK_Stretch"):
            if k in pb.keys():
                pb.keyframe_insert('["%s"]' % k, frame=f)
    r = {"plant_mm": round(plant_err() * 1000, 2), "knee_fold_mm": {s: round(knee_fold(s) * 1000, 1) for s in "lr"},
         "heel_lift_mm": {s: round((gw("foot_" + s).to_translation().z - rest_heel[s]) * 1000, 1) for s in "lr"}}
    if name == "punch":
        r["reach_err_mm"] = round((gw("hand_l").to_translation() - Vector((0.12, -0.37, 1.16))).length * 1000, 2)
        sh_, el, wr = (gw(n).to_translation() for n in ("upperarm_l", "lowerarm_l", "hand_l"))
        t = (el - sh_).dot(wr - sh_) / (wr - sh_).length_squared; r["elbow_drop_mm"] = round(((sh_ + (wr - sh_) * t) - el).z * 1000, 1)
    rep[name] = r
for o in bpy.context.selected_objects:
    o.select_set(False)
for i in range(1, len(POSES) + 1):
    sc.frame_set(i)
    dg = bpy.context.evaluated_depsgraph_get(); vs = {}
    for o in meshes:
        e = o.evaluated_get(dg); vs[o.name] = [v.co.copy() for v in e.to_mesh().vertices]; e.to_mesh_clear()
    ref[i] = ({n: gw(n).copy() for n in G.keys()}, vs)

# ---- renders (control rig hidden)
sc.render.engine = "BLENDER_WORKBENCH"; sh = sc.display.shading
sh.light = "STUDIO"; sh.color_type = "SINGLE"; sh.single_color = (0.75, 0.75, 0.75); sh.show_cavity = True
sh.background_type = "VIEWPORT"; sh.background_color = (0.40, 0.40, 0.42)
ctrl.hide_render = True
cam = bpy.data.objects.new("t_cam", bpy.data.cameras.new("t_cam")); sc.collection.objects.link(cam); sc.camera = cam; cam.data.clip_start = 0.01


def shoot(path, c, az, el, dist, lens=50, res=(600, 900)):
    sc.render.resolution_x, sc.render.resolution_y = res
    d = Vector((math.sin(math.radians(az)), -math.cos(math.radians(az)), math.tan(math.radians(el)))).normalized()
    cam.data.lens = lens; cam.location = Vector(c) + d * dist
    cam.rotation_euler = (Vector(c) - cam.location).to_track_quat("-Z", "Y").to_euler()
    sc.render.filepath = path; bpy.ops.render.render(write_still=True)


for i, (name, _) in enumerate(POSES, start=1):
    sc.frame_set(i)
    for vn, az in (("front", 0), ("side", 90), ("q34", 35)):
        shoot("%s_%s_%s.png" % (PRE, name, vn), (0, 0, 0.78), az, 4, 3.4)

# ---- lossless bake to the game bones
bpy.context.view_layer.objects.active = game; game.select_set(True)
bpy.ops.object.mode_set(mode="POSE")
bpy.ops.pose.select_all(action="SELECT")
bpy.ops.nla.bake(frame_start=1, frame_end=len(POSES), only_selected=False, visual_keying=True, clear_constraints=False,
                 use_current_action=False, bake_types={"POSE"})
bpy.ops.object.mode_set(mode="OBJECT")
for pb in G:
    for c in pb.constraints:   # export truth: glb drops every constraint (CTRL and the helpers'), only the baked keys remain
        c.mute = True
eb = em = 0; wb = None
for i in range(1, len(POSES) + 1):
    sc.frame_set(i); dg = bpy.context.evaluated_depsgraph_get()
    for n, M in ref[i][0].items():
        N = gw(n)
        e = max((N.to_translation() - M.to_translation()).length, max(abs(x - y) for ra, rb in zip(N.to_3x3(), M.to_3x3()) for x, y in zip(ra, rb)))
        if e > eb:
            eb, wb = e, "%s@%d" % (n, i)
    mv = 0
    for o in meshes:
        e = o.evaluated_get(dg); m = e.to_mesh()
        em = max(em, max((v.co - w).length for v, w in zip(m.vertices, ref[i][1][o.name])))
        mv = max(mv, max((v.co - w.co).length for v, w in zip(m.vertices, o.data.vertices)))
        e.to_mesh_clear()
    rep.setdefault("mesh_moved_mm", {})[POSES[i - 1][0]] = round(mv * 1000, 1)
rep["bake"] = {"worst_bone": wb, "bone_err": eb, "mesh_err_m": em, "action": game.animation_data.action.name if game.animation_data and game.animation_data.action else None}
rep["heel_roll_sign"] = ROLL
json.dump(rep, open(REP, "w"), indent=1)
print("TEST", json.dumps(rep))
print("TEST_DONE")
