"""Mateo rig_v1 s2 (venv python): joints fitted to the A-pose body (metres, feet z 0, faces -Y), the VW s2 method:
guesses read off the gridded ortho renders (work/grid_*.png), each limb joint refined to the bbox centre of the cross-section
perpendicular to its limb (full-res body verts), both sides measured and symmetrised. Thumb = the front cluster of the hand.
-> work/joints.json + work/joints_check.png"""
import json, numpy as np
from PIL import Image, ImageDraw
V = np.load("work/body_full_V.npy")
G = {   # left side (x > 0): guess, next joint (limb axis), section radius
    "shoulder": ([0.135, 0.02, 1.185], "elbow", 0.07),
    "elbow": ([0.265, 0.03, 1.025], "wrist", 0.06),
    "wrist": ([0.370, 0.02, 0.820], "knuckle", 0.045),
    "knee": ([0.085, -0.005, 0.44], "ankle", 0.08),
    "ankle": ([0.090, 0.015, 0.085], "knee", 0.07),
}
FIXED_L = {"clav_in": [0.020, -0.005, 1.195], "hip": [0.080, 0.0, 0.800], "knuckle": [0.410, 0.025, 0.745],
           "finger_mid": [0.430, 0.025, 0.710], "finger_tip": [0.452, 0.022, 0.675],
           "ball": [0.095, -0.100, 0.025], "toe": [0.095, -0.165, 0.015]}
def refine(p, d, r, side, band=0.01):
    p = np.asarray(p, float); d = np.asarray(d, float); d /= np.linalg.norm(d)
    a = np.cross(d, [0, 0, 1.0]) if abs(d[2]) < 0.9 else np.cross(d, [1.0, 0, 0]); a /= np.linalg.norm(a); b = np.cross(d, a)
    Q = V - p; t = Q @ d
    m = (np.abs(t) < band) & (np.linalg.norm(Q - np.outer(t, d), axis=1) < r) & (V[:, 0] * side > 0.015)
    if m.sum() < 8: return p, 0
    qa, qb = Q[m] @ a, Q[m] @ b
    return p + a * 0.5 * (qa.min() + qa.max()) + b * 0.5 * (qb.min() + qb.max()), int(m.sum())
out, info = {}, {}
for side, sfx in ((1, "_l"), (-1, "_r")):
    S = np.array([side, 1, 1.0]); pts = {k: np.array(v[0]) * S for k, v in G.items()}; pts.update({k: np.array(v) * S for k, v in FIXED_L.items()})
    for it in range(3):
        for k, (g, nxt, r) in G.items():
            d = pts[nxt] - pts[k] if k != "ankle" else pts[k] - pts["knee"]
            pts[k], info[k + sfx] = refine(pts[k], d, r, side)
    # hip: x / y from the thigh axis (section centres at z 0.62 and 0.70) extended to the hip height
    cs = []
    for z in (0.60, 0.66):
        m = (np.abs(V[:, 2] - z) < 0.006) & (V[:, 0] * side > 0.01) & (np.abs(V[:, 0]) < 0.20)
        q = V[m]; cs.append(np.array([0.5 * (q[:, 0].min() + q[:, 0].max()), 0.5 * (q[:, 1].min() + q[:, 1].max()), z]))
    ax = cs[1] - cs[0]; pts["hip"] = cs[1] + ax * (FIXED_L["hip"][2] - cs[1][2]) / ax[2]; info["thigh_axis" + sfx] = [c.round(4).tolist() for c in cs]
    for k, v in pts.items(): out[k + sfx] = v
sym = {}
for k in list(out):
    if k.endswith("_l"):
        l, r = out[k], out[k[:-2] + "_r"]; m = np.array([0.5 * (l[0] - r[0]), 0.5 * (l[1] + r[1]), 0.5 * (l[2] + r[2])])
        sym[k] = m; sym[k[:-2] + "_r"] = m * np.array([-1, 1, 1.0]); info["asym_" + k[:-2]] = round(float(np.linalg.norm(l - r * np.array([-1, 1, 1.0]))), 4)
# centre line: torso section centre (|x| < 0.11) per height, the spine 1.5 cm behind it; neck / head on the neck axis
def yc(z, half=0.11):
    m = (np.abs(V[:, 2] - z) < 0.006) & (np.abs(V[:, 0]) < half); q = V[m]; return 0.5 * (q[:, 1].min() + q[:, 1].max())
CZ = {"pelvis": 0.800, "spine_01": 0.880, "spine_02": 0.980, "spine_03": 1.080}
for k, z in CZ.items(): sym[k] = np.array([0.0, yc(z) + 0.015, z])
sym["neck_01"] = np.array([0.0, -0.004, 1.205]); sym["head"] = np.array([0.0, -0.004, 1.290]); sym["head_top"] = np.array([0.0, -0.004, 1.540])
for side, sfx in ((1, "_l"), (-1, "_r")):     # thumb: hand verts in front of the finger block
    w = sym["wrist" + sfx]; kn = sym["knuckle" + sfx]
    m = (V[:, 0] * side > 0.36) & (V[:, 2] < 0.80) & (V[:, 2] > 0.70) & (V[:, 1] < -0.008) & (np.linalg.norm(V - (w + kn) / 2, axis=1) < 0.08)
    T = V[m]; zs = np.quantile(T[:, 2], [0.85, 0.5, 0.05]); tp = [T[np.abs(T[:, 2] - z) < 0.005].mean(0) for z in zs]
    for nm, p in zip(("thumb_base", "thumb_mid", "thumb_tip"), tp): sym[nm + sfx] = p
    info["thumb_n" + sfx] = int(m.sum())
for k in ("thumb_base", "thumb_mid", "thumb_tip"):
    l, r = sym[k + "_l"], sym[k + "_r"]; m = np.array([0.5 * (l[0] - r[0]), 0.5 * (l[1] + r[1]), 0.5 * (l[2] + r[2])])
    sym[k + "_l"] = m; sym[k + "_r"] = m * np.array([-1, 1, 1.0])
J = {k: [round(float(x), 4) for x in v] for k, v in sorted(sym.items())}
json.dump({"joints": J, "info": info}, open("work/joints.json", "w"), indent=1)
for k in sorted(J):
    if not k.endswith("_r"): print(k, J[k])
print(json.dumps(info))
S = 500; x0, x1, y0, y1, z1 = -0.55, 0.55, -0.25, 0.25, 1.62
w = int((x1 - x0) * S) + int((y1 - y0) * S) + 20; h = int(z1 * S) + 10
A = np.full((h, w, 3), 255, np.uint8)
for X, Z in ((((V[:, 0] - x0) * S).astype(int), ((z1 - V[:, 2]) * S).astype(int)), (((V[:, 1] - y0) * S).astype(int) + int((x1 - x0) * S) + 20, ((z1 - V[:, 2]) * S).astype(int))):
    mm = (X >= 0) & (X < w) & (Z >= 0) & (Z < h); A[Z[mm], X[mm]] = (170, 170, 170)
img = Image.fromarray(A); dr = ImageDraw.Draw(img)
for k, v in sym.items():
    for (px, pz) in (((v[0] - x0) * S, (z1 - v[2]) * S), ((v[1] - y0) * S + int((x1 - x0) * S) + 20, (z1 - v[2]) * S)):
        dr.ellipse([px - 4, pz - 4, px + 4, pz + 4], fill=(255, 0, 0))
img.save("work/joints_check.png")
