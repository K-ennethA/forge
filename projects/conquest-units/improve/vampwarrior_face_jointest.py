# vampwarrior face v3: the join test. Runs the UNCHANGED v8 body stage (vampwarrior_v8_body.py, section 5 = the head join)
# with this face as --hyb, writing into a COPY work dir (face_v3/jointest/work) -- v8_forms/ is never written.
#   python vampwarrior_face_jointest.py <tag>
# Then checks: the shared neck loop closes (open edges = the lip rip only), the neck-band mismatch before the blend,
# the head scale vs the body, and writes jointest/<tag>_join.json (+ body.npz for the neck render).
import os, sys, json, shutil, runpy
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vampwarrior_face_cfg as FC
import vampwarrior_v8_cfg as C8

TAG = sys.argv[1]
JW = os.path.join(FC.OUT, "jointest", "work")
os.makedirs(JW, exist_ok=True)
for f in ("s7_raw.npz", "mpfb_rest.npz"):
    if not os.path.exists(os.path.join(JW, f)):
        shutil.copy2(os.path.join(C8.WORK, f), os.path.join(JW, f))
C8.WORK = JW                                   # the v8 modules read C.WORK at call time -> the copy
hyb = os.path.join(FC.WORK, TAG + "_face_fit.npz")
sys.argv = ["vampwarrior_v8_body.py", "--hyb", hyb, "--quick"]
runpy.run_path(os.path.join(FC.HERE, "vampwarrior_v8_body.py"), run_name="__main__")
rep = json.load(open(os.path.join(JW, "body.json")))
ZB = np.load(os.path.join(JW, "body.npz"))
V, F, HEADF = ZB["V"], ZB["F"], ZB["HEADF"]
from collections import Counter
cnt = Counter()
for f in F:
    for k in range(4):
        a, b = int(f[k]), int(f[(k + 1) % 4])
        if a != b:
            cnt[tuple(sorted((a, b)))] += 1
open_e = [e for e, c in cnt.items() if c == 1]
ov = np.unique(np.array(open_e).ravel()) if open_e else np.zeros(0, int)
# the hm08 neck loop vertices in the output (template y ~5.65 band) must not be open
TPL = ZB["TPL"]
neck_open = int((np.abs(TPL[ov, 2] - 5.7) < 0.12).sum()) if len(ov) else 0
out = {"tag": TAG, "head": rep["head"], "skin": rep["skin"], "open_edge_verts_at_neck_band": neck_open,
       "open_edges_total": len(open_e), "body_pose_scale_gk": rep["pose_to_s7"]["scale"],
       "head_vs_body_scale": round(rep["head"]["scale_vs_head7_glb"] * FC_S / rep["pose_to_s7"]["scale"], 4)
       if (FC_S := json.load(open(os.path.join(FC.WORK, TAG + "_face_fit.json")))["frame"]["S_f_per_m"]) else None}
shutil.copy2(os.path.join(JW, "body.npz"), os.path.join(FC.OUT, "jointest", TAG + "_body.npz"))
json.dump(out, open(os.path.join(FC.OUT, "jointest", TAG + "_join.json"), "w"), indent=1)
print("JOIN", json.dumps(out))
