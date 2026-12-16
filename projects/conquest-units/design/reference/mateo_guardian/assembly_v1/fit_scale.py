"""Uniform-scale fit of s11 to Mateo from the same features measured on both meshes (meas_*_pts.npz from measure.py).
Scale about the floor (soles stay z=0, x symmetric); ty from the leg / pelvis section centres. Writes fit.json."""
import numpy as np, json
def feats(f, ycen):
    d = np.load(f); P = d["P"]; out = {}
    def sl(z, h=0.002): return np.abs(P[:, 2] - z) < h
    # knee: the calf bulge (max back y of the leg, z 0.2-0.5) and the min front-back depth above it
    zz = np.arange(0.2, 0.55, 0.005); by = []
    for z in zz:
        m = sl(z) & (P[:, 0] > 0.02) & (P[:, 0] < 0.2); by.append(P[m, 1].max() if m.sum() else -9)
    out["calf_peak_z"] = float(zz[int(np.argmax(by))])
    for z in (0.10, 0.20, 0.44):
        m = sl(z) & (P[:, 0] > 0.0) & (P[:, 0] < 0.22); out["leg_cx_%.2f" % z] = float((P[m, 0].min() + P[m, 0].max()) / 2)
        out["leg_cy_%.2f" % z] = float((P[m, 1].min() + P[m, 1].max()) / 2)
    for z in (0.90, 0.95):
        m = sl(z) & (P[:, 0] > 0.2); out["forearm_cx_%.2f" % z] = float((P[m, 0].min() + P[m, 0].max()) / 2)
    m = P[:, 0] > 0.2; i = np.argmin(np.where(m, P[:, 2], 9)); out["tip_x"] = float(P[i, 0]); out["tip_z"] = float(P[i, 2])
    m = P[:, 0] < -0.2; i = np.argmin(np.where(m, P[:, 2], 9)); out["tip_x_r"] = float(-P[i, 0]); out["tip_z_r"] = float(P[i, 2])
    for z in np.arange(0.45, 0.95, 0.0025):
        m = sl(z) & (P[:, 1] > ycen) & (np.abs(P[:, 0]) < 0.05)
        if m.sum() > 3 and np.abs(P[m, 0]).min() < 0.004: out["crotch_z"] = float(z); break
    # armpit, right side (the left carries the tail / pauldron artefacts on s11)
    # armpit: scanning UP from z 0.95, the first slice where the torso-arm gap closes (a pauldron hanging over the arm
    # would make a false gap higher up), both sides averaged
    ap = []
    for sg in (1, -1):
        for z in np.arange(0.95, 1.2, 0.0025):
            m = sl(z) & (sg * P[:, 0] > 0); xs = np.sort(sg * P[m, 0]); g = np.diff(xs)
            if not ((g > 0.01) & (xs[1:] > 0.12)).any(): ap.append(float(z)); break
    out["armpit_z"] = float(np.mean(ap)); out["armpit_lr"] = ap
    return out
S = feats("meas_s11_pts.npz", -0.047); M = feats("meas_mateo_pts.npz", -0.003)
Z = ["tip_z", "tip_z_r", "armpit_z", "crotch_z", "calf_peak_z"]; X = ["tip_x", "tip_x_r", "forearm_cx_0.90", "forearm_cx_0.95", "leg_cx_0.44", "leg_cx_0.20", "leg_cx_0.10"]
a = np.array([S[k] for k in Z]); b = np.array([M[k] for k in Z]); sz = float(a @ b / (a @ a))
a2 = np.array([S[k] for k in Z + X]); b2 = np.array([M[k] for k in Z + X]); sall = float(a2 @ b2 / (a2 @ a2))
ty = float(np.mean([M["leg_cy_%.2f" % z] - S["leg_cy_%.2f" % z] for z in (0.10, 0.20, 0.44)]))
s = round(sz, 4)
print("ARMPIT", S["armpit_lr"], M["armpit_lr"])
res = {k: {"s11": round(S[k], 4), "mateo": round(M[k], 4), "s11_scaled": round(S[k] * s, 4), "resid_cm": round((S[k] * s - M[k]) * 100, 2),
           "resid_pct": round((S[k] * s - M[k]) / M[k] * 100, 1)} for k in Z + X}
R = {"scale_heights_only": round(sz, 4), "scale_all": round(sall, 4), "scale_used": s, "ty": round(ty, 4), "residuals": res,
     "rule": "s = least squares over joint-height features (about the floor); x features are stance / arm abduction (pose), reported not fitted"}
json.dump(R, open("fit.json", "w"), indent=1); print(json.dumps(R, indent=1))
