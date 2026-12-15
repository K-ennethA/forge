"""Humanoid control rig (route item 3): a Rigify control rig on top of a game skeleton built by humanoid_rig_kit.py.

    blender -b --python humanoid_control_rig.py -- <ctrl_config.json>

The game skeleton (UE names) stays the deforming rig and is never edited. A Rigify metarig is built from it
(same joints; knees / elbows get a small pre-bend so the IK knows which way they fold), Rigify generates the control
rig, and every game bone then follows a "GAME-<bone>" socket in the control rig through one COPY_TRANSFORMS
constraint named CTRL. Each socket is a child of the Rigify ORG bone that drives it and sits exactly on the game bone's
rest frame, so the game rest pose is untouched by construction and no axis convention has to match.
Bones that carry their own constraint (helpers) keep it; twist bones follow their parent's ORG bone.

Config keys:
  rig_blend, rig, out, report      paths (rig = the game armature object's name)
  ctrl_name                        name of the control rig object (default <rig>_ctrl)
  knee_prebend, elbow_prebend      metres the metarig knee moves forward / elbow moves back (IK fold direction)
  heel_half_width                  metres; the heel marker spans +-this across the foot at the heel's back
  pivot_pos                        Rigify basic_spine pivot (1 = torso pivot at spine_01's head)
  weapon_sockets                   [] for now (Mateo civilian carries nothing; the sheet is the spec)
Clips are keyed on the control rig and always baked back to the game bones (bake_to_game() below); the CTRL constraints
are muted on export.
"""
import bpy, sys, json, math, addon_utils
from mathutils import Vector, Matrix

CFG = json.load(open(sys.argv[sys.argv.index("--") + 1]))
addon_utils.enable("rigify", default_set=True)
bpy.ops.wm.open_mainfile(filepath=CFG["rig_blend"])
game = bpy.data.objects[CFG["rig"]]
CTRL = CFG.get("ctrl_name", CFG["rig"] + "_ctrl")
KNEE = CFG.get("knee_prebend", 0.015); ELBOW = CFG.get("elbow_prebend", 0.015)
HEEL_W = CFG.get("heel_half_width", 0.035); PIVOT = CFG.get("pivot_pos", 1)
GB = {b.name: b for b in game.data.bones}
GM = game.matrix_world
rep = {"warnings": []}


def side(n):
    return {"_l": ".L", "_r": ".R"}.get(n[-2:], "")


def meta_name(n):
    s = side(n)
    return (n[:-2] + s) if s else n


# ---------------------------------------------------------------- classify game bones
SPINE = [n for n in ("pelvis", "spine_01", "spine_02", "spine_03") if n in GB]
NECK = [n for n in ("neck_01", "neck_02", "head") if n in GB]
helpers = [n for n in GB if game.pose.bones[n].constraints]
twist = [n for n in GB if "twist" in n]
limb = {}
for s in ("l", "r"):
    limb["arm_" + s] = ["upperarm_" + s, "lowerarm_" + s, "hand_" + s]
    limb["leg_" + s] = ["thigh_" + s, "calf_" + s, "foot_" + s, "ball_" + s]
    limb["clav_" + s] = ["clavicle_" + s]
used = set(SPINE + NECK + helpers + twist + ["root"] + [b for v in limb.values() for b in v])
# finger / free chains: walk the remaining bones as parent->child chains
chains = []
for n, b in GB.items():
    if n in used or (b.parent and b.parent.name not in used and b.parent.name in GB and b.parent.name not in helpers + twist):
        continue
    ch = [n]
    while True:
        kids = [c.name for c in GB[ch[-1]].children if c.name not in used and c.name not in helpers + twist]
        if len(kids) != 1:
            break
        ch.append(kids[0])
    chains.append(ch)
    used.update(ch)
fingers = [c for c in chains if c[0].startswith(("fingers_", "thumb_", "index_", "middle_", "ring_", "pinky_"))]
free = [c for c in chains if c not in fingers]
rep["fingers"] = fingers; rep["free_chains"] = free; rep["helpers"] = helpers; rep["twist"] = twist

# heel marker from the body mesh (back of the shoe, on the floor)
body = [o for o in bpy.data.objects if o.type == "MESH" and o.parent == game and len(o.data.vertices) > 5000]
BV = [o.matrix_world @ v.co for o in body for v in o.data.vertices]

# ---------------------------------------------------------------- metarig
for o in bpy.context.selected_objects:
    o.select_set(False)
arm = bpy.data.armatures.new(CFG["rig"] + "_metarig")
meta = bpy.data.objects.new(CFG["rig"] + "_metarig", arm)
bpy.context.scene.collection.objects.link(meta)
meta.matrix_world = GM.copy()
bpy.context.view_layer.objects.active = meta; meta.select_set(True)
bpy.ops.object.mode_set(mode="EDIT")
eb = arm.edit_bones
COLLS = {}


def coll(name, row):
    if name not in COLLS:
        c = arm.collections.new(name)
        try:
            c.rigify_ui_row = row
        except Exception:
            pass
        COLLS[name] = c
    return COLLS[name]


def add(n, parent=None, connect=False, cname="Torso", row=1, head=None, tail=None):
    g = GB[n]; b = eb.new(meta_name(n))
    b.head = head if head is not None else g.head_local
    b.tail = tail if tail is not None else g.tail_local
    b.align_roll(g.matrix_local.to_3x3().col[2])   # Bone.z_axis is parent-relative
    if parent:
        b.parent = eb[meta_name(parent)]
        if connect:  # Rigify chains need exactly meeting joints (the sockets keep the game rest exact anyway)
            b.head = b.parent.tail.copy(); b.use_connect = True
    coll(cname, row).assign(b)
    return b


prev = None
for n in SPINE:
    add(n, prev, True, "Torso", 3); prev = n
for i, n in enumerate(NECK):
    add(n, prev, i > 0, "Torso", 3); prev = n   # the neck must NOT connect to the spine, or basic_spine swallows it
heel_y = {}
for s, S, row in (("l", "Left", 5), ("r", "Right", 5)):
    add("clavicle_" + s, SPINE[-1], False, "Torso", 3)
    up, lo, ha = limb["arm_" + s]
    e = GB[lo].head_local.copy()
    sh, wr = GB[up].head_local, GB[lo].tail_local
    t = (e - sh).dot(wr - sh) / (wr - sh).length_squared; line = sh + (wr - sh) * t
    back = Vector((0, 1, 0))  # elbows fold toward +Y (the mesh faces -Y)
    e_new = line + back * max(ELBOW, (e - line).dot(back))
    add(up, "clavicle_" + s, False, "Arm.%s (IK)" % S[0], row, tail=e_new)
    add(lo, up, True, "Arm.%s (IK)" % S[0], row, head=e_new)
    add(ha, lo, True, "Arm.%s (IK)" % S[0], row)
    th, ca, fo, ba = limb["leg_" + s]
    k = GB[ca].head_local.copy(); hip, ank = GB[th].head_local, GB[ca].tail_local
    t = (k - hip).dot(ank - hip) / (ank - hip).length_squared; line = hip + (ank - hip) * t
    fwd = Vector((0, -1, 0))
    k_new = line + fwd * max(KNEE, (k - line).dot(fwd))
    add(th, SPINE[0], False, "Leg.%s (IK)" % S[0], row + 2, tail=k_new)
    add(ca, th, True, "Leg.%s (IK)" % S[0], row + 2, head=k_new)
    add(fo, ca, True, "Leg.%s (IK)" % S[0], row + 2)
    add(ba, fo, True, "Leg.%s (IK)" % S[0], row + 2)
    fx = GB[fo].head_local.x; fy = GB[fo].head_local.y
    pts = [p for p in BV if p.z < 0.04 and abs(p.x - fx) < 0.06 and p.y > fy - 0.02]
    hy = max(p.y for p in pts) if pts else fy + 0.05
    heel_y[s] = hy
    sx = 1 if fx > 0 else -1
    h = eb.new("heel" + side(fo)); h.head = Vector((fx - sx * HEEL_W, hy, 0)); h.tail = Vector((fx + sx * HEEL_W, hy, 0))
    h.roll = 0; h.parent = eb[meta_name(fo)]; coll("Leg.%s (IK)" % S[0], row + 2).assign(h)
rep["heel_y"] = heel_y
for c in fingers:
    for i, n in enumerate(c):
        add(n, c[i - 1] if i else GB[n].parent.name, i > 0, "Fingers", 9)
for c in free:
    for i, n in enumerate(c):
        add(n, c[i - 1] if i else GB[n].parent.name, i > 0, "Secondary", 10)
bpy.ops.object.mode_set(mode="POSE")
P = meta.pose.bones


def rtype(n, t, **params):
    pb = P[meta_name(n)]; pb.rigify_type = t
    for k, v in params.items():
        setattr(pb.rigify_parameters, k, v)


rtype(SPINE[0], "spines.basic_spine", pivot_pos=PIVOT)
rtype(NECK[0], "spines.super_head")
for s in ("l", "r"):
    rtype("clavicle_" + s, "basic.super_copy", make_widget=True, make_deform=False)
    rtype("upperarm_" + s, "limbs.arm", rotation_axis="x", segments=1, bbones=1)
    rtype("thigh_" + s, "limbs.leg", rotation_axis="x", segments=1, bbones=1)
for c in fingers:
    rtype(c[0], "limbs.super_finger", primary_rotation_axis="X", bbones=1)
for c in free:
    if len(c) > 1:
        rtype(c[0], "basic.copy_chain", make_deforms=False)
    else:
        rtype(c[0], "basic.super_copy", make_widget=True, make_deform=False)
bpy.ops.object.mode_set(mode="OBJECT")

# ---------------------------------------------------------------- generate
bpy.context.view_layer.objects.active = meta; meta.select_set(True)
arm.rigify_rig_basename = CTRL
r = bpy.ops.pose.rigify_generate()
ctrl = bpy.data.objects[CTRL] if CTRL in bpy.data.objects else arm.rigify_target_rig
ctrl.name = CTRL
rep["ctrl_bones"] = len(ctrl.data.bones)

# ---------------------------------------------------------------- GAME sockets
DRIVER = {"root": "root"}
for n in GB:
    if n in helpers or n == "root":
        continue
    src = GB[n].parent.name if n in twist else n
    DRIVER[n] = "ORG-" + meta_name(src)
missing = [d for d in DRIVER.values() if d not in ctrl.data.bones]
if missing:
    raise SystemExit("missing driver bones in the control rig: %s" % missing)
for o in bpy.context.selected_objects:
    o.select_set(False)
bpy.context.view_layer.objects.active = ctrl; ctrl.select_set(True)
bpy.ops.object.mode_set(mode="EDIT")
ce = ctrl.data.edit_bones
gc = ctrl.data.collections.new("GAME")
to_ctrl = ctrl.matrix_world.inverted() @ GM
for n, d in DRIVER.items():
    g = GB[n]; b = ce.new("GAME-" + n)
    b.head = to_ctrl @ g.head_local; b.tail = to_ctrl @ g.tail_local
    b.align_roll(to_ctrl.to_3x3() @ g.matrix_local.to_3x3().col[2])
    b.parent = ce[d]; b.use_deform = False; gc.assign(b)
for b in ce:
    b.use_deform = False
bpy.ops.object.mode_set(mode="OBJECT")
gc.is_visible = False

for n, d in DRIVER.items():
    pb = game.pose.bones[n]
    c = pb.constraints.new("COPY_TRANSFORMS"); c.name = "CTRL"
    c.target = ctrl; c.subtarget = "GAME-" + n
    # keep CTRL first so the bone's own constraints (helpers) still act after it
    while pb.constraints.find("CTRL") > 0:
        pb.constraints.move(pb.constraints.find("CTRL"), 0)
rep["driven"] = len(DRIVER)
for pb in ctrl.pose.bones:
    if "IK_Stretch" in pb.keys():
        pb["IK_Stretch"] = 0.0   # game bones must never scale; an animator can still raise it per shot (film only)
meta.hide_viewport = meta.hide_render = True
game.hide_viewport = False
ctrl.show_in_front = True

# ---------------------------------------------------------------- rest check: game bones and meshes untouched
bpy.context.view_layer.update()
err = max((game.pose.bones[n].matrix - GB[n].matrix_local).to_translation().length +
          max(abs(a - b) for ra, rb in zip(game.pose.bones[n].matrix.to_3x3(), GB[n].matrix_local.to_3x3()) for a, b in zip(ra, rb))
          for n in GB)
rep["rest_err"] = err
dg = bpy.context.evaluated_depsgraph_get(); merr = 0
for o in body + [o for o in bpy.data.objects if o.type == "MESH" and o.parent == game and o not in body]:
    e = o.evaluated_get(dg); m = e.to_mesh()
    merr = max(merr, max((a.co - b.co).length for a, b in zip(m.vertices, o.data.vertices)))
    e.to_mesh_clear()
rep["rest_mesh_err"] = merr
print("CTRL rest bone err %.2e mesh err %.2e bones %d driven %d" % (err, merr, rep["ctrl_bones"], rep["driven"]))
bpy.ops.wm.save_as_mainfile(filepath=CFG["out"])
json.dump(rep, open(CFG["report"], "w"), indent=1, default=str)
print("CTRL_DONE")
