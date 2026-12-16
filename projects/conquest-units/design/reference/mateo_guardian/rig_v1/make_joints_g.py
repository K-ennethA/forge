"""Guardian rig v1 step 1b (service python -P, cwd rig_v1): the temporary skeleton's joints = the Guardian's own joints in the
s11 stance, written as Mateo's joints + (Guardian fit - civilian fit) with the SAME measuring method (fit_joints.py), so the
method's own bias cancels. Hip: thigh section centres (z 0.62 / 0.66 / 0.70) offset, not the extrapolated axis. Shoulder,
wrist, hand / fingers, spine, neck, head: Mateo's (measured within the method noise; the gloves ARE Mateo's hands).
Feet ride rigidly with the ankle (ball / toe shifted with it), so the boots keep their orientation (soles stay flat).
-> work/joints_g.json"""
import json, numpy as np
JM = {k: np.array(v) for k, v in json.load(open("../../mateo_civilian/rig_v1/work/joints.json"))["joints"].items()}
G = {k: np.array(v) for k, v in json.load(open("work/joints_s11.json"))["joints"].items()}
C = {k: np.array(v) for k, v in json.load(open("work/joints_civ_selftest.json"))["joints"].items()}
B = np.load("work/gd_body_V.npy"); CB = np.load("../../mateo_civilian/rig_v1/work/body_full_V.npy")
def sec(V, z, side):
    m = (np.abs(V[:, 2] - z) < 0.006) & (V[:, 0] * side > 0.01) & (np.abs(V[:, 0]) < 0.20); q = V[m]
    return 0.5 * (q.min(0) + q.max(0))
J = {k: v.copy() for k, v in JM.items()}; info = {}
for side, s in ((1, "_l"), (-1, "_r")):
    for k in ("elbow", "knee", "ankle"):
        J[k + s] = JM[k + s] + (G[k + s] - C[k + s])
    off = np.mean([sec(B, z, side) - sec(CB, z, side) for z in (0.62, 0.66, 0.70)], 0); off[2] = 0
    J["hip" + s] = JM["hip" + s] + off; info["hip_off_mm" + s] = (off * 1000).round(1).tolist()
    for k in ("ball", "toe"):
        J[k + s] = JM[k + s] + (J["ankle" + s] - JM["ankle" + s])
for k in J:
    if k.endswith("_l"):   # symmetric
        r = k[:-2] + "_r"; m = 0.5 * (J[k] + J[r] * np.array([-1, 1, 1])); J[k] = m; J[r] = m * np.array([-1, 1, 1])
d = {k: round(float(np.linalg.norm(J[k] - JM[k])) * 1000, 1) for k in J}
json.dump({"joints": {k: [round(float(x), 5) for x in v] for k, v in sorted(J.items())}, "info": info, "delta_vs_mateo_mm": d}, open("work/joints_g.json", "w"), indent=1)
print({k: v for k, v in d.items() if v > 0}, info)
