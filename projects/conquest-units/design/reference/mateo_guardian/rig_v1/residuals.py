"""Guardian rig v1 step 1e (service python -P, cwd rig_v1): repose residuals per joint = (fit on the reposed Guardian) - (fit on the
civilian body), the same method on both (fit_joints.py), so the measuring bias cancels; plus the raw distance to Mateo's
joints.json and the thigh-section hip check. -> work/residuals.json"""
import json, numpy as np
R = {k: np.array(v) for k, v in json.load(open("work/joints_reposed_fit.json"))["joints"].items()}
C = {k: np.array(v) for k, v in json.load(open("work/joints_civ_selftest.json"))["joints"].items()}
S = {k: np.array(v) for k, v in json.load(open("work/joints_s11.json"))["joints"].items()}
B = np.load("work/repose_body_V.npy"); B0 = np.load("work/gd_body_V.npy"); CB = np.load("../../mateo_civilian/rig_v1/work/body_full_V.npy")
G0 = np.load("work/gd_gloves_V.npy"); G1 = np.load("work/repose_gloves_V.npy")
def sec(V, z, side):
    m = (np.abs(V[:, 2] - z) < 0.006) & (V[:, 0] * side > 0.01) & (np.abs(V[:, 0]) < 0.20); q = V[m]; return 0.5 * (q.min(0) + q.max(0))
out = {"measured_joints_mm": {}, "before_mm": {}}
for k in ("shoulder_l", "elbow_l", "knee_l", "ankle_l"):
    out["measured_joints_mm"][k[:-2]] = round(float(np.linalg.norm(R[k] - C[k])) * 1000, 1)
    out["before_mm"][k[:-2]] = round(float(np.linalg.norm(S[k] - C[k])) * 1000, 1)
for nm, V in (("measured_joints_mm", B), ("before_mm", B0)):
    out[nm]["hip(thigh sections)"] = round(float(np.linalg.norm(np.mean([sec(V, z, 1) - sec(CB, z, 1) for z in (0.62, 0.66, 0.70)], 0)[:2])) * 1000, 1)
    out[nm]["knee(section z0.44)"] = round(float(np.linalg.norm((sec(V, 0.44, 1) - sec(CB, 0.44, 1))[:2])) * 1000, 1)
    out[nm]["forearm(section z0.90)"] = None
hand = G0[:, 2] < 0.80
out["glove_hand_part_moved_mm_max"] = round(float(np.linalg.norm(G1[hand] - G0[hand], axis=1).max()) * 1000, 2)
out["wrist_fit_vs_mateo_mm"] = "gloves = Mateo's hands (wrist / knuckle / fingers / thumb taken as Mateo's)"
json.dump(out, open("work/residuals.json", "w"), indent=1); print(json.dumps(out, indent=1))
