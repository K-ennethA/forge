"""Mateo Guardian master v1: Pixal3D 4-view (front, left, right = mirrored left, back) from the sheet-proxy cut-outs,
shared_frame, 4k texture, one glb per seed (VW body6 / parts_v1 recipe; memory proxy-three-quarter-sheets)."""
import sys, os
REPO = r"C:\Users\kenne\OneDrive\Desktop\git\forge"; sys.path.insert(0, REPO)
from PIL import Image, ImageOps
from meshgen import config as mconfig
from meshgen.comfyui_client import ComfyUIClient
from meshgen.backends.comfyui_pixal3d import Pixal3DBackend
from meshgen.backends import multiview
src, out = sys.argv[1], sys.argv[2]; seeds = [int(s) for s in sys.argv[3].split(",")]
right = os.path.join(out, "view_side_mirrored.png")
ImageOps.mirror(Image.open(os.path.join(src, "view_side.png"))).save(right)
mv = {"front": os.path.join(src, "view_front.png"), "left": os.path.join(src, "view_side.png"),
      "back": os.path.join(src, "view_back.png")}
if "--mirror-right" in sys.argv:          # the tail + one-sided crest are asymmetric: no mirrored right by default
    mv["right"] = right
cfg = mconfig.load(); cl = ComfyUIClient(cfg, log=lambda *_a: None); cl.ensure_running()
be = Pixal3DBackend(cfg, cl)
for seed in seeds:
    opts = {"seed": seed, "shared_frame": True, "texture_resolution": 4096, "views": multiview.normalise_views(mv)}
    res = be.generate(None, opts, os.path.join(out, "guardian_master_s%d.glb" % seed))
    print("MASTER", seed, {k: res.get(k) for k in ("duration_ms", "stats", "warnings")}, flush=True)
