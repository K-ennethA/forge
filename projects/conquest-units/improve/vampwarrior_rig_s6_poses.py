"""vampwarrior_rig_s6_poses.py (Blender, background) -- [tag] : the DEFORMATION PROOF on the game rig.

Solves the right-hand GRIP (finger-block curl + thumb wrap around the hilt, carry and natural sword angles), then poses
10 gameplay poses (walk contact / passing, jump crouch / tuck, wide one-handed cleave, two-handed heavy swing the other
way, overhead slash into the floor, brace / gather, arms out with the blade raised, run stride). Body / arms / legs are
authored in world terms (aim directions, hand grip position + blade direction, two-bone IK for the second hand); the cape,
hair, tabard and tassel chains are solved per pose (gravity hang + capsule collision against the posed limbs / torso,
never closer than at rest), the way a clip would key them.

Per pose: skin / cape / hair edge stretch p99 / max, intersections (cape verts inside the body, hair inside the body,
sword inside the body, each beyond the rest baseline and deeper than 3 mm), seam cracks between UV-split twins, the rigid
share of the armour, the thumb wrap. Renders: textured 3/4 front, clay 3/4 front, clay 3/4 back -> renders/poses_<tag>/.
Writes poses_<tag>.json and actions 'grip_r' (+ one action per pose) into work/s6_poses_<tag>.blend (never the rig blend).
"""
import sys, os, json, math, time
sys.path.insert(0, "C:/Users/kenne/OneDrive/Desktop/git/forge/projects/conquest-units/improve")
import numpy as np
import bpy, bmesh
from mathutils import Vector, Matrix, Quaternion
from mathutils.bvhtree import BVHTree
import vampwarrior_rig_common as C
import vampwarrior_rig_lib as L

TAG = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "b1"
OUTR = C.REND + "/poses_" + TAG
os.makedirs(OUTR, exist_ok=True)
t0 = time.time()
bpy.ops.wm.open_mainfile(filepath=C.OUT + "/vampwarrior_rig_v1.blend")
RIG = json.load(open(C.OUT + "/rig.json"))
sc = bpy.context.scene
rig = bpy.data.objects["vampwarrior_rig"]
PB = rig.pose.bones
MESH = {n: bpy.data.objects[n] for n in ("vw_body", "vw_cape", "vw_head", "vw_hair", "vw_hair_cap", "vw_sword")}
G = RIG["grip"]
GRIP_C = np.array(G["grip_c"]); PALM_N = np.array(G["palm_n"]); BLADE0 = np.array(G["blade_dir"])
HILT_R = G["hilt_r_m"]
ALPHA_C, ALPHA_N = G["alpha_carry_deg"], G["alpha_natural_deg"]


def upd():
    bpy.context.view_layer.update()


def mods(on):
    """armature modifiers off while posing (the depsgraph then evaluates the armature only), on to measure / render"""
    for o in MESH.values():
        for m in o.modifiers:
            if m.type == "ARMATURE":
                m.show_viewport = on; m.show_render = on
    upd()


def v3(x):
    return np.array(x, float)


def head(b):
    return v3(PB[b].head)


def tail(b):
    return v3(PB[b].tail)


def bdir(b):
    d = tail(b) - head(b); return d / np.linalg.norm(d)


def rot_about(b, R3, pivot=None):
    """world-space rotation R3 (3x3) of bone b about pivot (default its head); children follow."""
    pb = PB[b]
    p = head(b) if pivot is None else v3(pivot)
    M = np.array(pb.matrix)
    T = np.eye(4); T[:3, :3] = R3; T[:3, 3] = p - R3 @ p
    pb.matrix = Matrix((T @ M).tolist())
    upd()


def rmat(axis, deg):
    a = v3(axis); a = a / np.linalg.norm(a)
    return np.array(Quaternion(Vector(a), math.radians(deg)).to_matrix())


def rot_between(a, b):
    a = a / np.linalg.norm(a); b = b / np.linalg.norm(b)
    return np.array(Vector(a).rotation_difference(Vector(b)).to_matrix())


def aim(b, d, frac=1.0):
    d = v3(d); d /= np.linalg.norm(d)
    cur = bdir(b)
    if frac < 1.0:
        d = cur * (1 - frac) + d * frac; d /= np.linalg.norm(d)
    rot_about(b, rot_between(cur, d))


def set_frame(b, R_world_from_rest):
    """bone b gets the world rotation R (applied to its REST armature-space frame), head kept where the parent puts it"""
    pb = PB[b]
    h = head(b)
    Rr = np.array(rig.data.bones[b].matrix_local)[:3, :3]
    M = np.eye(4); M[:3, :3] = R_world_from_rest @ Rr; M[:3, 3] = h
    pb.matrix = Matrix(M.tolist()); upd()


def rest_frame(b):
    return np.array(rig.data.bones[b].matrix_local)


def world_rot(b):
    """current world rotation relative to rest: R such that pose_matrix = R @ rest (rotation part)"""
    return np.array(PB[b].matrix)[:3, :3] @ np.linalg.inv(rest_frame(b)[:3, :3])


def reset():
    for pb in PB:
        pb.rotation_mode = "QUATERNION"
        pb.rotation_quaternion = (1, 0, 0, 0); pb.location = (0, 0, 0); pb.scale = (1, 1, 1)
    upd()


def twist_spine(deg_total, axis=(0, 0, 1), bones=("spine_01", "spine_02", "spine_03"), w=(0.3, 0.35, 0.35)):
    for b, f in zip(bones, w):
        rot_about(b, rmat(axis, deg_total * f))


def bend_spine(deg_total, bones=("spine_01", "spine_02", "spine_03"), w=(0.35, 0.35, 0.3)):
    for b, f in zip(bones, w):
        rot_about(b, rmat((1, 0, 0), deg_total * f))       # +X rotation: the top tips forward


def pelvis_move(dz=0.0, dy=0.0, yaw=0.0):
    pb = PB["pelvis"]
    M = np.array(pb.matrix); M[:3, 3] += np.array([0, dy, dz]); pb.matrix = Matrix(M.tolist()); upd()
    if yaw:
        rot_about("pelvis", rmat((0, 0, 1), yaw))


def leg(side, thigh_fwd, knee, foot=0.0, out=0.0):
    """thigh_fwd: hip flexion deg (+ forward), knee: flexion deg (+ foot back), foot: plantar (+ toe down), out: abduction"""
    s = "_l" if side > 0 else "_r"
    if out:
        rot_about("thigh" + s, rmat((0, 1, 0), -out * side))
    rot_about("thigh" + s, rmat((1, 0, 0), -thigh_fwd))
    rot_about("calf" + s, rmat(knee_axis(s), knee))
    if foot:
        rot_about("foot" + s, rmat(knee_axis(s), foot))     # + = toe down


def knee_axis(s):
    """axis that swings the calf's foot end backward (knee flexion): perpendicular to the thigh plane"""
    t = bdir("thigh" + s)
    a = np.cross(t, (0, -1, 0))   # thigh x forward
    a = a / np.linalg.norm(a)
    # rotate +deg about a moves the calf toward -forward (back)
    test = rmat(a, 10) @ bdir("calf" + s)
    if test[1] < bdir("calf" + s)[1]:
        a = -a
    return a


def elbow_axis(s):
    u = bdir("upperarm" + s)
    a = np.cross(u, (0, -1, 0)); a /= np.linalg.norm(a)
    test = rmat(a, 10) @ bdir("lowerarm" + s)
    if test[1] > bdir("lowerarm" + s)[1]:   # +deg must bring the hand forward
        a = -a
    return a


def arm_fk(side, upper_dir, elbow_deg=0.0, upper_frac=1.0):
    s = "_l" if side > 0 else "_r"
    aim("upperarm" + s, upper_dir, upper_frac)
    if elbow_deg:
        rot_about("lowerarm" + s, rmat(elbow_axis(s), elbow_deg))


def ik2(s, target_wrist, pole):
    S = head("upperarm" + s); a = np.linalg.norm(tail("upperarm" + s) - S); b = np.linalg.norm(tail("lowerarm" + s) - head("lowerarm" + s))
    T = v3(target_wrist); d = T - S; Ld = np.linalg.norm(d)
    Ld_c = min(Ld, (a + b) * 0.999)
    u = d / Ld
    pv = v3(pole) - u * np.dot(pole, u); pv /= np.linalg.norm(pv)
    ca = (a * a + Ld_c * Ld_c - b * b) / (2 * a * Ld_c)
    ang = math.acos(max(-1, min(1, ca)))
    E = S + a * (u * math.cos(ang) + pv * math.sin(ang))
    aim("upperarm" + s, E - S)
    aim("lowerarm" + s, (S + u * Ld_c) - head("lowerarm" + s))
    return Ld - Ld_c


# ---------------------------------------------------------------------------------------------- hand / sword frames
def hand_vectors_rest(s):
    w = v3(rig.data.bones["hand" + s].head_local); kn = v3(rig.data.bones["hand" + s].tail_local)
    f = (kn - w) / np.linalg.norm(kn - w)
    Rr = rest_frame("hand" + s)[:3, :3]
    n = Rr[:, 2]                     # bone Z = palm side (rig s5 roll)
    k = np.cross(f, n)
    th = v3(rig.data.bones["thumb_02" + s].head_local) - (w + kn) / 2
    if np.dot(th, k) < 0:
        k = -k
    return w, f, n, k


W_R, F_R, N_R, K_R = hand_vectors_rest("_r")
W_L, F_L, N_L, K_L = hand_vectors_rest("_l")
GRIP_L_REST = W_L + (GRIP_C - W_R) * np.array([-1, 1, 1])          # mirror of the right grip point in the left hand
SWORD_REST = rest_frame("sword")


def sword_natural():
    """rotate the sword bone about the palm normal through the grip: carry -> natural grip angle"""
    Rw = world_rot("hand_r")
    n = Rw @ N_R
    # rotating by -(alpha_c - alpha_n) about n moves the blade from toward-fingertips back toward the knuckle line
    d_try = rmat(n, -(ALPHA_C - ALPHA_N)) @ bdir("sword")
    kk = Rw @ K_R; ff = Rw @ F_R
    sgn = -1.0 if np.dot(d_try, ff) < np.dot(bdir("sword"), ff) else 1.0
    rot_about("sword", rmat(n, sgn * (ALPHA_C - ALPHA_N)), pivot=head("sword"))


def hand_place(s, G_world, B_world, N_world, natural=True):
    """put the right hand so the (natural-grip) blade points B_world with the palm normal toward N_world and the grip at
    G_world; the arm is solved by IK with the pole picked for the most neutral wrist. Returns wrist residual (m)."""
    assert s == "_r"
    a_n = ALPHA_N if natural else ALPHA_C
    b0 = math.cos(math.radians(a_n)) * K_R + math.sin(math.radians(a_n)) * F_R    # rest-world blade dir at that angle
    B = v3(B_world); B /= np.linalg.norm(B)
    Nw = v3(N_world) - B * np.dot(N_world, B); Nw /= np.linalg.norm(Nw)
    n0 = N_R - b0 * np.dot(N_R, b0); n0 /= np.linalg.norm(n0)
    A0 = np.stack([b0, n0, np.cross(b0, n0)], 1); A1 = np.stack([B, Nw, np.cross(B, Nw)], 1)
    R = A1 @ A0.T
    Gw = v3(G_world)
    Wt = Gw - R @ (GRIP_C - W_R)
    hd = R @ F_R          # desired forearm-ish direction (wrist neutral)
    best = None
    for pa in range(0, 360, 15):
        u = Wt - head("upperarm" + s); u /= np.linalg.norm(u)
        p0 = np.cross(u, (0, 0, 1.0)); p0 /= np.linalg.norm(p0); p1 = np.cross(u, p0)
        pole = math.cos(math.radians(pa)) * p0 + math.sin(math.radians(pa)) * p1
        S = head("upperarm" + s)
        a = np.linalg.norm(tail("upperarm" + s) - S); b = np.linalg.norm(tail("lowerarm" + s) - head("lowerarm" + s))
        Ld = min(np.linalg.norm(Wt - S), (a + b) * 0.999)
        ca = (a * a + Ld * Ld - b * b) / (2 * a * Ld); ang = math.acos(max(-1, min(1, ca)))
        E = S + a * (u * math.cos(ang) + pole * math.sin(ang))
        fa = (S + u * Ld) - E; fa /= np.linalg.norm(fa)
        cost = -np.dot(fa, hd) + 0.3 * max(0.0, E[2] - S[2] - 0.05)     # neutral wrist, elbows not above the shoulder
        if best is None or cost < best[0]:
            best = (cost, pole)
    res = ik2(s, Wt, best[1])
    set_frame("hand" + s, R)
    if natural:
        sword_natural()
    return res


def left_hand_on_grip2():
    """two-handed: the left palm contact on the sword's second grip point, thumb toward the blade, the wrist choice
    that is closest to the left shoulder; arm by IK."""
    Msw = np.array(PB["sword"].matrix); Rs = Msw[:3, :3] @ np.linalg.inv(SWORD_REST[:3, :3])
    g2 = Rs @ (v3(G["grip2"]) - v3(rig.data.bones["sword"].head_local)) + head("sword")
    axis = bdir("sword")                               # toward the tip
    best = None
    for ang in range(0, 360, 10):
        p0 = np.cross(axis, (0, 0, 1.0)); p0 /= np.linalg.norm(p0); p1 = np.cross(axis, p0)
        nn = math.cos(math.radians(ang)) * p0 + math.sin(math.radians(ang)) * p1     # palm normal (toward the axis)
        k1 = axis
        # left-hand frame handedness: f = sgn * cross(k, n) with sgn from the rest frame
        sgn = 1.0 if np.dot(np.cross(K_L, N_L), F_L) > 0 else -1.0
        f1 = sgn * np.cross(k1, nn)
        A0 = np.stack([K_L, N_L, F_L], 1); A1 = np.stack([k1, nn, f1], 1)
        R = A1 @ np.linalg.inv(A0)
        contact0 = GRIP_L_REST
        Wt = g2 - nn * 0.0 - R @ (contact0 - W_L)
        dS = np.linalg.norm(Wt - head("upperarm_l"))
        fa_ok = np.dot(-f1, (head("upperarm_l") - Wt) / max(dS, 1e-6))   # forearm roughly behind the fingers
        cost = dS - 0.15 * fa_ok
        if best is None or cost < best[0]:
            best = (cost, R, Wt)
    _, R, Wt = best
    res = ik2("_l", Wt, (0.3, 0.2, -1.0))
    set_frame("hand_l", R)
    return res, g2


# ---------------------------------------------------------------------------------------------- grip solve (fingers)
def hilt_axis_world():
    return head("sword"), bdir("sword")


def dist_to_axis(P, o, d):
    q = P - o
    return np.linalg.norm(q - np.outer(q @ d, d), axis=1) if q.ndim == 2 else np.linalg.norm(q - (q @ d) * d)


def curl(b, deg):
    pb = PB[b]
    pb.rotation_mode = "QUATERNION"
    pb.rotation_quaternion = Quaternion((1, 0, 0), math.radians(deg))   # local X = knuckle axis (Z = palm side)
    upd()


def thumb_set(a1x, a1z, a2x):
    pb = PB["thumb_01_r"]; pb.rotation_mode = "QUATERNION"
    pb.rotation_quaternion = Quaternion((0, 0, 1), math.radians(a1z)) @ Quaternion((1, 0, 0), math.radians(a1x))
    curl("thumb_02_r", a2x)


def seg_pts(b, n=5):
    return np.array([head(b) + (tail(b) - head(b)) * t for t in np.linspace(0, 1, n)])


def solve_grip():
    o, d = hilt_axis_world()
    clear = HILT_R + 0.008
    best = None
    for p1 in range(0, 105, 5):
        for p2 in range(0, 105, 5):
            curl("fingers_01_r", p1); curl("fingers_02_r", p2)
            P = np.concatenate([seg_pts("fingers_01_r"), seg_pts("fingers_02_r")])
            dd = dist_to_axis(P, o, d)
            if dd.min() < clear * 0.92:
                continue
            tip = tail("fingers_02_r")
            # wrap: angle around the hilt from the palm side to the fingertip
            q = tip - o; q -= (q @ d) * d
            nn = world_rot("hand_r") @ N_R
            ref = -nn                                     # from the axis toward the palm
            ang = math.degrees(math.atan2(np.dot(np.cross(ref, q), d), np.dot(ref, q)))
            score = abs(ang) - 40 * abs(np.linalg.norm(q) - clear) / 0.01
            if best is None or score > best[0]:
                best = (score, p1, p2, abs(ang), float(np.linalg.norm(q)))
    _, p1, p2, wrapf, rtipf = best
    curl("fingers_01_r", p1); curl("fingers_02_r", p2)
    bt = None
    for a1x in range(-30, 75, 10):
        for a1z in range(-60, 65, 10):
            for a2x in range(0, 75, 10):
                thumb_set(a1x, a1z, a2x)
                P = np.concatenate([seg_pts("thumb_01_r"), seg_pts("thumb_02_r")])
                dd = dist_to_axis(P, o, d)
                if dd.min() < (HILT_R + 0.006) * 0.92:
                    continue
                tip = tail("thumb_02_r")
                q = tip - o; along = q @ d; q -= along * d
                nn = world_rot("hand_r") @ N_R
                ang = math.degrees(math.atan2(np.dot(np.cross(-nn, q), d), np.dot(-nn, q)))
                rr = float(np.linalg.norm(q))
                score = abs(ang) - 60 * max(0.0, rr - (HILT_R + 0.012)) / 0.01
                if bt is None or score > bt[0]:
                    bt = (score, a1x, a1z, a2x, abs(ang), rr)
    _, a1x, a1z, a2x, wrapt, rtipt = bt
    thumb_set(a1x, a1z, a2x)
    return {"fingers_01_deg": p1, "fingers_02_deg": p2, "finger_wrap_deg": round(wrapf, 1), "finger_tip_axis_m": round(rtipf, 4),
            "thumb_01_x_deg": a1x, "thumb_01_z_deg": a1z, "thumb_02_deg": a2x, "thumb_wrap_deg": round(wrapt, 1),
            "thumb_tip_axis_m": round(rtipt, 4), "hilt_r_m": HILT_R}


GRIP_LOCAL = {}


def apply_grip(natural):
    """fingers + thumb grip pose (solved once per sword angle in the rest hand)"""
    key = "nat" if natural else "carry"
    for b, q in GRIP_LOCAL[key].items():
        PB[b].rotation_mode = "QUATERNION"; PB[b].rotation_quaternion = q
    upd()


def solve_both():
    out = {}
    for natural in (False, True):
        reset()
        if natural:
            sword_natural()
        out["natural" if natural else "carry"] = solve_grip()
        GRIP_LOCAL["nat" if natural else "carry"] = {b: PB[b].rotation_quaternion.copy() for b in
                                                     ("fingers_01_r", "fingers_02_r", "thumb_01_r", "thumb_02_r")}
        GRIP_LOCAL[("nat" if natural else "carry") + "_sword"] = PB["sword"].rotation_quaternion.copy()
    return out


# ---------------------------------------------------------------------------------------------- secondary chains
REST = {pb.name: (v3(rig.data.bones[pb.name].head_local), v3(rig.data.bones[pb.name].tail_local)) for pb in PB}
CAPS = {  # bone: radius (m) of its collision capsule
    "pelvis": 0.15, "spine_01": 0.14, "spine_02": 0.14, "spine_03": 0.15, "neck_01": 0.06, "head": 0.10,
    "thigh_l": 0.09, "thigh_r": 0.09, "calf_l": 0.065, "calf_r": 0.065, "foot_l": 0.05, "foot_r": 0.05,
    "upperarm_l": 0.06, "upperarm_r": 0.06, "lowerarm_l": 0.05, "lowerarm_r": 0.05, "hand_l": 0.045, "hand_r": 0.045}


def seg_closest(p, a, b):
    d = b - a; t = np.clip(np.dot(p - a, d) / max(np.dot(d, d), 1e-12), 0, 1)
    c = a + d * t
    return c, np.linalg.norm(p - c)


def rest_clear(p_rest, cap):
    a, b = REST[cap]
    return seg_closest(p_rest, a, b)[1]


RFLOOR = 0.75        # a chain joint may sit closer than the capsule radius only down to 75 % of it
MAX_BEND = 65.0      # deg, max chain-joint bend (LBS folds collapse beyond this)


def chain_solve(chains, caps, k_grav=0.85, margin=0.0, iters=24, chord_pairs=None):
    """chains: list of bone-name lists (root first). Gravity hang toward the REST world direction, then push every joint
    (and the chord midpoints between neighbour chains) out of the posed capsules to max(rest clearance, radius)."""
    nseg = max(len(c) for c in chains)
    for si in range(nseg):
        for ch in chains:
            if si >= len(ch):
                continue
            b = ch[si]
            h = head(b); Lb = np.linalg.norm(tail(b) - h)
            rd = REST[b][1] - REST[b][0]; rd /= np.linalg.norm(rd)
            d = bdir(b) * (1 - k_grav) + rd * k_grav; d /= np.linalg.norm(d)
            p = h + d * Lb
            prest = REST[b][1]
            for _ in range(iters):
                moved = False
                # b3: test the bone's mid point too (a boot between two joints went through the lower cape, Codex 1)
                for frac in (1.0, 0.5):
                    q_ = h + (p - h) * frac
                    qrest = REST[b][0] + (REST[b][1] - REST[b][0]) * frac
                    for cb, r in caps.items():
                        a_, b_ = head(cb), tail(cb)
                        c, dist = seg_closest(q_, a_, b_)
                        need = max(min(r, rest_clear(qrest, cb)), RFLOOR * r) + margin
                        if dist < need - 1e-4:
                            nrm = (q_ - c) / max(dist, 1e-9) if dist > 1e-6 else np.array([0, 1.0, 0])
                            p = p + nrm * (need - dist) / frac
                            moved = True
                q = p - h; q /= np.linalg.norm(q); p = h + q * Lb
                if not moved:
                    break
            par = PB[b].parent.name
            if par in REST and not par.startswith(("spine", "head", "pelvis", "sword")):
                pd = bdir(par); q = (p - h) / np.linalg.norm(p - h)
                ang = math.degrees(math.acos(max(-1, min(1, float(np.dot(pd, q))))))
                if ang > MAX_BEND:
                    ax = np.cross(pd, q); ax /= max(np.linalg.norm(ax), 1e-9)
                    q = rmat(ax, MAX_BEND) @ pd; p = h + q * Lb
            aim(b, p - h)
        if chord_pairs:
            # b4: sample the cloth between neighbour columns (1/4, 1/2, 3/4 across) at the bone tail AND mid, iterate,
            # and push each column by its share (a boot between two columns went through the lower cape, Codex 1)
            for _it in range(4):
                any_push = False
                for (ca, cb2) in chord_pairs:
                    if si >= len(ca) or si >= len(cb2):
                        continue
                    pushes = {ca[si]: np.zeros(3), cb2[si]: np.zeros(3)}
                    for frac in (1.0, 0.5):
                        A = head(ca[si]) + (tail(ca[si]) - head(ca[si])) * frac
                        Bp = head(cb2[si]) + (tail(cb2[si]) - head(cb2[si])) * frac
                        Ar = REST[ca[si]][0] + (REST[ca[si]][1] - REST[ca[si]][0]) * frac
                        Br = REST[cb2[si]][0] + (REST[cb2[si]][1] - REST[cb2[si]][0]) * frac
                        for u in (0.25, 0.5, 0.75):
                            m = A * (1 - u) + Bp * u; mrest = Ar * (1 - u) + Br * u
                            for cap, r in caps.items():
                                c, dist = seg_closest(m, head(cap), tail(cap))
                                need = max(min(r, rest_clear(mrest, cap)), RFLOOR * r)
                                if dist < need - 1e-4:
                                    nrm = (m - c) / max(dist, 1e-9)
                                    pv = nrm * (need - dist) / frac
                                    pushes[ca[si]] += pv * (1 - u); pushes[cb2[si]] += pv * u
                    for bb, pv in pushes.items():
                        if np.linalg.norm(pv) > 1e-5:
                            any_push = True
                            h = head(bb)
                            aim(bb, tail(bb) + pv * 1.3 - h)
                if not any_push:
                    break


CAPE_CH = [["cape_%d_%d" % (c, s) for s in range(5)] for c in range(5)]
HAIR_CH = [["hair_%s_%d" % (n, s) for s in range(4)] for n in ("back_R", "back_C", "back_L", "front_L", "front_R")]
TAB_CH = [["tabard_%d" % s for s in range(3)]]
TAS_CH = [["tassel.0", "tassel.1"]]


def secondary():
    caps_body = {k: v for k, v in CAPS.items() if k not in ("head", "neck_01")}
    caps_body.update({"upperarm_l": 0.075, "upperarm_r": 0.075, "thigh_l": 0.11, "thigh_r": 0.11, "calf_l": 0.09,
                      "calf_r": 0.09, "foot_l": 0.12, "foot_r": 0.12})
    chain_solve(CAPE_CH, caps_body, k_grav=0.8, chord_pairs=[(CAPE_CH[i], CAPE_CH[i + 1]) for i in range(4)])
    caps_h = dict(caps_body); caps_h.update({"spine_03": 0.18, "spine_02": 0.19, "spine_01": 0.2, "pelvis": 0.21,
                                             "thigh_l": 0.12, "thigh_r": 0.12})
    chain_solve(HAIR_CH, caps_h, k_grav=0.85, chord_pairs=[(HAIR_CH[0], HAIR_CH[1]), (HAIR_CH[1], HAIR_CH[2])])
    # b2: the back curtain is one sheet of hair -- pull the 3 back chains toward their mean direction per segment
    for si in range(4):
        ds = [bdir(HAIR_CH[c][si]) for c in range(3)]
        mean = np.mean(ds, 0); mean /= np.linalg.norm(mean)
        for c in range(3):
            d = 0.25 * ds[c] + 0.75 * mean
            aim(HAIR_CH[c][si], d)
    chain_solve(TAB_CH, {k: CAPS[k] for k in ("thigh_l", "thigh_r", "calf_l", "calf_r")}, k_grav=0.9)
    chain_solve(TAS_CH, {}, k_grav=1.0)


# ---------------------------------------------------------------------------------------------- the poses
def P_walk_contact():
    pelvis_move(dz=-0.035)
    leg(1, 26, 6, foot=-8); leg(-1, -18, 22, foot=12)
    twist_spine(-6)
    arm_fk(1, (0.25, 0.18, -0.95), elbow_deg=12)
    arm_fk(-1, (-0.3, -0.25, -0.92), elbow_deg=20)
    apply_grip(False)


def P_walk_passing():
    pelvis_move(dz=0.0)
    leg(1, 2, 4); leg(-1, 22, 55, foot=10)
    arm_fk(1, (0.33, 0.05, -0.94), elbow_deg=8)
    arm_fk(-1, (-0.33, -0.05, -0.94), elbow_deg=14)
    apply_grip(False)


def P_jump_crouch():
    pelvis_move(dz=-0.28, dy=0.06)
    leg(1, 68, 105, foot=-30, out=6); leg(-1, 68, 105, foot=-30, out=6)
    bend_spine(28)
    arm_fk(1, (0.35, 0.55, -0.76), elbow_deg=15)
    arm_fk(-1, (-0.35, 0.55, -0.76), elbow_deg=15)
    apply_grip(False)


def P_jump_tuck():
    pelvis_move(dz=0.25)
    leg(1, 95, 120, foot=20, out=8); leg(-1, 95, 120, foot=20, out=8)
    bend_spine(18)
    arm_fk(1, (0.5, -0.45, 0.3), elbow_deg=40)
    arm_fk(-1, (-0.5, -0.5, 0.25), elbow_deg=35)
    apply_grip(False)


def P_cleave_wide():
    pelvis_move(dz=-0.08, yaw=12)
    leg(1, -12, 10, out=12); leg(-1, 30, 30, out=6)
    twist_spine(32)
    arm_fk(1, (0.75, 0.38, -0.55), elbow_deg=15)
    hand_place("_r", G_world=(0.18, -0.60, 1.28), B_world=(0.86, -0.50, 0.05), N_world=(0, 0, -1))
    apply_grip(True)


def P_heavy_two_hand():
    pelvis_move(dz=-0.12, yaw=-14)
    leg(1, 28, 34, out=10); leg(-1, -10, 16, out=14)
    twist_spine(-36)
    bend_spine(8)
    hand_place("_r", G_world=(-0.30, -0.52, 1.08), B_world=(-0.82, -0.52, 0.18), N_world=(0, 0.2, 1))
    apply_grip(True)
    res, g2 = left_hand_on_grip2()
    return {"left_hand_residual_m": round(float(res), 4)}


def P_overhead_floor():
    pelvis_move(dz=-0.36, dy=-0.05)
    leg(1, 72, 95, foot=-20, out=6); leg(-1, -22, 80, foot=25, out=6)
    bend_spine(36)
    hand_place("_r", G_world=(-0.10, -0.62, 0.78), B_world=(0.0, -0.80, -0.60), N_world=(1, 0, 0))
    apply_grip(True)
    arm_fk(1, (0.65, 0.45, -0.6), elbow_deg=20)


def P_brace():
    pelvis_move(dz=-0.16)
    leg(1, 40, 62, foot=-12, out=10); leg(-1, 40, 62, foot=-12, out=10)
    bend_spine(14)
    hand_place("_r", G_world=(-0.10, -0.30, 1.18), B_world=(0.45, -0.30, 0.84), N_world=(0, 1, 0))
    apply_grip(True)
    arm_fk(1, (0.25, -0.35, -0.9), elbow_deg=115)


def P_arms_out():
    arm_fk(1, (1.0, 0.0, 0.12), elbow_deg=5)
    arm_fk(-1, (-1.0, 0.0, 0.15), elbow_deg=25)
    # blade raised vertical, the edge out to the side
    Rw = world_rot("hand_r")
    hand_place("_r", G_world=tuple(head("hand_r") + Rw @ (GRIP_C - W_R)), B_world=(0, 0.0, 1.0), N_world=(0, -1, 0))
    apply_grip(True)
    rot_about("neck_01", rmat((1, 0, 0), -8))


def P_run_stride():
    pelvis_move(dz=-0.05, dy=-0.04)
    bend_spine(12)
    leg(1, 55, 35, foot=-10); leg(-1, -28, 100, foot=30)
    twist_spine(-10)
    arm_fk(1, (0.22, 0.5, -0.84), elbow_deg=75)
    arm_fk(-1, (-0.2, -0.7, -0.68), elbow_deg=80)
    Rw = world_rot("hand_r")
    hand_place("_r", G_world=tuple(head("hand_r") + Rw @ (GRIP_C - W_R)), B_world=(-0.15, 0.55, -0.82), N_world=(1, 0, 0))
    apply_grip(True)


POSES = [("walk_contact", P_walk_contact), ("walk_passing", P_walk_passing), ("jump_crouch", P_jump_crouch),
         ("jump_tuck", P_jump_tuck), ("cleave_wide", P_cleave_wide), ("heavy_two_hand", P_heavy_two_hand),
         ("overhead_floor", P_overhead_floor), ("brace_gather", P_brace), ("arms_out_blade", P_arms_out),
         ("run_stride", P_run_stride)]

# ---------------------------------------------------------------------------------------------- metrics
def eval_verts(o):
    return L.verts(o, evaluated=True)


def welded_twins(o):
    V = L.verts(o)
    key = np.round(V / 1e-5).astype(np.int64)
    _, inv = np.unique(key, axis=0, return_inverse=True)
    return inv.ravel()


MIN_EDGE = 1.5e-3     # stretch is measured on edges >= 1.5 mm at rest (sub-mm decimation slivers excluded)
REST_V = {n: L.verts(o) for n, o in MESH.items()}
EDGES = {n: L.edges(o) for n, o in MESH.items()}
TWINS = {n: welded_twins(MESH[n]) for n in ("vw_body", "vw_cape", "vw_hair", "vw_head")}
RL = {n: np.linalg.norm(REST_V[n][EDGES[n][:, 0]] - REST_V[n][EDGES[n][:, 1]], axis=1) for n in MESH}


def stretch(n, V):
    E = EDGES[n]; l = np.linalg.norm(V[E[:, 0]] - V[E[:, 1]], axis=1)
    m = RL[n] > MIN_EDGE
    r = l[m] / RL[n][m]
    c = 1.0 / np.maximum(r, 1e-9)                           # compression as a factor >= 1
    return {"p99": round(float(np.percentile(r, 99)), 3), "max": round(float(r.max()), 3),
            "edges_over_1.5": int((r > 1.5).sum()), "edges_over_2": int((r > 2.0).sum()),
            "compress_p99": round(float(np.percentile(c, 99)), 3), "compress_max": round(float(c.max()), 3)}


def bvh_of(V, o):
    me = o.data; me.calc_loop_triangles()
    T = np.empty(len(me.loop_triangles) * 3, dtype=np.int64); me.loop_triangles.foreach_get("vertices", T)
    return BVHTree.FromPolygons([tuple(x) for x in V], [tuple(t) for t in T.reshape(-1, 3)], all_triangles=True)


RAYS = [Vector(d) for d in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))]


def inside(P, bvh, maxd=0.05):
    """depth of points inside the (open, Pixal3D) body: nearest-face normal says inside AND >= 4 of 6 axis rays see an
    odd number of body hits (parity) -- the nearest-face test alone flags points beside inner / cut walls."""
    dep = np.zeros(len(P))
    for i, p in enumerate(P):
        pv = Vector(p)
        r = bvh.find_nearest(pv, maxd)
        if r[0] is None:
            continue
        loc, nrm, _, dist = r
        if (pv - loc).dot(nrm) >= 0:
            continue
        odd = 0
        for d in RAYS:
            n_hit = 0; o = pv.copy()
            for _ in range(40):
                h = bvh.ray_cast(o, d)
                if h[0] is None:
                    break
                n_hit += 1; o = h[0] + d * 1e-5
            odd += n_hit % 2
        if odd >= 4:
            dep[i] = dist
    return dep


def crack(n, V):
    inv = TWINS[n]
    mean = np.zeros((inv.max() + 1, 3)); np.add.at(mean, inv, V); mean /= np.bincount(inv)[:, None]
    return float(np.linalg.norm(V - mean[inv], axis=1).max())


GRIP_C_SW = None


DOM = {}
for n in ("vw_body", "vw_cape", "vw_hair"):
    o = MESH[n]; names = [g.name for g in o.vertex_groups]; dl = []
    for v in o.data.vertices:
        gs = sorted(v.groups, key=lambda g: -g.weight)
        dl.append(names[gs[0].group] if gs else "-")
    DOM[n] = dl


def worst(n, V, k=8):
    E = EDGES[n]; l = np.linalg.norm(V[E[:, 0]] - V[E[:, 1]], axis=1); m = RL[n] > MIN_EDGE
    r = np.where(m, l / np.maximum(RL[n], 1e-9), 1.0)
    out = []
    for i in np.argsort(-r)[:k]:
        a, b = E[i]
        out.append([round(float(r[i]), 1), [round(float(x), 3) for x in REST_V[n][a]], DOM[n][a], DOM[n][b]])
    return out


def measure(name, extra):
    Vb = eval_verts(MESH["vw_body"]); Vc = eval_verts(MESH["vw_cape"]); Vh = eval_verts(MESH["vw_hair"])
    Vs = eval_verts(MESH["vw_sword"]); Vhd = eval_verts(MESH["vw_head"])
    bb = bvh_of(Vb, MESH["vw_body"])
    dc = inside(Vc, bb); dh = inside(Vh, bb); ds = inside(Vs, bb)
    # sword verts near the grip (the hilt inside the closing hand) are not counted
    g = head("sword")
    far = np.linalg.norm(Vs - g, axis=1) > 0.09
    out = {"stretch": {"skin": stretch("vw_body", Vb), "cape": stretch("vw_cape", Vc), "hair": stretch("vw_hair", Vh)},
           "intersections": {}, "seam_crack_max_m": {n: round(crack(n, V), 6) for n, V in
                                                    (("vw_body", Vb), ("vw_cape", Vc), ("vw_hair", Vh), ("vw_head", Vhd))}}
    for k, d, base in (("cape_in_body", dc, BASE["cape"]), ("hair_in_body", dh, BASE["hair"]), ("sword_in_body", ds * far, BASE["sword"] * far)):
        new = (d > 0.003) & ~(base > 0.003)
        where = {}
        if new.any():
            src = {"cape_in_body": "vw_cape", "hair_in_body": "vw_hair", "sword_in_body": None}[k]
            if src:
                for i in np.where(new)[0]:
                    where[DOM[src][i]] = where.get(DOM[src][i], 0) + 1
        out["intersections"][k] = {"verts_new_over_3mm": int(new.sum()), "by_bone": dict(sorted(where.items(), key=lambda x: -x[1])[:6]),
                                   "depth_p99_mm": round(float(np.percentile(d[new], 99)) * 1000, 1) if new.any() else 0.0,
                                   "depth_max_mm": round(float(d[new].max()) * 1000, 1) if new.any() else 0.0}
    # where the new cape / hair penetrations are (nearest body bone of the body point)
    out["worst_edges"] = {"skin": worst("vw_body", Vb), "cape": worst("vw_cape", Vc), "hair": worst("vw_hair", Vh)}
    out.update(extra or {})
    return out


# ---------------------------------------------------------------------------------------------- run
REP = {"tag": TAG, "poses": {}}
mods(False)
reset()
REP["grip"] = solve_both()
reset(); mods(True)
# rest baselines (verts already inside at rest are not counted as pose intersections)
Vb0 = eval_verts(MESH["vw_body"]); bb0 = bvh_of(Vb0, MESH["vw_body"])
BASE = {"cape": inside(eval_verts(MESH["vw_cape"]), bb0), "hair": inside(eval_verts(MESH["vw_hair"]), bb0),
        "sword": inside(eval_verts(MESH["vw_sword"]), bb0)}
REP["rest_baseline_inside_over_3mm"] = {k: int((v > 0.003).sum()) for k, v in BASE.items()}
# rigid share of the body (dominant weight >= 0.95)
Wd = np.zeros(len(MESH["vw_body"].data.vertices))
for v in MESH["vw_body"].data.vertices:
    Wd[v.index] = max((g.weight for g in v.groups), default=0)
REP["body_rigid_share"] = round(float((Wd >= 0.95).mean()), 3)

VIEWS = [{"name": "f34", "az": 35, "el": 0.12, "c": [0, 0, 0.95], "dist": 5.6, "lens": 70},
         {"name": "b34", "az": 215, "el": 0.12, "c": [0, 0, 0.95], "dist": 5.6, "lens": 70}]
for o in bpy.data.objects:
    if o.type in ("ARMATURE", "EMPTY"):
        o.hide_render = True
# action store for the poses (reused by s7 / the clip lane)
for name, fn in POSES:
    mods(False)
    reset()
    extra = fn() or {}
    secondary()
    mods(True)
    m = measure(name, extra)
    # the sword stays in the hand: grip point vs the hand frame
    Rw = world_rot("hand_r")
    gp = head("hand_r") + Rw @ (GRIP_C - W_R)
    m["grip_offset_from_hand_m"] = round(float(np.linalg.norm(gp - head("sword"))), 5)
    REP["poses"][name] = m
    print("POSE", name, json.dumps(m), flush=True)
    act = bpy.data.actions.new("pose_" + name); act.use_fake_user = True
    rig.animation_data_create(); rig.animation_data.action = act
    for pb in PB:
        pb.keyframe_insert("rotation_quaternion", frame=1); pb.keyframe_insert("location", frame=1)
    rig.animation_data.action = None
    # renders: pose state is the current pose matrices (no action bound)
    for pb in PB:
        pass
    L.render_views(VIEWS[:1], OUTR, name, modes=("eevee", "single"), res=(560, 560))
    L.render_views(VIEWS[1:], OUTR, name, modes=("single",), res=(560, 560))
reset()
REP["seconds"] = round(time.time() - t0, 1)
C.jsave(C.OUT + "/poses_%s.json" % TAG, REP)
bpy.ops.wm.save_as_mainfile(filepath=C.WORK + "/s6_poses_%s.blend" % TAG, compress=False)
print("S6", json.dumps({"grip": REP["grip"], "rigid": REP["body_rigid_share"], "baseline": REP["rest_baseline_inside_over_3mm"],
                        "seconds": REP["seconds"]}))
