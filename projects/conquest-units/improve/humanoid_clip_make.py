"""humanoid_clip_make.py (Blender, background): idle / walk / run loops from 100STYLE mocap onto a humanoid_rig_kit skeleton.

    blender -b --python humanoid_clip_make.py -- <clips_config.json> <idle|walk|run> <tag>

The generic version of the Vampire Warrior drop-1 clip maker (vampwarrior_clip_make.py; same mocap library
vampwarrior_clip_lib.py): world-space rest-aligned retarget, one clean cycle searched in the take (pose + velocity match
across the seam), resampled to 30 fps, travel removed (in place; the grid scrolls in the renders), seam residual spread,
feet locked by 2-bone IK only around contact (heel / ball pivots held still in the world), both arms given an abduction
floor so they clear the body, forearm twist bone = a share of the hand twist, relaxed fingers.
Not here yet (route items 5-6): the secondary chains (hood / drawstrings / hair) stay at rest relative to their parent;
the hip helpers are driven by their own rig constraint (bake on export).

Config keys: rig_blend, rig, out_dir, src_dir (BVH folder: s100_<Style>_<ID|FW|FR>.bvh), cuts_csv (100STYLE Frame_Cuts),
styles {idle, walk, run}, speed_mps {walk, run} (null = the source's own speed at this character's leg length),
abd_min_deg, twist_share, fingers {bone: deg about local X}, idle_s, idle_sway_m, idle_bob_m, idle_breath_deg, gaze_fix.
Writes out_dir/work/<clip>_<tag>.npz (local quats, pelvis loc; frame N == frame 0) + .json, and
out_dir/renders/<clip>_<tag>/ (sheet stills, textured workbench) + <clip>_<tag>_<view>.mp4.
"""
import sys, os, json, math, time, csv
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import bpy, bmesh
from mathutils import Vector
import vampwarrior_clip_lib as CL

argv = sys.argv[sys.argv.index("--") + 1:]
CFG = json.load(open(argv[0])); MODE, TAG = argv[1], argv[2]
CFG.update(CFG.get("per_clip", {}).get(MODE.replace("scan", ""), {}))     # per-clip overrides (abd_min_deg, fingers, ...)
t0 = time.time(); FPS = 30
OUT = CFG["out_dir"]; CW = OUT + "/work"; CR = OUT + "/renders"
os.makedirs(CW, exist_ok=True); os.makedirs(CR, exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=CFG["rig_blend"])
rig = bpy.data.objects[CFG["rig"]]
for pb in rig.pose.bones:
    pb.rotation_mode = "QUATERNION"
for pb in rig.pose.bones:          # a control rig (if any) must not drive the game bones here
    for c in pb.constraints:
        if c.name == "CTRL":
            c.mute = True
rest, order = CL.rest_from_blender(rig)
CL.HEEL_REST_FEET = True; CL.PELVIS_FROM_HIP_CENTRE = True; CL.SOFT_IK_START = 0.998
if MODE in ("run", "runscan"):
    CL.WORLD_UP_AXIS = True
CUTS = {}
with open(CFG["cuts_csv"]) as f:
    for row in csv.DictReader(f):
        CUTS[row["STYLE_NAME"]] = row
HELPERS = [pb.name for pb in rig.pose.bones if any(c.name != "CTRL" for c in pb.constraints)]
CHAINS = [n for n in rest if n.startswith(("hood", "string", "hair"))]


def cut(style, key):
    return int(CUTS[style][key + "_START"]), int(CUTS[style][key + "_STOP"])


def yaw_of(Rw_pelvis):
    fwd = Rw_pelvis[:, :, 2]
    return np.degrees(np.arctan2(fwd[:, 0], -fwd[:, 1]))


def unwrap_deg(a):
    return np.degrees(np.unwrap(np.radians(a)))


def smooth(x, k):
    if k <= 1:
        return x
    pad = np.pad(x, (k // 2, k - 1 - k // 2), mode="edge")
    return np.convolve(pad, np.ones(k) / k, mode="valid")


def local_maxima(x, min_gap):
    out = []
    for i in [i for i in range(1, len(x) - 1) if x[i] >= x[i - 1] and x[i] > x[i + 1]]:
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
    return np.concatenate([np.einsum("fij,fjk->fik", Ys, rt["Rw"][b]).reshape(len(yaw), 9) for b in FEAT], 1), yaw


def resample_cycle(rt, a, b, N):
    u = a + np.arange(N + 1) * (b - a) / N
    i0 = np.floor(u).astype(int); i1 = np.minimum(i0 + 1, len(rt["hips"]) - 1); w = u - i0
    Q = {}
    for bn, R in rt["Rw"].items():
        q = CL.mat2quat(R[a:b + 2]) if b + 2 <= len(R) else CL.mat2quat(R[a:])
        Q[bn] = CL.slerp(q[i0 - a], q[np.minimum(i1 - a, len(q) - 1)], w)
    return Q, rt["hips"][i0] * (1 - w)[:, None] + rt["hips"][i1] * w[:, None]


def seam_quats(Q):
    N = len(Q) - 1
    rinv = CL.qinv(CL.qmul(Q[N], CL.qinv(Q[0])))
    corr = CL.slerp(np.tile([1.0, 0, 0, 0], (N + 1, 1)), np.tile(rinv, (N + 1, 1)), np.arange(N + 1) / N)
    out = CL.qmul(corr, Q); out[N] = out[0]
    return out


HEEL, BALLP = {}, {}
for s in ("_l", "_r"):
    Mf = rest["foot" + s]["M"]; ank = rest["foot" + s]["head"]; bal = rest["ball" + s]["head"]
    HEEL[s] = (np.linalg.inv(Mf) @ np.array([ank[0], ank[1] + 0.02, 0.0, 1.0]))[:3]
    BALLP[s] = (np.linalg.inv(Mf) @ np.array([bal[0], bal[1], 0.0, 1.0]))[:3]


def pivots(Mp, s):
    M = Mp["foot" + s]
    h = np.einsum("fij,j->fi", M[:, :3, :3], HEEL[s]) + M[:, :3, 3]
    b = np.einsum("fij,j->fi", M[:, :3, :3], BALLP[s]) + M[:, :3, 3]
    w = np.clip((h[:, 2] - b[:, 2] + 0.005) / 0.03, 0, 1); w = w * w * (3 - 2 * w)
    return h, b, w, h * (1 - w)[:, None] + b * w[:, None]


def body_from_cycle(Q, hips, travel, idle=False, stance_cfg=None, post=None):
    sc_ = stance_cfg or {}
    Rw = {bn: CL.quat2mat(q) for bn, q in Q.items()}
    F = len(hips); Np = F - 1
    rep = {}
    # both arms: an abduction floor (rigid rotation of the arm about the shoulder, about world Y) so they clear the hoodie
    for s, sx in (("_l", 1), ("_r", -1)):
        d = Rw["upperarm" + s][:, :, 1]
        abd = np.degrees(np.arctan2(sx * d[:, 0], -d[:, 2]))
        th = max(0.0, CFG["abd_min_deg"] - float(np.percentile(abd, 5)))
        Rab = CL.axis_angle([0, 1, 0], -sx * math.radians(th))
        for bn in ("upperarm" + s, "lowerarm" + s, "hand" + s):
            Rw[bn] = np.einsum("ij,fjk->fik", Rab, Rw[bn])
        rep["arm_abduction_added_deg" + s] = round(th, 1); rep["arm_abd_p5_src_deg" + s] = round(float(np.percentile(abd, 5)), 1)
        er = CFG.get("upperarm_ext_rot_deg", 0.0)   # external rotation about the upper arm's own axis: forearms swing outside the chest
        if er:
            for f in range(F):
                Rx = CL.axis_angle(Rw["upperarm" + s][f][:, 1], -sx * math.radians(er))
                for bn in ("upperarm" + s, "lowerarm" + s, "hand" + s):
                    Rw[bn][f] = Rx @ Rw[bn][f]
            rep["upperarm_ext_rot_deg" + s] = er
    if CFG.get("gaze_fix", True):
        fwd = Rw["head"][:, :, 2]
        pitch = np.degrees(np.arctan2(fwd[:, 2], np.hypot(fwd[:, 0], fwd[:, 1])))
        fr = rest["head"]["M"][:3, 2]
        th_g = math.degrees(math.atan2(fr[2], math.hypot(fr[0], fr[1]))) - float(pitch[:-1].mean())
        if abs(th_g) > 2.0:
            for bn, f_ in (("neck_01", 0.4), ("head", 1.0)):
                Rw[bn] = np.einsum("ij,fjk->fik", CL.axis_angle([1, 0, 0], -math.radians(th_g * f_)), Rw[bn])
        rep["gaze_pitch_correction_deg"] = round(th_g, 1) if abs(th_g) > 2.0 else 0.0
    Mp = CL.tgt_fk(rest, order, Rw, hips)
    piv = {s: pivots(Mp, s) for s in ("_l", "_r")}
    low = np.minimum(np.minimum(piv["_l"][0][:, 2], piv["_l"][1][:, 2]), np.minimum(piv["_r"][0][:, 2], piv["_r"][1][:, 2]))
    dz = -float(np.percentile(low, 10)); hips = hips + np.array([0, 0, dz]); rep["floor_shift_m"] = round(dz, 4)
    Mp = CL.tgt_fk(rest, order, Rw, hips)
    TG = {}
    for s in ("_l", "_r"):
        h, b, w, P = pivots(Mp, s)
        Pw = P + np.arange(F)[:, None] * np.asarray(travel)[None, :]
        spd = np.linalg.norm(np.gradient(Pw[:, :2], axis=0), axis=1) * FPS
        if idle:
            stance = np.ones(F, bool)
        else:
            if sc_.get("per_foot_floor"):
                stance = (spd < sc_.get("speed", 0.45)) & (P[:, 2] < P[:-1, 2].min() + 0.06)
            else:
                stance = (spd < 0.45) & (P[:, 2] < 0.05)
            st0 = stance[:Np].copy()
            if st0.any() and not st0.all():
                k0 = int(np.where(~st0)[0][0]); rolled = np.roll(st0, -k0); idx = np.where(rolled)[0]
                keep = np.zeros(Np, bool)
                for sg in np.split(idx, np.where(np.diff(idx) > 1)[0] + 1):
                    if len(sg) >= sc_.get("min", 5):
                        keep[sg] = True
                st0 = np.roll(keep, k0)
            stance = np.append(st0, st0[0])
        c = np.zeros((F, 3)); has = np.zeros(F, bool)
        st = np.where(stance[:Np])[0]
        if len(st):
            segs = [st] if idle else np.split(st, np.where(np.diff(st) > 1)[0] + 1)
            if not idle and len(segs) > 1 and segs[0][0] == 0 and segs[-1][-1] == Np - 1:
                segs = [np.concatenate([segs[-1], segs[0] + Np])] + segs[1:-1]
            for sg in segs:
                ii = sg % Np
                Pw_ = P[ii] + sg[:, None] * np.asarray(travel)[None, :]
                ref = Pw_[len(sg) // 2].copy()
                c[ii, :2] = ref[:2] - Pw_[:, :2]
                rep["raw_stance_drift_mm" + s] = round(max(rep.get("raw_stance_drift_mm" + s, 0.0), float(np.abs(c[ii, :2]).max()) * 1000), 1)
                c[ii, 2] = -P[ii, 2] if idle else -float(P[ii, 2].min())
                has[ii] = True
        if has[:Np].any() and not has[:Np].all():
            idx = np.where(has[:Np])[0]
            for i_ in np.where(~has[:Np])[0]:
                dd = np.abs(((idx - i_) + Np // 2) % Np - Np // 2)
                w_ = max(0.0, 1.0 - dd.min() / 4.0); c[i_] = c[idx[np.argmin(dd)]] * w_ * w_ * (3 - 2 * w_)
        for _ in range(sc_.get("c_smooth", 0)):
            cc = c[:Np]; c[:Np] = 0.25 * np.roll(cc, 1, 0) + 0.5 * cc + 0.25 * np.roll(cc, -1, 0)
        c[Np] = c[0]
        TG[s] = Mp["foot" + s][:, :3, 3] + c
        rep["stance" + s] = stance.astype(int).tolist()
    if post:          # pelvis changes made AFTER the foot targets are fixed: the legs absorb them through the IK
        Rw, hips = post(Rw, hips)
    Mp = CL.tgt_fk(rest, order, Rw, hips)
    for s in ("_l", "_r"):
        T = TG[s]
        H = Mp["thigh" + s][:, :3, 3]; K = Mp["calf" + s][:, :3, 3]; A = Mp["foot" + s][:, :3, 3]
        pole = K + 0.5 * Rw["thigh" + s][:, :, 2]
        a_ = rest["thigh" + s]["len"]; b_ = np.linalg.norm(rest["foot" + s]["head"] - rest["calf" + s]["head"])
        K2, T2 = CL.ik_leg(H, T, a_, b_, pole)
        Rw["thigh" + s] = CL.rot_between(K - H, K2 - H) @ Rw["thigh" + s]
        Rw["calf" + s] = CL.rot_between(A - K, T2 - K2) @ Rw["calf" + s]
        rep["ik_reach_short_mm" + s] = round(float(np.max(np.linalg.norm(T - T2, axis=1)) * 1000), 1)
    return Rw, hips, rep


def finish_local(Rw, hips, smooth_bones=()):
    Mp = CL.tgt_fk(rest, order, Rw, hips)
    loc = CL.to_local(rest, order, Mp)
    q = {n: v[0] for n, v in loc.items()}
    F = len(hips); I = np.tile([1.0, 0, 0, 0], (F, 1))
    for n in list(q):
        if n in HELPERS or n in CHAINS:
            q[n] = I.copy()
    for bn, deg in CFG.get("fingers", {}).items():
        for s in ("_l", "_r"):
            if bn + s in q:
                h = math.radians(deg) / 2; q[bn + s] = np.tile([math.cos(h), math.sin(h), 0, 0], (F, 1))
    for s in ("_l", "_r"):
        if "lowerarm_twist_01" + s in q:
            q["lowerarm_twist_01" + s] = CL.slerp(I, CL.twist_about_y(q["hand" + s]), CFG.get("twist_share", 0.5))
    for bn in smooth_bones:
        qq = q[bn][:-1]
        prev, nxt = np.roll(qq, 1, 0), np.roll(qq, -1, 0)
        prev = np.where((np.sum(prev * qq, 1) < 0)[:, None], -prev, prev); nxt = np.where((np.sum(nxt * qq, 1) < 0)[:, None], -nxt, nxt)
        sm_ = CL.unit(0.25 * prev + 0.5 * qq + 0.25 * nxt); q[bn] = np.vstack([sm_, sm_[:1]])
    pl = loc["pelvis"][1].copy()
    for n in q:
        q[n][-1] = q[n][0]
    pl[-1] = pl[0]
    return q, pl


def measures(q, pl, travel, stance):
    Mp = CL.fk_local(rest, order, q, pl)
    F = len(pl); N = F - 1
    r = {}
    for s in ("_l", "_r"):
        h, b, w, P = pivots(Mp, s)
        st = np.array(stance[s], bool) & (np.minimum(h[:, 2], b[:, 2]) < 0.03)
        drift = 0.0
        if st.any():
            idx = np.where(st)[0]; segs = np.split(idx, np.where(np.diff(idx) > 1)[0] + 1)
            if len(segs) > 1 and segs[0][0] == 0 and segs[-1][-1] == F - 1:
                segs = [np.concatenate([segs[-1], segs[0][1:] + N])] + segs[1:-1]
            for sg in segs:
                Pw_ = P[sg % N] + sg[:, None] * np.asarray(travel)[None, :]
                drift = max(drift, float(np.max(np.linalg.norm(Pw_[:, :2] - Pw_[:, :2].mean(0), axis=1))))
        r["foot_contact_drift_mm" + s] = round(drift * 1000, 1)
        r["sole_min_z_mm" + s] = round(float(min(h[:, 2].min(), b[:, 2].min())) * 1000, 1)
        # arms vs body: the wrist's horizontal distance from the pelvis-thigh line (the hoodie hem / pocket zone)
        wr = Mp["hand" + s][:, :3, 3]; hip = Mp["thigh" + s][:, :3, 3]; kn = Mp["calf" + s][:, :3, 3]
        t_ = np.clip(np.sum((wr - hip) * (kn - hip), 1) / np.sum((kn - hip) ** 2, 1), 0, 1)
        r["wrist_lateral_min_mm" + s] = round(float(((1 if s == "_l" else -1) * (wr[:, 0] - Mp["pelvis"][:, 0, 3])).min()) * 1000, 1)  # <0 = hand crosses the midline
        r["wrist_to_thigh_min_mm" + s] = round(float(np.linalg.norm(wr - (hip + (kn - hip) * t_[:, None]), axis=1).min()) * 1000, 1)
    seam = []
    for n, qq in q.items():
        d = CL.qangle(qq[1:], qq[:-1]); seam.append(d[-1] - np.median(d))
    r["seam_step_excess_deg_max"] = round(float(max(seam)), 2)
    r["pelvis_range_m"] = np.round(np.ptp(Mp["pelvis"][:, :3, 3], 0), 3).tolist()
    st = [np.mean(stance[s][:-1]) for s in ("_l", "_r")]
    r["stance_share"] = [round(float(x), 2) for x in st]
    return r


def find_cycle(rt, V, lo_s, hi_s, min_speed, cv_max, both_feet=False, kind="100style", edge=30):
    Fe, yaw = features(rt)
    yaw_u = unwrap_deg(yaw); H = rt["hips"]; fps = rt["fps"]
    sp_s = smooth(np.linalg.norm(np.gradient(H[:, :2], axis=0), axis=1) * fps, 31 if not both_feet else 15)
    jx = {n: i for i, n in enumerate(rt["names"])}
    fwd = np.stack([np.sin(np.radians(yaw)), -np.cos(np.radians(yaw)), np.zeros_like(yaw)], 1)
    pairs = []
    lf = CL.LEG_J[kind][2]
    for foot in ((lf, lf.replace("Left", "Right")) if both_feet else (lf,)):
        rel = np.sum((rt["P"][:, jx[foot]] - H) * fwd, 1)
        st_ = local_maxima(smooth(rel, 5), int(lo_s * 0.75 * fps))
        pairs += list(zip(st_[:-1], st_[1:]))
    vel = np.gradient(Fe, axis=0); best = None
    for a, b in pairs:
        if not (lo_s * fps < b - a < hi_s * fps) or a < edge or b > len(H) - edge:
            continue
        seg = sp_s[a:b]
        if seg.mean() < min_speed or seg.std() / seg.mean() > cv_max:
            continue
        dyaw = abs(yaw_u[b] - yaw_u[a])
        q1 = H[a + (b - a) // 2, :2] - H[a, :2]; q2 = H[b, :2] - H[a + (b - a) // 2, :2]
        bend = abs(math.degrees(math.atan2(q1[0] * q2[1] - q1[1] * q2[0], q1 @ q2)))
        for bb in range(max(a + 1, b - 3), min(len(H) - 2, b + 4)):
            e = np.linalg.norm(Fe[bb] - Fe[a]) + 0.5 * np.linalg.norm(vel[bb] - vel[a]) * fps / 30
            cost = e + 0.05 * dyaw + 0.03 * bend + (1.5 * abs(math.log(seg.mean() / V)) if V else 0.0)
            if best is None or cost < best[0]:
                best = (cost, a, bb, {"pose_err": round(float(e), 3), "dyaw_deg": round(float(dyaw), 1), "bend_deg": round(float(bend), 1),
                                      "speed_src_mps": round(float(seg.mean()), 3)})
    return best


def build_loco(kind):
    style = CFG["styles"][kind]; key = "FW" if kind == "walk" else "FR"
    V = CFG["speed_mps"].get(kind)
    if style.startswith("cmu_"):          # a CMU take (cgspeed BVH, 120 fps): the whole take, either foot's stride
        bv = CL.read_bvh(CFG["src_dir"] + "/%s.bvh" % style); a0, b0 = 0, len(bv["frames"]); src_kind = "cmu"
        rt = CL.retarget(bv, "cmu", rest)
    else:
        bv = CL.read_bvh(CFG["src_dir"] + "/s100_%s_%s.bvh" % (style, key)); src_kind = "100style"
        a0, b0 = cut(style, key)
        rt = CL.retarget(bv, "100style", rest, np.arange(a0, min(b0, len(bv["frames"]))))
    if kind == "walk":
        best = find_cycle(rt, V, 0.8, 1.6, 0.6, 0.12, kind=src_kind)
    else:
        best = find_cycle(rt, V, 0.45, 1.0, 1.6, 0.15, both_feet=True, kind=src_kind, edge=1 if src_kind == "cmu" else 30)
    if best is None:
        raise SystemExit("no clean %s cycle found in %s" % (kind, style))
    cost, a, b, info = best
    D = rt["hips"][b] - rt["hips"][a]
    CL.apply_yaw(rt, CL.yaw_mat(-math.degrees(math.atan2(D[0], -D[1]))))
    D = rt["hips"][b] - rt["hips"][a]
    L = float(np.hypot(D[0], D[1])); T_src = (b - a) / rt["fps"]
    speed = V or L / T_src
    N = int(round(FPS * L / speed))
    Q, hips = resample_cycle(rt, a, b, N)
    hips = hips - hips[0] * np.array([1, 1, 0]); hips[:, :2] -= np.outer(np.arange(N + 1) / N, D[:2])
    for bn in Q:
        Q[bn] = seam_quats(Q[bn])
    hips[:, 2] -= np.arange(N + 1) / N * (hips[N, 2] - hips[0, 2]); hips[N] = hips[0]
    travel = np.array([0.0, -(L / N), 0.0])
    stc = CFG.get("walk_stance", {}) if kind == "walk" else CFG.get("run_stance", {"per_foot_floor": True, "speed": 2.0, "min": 3, "c_smooth": 2})
    Rw, hips, lock = body_from_cycle(Q, hips, travel, stance_cfg=stc)
    q, pl = finish_local(Rw, hips, () if kind == "walk" else ("ball_l", "ball_r"))
    rep = {"clip": kind, "style": style, "source": "%s frames %d-%d (%d fps; cycle %d-%d)" % (style if src_kind == "cmu" else "100STYLE %s_%s.bvh" % (style, key), a0, b0, round(rt["fps"]), a0 + a, a0 + b),
           "cycle_info": info, "scale": round(rt["scale"], 5), "stride_m": round(L, 3), "src_cycle_s": round(T_src, 3),
           "N_frames": N, "clip_s": round(N / FPS, 3), "speed_mps": round(L / (N / FPS), 3),
           "cadence_steps_per_s": round(2 * FPS / N, 3), "time_scale_vs_source": round(T_src / (N / FPS), 3),
           "lock": {k: v for k, v in lock.items() if not k.startswith("stance")}}
    rep["measures"] = measures(q, pl, travel, {s: lock["stance" + s] for s in ("_l", "_r")})
    return q, pl, travel, rep


def build_idle():
    style = CFG["styles"]["idle"]
    bv = CL.read_bvh(CFG["src_dir"] + "/s100_%s_ID.bvh" % style)
    a0, b0 = cut(style, "ID")
    rt = CL.retarget(bv, "100style", rest, np.arange(a0, min(b0, len(bv["frames"]))))
    Fe, yaw = features(rt)
    n_src = int(round(CFG["idle_s"] * rt["fps"])); vel = np.gradient(Fe, axis=0); energy = np.linalg.norm(vel, axis=1); H = rt["hips"]
    best = None
    for a in range(10, len(Fe) - n_src - 10, 3):
        b = a + n_src
        e = np.linalg.norm(Fe[b] - Fe[a]) + np.linalg.norm(vel[b] - vel[a]); mot = float(energy[a:b].mean())
        drift = float(np.linalg.norm(H[b, :2] - H[a, :2])); cost = e + CFG.get("idle_motion_w", 2.0) * mot + 5.0 * drift
        if best is None or cost < best[0]:
            best = (cost, a, b, {"pose_err": round(float(e), 3), "motion": round(mot, 4), "hip_drift_m": round(drift, 3)})
    _, a, b, info = best
    yw = math.degrees(math.atan2(np.mean(np.sin(np.radians(yaw[a:b]))), np.mean(np.cos(np.radians(yaw[a:b])))))
    CL.apply_yaw(rt, CL.yaw_mat(-yw))
    N = int(round(CFG["idle_s"] * FPS))
    Q, hips = resample_cycle(rt, a, b, N)
    for bn in Q:
        Q[bn] = seam_quats(Q[bn])
    hips = hips - np.outer(np.arange(N + 1) / N, hips[N] - hips[0]); hips[:, :2] -= hips[:, :2].mean(0); hips[N] = hips[0]
    ph = 2 * math.pi * np.arange(N + 1) / N
    hips = hips + np.stack([CFG["idle_sway_m"] * np.sin(ph), np.zeros(N + 1), CFG["idle_bob_m"] * np.sin(2 * ph)], 1)
    # weight shift (contrapposto), applied after the feet are pinned: the pelvis moves over one foot and drops, its hip line
    # tilts up on that side; the IK straightens the support leg and bends the free knee. The spine keeps its world pose.
    def contrapposto(Rw, hips):
        sh = CFG.get("idle_weight_shift_m", 0.0); tilt = CFG.get("idle_hip_tilt_deg", 0.0) * (1 if sh >= 0 else -1)
        hips = hips + np.array([sh, 0.0, -CFG.get("idle_drop_m", 0.0)])
        if tilt:
            Rw["pelvis"] = np.einsum("ij,fjk->fik", CL.axis_angle([0, 1, 0], -math.radians(tilt)), Rw["pelvis"])
        return Rw, hips
    travel = np.zeros(3)
    Rw, hips, lock = body_from_cycle(Q, hips, travel, idle=True, post=contrapposto)
    q, pl = finish_local(Rw, hips)
    br = np.sin(ph - 0.4); bd = CFG["idle_breath_deg"]
    for bn, k in (("spine_02", -1.0), ("spine_03", -0.8), ("neck_01", 0.9), ("head", 0.5)):
        h = np.radians(k * bd * br) / 2
        q[bn] = CL.qmul(q[bn], np.stack([np.cos(h), np.sin(h), 0 * h, 0 * h], 1))
    for n in q:
        q[n][-1] = q[n][0]
    rep = {"clip": "idle", "style": style, "source": "100STYLE %s_ID.bvh frames %d-%d (60 fps)" % (style, a0 + a, a0 + b),
           "window_info": info, "N_frames": N, "clip_s": N / FPS, "lock": {k: v for k, v in lock.items() if not k.startswith("stance")}}
    rep["measures"] = measures(q, pl, travel, {s: [1] * (N + 1) for s in ("_l", "_r")})
    return q, pl, travel, rep


# ------------------------------------------------------------------------------------------------ keys + renders
def fcurves_of(act):
    if hasattr(act, "fcurves"):
        return list(act.fcurves)
    out = []
    for layer in act.layers:          # Blender 4.4+ layered actions
        for strip in layer.strips:
            for cb in strip.channelbags:
                out += list(cb.fcurves)
    return out


def key_clip(name, q, pl):
    sc = bpy.context.scene; sc.render.fps = FPS; sc.render.fps_base = 1.0
    act = bpy.data.actions.new(name); rig.animation_data_create(); rig.animation_data.action = act
    F = len(pl)
    for i in range(F):
        for pb in rig.pose.bones:
            if pb.name in q:
                pb.rotation_quaternion = tuple(q[pb.name][i])
            pb.location = tuple(pl[i]) if pb.name == "pelvis" else (0, 0, 0)
            if pb.name in q:
                pb.keyframe_insert("rotation_quaternion", frame=i)
            if pb.name == "pelvis":
                pb.keyframe_insert("location", frame=i)
    act.use_fake_user = True
    return act


def floor_grid(size=6.0, step=0.25):
    bm = bmesh.new(); n = int(size / step)
    for k in range(-n, n + 1):
        w = 0.006 if k % 4 else 0.012
        for x0, x1, y0, y1 in ((-size, size, k * step - w, k * step + w), (k * step - w, k * step + w, -size, size)):
            bm.faces.new([bm.verts.new((x0, y0, 0.001)), bm.verts.new((x1, y0, 0.001)), bm.verts.new((x1, y1, 0.001)), bm.verts.new((x0, y1, 0.001))])
    me = bpy.data.meshes.new("grid"); bm.to_mesh(me)
    g = bpy.data.objects.new("grid", me); bpy.context.scene.collection.objects.link(g)
    m = bpy.data.materials.new("grid_m"); m.diffuse_color = (0.12, 0.12, 0.12, 1); me.materials.append(m)
    bpy.ops.mesh.primitive_plane_add(size=size * 2); pl_ = bpy.context.active_object
    pm = bpy.data.materials.new("ground_m"); pm.diffuse_color = (0.55, 0.55, 0.55, 1); pl_.data.materials.append(pm)
    return g


def setup_wb(res):
    sc = bpy.context.scene; sc.render.engine = "BLENDER_WORKBENCH"
    sc.render.resolution_x, sc.render.resolution_y = res; sc.render.resolution_percentage = 100
    sh = sc.display.shading; sh.light = "STUDIO"; sh.show_cavity = False; sh.show_shadows = False
    sh.color_type = "TEXTURE"; sh.background_type = "WORLD"
    w = sc.world or bpy.data.worlds.new("w"); sc.world = w; w.color = (0.42, 0.42, 0.42)
    sc.view_settings.view_transform = "Standard"


def set_cam(az, el=0.08, dist=5.0, lens=60, c=(0, 0, 0.8)):
    sc = bpy.context.scene; cam = sc.camera
    if cam is None:
        cam = bpy.data.objects.new("clip_cam", bpy.data.cameras.new("clip_cam")); sc.collection.objects.link(cam); sc.camera = cam
    cam.data.lens = lens; cam.data.clip_start = 0.01
    a = math.radians(az); d = Vector((math.sin(a), -math.cos(a), el)).normalized()
    cam.location = Vector(c) + d * dist; cam.rotation_euler = (Vector(c) - cam.location).to_track_quat("-Z", "Y").to_euler()


SHEET_VIEWS = [("side", 90, 5.0, 0.8), ("front", 0, 5.0, 0.8), ("f34", 35, 5.0, 0.8)]
VIDEO_VIEWS = [("side", 90, 5.0, 0.8), ("f34", 35, 5.0, 0.8)]


def render_clip(name, q, pl, travel):
    D = CR + "/" + name; os.makedirs(D, exist_ok=True)
    key_clip(name, q, pl)
    sc = bpy.context.scene; F = len(pl); N = F - 1
    grid = floor_grid()
    v = -np.asarray(travel)
    for f in range(3 * N + 1):     # the ground scrolls against the travel so sliding shows (keyed per frame, 3 loops)
        grid.location = tuple((v * f) % 1.0); grid.keyframe_insert("location", frame=f)
    for fc in fcurves_of(grid.animation_data.action):
        for kp in fc.keyframe_points:
            kp.interpolation = "CONSTANT"
    setup_wb((520, 720))
    frames = sorted(set(int(round(k * N / 8)) for k in range(8)))
    for view, az, dist, cz in SHEET_VIEWS:
        set_cam(az, dist=dist, c=(0, 0, cz))
        for i, f in enumerate(frames):
            sc.frame_set(f); sc.render.filepath = D + "/sheet_%s_%02d.png" % (view, i); bpy.ops.render.render(write_still=True)
    # videos: 3 loops, front + side
    json.dump(rep, open(CW + "/%s.json" % name, "w"), indent=1, default=str)   # numbers first (videos are the slow part)
    try:
        sc.render.image_settings.media_type = "VIDEO"          # Blender 5.0: video output is a media type
    except Exception:
        pass
    sc.render.image_settings.file_format = "FFMPEG"; sc.render.ffmpeg.format = "MPEG4"; sc.render.ffmpeg.codec = "H264"
    sc.render.ffmpeg.constant_rate_factor = "HIGH"
    for fc in fcurves_of(rig.animation_data.action):
        fc.modifiers.new("CYCLES")
    sc.frame_start = 0; sc.frame_end = 3 * N - 1
    setup_wb((480, 640))
    for view, az, dist, cz in VIDEO_VIEWS:
        set_cam(az, dist=dist, c=(0, 0, cz)); sc.render.filepath = OUT + "/renders/%s_%s.mp4" % (name, view)
        bpy.ops.render.render(animation=True)
    try:
        sc.render.image_settings.media_type = "IMAGE"
    except Exception:
        pass
    sc.render.image_settings.file_format = "PNG"
    json.dump({"frames": frames}, open(D + "/sheet_meta.json", "w"))


if MODE.endswith("scan"):          # <walk|run>scan <tag> <style,style,...>: numbers only, one line per candidate
    import glob
    kind = MODE[:-4]; res = {}
    names_ = argv[3].split(",") if not argv[3].startswith("glob:") else sorted(
        os.path.basename(f)[:-4] for f in glob.glob(CFG["src_dir"] + "/" + argv[3][5:]))
    for st in names_:
        CFG["styles"][kind] = st
        try:
            q, pl, travel, rep = build_loco(kind)
        except BaseException as e:
            print("SCAN", st, "ERR", str(e)[:80]); continue
        m = rep["measures"]; lk = rep["lock"]
        res[st] = {k: rep[k] for k in ("stride_m", "speed_mps", "cadence_steps_per_s", "time_scale_vs_source", "cycle_info")}
        res[st].update({"seam": m["seam_step_excess_deg_max"], "drift": max(m["foot_contact_drift_mm_l"], m["foot_contact_drift_mm_r"]),
                        "sole_min": min(m["sole_min_z_mm_l"], m["sole_min_z_mm_r"]), "ik_short": max(lk["ik_reach_short_mm_l"], lk["ik_reach_short_mm_r"]),
                        "stance": m["stance_share"]})
        print("SCAN", st, json.dumps(res[st]))
    json.dump(res, open(CW + "/%s_%s.json" % (MODE, TAG), "w"), indent=1)
    raise SystemExit(0)
# ------------------------------------------------------------------------------------------------ secondary (route item 6)
def chain_pts_rest(ch):
    return np.array([rest[b]["head"] for b in ch] + [rest[ch[-1]]["tail"]])


def caps_at(Mp, spec, f):
    out = []
    for bn, r in spec:
        M = Mp[bn][f]; h = M[:3, 3]
        out.append((h, h + M[:3, :3] @ np.array([0, rest[bn]["len"], 0]), r))
    return out


def anchor(Mp, bn, f):
    Mr = Mp[bn][f] @ np.linalg.inv(rest[bn]["M"])
    return Mr[:3, :3], Mr[:3, 3]


def run_secondary(Mp_body, travel, groups, sub, passes):
    """groups: [{name, chains [[bone..]], anchor, caps [[bone, r]], sheet, mem [top, tip], damp, grav}] ->
    {chain bone: world rot (F,3,3)}, report. Verlet chains (CL.ChainSim) stepped over the loop `passes` times, the last
    pass kept, its periodic residual spread so frame N == frame 0."""
    F = len(Mp_body["pelvis"]); N = F - 1; dt = 1.0 / FPS / sub
    trav = np.asarray(travel) / sub
    out = {}; rep = {}
    for g in groups:
        chains = g["chains"]; anc = g["anchor"]; cspec = [tuple(c) for c in g.get("caps", [])]
        sim = CL.ChainSim([chain_pts_rest(ch) for ch in chains], sheet=g.get("sheet", False), mem=tuple(g["mem"]),
                          damping=g["damp"], grav=g.get("grav", 9.81),
                          caps_rest=[(rest[b]["head"], rest[b]["tail"], r) for b, r in cspec] if cspec else None,
                          rfloor=g.get("rfloor", 0.75))
        sim.reset([anchor(Mp_body, anc, 0)] * len(chains))
        rec = [np.zeros((F, len(ch) + 1, 3)) for ch in chains]; start = None
        for p in range(passes):
            if p == passes - 1:
                start = [x.copy() for x in sim.X]
            for f in range(N):
                Ra, ta = anchor(Mp_body, anc, f); Rb, tb = anchor(Mp_body, anc, f + 1)
                ca = caps_at(Mp_body, cspec, f) if cspec else []; cb = caps_at(Mp_body, cspec, f + 1) if cspec else []
                for k in range(sub):
                    w = (k + 1) / sub
                    Rm = CL.quat2mat(CL.slerp(CL.mat2quat(Ra[None])[0], CL.mat2quat(Rb[None])[0], w)); tm = ta * (1 - w) + tb * w
                    caps = [(A1 * (1 - w) + A2 * w, B1 * (1 - w) + B2 * w, r) for (A1, B1, r), (A2, B2, _) in zip(ca, cb)]
                    sim.step([(Rm, tm)] * len(chains), caps, dt, travel=trav)
                if p == passes - 1:
                    for c in range(len(chains)):
                        rec[c][f + 1] = sim.X[c]
        res = 0.0
        for c in range(len(chains)):
            r_ = rec[c][N] - start[c]; res = max(res, float(np.abs(r_).max()))
            w = (1 - np.arange(N + 1) / N)[:, None, None]
            rec[c][1:] = rec[c][1:] + w[1:] * r_[None]; rec[c][0] = rec[c][N]
        RA = np.stack([anchor(Mp_body, anc, f)[0] for f in range(F)])
        swing = 0.0; jerk = 0.0; clear = 1e9
        for c, ch in enumerate(chains):
            out.update(CL.chain_rots(rest, ch, rec[c], RA))
            # swing: tip offset from the anchor-carried rest tip; jerk: max 2nd difference of the tip (periodic)
            tip_rest = np.stack([anchor(Mp_body, anc, f)[0] @ chain_pts_rest(ch)[-1] + anchor(Mp_body, anc, f)[1] for f in range(F)])
            swing = max(swing, float(np.linalg.norm(rec[c][:, -1] - tip_rest, axis=1).max()))
            tp = rec[c][:N, -1]; jerk = max(jerk, float(np.linalg.norm(np.roll(tp, -1, 0) - 2 * tp + np.roll(tp, 1, 0), axis=1).max()))
            for f in range(F):     # clearance vs the collision capsules, as a share of the rest clearance (min over points)
                for (A, B, r), (bn, _) in zip(caps_at(Mp_body, cspec, f), cspec):
                    d = CL.seg_closest(rec[c][f][1:], A, B)[1]
                    d0 = CL.seg_closest(chain_pts_rest(ch)[1:], rest[bn]["head"], rest[bn]["tail"])[1]
                    clear = min(clear, float((d / np.maximum(np.minimum(d0, r), 1e-6)).min()))
        rep[g["name"]] = {"chains": len(chains), "periodic_residual_mm": round(res * 1000, 1), "tip_swing_max_mm": round(swing * 1000, 1),
                          "tip_accel_max_mm_per_frame2": round(jerk * 1000, 1), "min_clearance_share": round(clear, 3) if clear < 1e9 else None}
    return out, rep


def assemble(qbody, pl, chain_rots):
    Mp = CL.fk_local(rest, order, qbody, pl)
    Rw = {n: Mp[n][:, :3, :3] for n in order if rest[n]["parent"] is not None}
    Rw.update(chain_rots)
    loc = CL.to_local(rest, order, CL.tgt_fk(rest, order, Rw, Mp["pelvis"][:, :3, 3]))
    q = {n: qq.copy() for n, qq in qbody.items()}
    for n in chain_rots:
        q[n] = loc[n][0].copy(); q[n][-1] = q[n][0]
    return q


if MODE == "sec":          # sec <tag> <locked clip npz>: secondary chains on an approved clip, body bones untouched
    src = argv[3]; d = np.load(src)
    qbody = {str(n): d["q"][i] for i, n in enumerate(d["names"])}; pl = d["pelvis_loc"]; travel = d["travel"]
    sc_ = CFG["secondary"]; kind = os.path.basename(src).split("_")[0]
    groups = [dict(g, **sc_.get("per_clip", {}).get(kind, {}).get(g["name"], {})) for g in sc_["groups"]]
    Mp = CL.fk_local(rest, order, qbody, pl)
    rots, srep = run_secondary(Mp, travel, groups, sc_.get("sub", 4), sc_.get("passes", 6))
    q = assemble(qbody, pl, rots)
    body_diff = max(float(np.abs(q[n] - qbody[n]).max()) for n in qbody if n not in rots)
    seam = max(float(CL.qangle(q[n][-1:], q[n][:1]).max()) for n in rots)
    step = {n: CL.qangle(q[n][1:], q[n][:-1]) for n in rots}
    rep = {"clip": "sec", "source_clip": os.path.basename(src), "secondary": srep, "body_bones_max_abs_diff": body_diff,
           "chain_seam_deg": round(seam, 3), "chain_step_deg_max": round(max(float(v.max()) for v in step.values()), 2),
           "chain_seam_step_excess_deg": round(max(float(v[-1] - np.median(v)) for v in step.values()), 2),
           "N_frames": len(pl) - 1, "clip_s": (len(pl) - 1) / FPS}
    name = "%s_%s" % (os.path.basename(src)[:-4], TAG)
    SHEET_VIEWS = [tuple(v) for v in sc_.get("sheet_views", SHEET_VIEWS)]; VIDEO_VIEWS = [tuple(v) for v in sc_.get("video_views", VIDEO_VIEWS)]
else:
    if MODE == "idle":
        q, pl, travel, rep = build_idle()
    elif MODE in ("walk", "run"):
        q, pl, travel, rep = build_loco(MODE)
    name = "%s_%s" % (MODE, TAG)
rep["cfg"] = {k: v for k, v in CFG.items() if k not in ("rig_blend",)}
names = sorted(q)
np.savez_compressed(CW + "/%s.npz" % name, names=np.array(names), q=np.stack([q[n] for n in names]), pelvis_loc=pl, travel=travel)
print("CLIP", name, json.dumps({k: v for k, v in rep.items() if k != "cfg"}, default=str)[:2500])
if "--norender" not in argv:
    render_clip(name, q, pl, travel)
rep["seconds"] = round(time.time() - t0, 1)
json.dump(rep, open(CW + "/%s.json" % name, "w"), indent=1, default=str)
print("CLIP_DONE", name, rep["seconds"])
