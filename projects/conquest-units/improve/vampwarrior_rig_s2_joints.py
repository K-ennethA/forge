"""vampwarrior_rig_s2_joints.py (venv python) : the body skeleton fitted to her A-pose (game frame, metres).

Joint guesses read off the s1 projections (work/s1_vw_body.npz), each refined to the bbox centre of the local cross-section
perpendicular to its limb, measured on BOTH sides and symmetrised (rest pose symmetric; |x| averaged, y / z averaged).
Writes work/joints.json {joint: [x, y, z]} + work/joints_check.png (overlay on the front / side projections).
"""
import sys, json
import numpy as np
sys.path.insert(0, "C:/Users/kenne/OneDrive/Desktop/git/forge/projects/conquest-units/improve")
import vampwarrior_rig_common as C

V = np.load(C.WORK + "/s1_vw_body.npz")["V"]

# left-side guesses (x > 0); the right side mirrors x
G = {
    "shoulder": ([0.175, 0.03, 1.535], "elbow", 0.07),
    "elbow": ([0.262, 0.055, 1.31], "wrist", 0.06),
    "forearm_mid": ([0.307, 0.07, 1.212], "wrist", 0.05),
    "wrist": ([0.356, 0.10, 1.108], "knuckle", 0.045),
    "hip": ([0.09, 0.0, 0.975], "knee", 0.11),
    "knee": ([0.135, 0.02, 0.56], "ankle", 0.08),
    "ankle": ([0.155, 0.005, 0.12], "knee", 0.07),
}
FIXED_L = {   # read directly off the zoomed projections (handF / handS / footS); not cross-section refined
    "clav_in": [0.025, 0.0, 1.585],
    "knuckle": [0.390, 0.130, 1.028],
    "finger_mid": [0.395, 0.136, 0.977],
    "finger_tip": [0.398, 0.140, 0.928],
    "ball": [0.150, -0.105, 0.025],
    "toe": [0.150, -0.175, 0.012],
}
AXIS_NEXT = {"shoulder": "elbow", "elbow": "wrist", "forearm_mid": "wrist", "wrist": "knuckle", "hip": "knee",
             "knee": "ankle", "ankle": "knee"}


def refine(p, d, r, side, band=0.012):
    p = np.asarray(p, float); d = np.asarray(d, float); d /= np.linalg.norm(d)
    a = np.cross(d, [0, 0, 1.0]) if abs(d[2]) < 0.9 else np.cross(d, [1.0, 0, 0]); a /= np.linalg.norm(a)
    b = np.cross(d, a)
    Q = V - p
    t = Q @ d
    m = (np.abs(t) < band) & (np.linalg.norm(Q - np.outer(t, d), axis=1) < r) & (V[:, 0] * side > 0.02)
    if m.sum() < 8:
        return p, 0
    qa, qb = Q[m] @ a, Q[m] @ b
    ca = 0.5 * (qa.min() + qa.max()); cb = 0.5 * (qb.min() + qb.max())
    return p + a * ca + b * cb, int(m.sum())


out, info = {}, {}
for side, sfx in ((1, "_l"), (-1, "_r")):
    S = np.array([side, 1, 1.0])
    pts = {k: np.array(v[0]) * S for k, v in G.items()}
    pts.update({k: np.array(v) * S for k, v in FIXED_L.items()})
    for it in range(3):
        for k, (g, nxt, r) in G.items():
            d = pts[nxt] - pts[k] if k != "ankle" else pts[k] - pts["knee"]
            p, n = refine(pts[k], d, r, side)
            # keep the guess along the limb axis (the cross-section fixes only the perpendicular position)
            pts[k] = p
            info[k + sfx] = n
    for k, v in pts.items():
        out[k + sfx] = v
# symmetrise
sym = {}
for k in list(out):
    if k.endswith("_l"):
        l, r = out[k], out[k[:-2] + "_r"]
        m = np.array([0.5 * (l[0] - r[0]), 0.5 * (l[1] + r[1]), 0.5 * (l[2] + r[2])])
        sym[k] = m; sym[k[:-2] + "_r"] = m * np.array([-1, 1, 1.0])
        info["asym_" + k[:-2]] = float(np.linalg.norm(l - r * np.array([-1, 1, 1.0])))
# the centre line (side-view reading: the spine sits ~3-4 cm in front of the back surface)
CENTRE = {
    "pelvis": [0.0, -0.005, 1.000],
    "spine_01": [0.0, -0.005, 1.075],
    "spine_02": [0.0, 0.000, 1.205],
    "spine_03": [0.0, -0.025, 1.355],
    "neck_01": [0.0, 0.010, 1.605],
    "head": [0.0, 0.000, 1.765],
    "head_top": [0.0, -0.010, 1.965],
}
for k, v in CENTRE.items():
    sym[k] = np.array(v)
# thumb: the separate front cluster of each hand (y below the fingers block), centroids per third of its length
for side, sfx in ((1, "_l"), (-1, "_r")):
    w = sym["wrist" + sfx]
    m = (V[:, 0] * side > 0.33) & (V[:, 2] < 1.09) & (V[:, 2] > 0.97) & (V[:, 1] < 0.093)
    Tq = V[m]
    zs = np.quantile(Tq[:, 2], [0.85, 0.5, 0.06])
    tp = [Tq[np.abs(Tq[:, 2] - z) < 0.008].mean(0) for z in zs]
    sym["thumb_base" + sfx] = (tp[0] + w) * 0.5 if False else tp[0]
    sym["thumb_mid" + sfx] = tp[1]
    sym["thumb_tip" + sfx] = tp[2]
    info["thumb_n" + sfx] = int(m.sum())
# re-symmetrise the thumb
for k in ("thumb_base", "thumb_mid", "thumb_tip"):
    l, r = sym[k + "_l"], sym[k + "_r"]
    m = np.array([0.5 * (l[0] - r[0]), 0.5 * (l[1] + r[1]), 0.5 * (l[2] + r[2])])
    info["asym_" + k] = float(np.linalg.norm(l - r * np.array([-1, 1, 1.0])))
    sym[k + "_l"] = m; sym[k + "_r"] = m * np.array([-1, 1, 1.0])

J = {k: [round(float(x), 4) for x in v] for k, v in sorted(sym.items())}
C.jsave(C.WORK + "/joints.json", {"joints": J, "info": info})
print(json.dumps(J, indent=0)); print(json.dumps(info))

# overlay check image
from PIL import Image, ImageDraw
S = 450; x0, x1, y0, y1, z1 = -0.55, 0.55, -0.3, 0.6, 2.0
w = int((x1 - x0) * S) + int((y1 - y0) * S) + 20; h = int(2.0 * S)
A = np.full((h, w, 3), 255, np.uint8)
for X, Z in ((((V[:, 0] - x0) * S).astype(int), ((z1 - V[:, 2]) * S).astype(int)),
             (((V[:, 1] - y0) * S).astype(int) + int((x1 - x0) * S) + 20, ((z1 - V[:, 2]) * S).astype(int))):
    mm = (X >= 0) & (X < w) & (Z >= 0) & (Z < h); A[Z[mm], X[mm]] = (150, 150, 150)
img = Image.fromarray(A); dr = ImageDraw.Draw(img)
for k, v in sym.items():
    for (px, pz) in (((v[0] - x0) * S, (z1 - v[2]) * S), ((v[1] - y0) * S + int((x1 - x0) * S) + 20, (z1 - v[2]) * S)):
        dr.ellipse([px - 3, pz - 3, px + 3, pz + 3], fill=(255, 0, 0))
img.save(C.WORK + "/joints_check.png")
