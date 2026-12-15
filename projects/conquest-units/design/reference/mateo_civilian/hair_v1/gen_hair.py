"""Mateo hair v1: Pixal3D 4-view of the registered hair-only images (sheets_r1/reg_haironly_*), 4k texture. argv: <dir> <seeds csv>"""
import sys, os
REPO = r"C:\Users\kenne\OneDrive\Desktop\git\forge"; sys.path.insert(0, REPO)
from meshgen import config as mconfig
from meshgen.comfyui_client import ComfyUIClient
from meshgen.backends.comfyui_pixal3d import Pixal3DBackend
from meshgen.backends import multiview
d = sys.argv[1]; seeds = [int(s) for s in sys.argv[2].split(",")]; r = os.path.join(d, "sheets_r1")
mv = {"front": os.path.join(r, "reg_haironly_front.png"), "left": os.path.join(r, "reg_haironly_side_left.png"),
      "right": os.path.join(r, "reg_haironly_side_right.png"), "back": os.path.join(r, "reg_haironly_back.png")}
cfg = mconfig.load(); cl = ComfyUIClient(cfg, log=lambda *_a: None); cl.ensure_running(); be = Pixal3DBackend(cfg, cl)
for seed in seeds:
    opts = {"seed": seed, "shared_frame": True, "texture_resolution": 4096, "views": multiview.normalise_views(mv)}
    res = be.generate(None, opts, os.path.join(d, "mateo_hair_s%d.glb" % seed))
    print("HAIR", seed, {k: res.get(k) for k in ("duration_ms", "stats", "warnings")}, flush=True)
