"""vampwarrior_rig_v1d_s5_rig.py (Blender, background) : rig_v1d = rig_v1c + the joint audit corrections
(shoulder / elbow on the arm axis, hips at 1.15, ball / toe straight; see vampwarrior_rig_v1d_common), a wide hip-crease
weight gradient (+-6 cm) and the pauldron cap blended onto the upper arm. rig_v1c header:
 rig_v1c = rig_v1b with the HIP JOINTS at her true hip sockets
(z 1.12, x +-0.100; were z 0.976 at the boot top) and the upper thigh re-weighted to the thigh bones: pelvis / thigh
blend only at the crease (+-2.5 cm around the hip height; above it the hip sides ride the pelvis through the leg
chain partition). Spine bones / splits unchanged. Everything else as rig_v1b (one variable). rig_v1b header:
 Bone axes are
unchanged on purpose: they were verified standard (local Y along the bone, local X = the flexion axis on every limb, see
clips_v1 digest "axis_bug"); the jump_tuck splay was the rig_v1 s6 pose helper (knee axis from a world cross product).
Inputs read from rig_v1/work, outputs to rig_v1b/. Original header follows.

cape / hair / tabard chains, VFX anchors, skin weights. No clips here (s6 = pose proof, s7 = idle + glb).

  in : work/s3_game_mesh.blend, work/joints.json, the shipped glb's traced sword (read only, rest pose)
  out: vampwarrior_rig_v1.blend, rig.json (bones, chains, grip solve, weight stats), retarget_name_map.json

Skeleton (UE-mannequin names, like the shipped vampwarrior_forge.glb): root > pelvis > spine_01..03 > neck_01 > head;
clavicle / upperarm / lowerarm (+ lowerarm_twist_01) / hand / fingers_01..02 + thumb_01..02 per side; thigh / calf /
foot / ball per side; sword (+ tassel.0..1) under hand_r; cape_<c>_<s>, hair_back_<L|C|R>_<s>, hair_front_<L|R>_<s>,
tabard_<s> chains. Rolls: every bone's local Z points forward (-Y) except the hand / finger bones (Z = palm side).

Weights (all computed on WELDED positions: the Pixal3D meshes are split along every UV seam, so split twins get identical
weights): body = chain partition with narrow joint bands (rigid plates between joints, the "near-rigid armour"), radius-
normalised nearest-chain choice, 2 light Laplacian passes; head rigid (its neck band copies the body); cape = column x
segment hats on 5 x 5 chains, the top + every contact / cut-rim vertex copies the nearest body weights (shoulder / arm that
fills the cut); hair = crown + cap rigid on the head, back curtain on 3 chains, front strands on 2; sword rigid (tassel on
its 2 bones, from the shipped weights).
"""
import sys, os, json, math, time
sys.path.insert(0, "C:/Users/kenne/OneDrive/Desktop/git/forge/projects/conquest-units/improve")
import numpy as np
import bpy, bmesh
from mathutils import Vector, Matrix
from mathutils.kdtree import KDTree
from mathutils.bvhtree import BVHTree
import vampwarrior_rig_v1d_common as C
import vampwarrior_rig_lib as L

t0 = time.time()
CFG = {
    "sword_scale": C.GAME_H / 1.8407379388809204,     # shipped sword / shipped model height -> same proportion here
    "sword_grip_z": 1.31,        # shipped-sword axis height (its own rest frame) of the one-hand grip, near the guard
    "sword_grip2_z": 1.43,       # the second (left) hand on the two-handed swings
    "sword_tip_clear": 0.07,     # m above the floor at rest (bounds: the game fits the REST bounds to 2.0 m)
    "alpha_natural_deg": 12.0,   # natural grip: blade 12 deg off the knuckle line toward the fingertips
    "hilt_r": 0.0165,
    "cape_cols_deg": [-80.0, -60.0, -40.0, -20.0, 0.0, 20.0, 40.0, 60.0, 80.0],   # v1b: 9 columns (was 5)
    "cape_z": [1.47, 1.25, 1.03, 0.81, 0.59, 0.37, 0.15],      # v1b: 6 segments (was 5)
    "cape_yc": 0.05,
    "hair_back_x": [-0.075, 0.0, 0.075],
    "hair_back_z": [1.745, 1.55, 1.35, 1.15, 0.97],
    "hair_front_z": [1.745, 1.66, 1.57, 1.49, 1.42],
    "tabard_z": [0.93, 0.75, 0.58, 0.42],
    "bands": {"pelvis>spine_01": 0.04, "spine_01>spine_02": 0.05, "spine_02>spine_03": 0.06, "spine_03>neck_01": 0.03,
              "neck_01>head": 0.018, "spine_03>clavicle": 0.03, "clavicle>upperarm": 0.06, "upperarm>lowerarm": 0.03,
              "lowerarm>hand": 0.02, "hand>fingers_01": 0.012, "fingers_01>fingers_02": 0.01, "hand>thumb_01": 0.012,
              "thumb_01>thumb_02": 0.008, "pelvis>thigh": 0.06, "thigh>calf": 0.035, "calf>foot": 0.025, "foot>ball": 0.015},
    "neck_head_z": 1.705,        # body neck skin above this is rigid on the head (head mesh rigid too)
    "laplace_iters": 2,
    "rim_fade_m": 0.12,
    "rim_fade_fore_m": 0.05,
    "chain_tau": 0.12,
}
J = {k: np.array(v) for k, v in C.jload(C.WORK_V1 + "/joints.json")["joints"].items()}
J["hip_l"] = np.array(C.HIP["_l"]); J["hip_r"] = np.array(C.HIP["_r"])      # v1d: hip sockets (audit)
for _k, _v in C.FIX_L.items():                                               # v1d: audited joints, mirrored
    J[_k + "_l"] = np.array(_v, float); J[_k + "_r"] = np.array([-_v[0], _v[1], _v[2]], float)
for _s in ("_l", "_r"):
    J["forearm_mid" + _s] = 0.5 * (J["elbow" + _s] + J["wrist" + _s])
HIP_Z = C.HIP["_l"][2]
rep = {"cfg": CFG}

bpy.ops.wm.open_mainfile(filepath=C.WORK_V1 + "/s3_game_mesh.blend")
sc = bpy.context.scene
MESHES = {n: bpy.data.objects[n] for n in C.PARTS}

# ------------------------------------------------------------------------------------------------ the shipped sword
before = set(bpy.data.objects)
bpy.ops.import_scene.gltf(filepath=C.SHIPPED_GLB)
new = set(bpy.data.objects) - before
sw_src = next(o for o in new if o.name.startswith("vampwarrior_sword"))
me = sw_src.data.copy()
me.transform(sw_src.matrix_world)
sw = bpy.data.objects.new("vw_sword", me)
sc.collection.objects.link(sw)
src_groups = {g.index: g.name for g in sw_src.vertex_groups}
# shipped weights -> (sword, tassel.0, tassel.1)
SW_W = np.zeros((len(me.vertices), 3))
for v in sw_src.data.vertices:
    for g in v.groups:
        nm = src_groups[g.group]
        if nm in ("sword", "tassel.0", "tassel.1"):
            SW_W[v.index, ("sword", "tassel.0", "tassel.1").index(nm)] = g.weight
shipped_bones = {}
srig = next(o for o in new if o.type == "ARMATURE")
for bn in ("sword", "tassel.0", "tassel.1"):
    b = srig.data.bones[bn]
    shipped_bones[bn] = (np.array(srig.matrix_world @ b.head_local), np.array(srig.matrix_world @ b.tail_local))
for o in new:
    bpy.data.objects.remove(o, do_unlink=True)
for a in list(bpy.data.armatures):
    if a.users == 0:
        bpy.data.armatures.remove(a)
sw.vertex_groups.clear()
# colour sets: shipped 'Color' (albedo) -> 'Col', 'Color.001' (glow) -> 'Glow'
for a, b in (("Color", "Col"), ("Color.001", "Glow")):
    if a in me.attributes:
        me.attributes[a].name = b
me.color_attributes.active_color = me.color_attributes["Col"]
me.color_attributes.render_color_index = me.color_attributes.active_color_index
for a in [x.name for x in me.attributes if x.name.startswith("_")]:
    me.attributes.remove(me.attributes[a])
swm = bpy.data.materials.new("vw_sword_game"); swm.use_nodes = True
nt = swm.node_tree; bs = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
ca = nt.nodes.new("ShaderNodeVertexColor"); ca.layer_name = "Col"
nt.links.new(ca.outputs["Color"], bs.inputs["Base Color"])
bs.inputs["Roughness"].default_value = 0.62; bs.inputs["Metallic"].default_value = 0.0
swm.diffuse_color = (0.62, 0.55, 0.50, 1.0)
me.materials.clear(); me.materials.append(swm)

# sword frame (shipped rest: point-down, axis +Z from tip to pommel, blade width along X, flat normal along Y)
Vs = L.verts(sw)
s_sw = CFG["sword_scale"]
handle = Vs[(Vs[:, 2] > 1.27) & (Vs[:, 2] < 1.48) & (SW_W[:, 0] > 0.5)]
axis_xy = 0.5 * (handle[:, :2].min(0) + handle[:, :2].max(0))
P_grip_src = np.array([axis_xy[0], axis_xy[1], CFG["sword_grip_z"]])
P_grip2_src = np.array([axis_xy[0], axis_xy[1], CFG["sword_grip2_z"]])
tip_src = Vs[np.argmin(Vs[:, 2])]
top_src = Vs[np.argmax(Vs[:, 2])]
guard_z = 1.225
L_tip = (CFG["sword_grip_z"] - tip_src[2]) * s_sw

# --------------------------------------------------------------------------------------- right-hand grip frame
Vb_all = L.verts(MESHES["vw_body"])
def hand_frame(side):
    sfx = "_l" if side > 0 else "_r"
    w, kn = J["wrist" + sfx], J["knuckle" + sfx]
    f = (kn - w) / np.linalg.norm(kn - w)
    m = (np.linalg.norm(Vb_all - (w + kn) / 2, axis=1) < 0.09) & (Vb_all[:, 0] * side > 0.31)
    H = Vb_all[m]; c = H.mean(0)
    u, s_, vt = np.linalg.svd(H - c, full_matrices=False)
    n = vt[2] - f * np.dot(vt[2], f); n /= np.linalg.norm(n)
    if np.dot(n, [-side, 0, 0]) < 0:      # palm faces the thigh (inward)
        n = -n
    k = np.cross(f, n); k /= np.linalg.norm(k)
    th = J["thumb_mid" + sfx] - c
    if np.dot(th, k) < 0:                 # k toward the thumb side
        k = -k
    return w, kn, f, n, k, H

w_r, kn_r, f_r, n_r, k_r, H_r = hand_frame(-1)
# palm surface: hand verts in a slab at the finger base, farthest along n
cpt = kn_r - 0.30 * (kn_r - w_r)
slab = H_r[np.abs((H_r - cpt) @ f_r) < 0.012]
palm_off = float(np.percentile((slab - cpt) @ n_r, 97))
hilt_r = CFG["hilt_r"] * s_sw / 1.0865
grip_c = cpt + n_r * (palm_off + hilt_r * 0.9)


def blade_dir(alpha_deg):
    a = math.radians(alpha_deg)
    return math.cos(a) * k_r + math.sin(a) * f_r


alpha_carry = None
for a in np.arange(0.0, 89.0, 0.25):
    tipz = (grip_c + blade_dir(a) * L_tip)[2]
    if tipz <= CFG["sword_tip_clear"]:
        alpha_carry = float(a - 0.25)
        break
if alpha_carry is None:
    alpha_carry = 0.0
b_r = blade_dir(alpha_carry)
y_t = n_r - b_r * np.dot(n_r, b_r); y_t /= np.linalg.norm(y_t)
z_t = -b_r
x_t = np.cross(y_t, z_t)
R_sw = np.stack([x_t, y_t, z_t], 1)                          # sword local (X, Y, Z) -> world
M_sw = np.eye(4); M_sw[:3, :3] = R_sw * s_sw
M_sw[:3, 3] = grip_c - R_sw @ (P_grip_src * s_sw)
sw.data.transform(Matrix(M_sw.tolist()))
Vs2 = L.verts(sw)
xf = lambda p: (M_sw[:3, :3] @ np.asarray(p) + M_sw[:3, 3])
grip2_w = xf(P_grip2_src)
tip_w = xf(tip_src); guard_w = xf([axis_xy[0], axis_xy[1], guard_z]); top_w = xf(top_src)
rep["grip"] = {"grip_c": grip_c.tolist(), "grip2": grip2_w.tolist(), "blade_dir": b_r.tolist(), "palm_n": n_r.tolist(),
               "knuckle_axis_thumbward": k_r.tolist(), "finger_dir": f_r.tolist(), "alpha_carry_deg": alpha_carry,
               "alpha_natural_deg": CFG["alpha_natural_deg"], "tip_rest": tip_w.tolist(), "guard_rest": guard_w.tolist(),
               "pommel_top_rest": top_w.tolist(), "sword_len_m": float((top_src[2] - tip_src[2]) * s_sw),
               "palm_offset_m": palm_off, "hilt_r_m": hilt_r,
               "note": "rest = carry angle (tip above the floor, bounds); attack clips key the sword bone to grip_natural "
                       "(rotation about the palm normal through the grip, alpha_carry -> alpha_natural)"}

# --------------------------------------------------------------------------------------------------- skeleton
def jl(n):
    return J[n]

BONES = []   # (name, head, tail, parent, zref, deform)
FWD = np.array([0, -1.0, 0])
BONES += [("pelvis", jl("pelvis"), jl("spine_01"), "root", FWD, True),
          ("spine_01", jl("spine_01"), jl("spine_02"), "pelvis", FWD, True),
          ("spine_02", jl("spine_02"), jl("spine_03"), "spine_01", FWD, True),
          ("spine_03", jl("spine_03"), jl("neck_01"), "spine_02", FWD, True),
          ("neck_01", jl("neck_01"), jl("head"), "spine_03", FWD, True),
          ("head", jl("head"), jl("head_top"), "neck_01", FWD, True)]
for side, s in ((1, "_l"), (-1, "_r")):
    w, kn, f, n, k, _ = hand_frame(side)
    BONES += [("clavicle" + s, jl("clav_in" + s), jl("shoulder" + s), "spine_03", FWD, True),
              ("upperarm" + s, jl("shoulder" + s), jl("elbow" + s), "clavicle" + s, FWD, True),
              ("lowerarm" + s, jl("elbow" + s), jl("wrist" + s), "upperarm" + s, FWD, True),
              ("lowerarm_twist_01" + s, jl("forearm_mid" + s), jl("wrist" + s), "lowerarm" + s, FWD, True),
              ("hand" + s, jl("wrist" + s), jl("knuckle" + s), "lowerarm" + s, n, True),
              ("fingers_01" + s, jl("knuckle" + s), jl("finger_mid" + s), "hand" + s, n, True),
              ("fingers_02" + s, jl("finger_mid" + s), jl("finger_tip" + s), "fingers_01" + s, n, True),
              ("thumb_01" + s, jl("thumb_base" + s), jl("thumb_mid" + s), "hand" + s, n, True),
              ("thumb_02" + s, jl("thumb_mid" + s), jl("thumb_tip" + s), "thumb_01" + s, n, True),
              ("thigh" + s, jl("hip" + s), jl("knee" + s), "pelvis", FWD, True),
              ("calf" + s, jl("knee" + s), jl("ankle" + s), "thigh" + s, FWD, True),
              ("foot" + s, jl("ankle" + s), jl("ball" + s), "calf" + s, np.array([0, 0, 1.0]), True),
              ("ball" + s, jl("ball" + s), jl("toe" + s), "foot" + s, np.array([0, 0, 1.0]), True)]
BONES.append(("sword", grip_c, grip_c + b_r * 0.25, "hand_r", n_r, True))
th0, th1 = (xf(shipped_bones["tassel.0"][0] / 1.0), xf(shipped_bones["tassel.0"][1]))
th2 = xf(shipped_bones["tassel.1"][1])
# the shipped tassel bones were in the shipped frame: map them through the same sword transform
BONES.append(("tassel.0", th0, th1, "sword", n_r, True))
BONES.append(("tassel.1", th1, th2, "tassel.0", n_r, True))

# chains: cape (5 x 5), hair back (3 x 4), hair front (2 x 4), tabard (3)
Vc_all = L.verts(MESHES["vw_cape"])
yc = CFG["cape_yc"]
TH_c = np.degrees(np.arctan2(Vc_all[:, 0], Vc_all[:, 1] - yc))
R_c = np.hypot(Vc_all[:, 0], Vc_all[:, 1] - yc)
CAPE = {}
for ci, thc in enumerate(CFG["cape_cols_deg"]):
    pts = []
    for z in CFG["cape_z"]:
        score = np.abs(TH_c - thc) / 9.0 + np.abs(Vc_all[:, 2] - z) / 0.035
        m = np.argsort(score)[:60]
        r = np.percentile(R_c[m], 60)
        a = math.radians(thc)
        pts.append(np.array([math.sin(a) * r, yc + math.cos(a) * r, z]))
    CAPE[ci] = pts
    for si in range(len(pts) - 1):
        BONES.append(("cape_%d_%d" % (ci, si), pts[si], pts[si + 1], "spine_03" if si == 0 else "cape_%d_%d" % (ci, si - 1),
                      np.array([math.sin(math.radians(thc)), math.cos(math.radians(thc)), 0.0]), True))
Vh_all = L.verts(MESHES["vw_hair"])
HAIR = {}
front_m = (Vh_all[:, 1] < 0.0) & (Vh_all[:, 2] < 1.76) & (np.abs(Vh_all[:, 0]) > 0.04)
back_m = (Vh_all[:, 1] > 0.03) & (Vh_all[:, 2] < 1.80)
for nm, xs in zip(("R", "C", "L"), CFG["hair_back_x"]):
    pts = []
    for z in CFG["hair_back_z"]:
        m = back_m & (np.abs(Vh_all[:, 0] - xs) < 0.05) & (np.abs(Vh_all[:, 2] - z) < 0.03)
        pts.append(np.array([xs, float(np.median(Vh_all[m, 1])) if m.sum() > 3 else 0.1, z]))
    HAIR["back_" + nm] = pts
for nm, sgn in (("L", 1), ("R", -1)):
    pts = []
    for z in CFG["hair_front_z"]:
        m = front_m & (Vh_all[:, 0] * sgn > 0) & (np.abs(Vh_all[:, 2] - z) < 0.025)
        pts.append(np.median(Vh_all[m], 0) if m.sum() > 3 else np.array([0.1 * sgn, -0.08, z]))
    HAIR["front_" + nm] = pts
for ch, pts in HAIR.items():
    for si in range(len(pts) - 1):
        BONES.append(("hair_%s_%d" % (ch, si), pts[si], pts[si + 1], "head" if si == 0 else "hair_%s_%d" % (ch, si - 1),
                      np.array([0, -1.0, 0]) if ch.startswith("back") else np.array([0, 0, 1.0]), True))
TAB = [np.array([0.0, -0.115, z]) for z in CFG["tabard_z"]]
for si in range(len(TAB) - 1):
    BONES.append(("tabard_%d" % si, TAB[si], TAB[si + 1], "pelvis" if si == 0 else "tabard_%d" % (si - 1), FWD, True))

arm = bpy.data.armatures.new("vampwarrior_rig")
rig = bpy.data.objects.new("vampwarrior_rig", arm)
sc.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig
for o in sc.objects:
    o.select_set(o is rig)
bpy.ops.object.mode_set(mode="EDIT")
eb = arm.edit_bones.new("root"); eb.head = (0, 0, 0); eb.tail = (0, 0.25, 0); eb.roll = 0.0; eb.use_deform = True
for (nm, h, t_, p, z, dfm) in BONES:
    e = arm.edit_bones.new(nm)
    e.head = Vector(h); e.tail = Vector(t_)
    e.align_roll(Vector(z))
    e.parent = arm.edit_bones[p]; e.use_connect = False; e.use_deform = dfm
bpy.ops.object.mode_set(mode="OBJECT")
BN = ["root"] + [b[0] for b in BONES]
HEAD = {b[0]: np.array(b[1], float) for b in BONES}; TAIL = {b[0]: np.array(b[2], float) for b in BONES}
HEAD["root"] = np.zeros(3); TAIL["root"] = np.array([0, 0.25, 0])
PARENT = {b[0]: b[3] for b in BONES}

# ----------------------------------------------------------------------------------------------------- helpers
def weld(o, tol=1e-5):
    V = L.verts(o)
    key = np.round(V / tol).astype(np.int64)
    uk, inv = np.unique(key, axis=0, return_inverse=True)
    inv = inv.ravel()
    U = np.zeros((len(uk), 3)); np.add.at(U, inv, V); U /= np.bincount(inv)[:, None]
    E = L.edges(o); E = inv[E]; E = E[E[:, 0] != E[:, 1]]
    E = np.unique(np.sort(E, 1), axis=0)
    return V, U, inv, E


def laplace(W, E, n, iters, mask=None, lam=0.5):
    for _ in range(iters):
        deg = np.bincount(E.ravel(), minlength=n).astype(float)
        S = np.zeros_like(W)
        np.add.at(S, E[:, 0], W[E[:, 1]]); np.add.at(S, E[:, 1], W[E[:, 0]])
        A = S / np.maximum(deg, 1)[:, None]
        upd = np.where(deg[:, None] > 0, (1 - lam) * W + lam * A, W)
        W = upd if mask is None else np.where(mask[:, None], upd, W)
    return W


def segdist(P, a, b):
    d = b - a; L2 = float(d @ d)
    t = np.clip((P - a) @ d / max(L2, 1e-12), 0, 1)
    return np.linalg.norm(P - (a + np.outer(t, d)), axis=1), t


def sstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def hat_weights(x, centers):
    """piecewise-linear partition of unity over increasing centers (clamped at the ends) -> (n, len(centers))"""
    x = np.clip(np.asarray(x, float), centers[0], centers[-1])
    W = np.zeros((len(x), len(centers)))
    i = np.clip(np.searchsorted(centers, x, side="right") - 1, 0, len(centers) - 2)
    t = (x - centers[i]) / (centers[i + 1] - centers[i])
    W[np.arange(len(x)), i] = 1 - t
    W[np.arange(len(x)), i + 1] += t
    return W


IDX = {n: i for i, n in enumerate(BN)}
NB = len(BN)

# ------------------------------------------------------------------------------------------------ body weights
Vb, Ub, inv_b, Eb = weld(MESHES["vw_body"])
nu = len(Ub)
band = CFG["bands"]
BODY_BONES = ["pelvis", "spine_01", "spine_02", "spine_03", "neck_01", "head"] + \
    [p + s for s in ("_l", "_r") for p in ("clavicle", "upperarm", "lowerarm", "hand", "fingers_01", "fingers_02",
                                           "thumb_01", "thumb_02", "thigh", "calf", "foot", "ball")]
D = {b: segdist(Ub, HEAD[b], TAIL[b])[0] for b in BODY_BONES}
# per-bone radius: median distance of the verts that are nearest to it (2 rounds)
Dm = np.stack([D[b] for b in BODY_BONES], 1)
rad = {}
near = np.argmin(Dm, 1)
for i, b in enumerate(BODY_BONES):
    rad[b] = float(np.median(Dm[near == i, i])) if (near == i).sum() > 20 else 0.03
for b in ("spine_01", "spine_02", "spine_03", "pelvis"):
    rad[b] = max(rad[b], 0.11)
Dn = Dm / np.array([rad[b] for b in BODY_BONES])[None, :]
rep["body_bone_radius"] = {k: round(v, 4) for k, v in rad.items()}
CHAINS = {"spine": ["pelvis", "spine_01", "spine_02", "spine_03", "neck_01", "head"]}
for s in ("_l", "_r"):
    CHAINS["arm" + s] = ["clavicle" + s, "upperarm" + s, "lowerarm" + s, "hand" + s, "fingers_01" + s, "fingers_02" + s,
                         "thumb_01" + s, "thumb_02" + s]
    CHAINS["leg" + s] = ["thigh" + s, "calf" + s, "foot" + s, "ball" + s]
cd = {c: np.min(np.stack([Dn[:, BODY_BONES.index(b)] for b in bs], 1), 1) for c, bs in CHAINS.items()}
cn = list(CHAINS)
CD = np.stack([cd[c] for c in cn], 1)
CW = np.exp(-(CD - CD.min(1, keepdims=True)) / CFG["chain_tau"])
CW[CW < 0.05] = 0
CW /= CW.sum(1, keepdims=True)


def partition(P, seq, joints):
    """seq: bones b0..bm along a chain, joints: [(point, u_dir, halfband)] between b_k and b_k+1 -> (n, m+1) weights"""
    S = [np.ones(len(P))]
    for (jp, u, h) in joints:
        S.append(sstep(-h, h, (P - jp) @ u))
    S.append(np.zeros(len(P)))
    return np.stack([S[k] * (1 - S[k + 1]) for k in range(len(seq))], 1)


def ujoint(a, b):
    da = TAIL[a] - HEAD[a]; db = TAIL[b] - HEAD[b]
    u = da / np.linalg.norm(da) + db / np.linalg.norm(db)
    return u / np.linalg.norm(u)


Wb = np.zeros((nu, NB))
# spine
sp = CHAINS["spine"]
jts = []
for a, b in zip(sp[:-1], sp[1:]):
    jp = HEAD[b].copy()
    if b == "head":
        jp = np.array([HEAD[b][0], HEAD[b][1], CFG["neck_head_z"]])
    jts.append((jp, ujoint(a, b), band["%s>%s" % (a, b)]))
Wsp = partition(Ub, sp, jts)
for k, b in enumerate(sp):
    Wb[:, IDX[b]] += CW[:, cn.index("spine")] * Wsp[:, k]
for s in ("_l", "_r"):
    # arm: spine_03 > clavicle > upperarm > lowerarm > hand > (fingers | thumb)
    dth = np.minimum(Dn[:, BODY_BONES.index("thumb_01" + s)], Dn[:, BODY_BONES.index("thumb_02" + s)])
    dfi = np.minimum(Dn[:, BODY_BONES.index("fingers_01" + s)], Dn[:, BODY_BONES.index("fingers_02" + s)])
    is_th = dth < dfi
    base = ["spine_03", "clavicle" + s, "upperarm" + s, "lowerarm" + s, "hand" + s]
    jb = [(HEAD["clavicle" + s], ujoint("spine_03", "clavicle" + s) * 0 + (TAIL["clavicle" + s] - HEAD["clavicle" + s]) /
           np.linalg.norm(TAIL["clavicle" + s] - HEAD["clavicle" + s]), band["spine_03>clavicle"]),
          (HEAD["upperarm" + s] - 0.035 * (TAIL["clavicle" + s] - HEAD["clavicle" + s]) /
           np.linalg.norm(TAIL["clavicle" + s] - HEAD["clavicle" + s]), ujoint("clavicle" + s, "upperarm" + s),
           band["clavicle>upperarm"]),     # v1d: split 3.5 cm medial of the shoulder -> the pauldron cap rides the upper arm
          (HEAD["lowerarm" + s], ujoint("upperarm" + s, "lowerarm" + s), band["upperarm>lowerarm"]),
          (HEAD["hand" + s], ujoint("lowerarm" + s, "hand" + s), band["lowerarm>hand"])]
    for sub, extra, ej in ((~is_th, ["fingers_01" + s, "fingers_02" + s],
                            [(HEAD["fingers_01" + s], ujoint("hand" + s, "fingers_01" + s), band["hand>fingers_01"]),
                             (HEAD["fingers_02" + s], ujoint("fingers_01" + s, "fingers_02" + s), band["fingers_01>fingers_02"])]),
                           (is_th, ["thumb_01" + s, "thumb_02" + s],
                            [(HEAD["thumb_01" + s], ujoint("hand" + s, "thumb_01" + s), band["hand>thumb_01"]),
                             (HEAD["thumb_02" + s], ujoint("thumb_01" + s, "thumb_02" + s), band["thumb_01>thumb_02"])])):
        seq = base + extra
        Wa = partition(Ub, seq, jb + ej)
        cw = CW[:, cn.index("arm" + s)] * sub
        for k, b in enumerate(seq):
            Wb[:, IDX[b]] += cw * Wa[:, k]
    # leg: pelvis > thigh > calf > foot > ball
    seq = ["pelvis", "thigh" + s, "calf" + s, "foot" + s, "ball" + s]
    jl_ = [(HEAD["thigh" + s] + np.array([0, 0, 0.0]), np.array([0, 0, -1.0]), band["pelvis>thigh"]),     # v1c: blend at the crease
           (HEAD["calf" + s], ujoint("thigh" + s, "calf" + s), band["thigh>calf"]),
           (HEAD["foot" + s], ujoint("calf" + s, "foot" + s), band["calf>foot"]),
           (HEAD["ball" + s], ujoint("foot" + s, "ball" + s), band["foot>ball"])]
    Wl = partition(Ub, seq, jl_)
    for k, b in enumerate(seq):
        Wb[:, IDX[b]] += CW[:, cn.index("leg" + s)] * Wl[:, k]
# forearm twist: the distal part of the lowerarm weight
for s in ("_l", "_r"):
    e, w = HEAD["lowerarm" + s], TAIL["lowerarm" + s]
    t = np.clip((Ub - e) @ (w - e) / float((w - e) @ (w - e)), 0, 1)
    f = sstep(0.3, 0.95, t) * 0.85
    la = Wb[:, IDX["lowerarm" + s]].copy()
    Wb[:, IDX["lowerarm_twist_01" + s]] += la * f
    Wb[:, IDX["lowerarm" + s]] = la * (1 - f)
# neck / collar: the collar flare (outside the neck skin) rides spine_03 / neck_01, never the head
r_neck = np.hypot(Ub[:, 0] - HEAD["neck_01"][0], Ub[:, 1] - HEAD["neck_01"][1] - 0.0)
collar = (r_neck > 0.062) & (Ub[:, 2] > 1.62 + 0.4 * np.maximum(0.0, r_neck - 0.09))   # not the shoulder tops
Wb[collar] = 0; Wb[collar, IDX["spine_03"]] = 0.7; Wb[collar, IDX["neck_01"]] = 0.3
# tabard strip
# the strip is a thick sheet (front y ~ -0.12, back ~ -0.098): grow it over the welded graph from verts that are surely
# strip, staying inside its box, so its back face is not split from its front face
box = (np.abs(Ub[:, 0]) < 0.07) & (Ub[:, 1] < -0.075) & (Ub[:, 2] < 0.925) & (Ub[:, 2] > 0.38)
strip = (np.abs(Ub[:, 0]) < 0.035) & (Ub[:, 1] < -0.108) & (Ub[:, 2] < 0.85) & (Ub[:, 2] > 0.45)
for _ in range(200):
    nb = np.zeros(nu, bool)
    nb[Eb[strip[Eb[:, 0]], 1]] = True; nb[Eb[strip[Eb[:, 1]], 0]] = True
    grow = nb & box & ~strip
    if not grow.any():
        break
    strip |= grow
strip |= box & (np.abs(Ub[:, 0]) < 0.05) & (Ub[:, 2] < 0.85)     # nothing else lives between the legs below the crotch
seq = ["pelvis", "tabard_0", "tabard_1", "tabard_2"]
jt = [(TAB[0] - np.array([0, 0, 0.03]), np.array([0, 0, -1.0]), 0.03),
      (TAB[1], np.array([0, 0, -1.0]), 0.05), (TAB[2], np.array([0, 0, -1.0]), 0.05)]
Wt = partition(Ub[strip], seq, jt)
Wb[strip] = 0
for k, b in enumerate(seq):
    Wb[strip, IDX[b]] = Wt[:, k]
rep["body_masks"] = {"collar": int(collar.sum()), "tabard_strip": int(strip.sum())}
Wb /= np.maximum(Wb.sum(1, keepdims=True), 1e-9)
Wb = laplace(Wb, Eb, nu, CFG["laplace_iters"], mask=~(collar | strip))


def finish(W, maxinf=4, prune=0.01):
    W = W.copy()
    W[W < prune] = 0
    if maxinf:
        o = np.argsort(-W, 1)
        keep = np.zeros_like(W, bool)
        np.put_along_axis(keep, o[:, :maxinf], True, 1)
        W[~keep] = 0
    s = W.sum(1, keepdims=True)
    return W / np.maximum(s, 1e-9)


Wb = finish(Wb)
WB_U = Wb                                  # welded body weights (for the copies below)
BODY_KD = KDTree(len(Ub))
for i, p in enumerate(Ub):
    BODY_KD.insert(Vector(p), i)
BODY_KD.balance()


def body_copy(P, exclude=(), k=8, allow=None):
    """distance-weighted mean of the k nearest welded body verts' weights. allow: bone names the copy may use; rows whose
    copied weight falls mostly outside it come back with ok=False (the caller keeps its own weights there)."""
    out = np.zeros((len(P), NB)); ok = np.ones(len(P), bool)
    for i, p in enumerate(P):
        hits = BODY_KD.find_n(Vector(p), k)
        ws = np.array([1.0 / max(h[2], 1e-4) for h in hits])
        out[i] = (ws[:, None] * WB_U[[h[1] for h in hits]]).sum(0) / ws.sum()
    if exclude:
        out[:, [IDX[b] for b in exclude]] = 0
    if allow is not None:
        al = np.zeros(NB, bool); al[[IDX[b] for b in allow]] = True
        frac = out[:, al].sum(1) / np.maximum(out.sum(1), 1e-9)
        ok = frac > 0.6
        out[:, ~al] = 0
    s = out.sum(1)
    out[s < 1e-6, IDX["spine_03"]] = 1.0
    out /= out.sum(1, keepdims=True)
    return out, ok


# body surface BVH for distances
bmb = bmesh.new(); bmb.from_mesh(MESHES["vw_body"].data); bmb.transform(MESHES["vw_body"].matrix_world)
BVH_B = BVHTree.FromBMesh(bmb)


def body_dist(P):
    d = np.empty(len(P)); sgn = np.empty(len(P))
    for i, p in enumerate(P):
        loc, nrm, fi, dist = BVH_B.find_nearest(Vector(p))
        d[i] = dist
        sgn[i] = 1.0 if (Vector(p) - loc).dot(nrm) >= 0 else -1.0
    return d, sgn


# ------------------------------------------------------------------------------------------------ head weights
Vhd, Uhd, inv_hd, Ehd = weld(MESHES["vw_head"])
Whd = np.zeros((len(Uhd), NB)); Whd[:, IDX["head"]] = 1.0
low = Uhd[:, 2] < CFG["neck_head_z"] + 0.03
if low.any():
    cp, _ = body_copy(Uhd[low], k=4)
    f = sstep(CFG["neck_head_z"] + 0.03, CFG["neck_head_z"] - 0.005, Uhd[low, 2])[:, None]
    Whd[low] = (1 - f) * Whd[low] + f * cp
Whd = finish(Whd)
rep["head"] = {"rigid_verts": int((Whd[:, IDX["head"]] > 0.999).sum()), "neck_band_verts": int(low.sum())}

# ------------------------------------------------------------------------------------------------ cape weights
Vc, Uc, inv_c, Ec = weld(MESHES["vw_cape"])
th = np.degrees(np.arctan2(Uc[:, 0], Uc[:, 1] - yc))
cols = np.array(CFG["cape_cols_deg"])
WCcol = hat_weights(th, cols)
zs = np.array(CFG["cape_z"])
mids = 0.5 * (zs[:-1] + zs[1:])      # bone mid heights (descending)
nseg = len(mids)
z = Uc[:, 2]
WCseg = hat_weights(z, mids[::-1])[:, ::-1]
Wc = np.zeros((len(Uc), NB))
for ci in range(len(cols)):
    for si in range(nseg):
        Wc[:, IDX["cape_%d_%d" % (ci, si)]] = WCcol[:, ci] * WCseg[:, si]
dcb, sgn_cb = body_dist(Uc)
CAPE_ALLOW = ["spine_01", "spine_02", "spine_03", "neck_01"] + [p + s for s in ("_l", "_r") for p in
                                                                ("clavicle", "upperarm", "lowerarm", "lowerarm_twist_01")]
Wcopy, copy_ok = body_copy(Uc, allow=CAPE_ALLOW)
# b2: the contact band (not the rims) copies the torso / shoulder / upper arm only -- a forearm-copied band dragged the cape
# sides out into "wings" on arms-out (b1 sheet)
NOFORE = [b for b in CAPE_ALLOW if not b.startswith("lowerarm")]
Wcopy_nf, copy_ok_nf = body_copy(Uc, allow=NOFORE)
w_top = sstep(CFG["cape_z"][0] - 0.08, CFG["cape_z"][0] + 0.03, z)
w_contact = (1 - sstep(0.004, 0.045, dcb)) * sstep(1.20, 1.32, z)
rims = (dcb < 0.002) & copy_ok
w_body = np.maximum(w_top, w_contact) * copy_ok_nf + w_top * (~copy_ok_nf)
Wc = (1 - w_body)[:, None] * Wc + w_body[:, None] * Wcopy_nf
# cut rims: copy the filling arm / shoulder at the rim, fading over 12 cm of cape (geodesic over the welded graph) so a
# moving arm drags a wide band, not one ring of triangles; forearm rims fade over 5 cm (limits the arms-out "wings")
import heapq
adj = [[] for _ in range(len(Uc))]
el = np.linalg.norm(Uc[Ec[:, 0]] - Uc[Ec[:, 1]], axis=1)
for (a_, b_), l_ in zip(Ec, el):
    adj[a_].append((b_, l_)); adj[b_].append((a_, l_))


def geod(seeds, lim):
    gd = np.full(len(Uc), np.inf)
    hq = [(0.0, int(i)) for i in np.where(seeds)[0]]
    for _, i in hq:
        gd[i] = 0.0
    heapq.heapify(hq)
    while hq:
        d0, i = heapq.heappop(hq)
        if d0 > gd[i] or d0 > lim:
            continue
        for j, l_ in adj[i]:
            if d0 + l_ < gd[j]:
                gd[j] = d0 + l_; heapq.heappush(hq, (d0 + l_, j))
    return gd


fore = np.zeros(NB, bool)
fore[[IDX[b] for b in ("lowerarm_l", "lowerarm_r", "lowerarm_twist_01_l", "lowerarm_twist_01_r")]] = True
fore_share = Wcopy[:, fore].sum(1)
rim_fore = rims & (fore_share > 0.5)
g_sh = geod(rims & ~rim_fore, CFG["rim_fade_m"]); g_fo = geod(rim_fore, CFG["rim_fade_fore_m"])
w_rim = np.maximum(1 - sstep(0.0, CFG["rim_fade_m"], g_sh), 1 - sstep(0.0, CFG["rim_fade_fore_m"], g_fo)) * copy_ok
w_rim[rims] = 1.0
Wc = (1 - w_rim)[:, None] * Wc + w_rim[:, None] * Wcopy
rep["cape_rims"] = {"shoulder_torso_upperarm": int((rims & ~rim_fore).sum()), "forearm": int(rim_fore.sum()),
                    "fade_m": [CFG["rim_fade_m"], CFG["rim_fade_fore_m"]]}
Wc = laplace(Wc, Ec, len(Uc), 6, mask=~rims)
Wc = finish(Wc)
rim_bones = {}
for i in np.where(rims)[0]:
    b = BN[int(np.argmax(Wc[i]))]
    rim_bones[b] = rim_bones.get(b, 0) + 1
rep["cape"] = {"rim_verts": int(rims.sum()), "rim_dominant_bones": rim_bones, "contact_band_verts": int((w_contact > 0.5).sum()),
               "inside_body_at_rest": int(((sgn_cb < 0) & (dcb > 0.001)).sum()), "chain_pts": {k: [p.tolist() for p in v] for k, v in CAPE.items()}}

# ------------------------------------------------------------------------------------------------ hair weights
Vh, Uh, inv_h, Eh = weld(MESHES["vw_hair"])
Wh = np.zeros((len(Uh), NB))
z = Uh[:, 2]
w_head = sstep(1.705, 1.76, z)
is_front = (Uh[:, 1] < 0.015) & (np.abs(Uh[:, 0]) > 0.035)
for ch, pts in HAIR.items():
    zz = np.array([p[2] for p in pts]); md = 0.5 * (zz[:-1] + zz[1:]); nseg = len(md)
    seg = hat_weights(z, md[::-1])[:, ::-1]
    if ch.startswith("back"):
        k = ("R", "C", "L").index(ch[-1])
        cw = hat_weights(Uh[:, 0], np.array(CFG["hair_back_x"]))[:, k]
        cw = cw * (~is_front)
    else:
        cw = (is_front & ((Uh[:, 0] > 0) == (ch[-1] == "L"))).astype(float)
    for si in range(nseg):
        Wh[:, IDX["hair_%s_%d" % (ch, si)]] += cw * seg[:, si]
s_ = Wh.sum(1)
Wh[s_ < 1e-6, IDX["head"]] = 1.0
Wh /= Wh.sum(1, keepdims=True)
Wh = (1 - w_head)[:, None] * Wh
Wh[:, IDX["head"]] += w_head
Wh = laplace(Wh, Eh, len(Uh), 2)
Wh = finish(Wh)
rep["hair"] = {"crown_rigid_verts": int((Wh[:, IDX["head"]] > 0.999).sum()), "front_verts": int(is_front.sum()),
               "chain_pts": {k: [p.tolist() for p in v] for k, v in HAIR.items()}}
Wcap = np.zeros((len(L.verts(MESHES["vw_hair_cap"])), NB)); Wcap[:, IDX["head"]] = 1.0

# ------------------------------------------------------------------------------------------------ sword weights
Wsw = np.zeros((len(Vs2), NB))
SW_W[SW_W.sum(1) < 1e-6, 0] = 1.0
SW_W /= SW_W.sum(1, keepdims=True)
for k, b in enumerate(("sword", "tassel.0", "tassel.1")):
    Wsw[:, IDX[b]] = SW_W[:, k]


# ------------------------------------------------------------------------------------------------ assign
def assign(o, Wv):
    o.vertex_groups.clear()
    used = np.where(Wv.sum(0) > 0)[0]
    groups = {}
    for bi in used:
        groups[bi] = o.vertex_groups.new(name=BN[bi])
    for bi in used:
        col = Wv[:, bi]
        nz = np.where(col > 0)[0]
        # group verts by identical weight to batch the add() calls
        vals = np.round(col[nz], 5)
        order = np.argsort(vals)
        nz, vals = nz[order], vals[order]
        cuts = np.where(np.diff(vals) != 0)[0] + 1
        for seg_i, seg_v in zip(np.split(nz, cuts), np.split(vals, cuts)):
            groups[bi].add(seg_i.tolist(), float(seg_v[0]), "REPLACE")
    m = o.modifiers.new("rig", "ARMATURE"); m.object = rig; m.use_deform_preserve_volume = False
    o.parent = rig
    o.matrix_parent_inverse = rig.matrix_world.inverted()


assign(MESHES["vw_body"], WB_U[inv_b])
assign(MESHES["vw_head"], Whd[inv_hd])
assign(MESHES["vw_cape"], Wc[inv_c])
assign(MESHES["vw_hair"], Wh[inv_h])
assign(MESHES["vw_hair_cap"], Wcap)
assign(sw, Wsw)

# colour sets on every textured mesh: 'Col' white (COLOR_0 = albedo multiplier in Godot), 'Glow' black
for n, o in MESHES.items():
    me = o.data
    for nm, val in (("Col", 1.0), ("Glow", 0.0)):
        if nm not in me.color_attributes:
            a = me.color_attributes.new(nm, "BYTE_COLOR", "CORNER")
            buf = np.full(len(me.loops) * 4, val); buf[3::4] = 1.0
            a.data.foreach_set("color", buf)
    me.color_attributes.active_color = me.color_attributes["Col"]
    me.color_attributes.render_color_index = me.color_attributes.active_color_index

# ------------------------------------------------------------------------------------------------ VFX anchors
def empty(name, bone, pos, size=0.04):
    e = bpy.data.objects.new(name, None)
    e.empty_display_type = "PLAIN_AXES"; e.empty_display_size = size
    sc.collection.objects.link(e)
    e.parent = rig; e.parent_type = "BONE"; e.parent_bone = bone
    bpy.context.view_layer.update()
    e.matrix_world = Matrix.Translation(Vector(pos))
    return e


chest_p = np.array([0.0, -0.17, 1.45])
hand_l_c = 0.5 * (J["wrist_l"] + J["knuckle_l"]) + hand_frame(1)[3] * 0.02
ANCH = {"blade_tip": ("sword", tip_w), "blade_base": ("sword", guard_w), "hand_r": ("hand_r", grip_c),
        "hand_l": ("hand_l", hand_l_c), "chest": ("spine_03", chest_p)}
for nm, (bn, p) in ANCH.items():
    empty(nm, bn, p)
rep["anchors"] = {k: {"bone": v[0], "rest_pos": [round(float(x), 4) for x in v[1]]} for k, v in ANCH.items()}

# ------------------------------------------------------------------------------------------------ report + save
rep["bones"] = {"count": len(BN), "deform": len(BN), "names": BN}
rep["chains"] = {"cape": "cape_<col 0..8 R->L>_<seg 0..5> (9 x 6), parent spine_03",
                 "hair_back": "hair_back_<R|C|L>_<0..3>, parent head", "hair_front": "hair_front_<L|R>_<0..3>, parent head",
                 "tabard": "tabard_0..2, parent pelvis (the front loin strip)", "tassel": "tassel.0..1, parent sword"}
tri = {n: L.ntris(o) for n, o in MESHES.items()}; tri["vw_sword"] = L.ntris(sw)
rep["tris"] = tri; rep["tris_total"] = sum(tri.values())
# rest bounds
allV = np.concatenate([L.verts(o) for o in list(MESHES.values()) + [sw]])
bodyV = np.concatenate([L.verts(MESHES[n]) for n in ("vw_body", "vw_head")])
rep["rest_bounds"] = {"all_min": allV.min(0).tolist(), "all_max": allV.max(0).tolist(),
                      "height_all": float(allV[:, 2].max() - allV[:, 2].min()),
                      "height_body_head": float(bodyV[:, 2].max() - bodyV[:, 2].min()),
                      "centre_xy_all": (0.5 * (allV.min(0) + allV.max(0)))[:2].tolist()}
rep["seconds"] = round(time.time() - t0, 1)
for o in list(MESHES.values()) + [sw]:      # mesh data named like its object (glb mesh names: no '.001')
    o.data.name = o.name
out_blend = C.RIG_BLEND
bpy.ops.wm.save_as_mainfile(filepath=out_blend, compress=False)
rep["blend"] = out_blend
C.jsave(C.OUT + "/rig.json", rep)
np.savez_compressed(C.WORK + "/s5_weights.npz", BN=np.array(BN), WB=WB_U, inv_b=inv_b, WC=Wc, inv_c=inv_c, WH=Wh, inv_h=inv_h)
print("S5", json.dumps({k: rep[k] for k in ("tris", "tris_total", "rest_bounds", "grip", "cape", "head", "seconds")}, default=str))
