# debug: posed template (pre-fit / fitted) next to + overlaid on s7 -> work/dbg_fit_*.png
import numpy as np, sys, os, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vampwarrior_v8_cfg as C
B = np.load(os.path.join(C.WORK, "body.npz")); S = np.load(os.path.join(C.WORK, "s7_reg.npz"))
key = sys.argv[1] if len(sys.argv) > 1 else "P0"
F = B["F"]; P = B[key] if key != "V" else B["V"]
off = np.array([2.2, 0, 0])
d = {"s7_V": S["V"], "s7_F": S["F"], "s7_FCOL": np.where(S["CAPE"][:, None], [0.5, 0.25, 0.25], [0.6, 0.6, 0.6]),
     "t_V": P, "t_F": F, "t_FCOL": np.tile([0.3, 0.55, 0.9], (len(F), 1)),
     "t2_V": P + off, "t2_F": F, "t2_FCOL": np.tile([0.3, 0.55, 0.9], (len(F), 1)),
     "s72_V": S["V"] - off, "s72_F": S["F"], "s72_FCOL": np.tile([0.6, 0.6, 0.6], (len(S["F"]), 1))}
p = os.path.join(C.WORK, "dbg_fit.npz"); np.savez(p, **d)
subprocess.run([C.BLENDER, "-b", "--factory-startup", "--python", os.path.join(C.HERE, "vampwarrior_v8_preview.py"), "--",
                os.path.join(C.WORK, "dbg_fit_" + key), "front,side", "1100", p + "@*"], capture_output=True)
print("ok")
