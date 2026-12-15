"""humanoid_rig_kit.py (Blender, background) -- <config.json> : the generic humanoid game rig (route 2026-12-14, item 1).

The Vampire Warrior rig_v1d method made config-driven, so a new hero needs a config + a joint fit, not a rewrite:
  skeleton  UE-mannequin names: root > pelvis > spine_01..03 > neck_01 > head; clavicle / upperarm / lowerarm (+ lowerarm_twist_01)
            / hand / fingers_01..02 + thumb_01..02 per side; thigh / calf / foot / ball per side; plus the config's secondary
            chains (hair, hood, strings, ...). Rolls: local Z forward (-Y) on every bone, hand / finger bones Z = palm normal,
            local X = the flexion axis on the limbs (VW-verified convention).
  weights   on WELDED positions (Pixal3D meshes are split along UV seams): body = chain partition with joint bands, radius-
            normalised nearest-chain blend, light Laplacian; the neck / head split is a slanted plane (the jaw rides the
            head, the neck skin the neck); head-mesh verts below it get the SAME spine partition as the body (seam-consistent);
            garment regions (config 'regions') override with fixed bone mixes; secondary chains = column x segment hats
            inside a mask, faded into their parent weights.
config: see design/reference/mateo_civilian/rig_v1/rig_config.json (paths, joints json, mesh roles, bands, splits, chains).
out: the rig blend + rig.json (bones, weight stats, chain points) + weights npz.
helpers  config "helpers": half-rotation helper bones on the limb joints (route item 2), see the HELPERS block.
VW regression (rebuild drop 1 through this kit) is NOT done yet: the VW sword / cape / tabard specials are not in the kit.
"""
import sys, os, json, math, time
import numpy as np
import bpy, bmesh
from mathutils import Vector, Matrix
from mathutils.kdtree import KDTree

t0 = time.time()
CFG = json.load(open(sys.argv[sys.argv.index("--") + 1]))
J = {k: np.array(v, float) for k, v in json.load(open(CFG["joints"]))["joints"].items()}
for s in ("_l", "_r"):
    J["forearm_mid" + s] = 0.5 * (J["elbow" + s] + J["wrist" + s])
bpy.ops.wm.open_mainfile(filepath=CFG["blend_in"])
sc = bpy.context.scene
MESH = {role: bpy.data.objects[n] for role, n in CFG["meshes"].items()}
rep = {"config": CFG}


def verts(o):
    co = np.empty(len(o.data.vertices) * 3); o.data.vertices.foreach_get("co", co)
    M = np.array(o.matrix_world); return co.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]


def edges(o):
    E = np.empty(len(o.data.edges) * 2, dtype=np.int64); o.data.edges.foreach_get("vertices", E); return E.reshape(-1, 2)


def weld(o, tol=1e-5):
    V = verts(o); key = np.round(V / tol).astype(np.int64)
    uk, inv = np.unique(key, axis=0, return_inverse=True); inv = inv.ravel()
    U = np.zeros((len(uk), 3)); np.add.at(U, inv, V); U /= np.bincount(inv)[:, None]
    E = inv[edges(o)]; E = E[E[:, 0] != E[:, 1]]; E = np.unique(np.sort(E, 1), axis=0)
    return V, U, inv, E


def laplace(W, E, n, iters, mask=None, lam=0.5):
    for _ in range(iters):
        deg = np.bincount(E.ravel(), minlength=n).astype(float); S = np.zeros_like(W)
        np.add.at(S, E[:, 0], W[E[:, 1]]); np.add.at(S, E[:, 1], W[E[:, 0]])
        upd = np.where(deg[:, None] > 0, (1 - lam) * W + lam * S / np.maximum(deg, 1)[:, None], W)
        W = upd if mask is None else np.where(mask[:, None], upd, W)
    return W


def segdist(P, a, b):
    d = b - a; t = np.clip((P - a) @ d / max(float(d @ d), 1e-12), 0, 1)
    return np.linalg.norm(P - (a + np.outer(t, d)), axis=1)


def sstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1); return t * t * (3 - 2 * t)


def hat_weights(x, centers):
    centers = np.asarray(centers, float); x = np.clip(np.asarray(x, float), centers[0], centers[-1])
    W = np.zeros((len(x), len(centers)))
    if len(centers) == 1:
        W[:, 0] = 1; return W
    i = np.clip(np.searchsorted(centers, x, side="right") - 1, 0, len(centers) - 2)
    t = (x - centers[i]) / (centers[i + 1] - centers[i])
    W[np.arange(len(x)), i] = 1 - t; W[np.arange(len(x)), i + 1] += t
    return W


def finish(W, maxinf=4, prune=0.01):
    W = W.copy(); W[W < prune] = 0
    o = np.argsort(-W, 1); keep = np.zeros_like(W, bool); np.put_along_axis(keep, o[:, :maxinf], True, 1); W[~keep] = 0
    return W / np.maximum(W.sum(1, keepdims=True), 1e-9)


# ------------------------------------------------------------------------------------------------ hand frames
Vb_all = verts(MESH["body"])


def hand_frame(side):
    sfx = "_l" if side > 0 else "_r"
    w, kn = J["wrist" + sfx], J["knuckle" + sfx]; f = (kn - w) / np.linalg.norm(kn - w)
    m = (np.linalg.norm(Vb_all - (w + kn) / 2, axis=1) < CFG.get("hand_r", 0.07)) & (Vb_all[:, 0] * side > abs(w[0]) - 0.02)
    H = Vb_all[m]; c = H.mean(0)
    _, _, vt = np.linalg.svd(H - c, full_matrices=False)
    n = vt[2] - f * np.dot(vt[2], f); n /= np.linalg.norm(n)
    if np.dot(n, [-side, 0, 0]) < 0: n = -n          # palm faces the thigh (inward)
    return n


# ------------------------------------------------------------------------------------------------ skeleton
FWD = np.array([0, -1.0, 0]); UP = np.array([0, 0, 1.0])
BONES = [("pelvis", J["pelvis"], J["spine_01"], "root", FWD), ("spine_01", J["spine_01"], J["spine_02"], "pelvis", FWD),
         ("spine_02", J["spine_02"], J["spine_03"], "spine_01", FWD), ("spine_03", J["spine_03"], J["neck_01"], "spine_02", FWD),
         ("neck_01", J["neck_01"], J["head"], "spine_03", FWD), ("head", J["head"], J["head_top"], "neck_01", FWD)]
PALM = {}
for side, s in ((1, "_l"), (-1, "_r")):
    n = hand_frame(side); PALM[s] = n
    BONES += [("clavicle" + s, J["clav_in" + s], J["shoulder" + s], "spine_03", FWD),
              ("upperarm" + s, J["shoulder" + s], J["elbow" + s], "clavicle" + s, FWD),
              ("lowerarm" + s, J["elbow" + s], J["wrist" + s], "upperarm" + s, FWD),
              ("lowerarm_twist_01" + s, J["forearm_mid" + s], J["wrist" + s], "lowerarm" + s, FWD),
              ("hand" + s, J["wrist" + s], J["knuckle" + s], "lowerarm" + s, n),
              ("fingers_01" + s, J["knuckle" + s], J["finger_mid" + s], "hand" + s, n),
              ("fingers_02" + s, J["finger_mid" + s], J["finger_tip" + s], "fingers_01" + s, n),
              ("thumb_01" + s, J["thumb_base" + s], J["thumb_mid" + s], "hand" + s, n),
              ("thumb_02" + s, J["thumb_mid" + s], J["thumb_tip" + s], "thumb_01" + s, n),
              ("thigh" + s, J["hip" + s], J["knee" + s], "pelvis", FWD),
              ("calf" + s, J["knee" + s], J["ankle" + s], "thigh" + s, FWD),
              ("foot" + s, J["ankle" + s], J["ball" + s], "calf" + s, UP),
              ("ball" + s, J["ball" + s], J["toe" + s], "foot" + s, UP)]
# secondary chains: points sampled on their mesh (median of the mesh verts near each (x, z) on the given side)
CHAIN_PTS = {}
for ch in CFG.get("chains", []):
    Vm = verts(MESH[ch["mesh"]])
    pts = []
    for (x, z) in ch["xz"]:
        m = (np.abs(Vm[:, 0] - x) < ch.get("pick_dx", 0.03)) & (np.abs(Vm[:, 2] - z) < ch.get("pick_dz", 0.02))
        if ch.get("side") == "back": m &= Vm[:, 1] > ch.get("y_cut", 0.0)
        if ch.get("side") == "front": m &= Vm[:, 1] < ch.get("y_cut", 0.0)
        y = float(np.percentile(Vm[m, 1], ch.get("y_pct", 50))) if m.sum() > 3 else ch.get("y_default", 0.0)
        pts.append(np.array([x, y + ch.get("y_inset", 0.0), z]))
    CHAIN_PTS[ch["name"]] = pts
    zref = np.array(ch.get("zref", [0, -1.0, 0]))
    for si in range(len(pts) - 1):
        BONES.append(("%s_%d" % (ch["name"], si), pts[si], pts[si + 1], ch["parent"] if si == 0 else "%s_%d" % (ch["name"], si - 1), zref))

# deformation layer (route item 2): half-rotation helpers. Each helper sits on the joint with the CHILD bone's rest frame,
# shares the child's parent, and copies a share ('mix') of the child's local rotation. In the joint's blend band the
# linear prox/child mix is re-split three ways (prox -> helper -> child), so the band follows the in-between rotation:
# less collapse / pinching, the same influence count, and an identical rest pose.
HELPERS = []
_BD = {b[0]: b for b in BONES}
for hp in CFG.get("helpers", []):
    for s in ("_l", "_r"):
        ch = _BD[hp["child"] + s]; h = np.array(ch[1], float); d = np.array(ch[2], float) - h; d /= np.linalg.norm(d)
        nm = hp["name"] + s
        BONES.append((nm, h, h + d * hp.get("length", 0.06), ch[3], ch[4]))
        HELPERS.append({"name": nm, "child": ch[0], "prox": [x + s if x + s in _BD else x for x in hp["prox"]], "mix": hp.get("mix", 0.5), "split": hp.get("split", "bezier"),
                        "meshes": hp.get("meshes", ["body"])})

arm = bpy.data.armatures.new(CFG["rig_name"]); rig = bpy.data.objects.new(CFG["rig_name"], arm); sc.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig
for o in sc.objects: o.select_set(o is rig)
bpy.ops.object.mode_set(mode="EDIT")
e = arm.edit_bones.new("root"); e.head = (0, 0, 0); e.tail = (0, 0.20, 0); e.roll = 0.0
for (nm, h, t_, p, z) in BONES:
    e = arm.edit_bones.new(nm); e.head = Vector(h); e.tail = Vector(t_); e.align_roll(Vector(z))
    e.parent = arm.edit_bones[p]; e.use_connect = False; e.use_deform = True
bpy.ops.object.mode_set(mode="OBJECT")
for hp in HELPERS:
    c = rig.pose.bones[hp["name"]].constraints.new("COPY_ROTATION"); c.target = rig; c.subtarget = hp["child"]
    c.owner_space = c.target_space = "LOCAL"; c.mix_mode = "REPLACE"; c.influence = hp["mix"]
BN = ["root"] + [b[0] for b in BONES]; IDX = {n: i for i, n in enumerate(BN)}; NB = len(BN)
HEAD = {b[0]: np.array(b[1], float) for b in BONES}; TAIL = {b[0]: np.array(b[2], float) for b in BONES}

# ------------------------------------------------------------------------------------------------ body partition
band = CFG["bands"]
SPLIT = CFG["neck_head_split"]       # {"y_back": .., "z_back": .., "y_front": .., "z_front": ..}


def neck_head_coord(P):
    """signed distance-like coordinate above the slanted neck / head split (jaw rides the head)"""
    t = np.clip((P[:, 1] - SPLIT["y_back"]) / (SPLIT["y_front"] - SPLIT["y_back"]), 0, 1)
    return P[:, 2] - (SPLIT["z_back"] + t * (SPLIT["z_front"] - SPLIT["z_back"]))


def ujoint(a, b):
    da = TAIL[a] - HEAD[a]; db = TAIL[b] - HEAD[b]; u = da / np.linalg.norm(da) + db / np.linalg.norm(db); return u / np.linalg.norm(u)


def partition(P, seq, coords):
    """seq: bones along a chain; coords: per joint between seq[k] and seq[k+1] a (n,) signed coordinate + halfband"""
    S = [np.ones(len(P))] + [sstep(-h, h, c) for (c, h) in coords] + [np.zeros(len(P))]
    return np.stack([S[k] * (1 - S[k + 1]) for k in range(len(seq))], 1)


def plane(P, p, u):
    return (P - p) @ u


SPINE = ["pelvis", "spine_01", "spine_02", "spine_03", "neck_01", "head"]


def spine_weights(P):
    co = []
    for a, b in zip(SPINE[:-1], SPINE[1:]):
        c = neck_head_coord(P) if b == "head" else plane(P, HEAD[b], ujoint(a, b))
        co.append((c, band["%s>%s" % (a, b)]))
    return partition(P, SPINE, co)


def body_weights(U):
    n = len(U)
    BODY_BONES = SPINE + [p + s for s in ("_l", "_r") for p in ("clavicle", "upperarm", "lowerarm", "hand", "fingers_01", "fingers_02",
                                                                 "thumb_01", "thumb_02", "thigh", "calf", "foot", "ball")]
    D = np.stack([segdist(U, HEAD[b], TAIL[b]) for b in BODY_BONES], 1)
    near = np.argmin(D, 1); rad = {}
    for i, b in enumerate(BODY_BONES):
        rad[b] = float(np.median(D[near == i, i])) if (near == i).sum() > 20 else 0.03
    for b in ("pelvis", "spine_01", "spine_02", "spine_03"):
        rad[b] = max(rad[b], CFG.get("spine_min_radius", 0.09))
    Dn = D / np.array([rad[b] for b in BODY_BONES])[None, :]
    rep["body_bone_radius"] = {k: round(v, 4) for k, v in rad.items()}
    CH = {"spine": SPINE}
    for s in ("_l", "_r"):
        CH["arm" + s] = ["clavicle" + s, "upperarm" + s, "lowerarm" + s, "hand" + s, "fingers_01" + s, "fingers_02" + s, "thumb_01" + s, "thumb_02" + s]
        CH["leg" + s] = ["thigh" + s, "calf" + s, "foot" + s, "ball" + s]
    cn = list(CH); CD = np.stack([np.min(np.stack([Dn[:, BODY_BONES.index(b)] for b in CH[c]], 1), 1) for c in cn], 1)
    CW = np.exp(-(CD - CD.min(1, keepdims=True)) / CFG.get("chain_tau", 0.12)); CW[CW < 0.05] = 0; CW /= CW.sum(1, keepdims=True)
    W = np.zeros((n, NB))
    Wsp = spine_weights(U)
    for k, b in enumerate(SPINE): W[:, IDX[b]] += CW[:, cn.index("spine")] * Wsp[:, k]
    if not CFG.get("body_has_head", False):     # a separate head mesh owns everything above the neck: the body's head share -> neck_01
        W[:, IDX["neck_01"]] += W[:, IDX["head"]]; W[:, IDX["head"]] = 0
    for s in ("_l", "_r"):
        dth = np.minimum(Dn[:, BODY_BONES.index("thumb_01" + s)], Dn[:, BODY_BONES.index("thumb_02" + s)])
        dfi = np.minimum(Dn[:, BODY_BONES.index("fingers_01" + s)], Dn[:, BODY_BONES.index("fingers_02" + s)])
        is_th = dth < dfi
        cu = (TAIL["clavicle" + s] - HEAD["clavicle" + s]); cu /= np.linalg.norm(cu)
        base = ["spine_03", "clavicle" + s, "upperarm" + s, "lowerarm" + s, "hand" + s]
        jb = [(plane(U, HEAD["clavicle" + s], cu), band["spine_03>clavicle"]),
              (plane(U, HEAD["upperarm" + s] - CFG.get("shoulder_split_medial", 0.0) * cu, ujoint("clavicle" + s, "upperarm" + s)), band["clavicle>upperarm"]),
              (plane(U, HEAD["lowerarm" + s], ujoint("upperarm" + s, "lowerarm" + s)), band["upperarm>lowerarm"]),
              (plane(U, HEAD["hand" + s] + ujoint("lowerarm" + s, "hand" + s) * CFG.get("split_offset", {}).get("lowerarm>hand", 0.0),
                     ujoint("lowerarm" + s, "hand" + s)), band["lowerarm>hand"])]
        for sub, extra in ((~is_th, ["fingers_01" + s, "fingers_02" + s]), (is_th, ["thumb_01" + s, "thumb_02" + s])):
            ej = [(plane(U, HEAD[extra[0]], ujoint("hand" + s, extra[0])), band["hand>" + extra[0][:-2]]),
                  (plane(U, HEAD[extra[1]], ujoint(extra[0], extra[1])), band["%s>%s" % (extra[0][:-2], extra[1][:-2])])]
            seq = base + extra; Wa = partition(U, seq, jb + ej); cw = CW[:, cn.index("arm" + s)] * sub
            for k, b in enumerate(seq): W[:, IDX[b]] += cw * Wa[:, k]
        seq = ["pelvis", "thigh" + s, "calf" + s, "foot" + s, "ball" + s]
        jl = [(plane(U, HEAD["thigh" + s] + np.array([0, 0, CFG.get("hip_crease_dz", 0.0)]), np.array([0, 0, -1.0])), band["pelvis>thigh"]),
              (plane(U, HEAD["calf" + s], ujoint("thigh" + s, "calf" + s)), band["thigh>calf"]),
              (plane(U, HEAD["foot" + s], ujoint("calf" + s, "foot" + s)), band["calf>foot"]),
              (plane(U, HEAD["ball" + s], ujoint("foot" + s, "ball" + s)), band["foot>ball"])]
        Wl = partition(U, seq, jl)
        for k, b in enumerate(seq): W[:, IDX[b]] += CW[:, cn.index("leg" + s)] * Wl[:, k]
        # forearm twist: the distal lowerarm share
        e_, w_ = HEAD["lowerarm" + s], TAIL["lowerarm" + s]
        t = np.clip((U - e_) @ (w_ - e_) / float((w_ - e_) @ (w_ - e_)), 0, 1); f = sstep(0.3, 0.95, t) * 0.85
        la = W[:, IDX["lowerarm" + s]].copy(); W[:, IDX["lowerarm_twist_01" + s]] += la * f; W[:, IDX["lowerarm" + s]] = la * (1 - f)
    return W / np.maximum(W.sum(1, keepdims=True), 1e-9)


def region_mask(U, r):
    m = np.ones(len(U), bool)
    for ax, k in (("x", 0), ("y", 1), ("z", 2)):
        if ax + "_min" in r: m &= U[:, k] >= r[ax + "_min"]
        if ax + "_max" in r: m &= U[:, k] <= r[ax + "_max"]
    if "absx_max" in r: m &= np.abs(U[:, 0]) <= r["absx_max"]
    if "absx_min" in r: m &= np.abs(U[:, 0]) >= r["absx_min"]
    if "neck_r_min" in r: m &= np.hypot(U[:, 0], U[:, 1] - HEAD["neck_01"][1]) >= r["neck_r_min"]
    if "near_joint" in r: m &= np.linalg.norm(U - J[r["near_joint"][0]], axis=1) <= r["near_joint"][1]
    if "skin" in r and SKIN is not None: m &= SKIN if r["skin"] else ~SKIN
    return m


def apply_regions(U, W, role):
    hits = {}
    for r in CFG.get("regions", []):
        if r["mesh"] != role: continue
        m = region_mask(U, r)
        if "fade_z" in r:     # fade the override in over a z range (lo -> hi)
            f = sstep(r["fade_z"][0], r["fade_z"][1], U[:, 2])
        else:
            f = np.ones(len(U))
        f = f * m
        R = np.zeros(NB)
        for b, w in r["mix"].items(): R[IDX[b]] = w
        R /= R.sum()
        W = (1 - f)[:, None] * W + f[:, None] * R[None, :]
        hits[r["name"]] = int((f > 0.5).sum())
    return W, hits


def chain_weights(U, W, role, colour=None):
    """secondary chains on this mesh: column x segment hats inside the chain mask, faded in over the chain's top"""
    out = {}
    for ch in CFG.get("chains", []):
        if ch["mesh"] != role: continue
        pts = CHAIN_PTS[ch["name"]]; zs = np.array([p[2] for p in pts]); mids = 0.5 * (zs[:-1] + zs[1:])
        m = region_mask(U, ch["mask"])
        if "colour_min" in ch["mask"] and colour is not None:
            m &= colour >= ch["mask"]["colour_min"]
        if "x_halfwidth" in ch: m &= np.abs(U[:, 0] - np.mean([p[0] for p in pts])) <= ch["x_halfwidth"]
        cw = np.ones(len(U))
        if "group" in ch:    # several parallel chains share a mask: hats across their x positions
            grp = [c for c in CFG["chains"] if c.get("group") == ch["group"]]
            xs = np.array([CHAIN_PTS[c["name"]][0][0] for c in grp]); order = np.argsort(xs)
            hw = hat_weights(U[:, 0], xs[order]); k = list(order).index([c["name"] for c in grp].index(ch["name"]))
            cw = hw[:, k]
        dz = -1 if zs[0] > zs[-1] else 1
        seg = hat_weights(U[:, 2], mids[::-1])[:, ::-1] if dz < 0 else hat_weights(U[:, 2], mids)
        lo, hi = ch["fade"]               # from the chain root inward: 0 at 'lo' (z) -> full at 'hi'
        f = sstep(lo, hi, U[:, 2]) if hi > lo else 1 - sstep(hi, lo, U[:, 2])
        f = f * m * cw * ch.get("strength", 1.0)
        Wc = np.zeros_like(W)
        for si in range(len(mids)): Wc[:, IDX["%s_%d" % (ch["name"], si)]] = seg[:, si]
        W = (1 - f)[:, None] * W + f[:, None] * Wc
        out[ch["name"]] = int((f > 0.5).sum())
    return W, out


SKIN = None


def vert_skin(o):
    """per-vertex: is its base colour skin (warm, saturated hue wedge), voted over its loops"""
    n = [x for x in o.active_material.node_tree.nodes if x.type == "TEX_IMAGE" and x.outputs[0].links and x.outputs[0].links[0].to_socket.name == "Base Color"][0]
    im = n.image; Wd, Hd = im.size; px = np.array(im.pixels[:], np.float32).reshape(Hd, Wd, 4)
    uv = np.empty(len(o.data.loops) * 2); o.data.uv_layers.active.data.foreach_get("uv", uv); uv = uv.reshape(-1, 2)
    lv = np.empty(len(o.data.loops), np.int64); o.data.loops.foreach_get("vertex_index", lv)
    c = px[(uv[:, 1] * (Hd - 1)).astype(int) % Hd, (uv[:, 0] * (Wd - 1)).astype(int) % Wd, :3]
    mx = c.max(1); sat = (mx - c.min(1)) / np.maximum(mx, 1e-6)
    sk = ((c[:, 0] > c[:, 1]) & (c[:, 1] > c[:, 2]) & (sat > 0.25) & (mx > 0.2)).astype(float)
    acc = np.zeros(len(o.data.vertices)); cnt = np.zeros(len(o.data.vertices)); np.add.at(acc, lv, sk); np.add.at(cnt, lv, 1)
    return acc / np.maximum(cnt, 1) > 0.5


def vert_colour_value(o):
    """per-vertex max-channel value of the base colour texture (for masks like the white strings)"""
    n = [x for x in o.active_material.node_tree.nodes if x.type == "TEX_IMAGE" and x.outputs[0].links and x.outputs[0].links[0].to_socket.name == "Base Color"][0]
    im = n.image; Wd, Hd = im.size; px = np.array(im.pixels[:], np.float32).reshape(Hd, Wd, 4)
    uv = np.empty(len(o.data.loops) * 2); o.data.uv_layers.active.data.foreach_get("uv", uv); uv = uv.reshape(-1, 2)
    lv = np.empty(len(o.data.loops), np.int64); o.data.loops.foreach_get("vertex_index", lv)
    c = px[(uv[:, 1] * (Hd - 1)).astype(int) % Hd, (uv[:, 0] * (Wd - 1)).astype(int) % Wd, :3]
    val = np.zeros(len(o.data.vertices)); np.maximum.at(val, lv, c.min(1))    # min channel: white strings stand out
    return val


WEIGHTS = {}
for role, o in MESH.items():
    V, U, inv, E = weld(o)
    if role == "body":
        W = body_weights(U)
    elif role == "head":
        Wsp = spine_weights(U); W = np.zeros((len(U), NB))
        for k, b in enumerate(SPINE): W[:, IDX[b]] = Wsp[:, k]
        above = neck_head_coord(U) > band["neck_01>head"]; W[above] = 0; W[above, IDX["head"]] = 1
    else:   # hair, hair cap: rigid on the head unless a chain claims them
        W = np.zeros((len(U), NB)); W[:, IDX["head"]] = 1
    if any(r["mesh"] == role and "skin" in r for r in CFG.get("regions", [])):
        sv = vert_skin(o); SKIN = np.zeros(len(U), bool); np.logical_or.at(SKIN, inv, sv)
    else:
        SKIN = None
    W, rh = apply_regions(U, W, role)
    col = None
    if any(c["mesh"] == role and "colour_min" in c["mask"] for c in CFG.get("chains", [])):
        cv = vert_colour_value(o); col = np.zeros(len(U)); np.maximum.at(col, inv, cv)
    W, chh = chain_weights(U, W, role, col)
    # spatial smoothing near given joints (folded Pixal3D cloth: thin flaps the edge Laplacian cannot reach): average the
    # weights over a ball of radius 'ball' (KD tree on welded positions), only inside 'zone' of the joint, faded at the edge
    for sp in CFG.get("spatial_smooth", []):
        if sp.get("mesh", "body") != role: continue
        for s in ("_l", "_r"):
            c = J[sp["joint"] + s]; d = np.linalg.norm(U - c, axis=1); zi = np.where(d < sp["zone"])[0]
            if not len(zi): continue
            kd = KDTree(len(U))
            for i, u in enumerate(U): kd.insert(Vector(u), i)
            kd.balance()
            fade = 1 - sstep(sp["zone"] * 0.6, sp["zone"], d[zi])
            for _ in range(sp.get("iters", 2)):
                Wn = W.copy()
                for k, i in enumerate(zi):
                    nb = [j for (_, j, _) in kd.find_range(Vector(U[i]), sp["ball"])]
                    Wn[i] = (1 - fade[k]) * W[i] + fade[k] * W[nb].mean(0)
                W = Wn
            chh["smooth_" + sp["joint"] + s] = int(len(zi))
    W = laplace(W, E, len(U), CFG.get("laplace_iters", 2) if role == "body" else 1)
    W = finish(W)
    hh = {}
    for hp in HELPERS:
        if role not in hp["meshes"]: continue
        pi = [IDX[x] for x in hp["prox"]]; ci = IDX[hp["child"]]; hi = IDX[hp["name"]]
        a = W[:, pi].sum(1); b = W[:, ci]; S = a + b; m = (a > 1e-4) & (b > 1e-4)
        t = np.where(m, b / np.maximum(S, 1e-9), 0)
        if hp.get("split", "bezier") == "bezier":    # Bernstein weights: smooth, prox -> helper -> child like a quadratic slerp
            an, hn, bn = S * (1 - t) ** 2, S * 2 * t * (1 - t), S * t * t
        else:                                         # 'linear3': piecewise, each half of the band gets the full step
            an = np.where(t < 0.5, S * (1 - 2 * t), 0); hn = np.where(t < 0.5, S * 2 * t, S * (2 - 2 * t)); bn = np.where(t < 0.5, 0, S * (2 * t - 1))
        sc_ = np.where(a > 0, an / np.maximum(a, 1e-9), 0)
        for k in pi: W[m, k] = W[m, k] * sc_[m]
        W[m, hi] = hn[m]; W[m, ci] = bn[m]
        hh[hp["name"]] = int(m.sum())
    if hh: W = finish(W)
    WEIGHTS[role] = (W, inv)
    rep["mesh_" + role] = {"verts": len(V), "welded": len(U), "regions": rh, "chains": chh, "helpers": hh,
                           "dominant": {BN[i]: int(c) for i, c in zip(*np.unique(np.argmax(W, 1), return_counts=True))}}


def assign(o, Wv):
    o.vertex_groups.clear()
    for bi in np.where(Wv.sum(0) > 0)[0]:
        g = o.vertex_groups.new(name=BN[bi]); col = Wv[:, bi]; nz = np.where(col > 0)[0]
        vals = np.round(col[nz], 5); order = np.argsort(vals); nz, vals = nz[order], vals[order]
        cuts = np.where(np.diff(vals) != 0)[0] + 1
        for seg_i, seg_v in zip(np.split(nz, cuts), np.split(vals, cuts)):
            g.add(seg_i.tolist(), float(seg_v[0]), "REPLACE")
    for m in list(o.modifiers): o.modifiers.remove(m)
    m = o.modifiers.new("rig", "ARMATURE"); m.object = rig; m.use_deform_preserve_volume = False
    o.parent = rig; o.matrix_parent_inverse = rig.matrix_world.inverted()


for role, (W, inv) in WEIGHTS.items():
    assign(MESH[role], W[inv])
rep["bones"] = {"count": len(BN), "names": BN}
rep["helpers"] = {h["name"]: {"copies": h["child"], "mix": h["mix"], "prox": h["prox"]} for h in HELPERS}
rep["helper_note"] = "helpers are driven by local COPY_ROTATION constraints; clip export must bake them (glTF has no constraints)"
rep["chain_pts"] = {k: [p.round(4).tolist() for p in v] for k, v in CHAIN_PTS.items()}
rep["palm_normal"] = {k: v.round(3).tolist() for k, v in PALM.items()}
rep["seconds"] = round(time.time() - t0, 1)
os.makedirs(os.path.dirname(CFG["blend_out"]), exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=CFG["blend_out"], compress=False)
json.dump(rep, open(CFG["report"], "w"), indent=1, default=str)
np.savez_compressed(CFG["report"].replace(".json", "_weights.npz"), BN=np.array(BN), **{r + "_W": w for r, (w, i) in WEIGHTS.items()}, **{r + "_inv": i for r, (w, i) in WEIGHTS.items()})
print("KIT", json.dumps({k: rep[k] for k in rep if k.startswith("mesh_") or k in ("chain_pts", "seconds")}, default=str))
