"""vampwarrior_clip_make.py (Blender, background) -- <mode> <tag> [args] : the drop-1 clips on rig_v1b from real mocap.

modes:
  walkprev <tag> <Style,Style,...> : candidate walks (100STYLE FW takes) -> cycle + in place + foot lock, no secondary;
                                     renders/walkprev_<tag>/ (4 phases side + 3/4, textured) + work/walkprev_<tag>.json
  walk <tag> <Style>               : the full walk  -> work/walk_<tag>.npz (local keys, N+1 frames, frame N == frame 0)
  idle <tag> <Style>               : the full idle  -> work/idle_<tag>.npz
  (each full clip: renders/<clip>/ sheet + gif frames, clearance + numbers in work/<clip>_<tag>.json)

Walk: one clean 2-step cycle searched in a straight steady stretch (pose + velocity match across the seam, heading change),
heading -> -Y, resampled to 30 fps with N = round(30 * stride / 1.5) frames (her game speed 1.5 m/s), pelvis forward
travel removed (lateral sway / bob kept), seam residual spread over the cycle, feet locked by 2-bone IK (the stance pivot
heel -> ball held still in the world while the ground scrolls at exactly 1.5 m/s; knee plane from the mocap), the free
(left) arm from the mocap with an abduction floor (clears the hip armour), the sword (right) arm = the carry pose + a
reduced share of the mocap swing (local delta from the cycle mean), grip fingers held, forearm twist = half the hand
twist. Secondary: verlet chains (cape 9 x 6 as a sheet, hair back sheet + front strands, tabard, tassel) with capsule
collisions (thighs / shins / feet / arms / torso; rest clearances respected), drag against the air she walks through,
4 passes over the loop, the last kept and its seam blended.
Idle: a 3 s window of a standing take with the smallest seam residual / motion, both feet locked in place, the same
arm / grip / secondary treatment (no travel).
"""
import sys, os, json, math, time, csv
sys.path.insert(0, "C:/Users/kenne/OneDrive/Desktop/git/forge/projects/conquest-units/improve")
import numpy as np
import bpy
import vampwarrior_clip_lib as CL
from mathutils import Vector
import vampwarrior_clip_bl as B
C = B.C

argv = sys.argv[sys.argv.index("--") + 1:]
MODE, TAG = argv[0], argv[1]
ARG = argv[2] if len(argv) > 2 else ""
t0 = time.time()
FPS = 30
V_GAME = 1.5
CFG = {
    "abd_min_deg": 20.0,          # free-arm abduction floor (her rest A-pose is ~23 deg)
    "sword_swing_k": 0.35,        # share of the mocap swing on the sword arm (local delta from the cycle mean)
    "sword_elbow_deg": 8.0,       # carry: slight elbow bend
    "sub": 4,                     # sim substeps per frame
    "passes": 4,
    "cape_mem": (0.10, 0.012), "cape_damp": 0.05,
    "hair_mem": (0.14, 0.02), "hair_damp": 0.06,
    "tab_mem": (0.16, 0.03), "tassel_mem": (0.05, 0.02),
    "idle_s": 3.0,
    "idle_sway_m": 0.012, "idle_bob_m": 0.003, "idle_breath_deg": 1.8,
    "free_arm_beta": None,                    # w7: the full mocap free arm (w6's half clavicle still hung it ~10 deg back)
    "free_upperarm_gain": 1.3,                # w7: upper-arm swing x1.3 about its cycle mean (source 24 deg vs a 90 deg
                                              #     forearm swing in the Proud style read as "elbow only")
    "pelvis_drop": False, "ik_contact_only": True,
    "sheet_views": (("side", 90), ("front", 0), ("f34", 35)), "gif_views": (("front", 0), ("side", 90)),
}
os.makedirs(B.CW, exist_ok=True)
rig, rest, order = B.open_rig()
GQ = B.grip_quats()
RJ = json.load(open(C.OUT + "/rig.json"))
CL.HEEL_REST_FEET = True; CL.PELVIS_FROM_HIP_CENTRE = True; CL.SOFT_IK_START = 0.998
TIP_REST = np.array(RJ["grip"]["tip_rest"])
CUTS = {}
with open("C:/forge-assets/work/100style/100STYLE/Frame_Cuts.csv") as f:
    for row in csv.DictReader(f):
        CUTS[row["STYLE_NAME"]] = row


def cut(style, key):
    a, b = CUTS[style][key + "_START"], CUTS[style][key + "_STOP"]
    return int(a), int(b)


def yaw_of(Rw_pelvis):
    fwd = Rw_pelvis[:, :, 2]                      # pelvis local Z = forward
    return np.degrees(np.arctan2(fwd[:, 0], -fwd[:, 1]))


def unwrap_deg(a):
    return np.degrees(np.unwrap(np.radians(a)))


def smooth(x, k):
    if k <= 1:
        return x
    w = np.ones(k) / k
    pad = np.pad(x, (k // 2, k - 1 - k // 2), mode="edge")
    return np.convolve(pad, w, mode="valid")


def local_maxima(x, min_gap):
    idx = [i for i in range(1, len(x) - 1) if x[i] >= x[i - 1] and x[i] > x[i + 1]]
    out = []
    for i in idx:
        if out and i - out[-1] < min_gap:
            if x[i] > x[out[-1]]:
                out[-1] = i
        else:
            out.append(i)
    return out


FEAT = ["pelvis", "spine_02", "head", "upperarm_l", "lowerarm_l", "upperarm_r", "lowerarm_r", "thigh_l", "calf_l",
        "foot_l", "thigh_r", "calf_r", "foot_r"]


def features(rt):
    yaw = yaw_of(rt["Rw"]["pelvis"])
    Ys = np.stack([CL.yaw_mat(-y) for y in yaw])
    fs = [np.einsum("fij,fjk->fik", Ys, rt["Rw"][b]).reshape(len(yaw), 9) for b in FEAT]
    return np.concatenate(fs, 1), yaw


def resample_cycle(rt, a, b, N):
    """N+1 samples over source frames [a, b] (inclusive), quats slerped, hips linear"""
    u = a + np.arange(N + 1) * (b - a) / N
    i0 = np.floor(u).astype(int); i1 = np.minimum(i0 + 1, len(rt["hips"]) - 1); w = u - i0
    Q = {}
    for bn, R in rt["Rw"].items():
        q = CL.mat2quat(R[a:b + 2]) if b + 2 <= len(R) else CL.mat2quat(R[a:])
        q0 = q[i0 - a]; q1 = q[np.minimum(i1 - a, len(q) - 1)]
        Q[bn] = CL.slerp(q0, q1, w)
    hips = rt["hips"][i0] * (1 - w)[:, None] + rt["hips"][i1] * w[:, None]
    return Q, hips, u


def seam_quats(Q):
    """Q (N+1, 4): spread the residual Q[N] * Q[0]^-1 so Q[N] == Q[0]"""
    N = len(Q) - 1
    r = CL.qmul(Q[N], CL.qinv(Q[0]))
    rinv = CL.qinv(r)
    w = np.arange(N + 1) / N
    corr = CL.slerp(np.tile([1.0, 0, 0, 0], (N + 1, 1)), np.tile(rinv, (N + 1, 1)), w)
    out = CL.qmul(corr, Q)
    out[N] = out[0]
    return out


# ------------------------------------------------------------------------------------------------ body build
HEEL = {}; BALLP = {}
for s in ("_l", "_r"):
    Mf = rest["foot" + s]["M"]
    ank = rest["foot" + s]["head"]; bal = rest["ball" + s]["head"]
    HEEL[s] = (np.linalg.inv(Mf) @ np.array([ank[0], ank[1] + 0.02, 0.0, 1.0]))[:3]
    BALLP[s] = (np.linalg.inv(Mf) @ np.array([bal[0], bal[1], 0.0, 1.0]))[:3]


def pivots(Mp, s):
    M = Mp["foot" + s]
    h = np.einsum("fij,j->fi", M[:, :3, :3], HEEL[s]) + M[:, :3, 3]
    b = np.einsum("fij,j->fi", M[:, :3, :3], BALLP[s]) + M[:, :3, 3]
    w = np.clip((h[:, 2] - b[:, 2] + 0.005) / 0.03, 0, 1)
    w = w * w * (3 - 2 * w)
    return h, b, w, h * (1 - w)[:, None] + b * w[:, None]


DBG = {}


def body_from_cycle(Q, hips, travel_per_frame, locked_feet="walk"):
    """Q world quats (N+1), hips (N+1, 3) in place. Returns Rw (N+1), hips, foot-lock report."""
    Rw = {bn: CL.quat2mat(q) for bn, q in Q.items()}
    F = len(hips)
    # free (left) arm abduction floor: rigid rotation of the whole arm about the shoulder, about world +Y
    d = Rw["upperarm_l"][:, :, 1]
    abd = np.degrees(np.arctan2(d[:, 0], -d[:, 2]))
    th = max(0.0, CFG["abd_min_deg"] - float(np.percentile(abd, 5)))
    Rab = CL.axis_angle([0, 1, 0], -math.radians(th))
    for bn in ("upperarm_l", "lowerarm_l", "hand_l"):
        Rw[bn] = np.einsum("ij,fjk->fik", Rab, Rw[bn])
    rep = {"left_arm_abduction_added_deg": round(th, 1), "left_arm_abd_p5_src_deg": round(float(np.percentile(abd, 5)), 1)}
    # gaze: the mean head pitch -> her rest head pitch (a downcast mocap gaze reads timid, not menacing); the
    # per-frame motion is kept, 40 % of the correction on the neck, all of it on the head
    fwd = Rw["head"][:, :, 2]
    pitch = np.degrees(np.arctan2(fwd[:, 2], np.hypot(fwd[:, 0], fwd[:, 1])))
    fr = rest["head"]["M"][:3, 2]
    p_rest = math.degrees(math.atan2(fr[2], math.hypot(fr[0], fr[1])))
    th_g = p_rest - float(pitch[:-1].mean())
    if abs(th_g) > 2.0:
        for bn, f_ in (("neck_01", 0.4), ("head", 1.0)):
            Rg = CL.axis_angle([1, 0, 0], -math.radians(th_g * f_))
            Rw[bn] = np.einsum("ij,fjk->fik", Rg, Rw[bn])
    rep["gaze_pitch_correction_deg"] = round(th_g, 1) if abs(th_g) > 2.0 else 0.0
    Mp = CL.tgt_fk(rest, order, Rw, hips)
    # floor: the stance pivots on z = 0
    piv = {s: pivots(Mp, s) for s in ("_l", "_r")}
    low = np.minimum(np.minimum(piv["_l"][0][:, 2], piv["_l"][1][:, 2]), np.minimum(piv["_r"][0][:, 2], piv["_r"][1][:, 2]))
    dz = -float(np.percentile(low, 10))
    hips = hips + np.array([0, 0, dz]); rep["floor_shift_m"] = round(dz, 4)
    Mp = CL.tgt_fk(rest, order, Rw, hips)
    tvec = np.arange(F)[:, None] * np.asarray(travel_per_frame)[None, :]     # her world travel since frame 0
    TG = {}
    for s in ("_l", "_r"):
        h, b, w, P = pivots(Mp, s)
        Pw = P + tvec
        spd = np.linalg.norm(np.gradient(Pw[:, :2], axis=0), axis=1) * FPS
        if locked_feet == "idle":
            stance = np.ones(F, bool)
        else:
            if CFG.get("stance_per_foot_floor"):
                # run: each foot's own lowest point (the short CMU cycles are not perfectly level / periodic, so one
                # foot can sit centimetres above the shared floor estimate); the IK then puts that stance on z = 0
                stance = (spd < CFG.get("stance_speed", 0.45)) & (P[:, 2] < P[:-1, 2].min() + 0.06)
            else:
                stance = (spd < 0.45) & (P[:, 2] < 0.05)
            # keep only real stance phases: periodic segments of >= 5 frames (an isolated low-speed swing frame
            # pulled the swing foot to the floor -> the w2 / w3 knee pops at the seam)
            Np_ = F - 1
            st0 = stance[:Np_].copy()
            if st0.any() and not st0.all():
                k0 = int(np.where(~st0)[0][0])
                rolled = np.roll(st0, -k0)
                idx = np.where(rolled)[0]
                segs_ = np.split(idx, np.where(np.diff(idx) > 1)[0] + 1)
                keep = np.zeros(Np_, bool)
                for sg in segs_:
                    if len(sg) >= CFG.get("stance_min", 5):
                        keep[sg] = True
                st0 = np.roll(keep, k0)
            stance = np.append(st0, st0[0])
        # corrections: hold the stance pivot still in the world (xy) and on the floor (z)
        # periodic frames 0..N-1 (frame N == frame 0)
        Np = F - 1
        c = np.zeros((F, 3)); has = np.zeros(F, bool)
        st = np.where(stance[:Np])[0]
        if len(st):
            if locked_feet == "idle":
                segs = [st]
            else:
                segs = np.split(st, np.where(np.diff(st) > 1)[0] + 1)
                if len(segs) > 1 and segs[0][0] == 0 and segs[-1][-1] == Np - 1:
                    segs = [np.concatenate([segs[-1], segs[0] + Np])] + segs[1:-1]
            for sg in segs:
                ii = sg % Np
                Pw_ = P[ii] + sg[:, None] * np.asarray(travel_per_frame)[None, :]     # time-unwrapped world
                ref = Pw_[len(sg) // 2].copy()
                c[ii, :2] = ref[:2] - Pw_[:, :2]
                rep["raw_stance_drift_mm" + s] = round(max(rep.get("raw_stance_drift_mm" + s, 0.0),
                                                          float(np.abs(c[ii, :2]).max()) * 1000), 1)
                # z: one constant per stance (its lowest pivot touches the floor), so heel strike / toe-off keep
                # their natural lift; the idle (whole loop one stance) holds the pivot on the floor every frame
                c[ii, 2] = -P[ii, 2] if locked_feet == "idle" else -float(P[ii, 2].min())
                has[ii] = True
        if CFG["ik_contact_only"] and has[:Np].any() and not has[:Np].all():
            # the IK blends in ONLY around contact: in swing the correction of the nearest stance frame fades to 0 over
            # 4 frames (position only; the foot keeps the source rotation: heel strike -> roll -> push-off)
            idx = np.where(has[:Np])[0]
            for i_ in np.where(~has[:Np])[0]:
                dd = np.abs(((idx - i_) + Np // 2) % Np - Np // 2)
                j_ = idx[np.argmin(dd)]; w_ = max(0.0, 1.0 - dd.min() / 4.0); w_ = w_ * w_ * (3 - 2 * w_)
                c[i_] = c[j_] * w_
        elif has[:Np].any() and not has[:Np].all():
            idx = np.where(has[:Np])[0]
            ext = np.concatenate([idx - Np, idx, idx + Np])
            miss = np.where(~has[:Np])[0]
            for k in range(3):
                vals = np.concatenate([c[idx, k]] * 3)
                c[miss, k] = np.interp(miss, ext, vals)
        for _ in range(CFG.get("c_smooth", 0)):        # run: periodic [1 2 1] smoothing of the IK correction (no release jerk)
            cc = c[:Np]
            c[:Np] = 0.25 * np.roll(cc, 1, 0) + 0.5 * cc + 0.25 * np.roll(cc, -1, 0)
        c[Np] = c[0]
        DBG["c" + s] = c.copy(); DBG["stance" + s] = stance.copy(); DBG["P" + s] = P.copy()
        TG[s] = (Mp["foot" + s][:, :3, 3] + c, Mp["calf" + s][:, :3, 3] + c)
        rep["stance_frames" + s] = int(stance.sum())
        rep["stance" + s] = stance.astype(int).tolist()
    # pelvis drop: where a foot target sits beyond the soft-IK knee (straight leg), lower the hips just enough
    # (periodic max-filter + smoothing) so the foot reaches its planted target instead of floating
    drop = np.zeros(F)
    for s in ("_l", "_r"):
        H = Mp["thigh" + s][:, :3, 3]
        a_ = rest["thigh" + s]["len"]; b_ = np.linalg.norm(rest["foot" + s]["head"] - rest["calf" + s]["head"])
        Lsoft = 0.965 * (a_ + b_) * 0.9995
        dvec = TG[s][0] - H
        # vertical drop needed so |T - H| <= Lsoft
        hz = dvec[:, 2]; hxy2 = np.sum(dvec[:, :2] ** 2, 1)
        need = np.where(np.linalg.norm(dvec, axis=1) > Lsoft, -np.sqrt(np.maximum(Lsoft ** 2 - hxy2, 0)) - hz, 0.0)
        drop = np.maximum(drop, np.maximum(need, 0))
    Np = F - 1
    k = 3
    d0 = drop[:Np]
    mx = np.array([d0[[(i + j) % Np for j in range(-k, k + 1)]].max() for i in range(Np)])
    sm = np.array([mx[[(i + j) % Np for j in range(-k, k + 1)]].mean() for i in range(Np)])
    sm = np.maximum(sm, d0); sm = np.append(sm, sm[0])
    if locked_feet == "idle":
        sm[:] = sm.max()
    if not CFG["pelvis_drop"]:
        sm[:] = 0.0                  # w6+: no hip lowering (the hip-centre pelvis placement makes the legs reach)
    hips = hips - np.outer(sm, [0, 0, 1.0])
    DBG["drop"] = sm.copy()
    rep["pelvis_drop_mm_max"] = round(float(sm.max()) * 1000, 1)
    Mp = CL.tgt_fk(rest, order, Rw, hips)
    for s in ("_l", "_r"):
        T, pole = TG[s]
        H = Mp["thigh" + s][:, :3, 3]; K = Mp["calf" + s][:, :3, 3]; A = Mp["foot" + s][:, :3, 3]
        # pole: well in front of the knee along the thigh's own forward axis (local Z) -- the knee point itself is
        # collinear with hip / ankle on a straight leg and flipped the knee sideways at heel strike (d2: 60 deg pops)
        pole = K + 0.5 * Rw["thigh" + s][:, :, 2]
        a_ = rest["thigh" + s]["len"]; b_ = np.linalg.norm(rest["foot" + s]["head"] - rest["calf" + s]["head"])
        K2, T2 = CL.ik_leg(H, T, a_, b_, pole)
        R1 = CL.rot_between(K - H, K2 - H)
        Rw["thigh" + s] = R1 @ Rw["thigh" + s]
        R2 = CL.rot_between(A - K, T2 - K2)
        Rw["calf" + s] = R2 @ Rw["calf" + s]
        rep["ik_reach_short_mm" + s] = round(float(np.max(np.linalg.norm(T - T2, axis=1)) * 1000), 1)
    return Rw, hips, rep


def finish_local(Rw, hips, sword_k):
    """mapped world rots -> local quats; sword arm = carry + k * (mocap local delta from its cycle mean); grip, twist"""
    Mp = CL.tgt_fk(rest, order, Rw, hips)
    loc = CL.to_local(rest, order, Mp)
    q = {n: v[0] for n, v in loc.items()}
    F = len(hips)
    I = np.tile([1.0, 0, 0, 0], (F, 1))
    for bn in ("clavicle_r", "upperarm_r", "lowerarm_r"):
        m = CL.qmean(q[bn][:-1])
        dl = CL.qmul(q[bn], np.tile(CL.qinv(m), (F, 1)))
        q[bn] = CL.slerp(I, dl, sword_k)
    # free (left) arm: the mocap swing (local delta from its cycle mean) around a base pose blended from her rest A-pose
    # toward the mocap mean by beta per bone -- the cape side panel / rims fit the rest arm (clrdiag c1: the mocap mean
    # arm pose put ~150 cape verts 37 mm into the upper arm whatever the abduction)
    if CFG.get("free_arm_beta") is not None:
        for bn, beta in zip(("clavicle_l", "upperarm_l", "lowerarm_l", "hand_l"), CFG["free_arm_beta"]):
            m = CL.qmean(q[bn][:-1])
            dl = CL.qmul(q[bn], np.tile(CL.qinv(m), (F, 1)))
            base = CL.slerp(np.array([1.0, 0, 0, 0]), m, beta)
            q[bn] = CL.qmul(dl, np.tile(base, (F, 1)))
    if CFG.get("free_upperarm_gain", 1.0) != 1.0:
        m = CL.qmean(q["upperarm_l"][:-1])
        dl = CL.qmul(q["upperarm_l"], np.tile(CL.qinv(m), (F, 1)))
        q["upperarm_l"] = CL.qmul(CL.slerp(I, dl, CFG["free_upperarm_gain"]), np.tile(m, (F, 1)))
    if CFG.get("sword_world_carry"):
        # run: the sword upper arm keeps its REST world orientation (pelvis heading only) + the reduced swing, so the
        # run's forward lean / twist does not swing the carried blade across the legs or into the floor
        Mp_ = CL.fk_local(rest, order, q, loc["pelvis"][1])
        fw = Mp_["pelvis"][:, :3, 2]
        Ry = np.stack([CL.yaw_mat(math.degrees(math.atan2(f_[0], -f_[1]))) for f_ in fw])
        Rrest = rest["upperarm_r"]["M"][:3, :3]
        Lrest = (np.linalg.inv(rest["clavicle_r"]["M"]) @ rest["upperarm_r"]["M"])[:3, :3]
        Rdes = Ry @ Rrest @ CL.quat2mat(q["upperarm_r"])
        Rpar = Mp_["clavicle_r"][:, :3, :3] @ Lrest
        q["upperarm_r"] = CL.mat2quat(np.einsum("fji,fjk->fik", Rpar, Rdes))
    el = np.array([math.cos(math.radians(CFG["sword_elbow_deg"]) / 2), math.sin(math.radians(CFG["sword_elbow_deg"]) / 2), 0, 0])
    q["lowerarm_r"] = CL.qmul(q["lowerarm_r"], np.tile(el, (F, 1)))
    q["hand_r"] = I.copy()
    for bn, g in GQ.items():
        q[bn] = np.tile(g, (F, 1))
    for s in ("_l", "_r"):
        tw = CL.twist_about_y(q["hand" + s])
        q["lowerarm_twist_01" + s] = CL.slerp(I, tw, 0.5)
    if CFG.get("hip_helper") and "hip_helper_l" in rest:
        # rig_v1e: the hip helper takes a share of the thigh rotation at high flex (0 below HELPER_FLEX[0] deg)
        lo, hi, mx = C.HELPER_FLEX
        for s in ("_l", "_r"):
            qt = q["thigh" + s]
            flex = np.degrees(2 * np.arctan2(qt[:, 1], qt[:, 0]))
            t = np.clip((flex - lo) / (hi - lo), 0, 1); sh = mx * t * t * (3 - 2 * t)
            q["hip_helper" + s] = CL.slerp(I, qt, sh)
            HELPER_REP["max_share" + s] = round(float(sh.max()), 3); HELPER_REP["max_flex_deg" + s] = round(float(flex.max()), 1)
    pel_loc = loc["pelvis"][1]
    for bn in CFG.get("smooth_bones", ()):                # run: periodic 3-tap quaternion smoothing (30 fps toe flutter)
        qq = q[bn][:-1]; Np_ = len(qq)
        prev, nxt = np.roll(qq, 1, 0), np.roll(qq, -1, 0)
        prev = np.where((np.sum(prev * qq, 1) < 0)[:, None], -prev, prev); nxt = np.where((np.sum(nxt * qq, 1) < 0)[:, None], -nxt, nxt)
        sm_ = CL.unit(0.25 * prev + 0.5 * qq + 0.25 * nxt)
        q[bn] = np.vstack([sm_, sm_[:1]])
    sword_clear(q, pel_loc)
    return q, pel_loc


TIP_LOC = None


def tip_z(q, pl):
    Mp = CL.fk_local(rest, order, q, pl)
    tl = (np.linalg.inv(rest["sword"]["M"]) @ np.append(TIP_REST, 1))[:3]
    return (np.einsum("fij,j->fi", Mp["sword"][:, :3, :3], tl) + Mp["sword"][:, :3, 3])[:, 2]


def sword_clear(q, pl, z_min=0.05):
    """keep the carried blade tip above the floor: per frame the smallest extra elbow flexion that lifts the tip to z_min,
    spread smoothly (periodic max + moving average) so the arm does not pop"""
    F = len(pl); N = F - 1
    base = q["lowerarm_r"].copy()
    need = np.full(F, np.nan)
    for e in range(0, 62, 2):
        qe = np.array([math.cos(math.radians(e) / 2), math.sin(math.radians(e) / 2), 0, 0])
        q["lowerarm_r"] = CL.qmul(base, np.tile(qe, (F, 1)))
        z = tip_z(q, pl)
        need[np.isnan(need) & (z >= z_min)] = e
    need = np.nan_to_num(need, nan=60.0)[:N]
    k = 4
    mx = np.array([need[[(i + d) % N for d in range(-k, k + 1)]].max() for i in range(N)])
    sm = np.array([mx[[(i + d) % N for d in range(-k, k + 1)]].mean() for i in range(N)])
    sm = np.maximum(sm, need)
    sm = np.append(sm, sm[0])
    half = np.radians(sm) / 2
    q["lowerarm_r"] = CL.qmul(base, np.stack([np.cos(half), np.sin(half), np.zeros(F), np.zeros(F)], 1))
    SWORD_FIX["elbow_extra_deg_max"] = round(float(sm.max()), 1)
    SWORD_FIX["elbow_extra_deg_mean"] = round(float(sm.mean()), 1)


SWORD_FIX = {}
HELPER_REP = {}


# ------------------------------------------------------------------------------------------------ secondary
CAPE = [["cape_%d_%d" % (c, k) for k in range(6)] for c in range(9)]
HAIRB = [["hair_back_%s_%d" % (n, k) for k in range(4)] for n in ("R", "C", "L")]
HAIRF = [["hair_front_%s_%d" % (n, k) for k in range(4)] for n in ("L", "R")]
TAB = [["tabard_%d" % k for k in range(3)]]
TAS = [["tassel.0", "tassel.1"]]
CAPS_CAPE = [("pelvis", 0.15), ("spine_01", 0.14), ("spine_02", 0.14), ("spine_03", 0.15), ("thigh_l", 0.115),
             ("thigh_r", 0.115), ("calf_l", 0.09), ("calf_r", 0.09), ("foot_l", 0.10), ("foot_r", 0.10),
             ("upperarm_l", 0.075), ("upperarm_r", 0.075), ("lowerarm_l", 0.06), ("lowerarm_r", 0.06),
             ("hand_l", 0.05), ("hand_r", 0.05)]
CAPS_HAIR = [("spine_03", 0.18), ("spine_02", 0.19), ("spine_01", 0.2), ("pelvis", 0.21), ("thigh_l", 0.12),
             ("thigh_r", 0.12), ("upperarm_l", 0.08), ("upperarm_r", 0.08), ("neck_01", 0.07)]
CAPS_HAIR_ARMS = [("lowerarm_l", 0.065), ("lowerarm_r", 0.065), ("hand_l", 0.06), ("hand_r", 0.06)]   # run: arms swing up front
CAPS_TAB = [("thigh_l", 0.10), ("thigh_r", 0.10), ("calf_l", 0.07), ("calf_r", 0.07)]


def chain_pts_rest(ch):
    return np.array([rest[b]["head"] for b in ch] + [rest[ch[-1]]["tail"]])


def caps_at(Mp, spec, f):
    out = []
    for bn, r in spec:
        M = Mp[bn][f]
        h = M[:3, 3]; t = h + M[:3, :3] @ np.array([0, rest[bn]["len"], 0])
        out.append((h, t, r))
    return out


def caps_rest(spec):
    return [(rest[bn]["head"], rest[bn]["tail"], r) for bn, r in spec]


def anchor(Mp, bn, f):
    Mr = Mp[bn][f] @ np.linalg.inv(rest[bn]["M"])
    return Mr[:3, :3], Mr[:3, 3]


def run_secondary(Mp_body, travel_per_frame, only=None):
    """Mp_body: posed matrices (N+1 frames, frame N == frame 0). -> {chain bone: world rot (N+1,3,3)}, report"""
    F = len(Mp_body["pelvis"]); N = F - 1
    caps_hair = CAPS_HAIR + (CAPS_HAIR_ARMS if CFG.get("hair_arm_caps") else [])
    groups = [("cape", CAPE, "spine_03", CAPS_CAPE, True, CFG["cape_mem"], CFG["cape_damp"]),
              ("hair_back", HAIRB, "head", caps_hair, True, CFG["hair_mem"], CFG["hair_damp"]),
              ("hair_front", HAIRF, "head", caps_hair, False, CFG["hair_mem"], CFG["hair_damp"]),
              ("tabard", TAB, "pelvis", CAPS_TAB, False, CFG["tab_mem"], 0.06),
              ("tassel", TAS, "sword", [], False, CFG["tassel_mem"], CFG.get("tassel_damp", 0.05))]
    out = {}; rep = {}
    sub = CFG["sub"]; dt = 1.0 / FPS / sub
    trav = np.asarray(travel_per_frame) / sub
    for gname, chains, anc, cspec, sheet, mem, damp in groups:
        if only is not None and gname not in only:
            continue
        sim = CL.ChainSim([chain_pts_rest(ch) for ch in chains], sheet=sheet, mem=mem, damping=damp,
                          caps_rest=caps_rest(cspec) if cspec else None, rfloor=CFG.get("rfloor", 0.75))
        sim.reset([anchor(Mp_body, anc, 0)] * len(chains))
        rec = [np.zeros((F, len(ch) + 1, 3)) for ch in chains]
        start_state = None
        for p in range(CFG["passes"]):
            if p == CFG["passes"] - 1:
                start_state = [x.copy() for x in sim.X]
            for f in range(N):
                for k in range(sub):
                    # interpolate the body between frame f and f + 1 for the substep
                    w = (k + 1) / sub
                    fa, fb = f, f + 1
                    Ra, ta = anchor(Mp_body, anc, fa); Rb, tb = anchor(Mp_body, anc, fb)
                    Rm = CL.quat2mat(CL.slerp(CL.mat2quat(Ra[None])[0], CL.mat2quat(Rb[None])[0], w))
                    tm = ta * (1 - w) + tb * w
                    caps = []
                    if cspec:
                        ca, cb = caps_at(Mp_body, cspec, fa), caps_at(Mp_body, cspec, fb)
                        caps = [(A1 * (1 - w) + A2 * w, B1 * (1 - w) + B2 * w, r) for (A1, B1, r), (A2, B2, _) in zip(ca, cb)]
                    sim.step([(Rm, tm)] * len(chains), caps, dt, travel=trav)
                if p == CFG["passes"] - 1:
                    if f == 0:
                        pass
                    for c in range(len(chains)):
                        rec[c][f + 1] = sim.X[c]
        # rec[c][1..N] from the last full pass, rec[c][0] = state after frame 1 of the extra pass -> use frame N as 0
        # loop seam: pass p ran s_1..s_N from s_0 = end of pass p-1; spread the periodic residual s_N - s_0 so
        # rec[0] == rec[N] and the step N -> 1 continues like N-1 -> N
        for c in range(len(chains)):
            res = rec[c][N] - start_state[c]
            w = (1 - np.arange(N + 1) / N)[:, None, None]
            rec[c][1:] = rec[c][1:] + (w[1:] * res[None])
            rec[c][0] = rec[c][N]
        rep_res = max(float(np.abs(rec[c][N] - start_state[c]).max()) for c in range(len(chains)))
        RA = np.stack([anchor(Mp_body, anc, f)[0] for f in range(F)])
        for c, ch in enumerate(chains):
            rots = CL.chain_rots(rest, ch, rec[c], RA, propagate=(gname in CFG.get("propagate_groups", ())))
            out.update(rots)
        rep[gname] = {"chains": len(chains), "periodic_residual_m": round(rep_res, 4)}
    return out, rep


def assemble(qbody, pel_loc, chain_rots):
    """body local quats + chain world rots -> final local quats (N+1)"""
    Mp = CL.fk_local(rest, order, qbody, pel_loc)
    Rw_all = {n: Mp[n][:, :3, :3] for n in order if rest[n]["parent"] is not None}
    Rw_all.update(chain_rots)
    Mp2 = CL.tgt_fk(rest, order, Rw_all, Mp["pelvis"][:, :3, 3])
    loc = CL.to_local(rest, order, Mp2)
    q = {n: v[0] for n, v in loc.items()}
    for n in qbody:                           # body bones stay exactly as built (chain bones come from the sim)
        if n not in chain_rots:
            q[n] = qbody[n]
    # chain seams: frame N == frame 0 already (rec[0] = rec[N]); enforce exactly
    for n in q:
        q[n][-1] = q[n][0]
    pl = pel_loc.copy(); pl[-1] = pl[0]
    return q, pl, Mp2


# ------------------------------------------------------------------------------------------------ measures
def measures(q, pl, travel_per_frame, stance=None):
    Mp = CL.fk_local(rest, order, q, pl)
    F = len(pl); N = F - 1
    tvec = np.arange(F)[:, None] * np.asarray(travel_per_frame)[None, :]
    r = {}
    for s in ("_l", "_r"):
        h, b, w, P = pivots(Mp, s)
        Pw = P + tvec
        st = np.array(stance[s], bool) if stance is not None else (P[:, 2] < 0.02)
        st = st & (np.minimum(h[:, 2], b[:, 2]) < 0.03)
        drift = 0.0
        if st.any():
            idx = np.where(st)[0]
            segs = np.split(idx, np.where(np.diff(idx) > 1)[0] + 1)
            if len(segs) > 1 and segs[0][0] == 0 and segs[-1][-1] == F - 1:
                segs = [np.concatenate([segs[-1], segs[0][1:] + N])] + segs[1:-1]
            for sg in segs:
                ii = sg % N
                Pw_ = P[ii] + (sg[:, None] * np.asarray(travel_per_frame)[None, :])
                drift = max(drift, float(np.max(np.linalg.norm(Pw_[:, :2] - Pw_[:, :2].mean(0), axis=1))))
        r["foot_contact_drift_mm" + s] = round(drift * 1000, 1)
        r["sole_min_z_mm" + s] = round(float(min(h[:, 2].min(), b[:, 2].min())) * 1000, 1)
    tip = np.einsum("fij,j->fi", Mp["sword"][:, :3, :3], (np.linalg.inv(rest["sword"]["M"]) @ np.append(TIP_REST, 1))[:3]) + Mp["sword"][:, :3, 3]
    r["sword_tip_min_z_m"] = round(float(tip[:, 2].min()), 3)
    # seam: the angular step across the seam vs the median step (every bone)
    steps, seam = [], []
    for n, qq in q.items():
        d = CL.qangle(qq[1:], qq[:-1])
        steps.append(np.median(d)); seam.append(d[-1] - np.median(d))
    r["loop_frame_N_equals_0"] = True
    r["seam_step_excess_deg_max"] = round(float(max(seam)), 2)
    acc = []
    for n in ("pelvis", "spine_02", "head", "thigh_l", "calf_l", "upperarm_l", "cape_4_5", "hair_back_C_3"):
        if n in q:
            qq = np.concatenate([q[n][-3:-1], q[n], q[n][1:3]])
            d = CL.qangle(qq[1:], qq[:-1])
            a2 = np.abs(np.diff(d))
            acc.append((n, round(float(a2[1:3].max() if len(a2) > 3 else 0), 2), round(float(np.median(a2)), 2),
                        round(float(a2.max()), 2)))
    r["seam_accel_check(bone, at_seam, median, max)"] = acc
    pel = Mp["pelvis"][:, :3, 3]
    r["pelvis_range_m"] = np.round(np.ptp(pel, 0), 3).tolist()
    return r, Mp


# ------------------------------------------------------------------------------------------------ renders
def render_clip(name, q, pl, travel_per_frame, frames_sheet, gif=True, title="", labels=None):
    D = B.CR + "/" + name
    os.makedirs(D, exist_ok=True)
    for f_ in os.listdir(D):
        if f_.endswith(".png"):
            os.remove(os.path.join(D, f_))
    grid, ground = B.floor_obj(size=5.0, step=0.25)
    B.setup_wb((560, 760), "TEXTURE")
    local = {n: (q[n], pl if n == "pelvis" else np.zeros((len(pl), 3))) for n in q}
    F = len(pl); N = F - 1
    v = -np.asarray(travel_per_frame)            # the ground scrolls opposite to her travel
    for i, f in enumerate(frames_sheet):
        B.pose_frame(rig, local, f)
        off = (v * f) % 1.0
        grid.location = (off[0], off[1], 0)
        for view, az in CFG["sheet_views"]:
            B.set_cam((0, 0, 0.95), az, dist=5.6)
            B.render(D + "/sheet_%s_%02d.png" % (view, i))
    json.dump({"title": title, "labels": labels or ["f%d" % f for f in frames_sheet]}, open(D + "/sheet_meta.json", "w"))
    if gif:
        B.setup_wb((400, 540), "TEXTURE")
        for f in range(N):
            B.pose_frame(rig, local, f)
            off = (v * f) % 1.0
            grid.location = (off[0], off[1], 0)
            for view, az in CFG["gif_views"]:
                B.set_cam((0, 0, 0.95), az, dist=5.6)
                B.render(D + "/gif_%s_%03d.png" % (view, f))
    bpy.data.objects.remove(grid, do_unlink=True); bpy.data.objects.remove(ground, do_unlink=True)


def clearance(q, pl, frames):
    local = {n: (q[n], pl if n == "pelvis" else np.zeros((len(pl), 3))) for n in q}
    rows = B.clearance_frames(rig, local, frames)
    summ = {}
    for pn in ("vw_cape", "vw_hair"):
        summ[pn] = {"max_verts_in_body": max(r[pn]["verts_in_body"] for r in rows),
                    "max_over_10mm": max(r[pn]["over_10mm"] for r in rows), "max_over_30mm": max(r[pn]["over_30mm"] for r in rows),
                    "worst_frame": max(rows, key=lambda r: r[pn]["deepest_mm"])["frame"],
                    "deepest_mm": max(r[pn]["deepest_mm"] for r in rows),
                    "frames_with_any": sum(1 for r in rows if r[pn]["verts_in_body"] > 0)}
    return rows, summ


# ------------------------------------------------------------------------------------------------ walk
def find_cycle(rt):
    Fe, yaw = features(rt)
    yaw_u = unwrap_deg(yaw)
    H = rt["hips"]
    sp = np.linalg.norm(np.gradient(H[:, :2], axis=0), axis=1) * rt["fps"]
    sp_s = smooth(sp, 31)
    ix = None
    P = rt["P"]
    names = rt["names"]; jx = {n: i for i, n in enumerate(names)}
    fwd = np.stack([np.sin(np.radians(yaw)), -np.cos(np.radians(yaw)), np.zeros_like(yaw)], 1)
    rel = np.sum((P[:, jx["LeftAnkle"]] - H) * fwd, 1)
    strikes = local_maxima(smooth(rel, 5), int(0.6 * rt["fps"]))
    best = None
    vel = np.gradient(Fe, axis=0)
    for a, b in zip(strikes[:-1], strikes[1:]):
        if not (0.8 * rt["fps"] < b - a < 1.6 * rt["fps"]):
            continue
        if a < 30 or b > len(H) - 30:
            continue
        seg_sp = sp_s[a:b]
        if seg_sp.mean() < 0.6 or seg_sp.std() / seg_sp.mean() > 0.12:
            continue
        dyaw = abs(yaw_u[b] - yaw_u[a])
        trav = H[b, :2] - H[a, :2]
        # travel straightness: heading of travel at start vs end quarter
        q1 = H[a + (b - a) // 2, :2] - H[a, :2]; q2 = H[b, :2] - H[a + (b - a) // 2, :2]
        bend = abs(math.degrees(math.atan2(q1[0] * q2[1] - q1[1] * q2[0], q1 @ q2)))
        # pose / velocity match across the seam (try +-3 frames on b)
        for bb in range(b - 3, b + 4):
            e = np.linalg.norm(Fe[bb] - Fe[a]) + 0.5 * np.linalg.norm(vel[bb] - vel[a]) * rt["fps"] / 30
            cost = e + 0.05 * dyaw + 0.03 * bend + 1.5 * abs(math.log(seg_sp.mean() / V_GAME))
            if best is None or cost < best[0]:
                best = (cost, a, bb, {"pose_err": round(float(e), 3), "dyaw_deg": round(float(dyaw), 1),
                                      "bend_deg": round(float(bend), 1), "speed_src_mps": round(float(seg_sp.mean()), 3)})
    return best


def build_walk(style, render=True, sim=True, gif=True, name="walk"):
    bv = CL.read_bvh(B.SRC + "/s100_%s_FW.bvh" % style)
    a0, b0 = cut(style, "FW")
    rt = CL.retarget(bv, "100style", rest, np.arange(a0, min(b0, len(bv["frames"]))))
    best = find_cycle(rt)
    cost, a, b, info = best
    D = rt["hips"][b] - rt["hips"][a]
    yaw = math.degrees(math.atan2(D[0], -D[1]))
    CL.apply_yaw(rt, CL.yaw_mat(-yaw))
    D = rt["hips"][b] - rt["hips"][a]
    L = float(np.hypot(D[0], D[1]))
    T_src = (b - a) / rt["fps"]
    N = int(round(FPS * L / V_GAME))
    Q, hips, u = resample_cycle(rt, a, b, N)
    hips = hips - hips[0] * np.array([1, 1, 0])
    hips[:, :2] -= np.outer(np.arange(N + 1) / N, D[:2])
    for bn in Q:
        Q[bn] = seam_quats(Q[bn])
    hips[:, 2] -= np.outer(np.arange(N + 1) / N, [hips[N, 2] - hips[0, 2]])[:, 0]
    hips[N] = hips[0]
    travel = np.array([0.0, -V_GAME / FPS, 0.0])
    Rw, hips, lock = body_from_cycle(Q, hips, travel)
    qb, pel_loc = finish_local(Rw, hips, CFG["sword_swing_k"])
    rep = {"style": style, "source": "100STYLE %s_FW.bvh frames %d-%d (60 fps; cycle %d-%d)" % (style, a0, b0, a0 + a, a0 + b),
           "cycle_src_frames": [int(a0 + a), int(a0 + b)], "cycle_info": info, "scale": round(rt["scale"], 5),
           "stride_m": round(L, 3), "src_cycle_s": round(T_src, 3), "src_speed_scaled_mps": round(L / T_src, 3),
           "N_frames": N, "clip_s": round(N / FPS, 3), "cadence_steps_per_s": round(2 * FPS / N, 3),
           "speed_mps": round(L / (N / FPS), 3), "speed_locked_mps": V_GAME,
           "time_scale_vs_source": round(T_src / (N / FPS), 3), "lock": {k: v for k, v in lock.items() if not k.startswith("stance")},
           "sword_fix": dict(SWORD_FIX)}
    if sim:
        Mp_body = CL.fk_local(rest, order, qb, pel_loc)
        crot, srep = run_secondary(Mp_body, travel)
        rep["secondary"] = srep
        q, pl, _ = assemble(qb, pel_loc, crot)
    else:
        q, pl = qb, pel_loc
        for n in q:
            q[n][-1] = q[n][0]
        pl = pl.copy(); pl[-1] = pl[0]
    m, Mp = measures(q, pl, travel, {s: lock["stance" + s] for s in ("_l", "_r")})
    rep["measures"] = m
    if render:
        fr = [int(round(k * N / 8)) for k in range(8)] if name == "walk" else [int(round(k * N / 4)) for k in range(4)]
        render_clip(name if name == "walk" else name + "_" + style, q, pl, travel, fr, gif=gif,
                    title="walk: 100STYLE %s, %d frames @30 fps, stride %.2f m, 1.5 m/s in place (grid scrolls at 1.5 m/s)" % (style, N, L),
                    labels=["f%d" % f for f in fr])
    return q, pl, rep


def find_cycle_run(rt, kind, V):
    """one left-to-left stride in a short CMU run take: cycle 0.45 - 0.95 s, steady speed, closest to V"""
    Fe, yaw = features(rt)
    yaw_u = unwrap_deg(yaw)
    H = rt["hips"]; fps = rt["fps"]
    sp_s = smooth(np.linalg.norm(np.gradient(H[:, :2], axis=0), axis=1) * fps, 15)
    jx = {n: i for i, n in enumerate(rt["names"])}
    fwd = np.stack([np.sin(np.radians(yaw)), -np.cos(np.radians(yaw)), np.zeros_like(yaw)], 1)
    pairs = []
    for foot in (CL.LEG_J[kind][2], CL.LEG_J[kind][2].replace("Left", "Right")):     # short takes: either foot's stride
        rel = np.sum((rt["P"][:, jx[foot]] - H) * fwd, 1)
        st_ = local_maxima(smooth(rel, 5), int(0.3 * fps))
        pairs += list(zip(st_[:-1], st_[1:]))
    vel = np.gradient(Fe, axis=0)
    best = None
    for a, b in pairs:
        if not (0.45 * fps < b - a < 0.95 * fps) or a < 1 or b > len(H) - 3:
            continue
        seg = sp_s[a:b]
        if seg.mean() < 2.0 or seg.std() / seg.mean() > 0.15:
            continue
        dyaw = abs(yaw_u[b] - yaw_u[a])
        for bb in range(max(a + 1, b - 3), min(len(H) - 2, b + 4)):
            e = np.linalg.norm(Fe[bb] - Fe[a]) + 0.5 * np.linalg.norm(vel[bb] - vel[a]) * fps / 30
            cost = e + 0.05 * dyaw + 1.5 * abs(math.log(seg.mean() / V))
            if best is None or cost < best[0]:
                best = (cost, a, bb, {"pose_err": round(float(e), 3), "dyaw_deg": round(float(dyaw), 1),
                                      "speed_src_mps": round(float(seg.mean()), 3)})
    return best


def build_run(take, render=True, sim=True, gif=True, name="run"):
    V = CFG["run_speed"]
    bv = CL.read_bvh(B.SRC + "/cmu_%s.bvh" % take)
    rt = CL.retarget(bv, "cmu", rest)
    best = find_cycle_run(rt, "cmu", V)
    cost, a, b, info = best
    D = rt["hips"][b] - rt["hips"][a]
    CL.apply_yaw(rt, CL.yaw_mat(-math.degrees(math.atan2(D[0], -D[1]))))
    D = rt["hips"][b] - rt["hips"][a]
    L = float(np.hypot(D[0], D[1])); T_src = (b - a) / rt["fps"]
    N = int(round(FPS * L / V))
    Q, hips, u = resample_cycle(rt, a, b, N)
    hips = hips - hips[0] * np.array([1, 1, 0])
    hips[:, :2] -= np.outer(np.arange(N + 1) / N, D[:2])
    for bn in Q:
        Q[bn] = seam_quats(Q[bn])
    hips[:, 2] -= np.outer(np.arange(N + 1) / N, [hips[N, 2] - hips[0, 2]])[:, 0]
    hips[N] = hips[0]
    travel = np.array([0.0, -V / FPS, 0.0])
    Rw, hips, lock = body_from_cycle(Q, hips, travel)
    qb, pel_loc = finish_local(Rw, hips, CFG["sword_swing_k"])
    rep = {"take": "CMU %s" % take, "source": "CMU %s (cgspeed BVH, 120 fps; cycle frames %d-%d)" % (take, a, b),
           "cycle_src_frames": [int(a), int(b)], "cycle_info": info, "scale": round(rt["scale"], 5), "stride_m": round(L, 3),
           "src_cycle_s": round(T_src, 3), "src_speed_scaled_mps": round(L / T_src, 3), "N_frames": N, "clip_s": round(N / FPS, 3),
           "cadence_steps_per_s": round(2 * FPS / N, 3), "speed_mps": round(L / (N / FPS), 3), "speed_locked_mps": V,
           "time_scale_vs_source": round(T_src / (N / FPS), 3),
           "lock": {k: v for k, v in lock.items() if not k.startswith("stance")}, "sword_fix": dict(SWORD_FIX),
           "hip_helper": dict(HELPER_REP)}
    if sim:
        Mp_body = CL.fk_local(rest, order, qb, pel_loc)
        crot, srep = run_secondary(Mp_body, travel)
        rep["secondary"] = srep
        q, pl, _ = assemble(qb, pel_loc, crot)
    else:
        q, pl = qb, pel_loc
        for n in q:
            q[n][-1] = q[n][0]
        pl = pl.copy(); pl[-1] = pl[0]
    m, Mp = measures(q, pl, travel, {s: lock["stance" + s] for s in ("_l", "_r")})
    rep["measures"] = m
    if render:
        k = 8 if name == "run" else 4
        fr = sorted(set(int(round(i * N / k)) for i in range(k)))
        render_clip(name, q, pl, travel, fr, gif=gif,
                    title="run: CMU %s, %d frames @30 fps, stride %.2f m, %.1f m/s in place (grid scrolls at %.1f m/s)" % (take, N, L, V, V),
                    labels=["f%d" % f for f in fr])
    return q, pl, rep


def build_idle(style, render=True, gif=True):
    bv = CL.read_bvh(B.SRC + "/s100_%s_ID.bvh" % style)
    a0, b0 = cut(style, "ID")
    rt = CL.retarget(bv, "100style", rest, np.arange(a0, min(b0, len(bv["frames"]))))
    Fe, yaw = features(rt)
    n_src = int(round(CFG["idle_s"] * rt["fps"]))
    best = None
    vel = np.gradient(Fe, axis=0)
    energy = np.linalg.norm(vel, axis=1)
    H = rt["hips"]
    for a in range(10, len(Fe) - n_src - 10, 3):
        b = a + n_src
        e = np.linalg.norm(Fe[b] - Fe[a]) + 0.5 * np.linalg.norm(vel[b] - vel[a]) * 2
        mot = float(energy[a:b].mean())
        drift = float(np.linalg.norm(H[b, :2] - H[a, :2]))
        cost = e + 2.0 * mot + 5.0 * drift
        if best is None or cost < best[0]:
            best = (cost, a, b, {"pose_err": round(float(e), 3), "motion": round(mot, 4), "hip_drift_m": round(drift, 3)})
    _, a, b, info = best
    # heading: the mean pelvis facing -> -Y
    yw = math.degrees(math.atan2(np.mean(np.sin(np.radians(yaw[a:b]))), np.mean(np.cos(np.radians(yaw[a:b])))))
    CL.apply_yaw(rt, CL.yaw_mat(-yw))
    N = int(round(CFG["idle_s"] * FPS))
    Q, hips, u = resample_cycle(rt, a, b, N)
    for bn in Q:
        Q[bn] = seam_quats(Q[bn])
    hips = hips - np.outer(np.arange(N + 1) / N, hips[N] - hips[0])
    hips[:, :2] -= hips[:, :2].mean(0)
    hips[N] = hips[0]
    travel = np.zeros(3)
    # the chosen standing window moves < 1.3 deg (i3 measured): layer one slow breath + a small weight shift over the
    # 3 s loop on top of it (periodic, so the seam stays exact); feet stay locked by the IK
    ph = 2 * math.pi * np.arange(N + 1) / N
    hips = hips + np.stack([CFG["idle_sway_m"] * np.sin(ph), np.zeros(N + 1), CFG["idle_bob_m"] * np.sin(2 * ph)], 1)
    Rw, hips, lock = body_from_cycle(Q, hips, travel, locked_feet="idle")
    qb, pel_loc = finish_local(Rw, hips, 0.3)
    def qx(deg):
        h = np.radians(deg) / 2
        return np.stack([np.cos(h), np.sin(h), np.zeros_like(h), np.zeros_like(h)], 1)
    br = np.sin(ph - 0.4)
    for bn, a in (("spine_02", -CFG["idle_breath_deg"]), ("spine_03", -0.8 * CFG["idle_breath_deg"]),
                  ("neck_01", 0.9 * CFG["idle_breath_deg"]), ("head", 0.5 * CFG["idle_breath_deg"]),
                  ("upperarm_l", 0.6 * CFG["idle_breath_deg"])):
        qb[bn] = CL.qmul(qb[bn], qx(a * br))
    Mp_body = CL.fk_local(rest, order, qb, pel_loc)
    crot, srep = run_secondary(Mp_body, travel)
    q, pl, _ = assemble(qb, pel_loc, crot)
    m, Mp = measures(q, pl, travel, {s: [1] * (N + 1) for s in ("_l", "_r")})
    m["secondary"] = srep
    rep = {"style": style, "source": "100STYLE %s_ID.bvh frames %d-%d (60 fps)" % (style, a0 + a, a0 + b),
           "window_src_frames": [int(a0 + a), int(a0 + b)], "window_info": info, "N_frames": N, "clip_s": N / FPS,
           "lock": {k: v for k, v in lock.items() if not k.startswith("stance")}, "measures": m, "sword_fix": dict(SWORD_FIX)}
    if render:
        fr = [int(round(k * N / 8)) for k in range(8)]
        render_clip("idle", q, pl, travel, fr, gif=gif, title="idle: 100STYLE %s standing take, %d frames @30 fps, loop" % (style, N),
                    labels=["f%d" % f for f in fr])
    return q, pl, rep


def save_npz(name, q, pl, rep):
    names = sorted(q)
    np.savez_compressed(B.CW + "/%s_%s.npz" % (name, TAG), names=np.array(names), q=np.stack([q[n] for n in names]),
                        pelvis_loc=pl)
    json.dump(rep, open(B.CW + "/%s_%s.json" % (name, TAG), "w"), indent=1, default=str)


if MODE in ("runprev", "run"):
    CFG.update({"run_speed": 6.9, "stance_min": 3, "free_upperarm_gain": 1.0, "hip_helper": True, "abd_min_deg": -90.0,
                "stance_per_foot_floor": True, "stance_speed": 2.5,
                "c_smooth": 2, "smooth_bones": ("ball_l", "ball_r"), "sword_world_carry": True, "sword_swing_k": 0.2,
                "rfloor": 1.0, "passes": 8, "hair_arm_caps": True})
    CL.WORLD_UP_AXIS = True
if MODE == "runprev":
    out = {}
    for tk in ARG.split(","):
        q, pl, rp = build_run(tk, render=True, sim=False, gif=False, name="runprev_%s_%s" % (TAG, tk))
        out[tk] = rp
        print("RPREV", tk, json.dumps({k: rp[k] for k in ("stride_m", "N_frames", "cadence_steps_per_s", "src_speed_scaled_mps",
                                                          "time_scale_vs_source", "cycle_info", "lock", "hip_helper")}),
              json.dumps({k: v for k, v in rp["measures"].items() if "accel" not in k}))
    json.dump(out, open(B.CW + "/runprev_%s.json" % TAG, "w"), indent=1, default=str)
elif MODE == "run":
    q, pl, rp = build_run(ARG, render=True, sim=True, gif=True)
    N = len(pl) - 1
    rows, summ = clearance(q, pl, list(range(N)))
    rp["clearance"] = summ; rp["clearance_rows"] = rows; rp["cfg"] = {k: v for k, v in CFG.items()}
    rp["seconds"] = round(time.time() - t0, 1)
    save_npz("run", q, pl, rp)
    print("RUN", json.dumps({k: v for k, v in rp.items() if k not in ("clearance_rows",)}, default=str)[:3000])
if MODE == "walkprev":
    out = {}
    for st in ARG.split(","):
        q, pl, rep = build_walk(st, render=True, sim=False, gif=False, name="walkprev_%s" % TAG)
        out[st] = rep
        print("PREV", st, json.dumps({k: rep[k] for k in ("stride_m", "N_frames", "cadence_steps_per_s", "src_speed_scaled_mps",
                                                          "time_scale_vs_source", "cycle_info")}), json.dumps(rep["measures"])[:400])
    json.dump(out, open(B.CW + "/walkprev_%s.json" % TAG, "w"), indent=1, default=str)
elif MODE == "walk":
    q, pl, rep = build_walk(ARG, render=True, sim=True, gif=True)
    N = len(pl) - 1
    rows, summ = clearance(q, pl, list(range(N)))
    rep["clearance"] = summ; rep["clearance_rows"] = rows; rep["cfg"] = {k: v for k, v in CFG.items()}
    rep["seconds"] = round(time.time() - t0, 1)
    save_npz("walk", q, pl, rep)
    print("WALK", json.dumps({k: v for k, v in rep.items() if k not in ("clearance_rows",)}, default=str)[:3000])
elif MODE == "idle":
    q, pl, rep = build_idle(ARG, render=True, gif=True)
    N = len(pl) - 1
    rows, summ = clearance(q, pl, list(range(0, N, 2)))
    rep["clearance"] = summ; rep["clearance_rows"] = rows; rep["cfg"] = {k: v for k, v in CFG.items()}
    rep["seconds"] = round(time.time() - t0, 1)
    save_npz("idle", q, pl, rep)
    print("IDLE", json.dumps({k: v for k, v in rep.items() if k not in ("clearance_rows",)}, default=str)[:3000])
if MODE == "walkdiag":
    q, pl, rep = build_walk(ARG, render=False, sim=False, gif=False)
    Mp = CL.fk_local(rest, order, q, pl)
    np.savez(B.CW + "/walkdiag_%s.npz" % TAG, **{"M_" + n: Mp[n] for n in ("pelvis", "thigh_l", "calf_l", "foot_l", "thigh_r", "calf_r", "foot_r")},
             **{"q_" + n: q[n] for n in ("thigh_l", "calf_l", "foot_l", "thigh_r", "calf_r")}, pl=pl, **{"D_" + k: v for k, v in DBG.items()})
    json.dump(rep, open(B.CW + "/walkdiag_%s.json" % TAG, "w"), indent=1, default=str)
    print("DIAG", json.dumps(rep["lock"]))
if MODE == "clrdiag":
    out = {}
    for abd in ((0.0, 0.0, 1.0, 1.0), (0.3, 0.3, 1.0, 1.0), (0.0, 0.0, 0.5, 0.5)):
        CFG["free_arm_beta"] = abd
        q, pl, rep = build_walk(ARG, render=False, sim=False, gif=False)
        N = len(pl) - 1
        rows, summ = clearance(q, pl, [0, N // 4, N // 2, 3 * N // 4])
        out[str(abd)] = {"summ": summ, "at": [r["vw_cape"]["deepest_at"] for r in rows]}
        print("CLR", abd, json.dumps(out[str(abd)]))
if MODE == "rundiag":
    CFG.update({"run_speed": 6.9, "stance_min": 3, "free_upperarm_gain": 1.0, "hip_helper": True, "abd_min_deg": -90.0,
                "stance_per_foot_floor": True, "stance_speed": 2.5,
                "c_smooth": 2, "smooth_bones": ("ball_l", "ball_r"), "sword_world_carry": True, "sword_swing_k": 0.2,
                "rfloor": 1.0, "passes": 8, "hair_arm_caps": True})
    CL.WORLD_UP_AXIS = True
    q, pl, rp = build_run(ARG, render=False, sim=False, gif=False)
    np.savez(B.CW + "/rundiag_%s.npz" % TAG, **{"D_" + k: v for k, v in DBG.items()}, pl=pl)
    print("RDIAG", json.dumps(rp["lock"]), json.dumps({k: v for k, v in rp["measures"].items() if "accel" not in k}))
    Mp = CL.fk_local(rest, order, q, pl)
    np.set_printoptions(precision=3, suppress=True, linewidth=220)
    for s_ in ("_l", "_r"):
        print("ANK" + s_, Mp["foot" + s_][:, 2, 3]); print("BALL" + s_, Mp["ball" + s_][:, 2, 3])
        print("THIGH" + s_, Mp["thigh" + s_][:, 2, 3])
        Rf = Mp["foot" + s_][:, :3, 1]; print("FOOTPITCH" + s_, np.degrees(np.arcsin(-Rf[:, 2])))
    print("cycle", rp["cycle_src_frames"])
    ex_ = []
    for n, qq in q.items():
        d_ = CL.qangle(qq[1:], qq[:-1]); ex_.append((round(float(d_[-1] - np.median(d_)), 2), round(float(d_[0] - np.median(d_)), 2), n,
                                                     np.round(d_, 1).tolist()))
    for e_ in sorted(ex_, reverse=True)[:6]:
        print("SEAM", e_)

if MODE == "runsword":
    # ARTIST CHANGE (run only): the blade forward-UP ~40 deg above horizontal, steady with a small bob. Starting from the
    # shipped run (npz ARG), only lowerarm_r (a constant elbow raise) and hand_r (the wrist, solved per frame onto the target
    # blade direction) change; the grip / fingers stay; the tassel is re-simulated on the new sword; everything else is copied.
    CFG.update({"run_speed": 6.9, "passes": 8, "tassel_mem": (0.0, 0.0), "propagate_groups": ("tassel",), "tassel_damp": 0.15})
    d = np.load(B.CW + "/run_%s.npz" % ARG); names = [str(n) for n in d["names"]]
    q = {n: d["q"][i].copy() for i, n in enumerate(names)}; pl = d["pelvis_loc"].copy()
    F = len(pl); N = F - 1
    PITCH, OUT_DEG, BOB = CFG.get("run_sword_pitch", 40.0), CFG.get("run_sword_out", 6.0), CFG.get("run_sword_bob", 3.0)
    def blade_dirs(qq):
        Mp_ = CL.fk_local(rest, order, qq, pl)
        return Mp_, CL.unit(Mp_["sword"][:, :3, 1])
    Mp0, _ = blade_dirs(q)
    fw = Mp0["pelvis"][:, :3, 2]; fw[:, 2] = 0; fw = CL.unit(fw)
    right = np.cross(fw, [0, 0, 1.0])            # her right (-X when she faces -Y)
    ph = 2 * np.pi * 2 * np.arange(F) / N        # two steps per cycle
    pit = np.radians(PITCH + BOB * np.sin(ph)); out = np.radians(OUT_DEG)
    tgt = CL.unit(fw * (np.cos(pit) * np.cos(out))[:, None] + right * (np.cos(pit) * np.sin(out))[:, None] + np.outer(np.sin(pit), [0, 0, 1.0]))
    base_lo = q["lowerarm_r"].copy()
    best = None
    for e in range(0, 72, 2):
        h = math.radians(e) / 2
        q["lowerarm_r"] = CL.qmul(base_lo, np.tile([math.cos(h), math.sin(h), 0, 0], (F, 1)))
        _, bd = blade_dirs(q)
        wa = np.degrees(np.arccos(np.clip(np.sum(bd * tgt, 1), -1, 1)))
        cost = wa.mean() + 0.15 * e
        if best is None or cost < best[0]:
            best = (cost, e, float(wa.mean()), float(wa.max()))
    _, e, wmean, wmax = best
    h = math.radians(e) / 2
    q["lowerarm_r"] = CL.qmul(base_lo, np.tile([math.cos(h), math.sin(h), 0, 0], (F, 1)))
    Mp1, bd = blade_dirs(q)
    Rh = Mp1["hand_r"][:, :3, :3]
    Rnew = np.einsum("fij,fjk->fik", CL.rot_between(bd, tgt), Rh)
    Lrest = (np.linalg.inv(rest["lowerarm_r"]["M"]) @ rest["hand_r"]["M"])[:3, :3]
    Rpar = Mp1["lowerarm_r"][:, :3, :3] @ Lrest
    q["hand_r"] = CL.mat2quat(np.einsum("fji,fjk->fik", Rpar, Rnew)); q["hand_r"][-1] = q["hand_r"][0]
    Mp2, bd2 = blade_dirs(q)
    pitch_out = np.degrees(np.arcsin(np.clip(bd2[:, 2], -1, 1)))
    # tassel re-sim on the new sword
    travel = np.array([0.0, -6.9 / FPS, 0.0])
    crot, srep = run_secondary(Mp2, travel, only=("tassel",))
    Rw_all = {n: Mp2[n][:, :3, :3] for n in order if rest[n]["parent"] is not None}; Rw_all.update(crot)
    loc2 = CL.to_local(rest, order, CL.tgt_fk(rest, order, Rw_all, Mp2["pelvis"][:, :3, 3]))
    for n in crot:
        q[n] = loc2[n][0]; q[n][-1] = q[n][0]
    # blade clearance vs head / hair / cape / the body (the right arm that holds it excluded), every frame
    import bmesh as _bm
    from mathutils.kdtree import KDTree as _KD
    local = {n: (q[n], pl if n == "pelvis" else np.zeros((F, 3))) for n in q}
    bodyo = bpy.data.objects["vw_body"]
    gi = {g.index: g.name for g in bodyo.vertex_groups}
    dom = []
    for v in bodyo.data.vertices:
        gg = max(v.groups, key=lambda g: g.weight) if len(v.groups) else None
        dom.append(gi[gg.group] if gg else "")
    RA = ("upperarm_r", "lowerarm_r", "lowerarm_twist_01_r", "hand_r", "fingers_01_r", "fingers_02_r", "thumb_01_r", "thumb_02_r")
    keep_body = np.array([not dn.endswith("_r") or dn not in RA for dn in dom])
    larm = np.array([dn.endswith("_l") and dn.startswith(("upperarm", "lowerarm", "hand", "fingers", "thumb")) for dn in dom])
    tipl = (np.linalg.inv(rest["sword"]["M"]) @ np.append(TIP_REST, 1))[:3]
    gl = (np.linalg.inv(rest["sword"]["M"]) @ np.append(np.array(RJ["grip"]["guard_rest"]), 1))[:3]
    dg = bpy.context.evaluated_depsgraph_get()
    mins = {"vw_head": 9, "vw_hair": 9, "vw_cape": 9, "body_left_arm": 9, "body_other": 9}
    for f in range(N):
        B.pose_frame(rig, local, f); dg.update()
        M = Mp2["sword"][f]
        a_ = M[:3, :3] @ gl + M[:3, 3]; b_ = M[:3, :3] @ tipl + M[:3, 3]
        S_ = a_ + np.outer(np.linspace(0, 1, 60), b_ - a_)
        for key, obj, mask in (("vw_head", "vw_head", None), ("vw_hair", "vw_hair", None), ("vw_cape", "vw_cape", None),
                               ("body_left_arm", "vw_body", larm), ("body_other", "vw_body", keep_body & ~larm)):
            Vv = B._evaluated_verts(bpy.data.objects[obj], dg)
            if mask is not None:
                Vv = Vv[mask]
            kd = _KD(len(Vv))
            for i_, p_ in enumerate(Vv):
                kd.insert(Vector(p_), i_)
            kd.balance()
            mins[key] = min(mins[key], min(kd.find(Vector(p_))[2] for p_ in S_))
    m, _ = measures(q, pl, travel, None)
    rp = {"from": "run_%s" % ARG, "elbow_raise_deg": e, "wrist_rotation_deg_mean": round(wmean, 1), "wrist_rotation_deg_max": round(wmax, 1),
          "blade_pitch_deg": [round(float(pitch_out.min()), 1), round(float(pitch_out.max()), 1)],
          "blade_axis_min_distance_m": {k: round(float(v), 3) for k, v in mins.items()},
          "blade_tip_z_m": [round(float((Mp2["sword"][:, :3, :3] @ tipl + Mp2["sword"][:, :3, 3])[:, 2].min()), 3),
                            round(float((Mp2["sword"][:, :3, :3] @ tipl + Mp2["sword"][:, :3, 3])[:, 2].max()), 3)],
          "measures": {k: v for k, v in m.items() if "accel" not in k}}
    fr = sorted(set(int(round(i * N / 8)) for i in range(8)))
    render_clip("run", q, pl, travel, fr, gif=True,
                title="run: CMU 127_08, %d frames @30 fps, 6.9 m/s in place; sword forward-up ~%d deg" % (N, PITCH), labels=["f%d" % f for f in fr])
    save_npz("run", q, pl, rp)
    print("RUNSWORD", json.dumps(rp))
