"""Guardian rig v1 step 1a (service python -P, cwd rig_v1): the Guardian's OWN joints on the un-reposed assembly (s11 stance),
the civilian s2 method (limb joints = bbox centre of the cross-section perpendicular to the limb, both sides, symmetrised),
started from Mateo's joints. Hands = the gloves (copies of Mateo's hands) -> wrist / fingers kept at Mateo's.
Usage: fit_joints.py <body_V.npy> <gloves_V.npy> <out.json> [--label s]"""
import json, sys, numpy as np
a = sys.argv[1:]
B = np.load(a[0]); G = np.load(a[1]); OUT = a[2]
V = np.vstack([B, G])
JM = {k: np.array(v) for k, v in json.load(open("../../mateo_civilian/rig_v1/work/joints.json"))["joints"].items()}
def refine(p, d, r, side, VV, band=0.01):
    p = np.asarray(p, float); d = np.asarray(d, float); d /= np.linalg.norm(d)
    a_ = np.cross(d, [0, 0, 1.0]) if abs(d[2]) < 0.9 else np.cross(d, [1.0, 0, 0]); a_ /= np.linalg.norm(a_); b_ = np.cross(d, a_)
    Q = VV - p; t = Q @ d
    m = (np.abs(t) < band) & (np.linalg.norm(Q - np.outer(t, d), axis=1) < r) & (VV[:, 0] * side > 0.015)
    if m.sum() < 8: return p, 0
    qa, qb = Q[m] @ a_, Q[m] @ b_
    return p + a_ * 0.5 * (qa.min() + qa.max()) + b_ * 0.5 * (qb.min() + qb.max()), int(m.sum())
GS = {"shoulder": ("elbow", 0.07, B), "elbow": ("wrist", 0.06, B), "knee": ("ankle", 0.08, B), "ankle": ("knee", 0.07, B), "wrist": ("knuckle", 0.045, V)}
out, info = {}, {}
for side, s in ((1, "_l"), (-1, "_r")):
    pts = {k[:-2]: JM[k].copy() for k in JM if k.endswith(s)}
    pts["knee"][0] -= side * 0.013; pts["ankle"][0] -= side * 0.016; pts["elbow"][0] -= side * 0.014   # start near the s11 stance
    for it in range(4):
        for k, (nxt, r, VV) in GS.items():
            d = pts[nxt] - pts[k] if k != "ankle" else pts[k] - pts["knee"]
            pts[k], info[k + s] = refine(pts[k], d, r, side, VV)
    cs = []
    for z in (0.60, 0.66):
        m = (np.abs(B[:, 2] - z) < 0.006) & (B[:, 0] * side > 0.01) & (np.abs(B[:, 0]) < 0.20)
        q = B[m]; cs.append(np.array([0.5 * (q[:, 0].min() + q[:, 0].max()), 0.5 * (q[:, 1].min() + q[:, 1].max()), z]))
    ax = cs[1] - cs[0]; pts["hip"] = cs[1] + ax * (JM["hip" + s][2] - cs[1][2]) / ax[2]
    # boot: toe = sole front (y min near the floor), ball = 60 % ankle->toe along y at the Mateo ball height
    m = (B[:, 2] < 0.06) & (B[:, 0] * side > 0.02) & (np.abs(B[:, 0]) < 0.2)
    q = B[m]; ymin = q[:, 1].min(); xs = q[q[:, 1] < ymin + 0.03, 0].mean()
    info["boot_tip_y" + s] = round(float(ymin), 4); info["boot_x" + s] = round(float(xs), 4)
    pts["toe"] = np.array([xs, JM["toe" + s][1] + (ymin - (-0.186)), JM["toe" + s][2]])
    pts["ball"] = np.array([xs, JM["ball" + s][1] + (ymin - (-0.186)), JM["ball" + s][2]])
    for k, v in pts.items(): out[k + s] = v
sym = {}
for k in list(out):
    if k.endswith("_l"):
        l, r = out[k], out[k[:-2] + "_r"]; m = np.array([0.5 * (l[0] - r[0]), 0.5 * (l[1] + r[1]), 0.5 * (l[2] + r[2])])
        sym[k] = m; sym[k[:-2] + "_r"] = m * np.array([-1, 1, 1.0]); info["asym_" + k[:-2]] = round(float(np.linalg.norm(l - r * np.array([-1, 1, 1.0]))), 4)
for k in ("pelvis", "spine_01", "spine_02", "spine_03", "neck_01", "head", "head_top"): sym[k] = JM[k].copy()
J = {k: [round(float(x), 4) for x in v] for k, v in sorted(sym.items())}
d = {k: round(float(np.linalg.norm(np.array(J[k]) - JM[k])) * 1000, 1) for k in J}
json.dump({"joints": J, "info": info, "delta_vs_mateo_mm": d}, open(OUT, "w"), indent=1)
for k in sorted(J):
    if not k.endswith("_r"): print("%-14s %s  mateo %s  d %.1f mm" % (k, J[k], JM[k].round(4).tolist(), d[k]))
print(json.dumps(info))
