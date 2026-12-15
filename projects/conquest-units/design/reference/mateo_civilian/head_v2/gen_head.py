"""Mateo bald head v2 (relaxed refs): Pixal3D 4-view from the aligned Astra head refs (head7_B_render recipe), 4k texture."""
import sys, os
REPO = r"C:\Users\kenne\OneDrive\Desktop\git\forge"; sys.path.insert(0, REPO)
from meshgen import config as mconfig
from meshgen.comfyui_client import ComfyUIClient
from meshgen.backends.comfyui_pixal3d import Pixal3DBackend
from meshgen.backends import multiview
d = sys.argv[1]; seeds = [int(s) for s in sys.argv[2].split(",")]
mv = {"front": os.path.join(d, "aligned_front.png"), "left": os.path.join(d, "aligned_side_left.png"),
      "right": os.path.join(d, "aligned_side_right.png"), "back": os.path.join(d, "aligned_back.png")}
cfg = mconfig.load(); cl = ComfyUIClient(cfg, log=lambda *_a: None); cl.ensure_running(); be = Pixal3DBackend(cfg, cl)
for seed in seeds:
    opts = {"seed": seed, "shared_frame": True, "texture_resolution": 4096, "views": multiview.normalise_views(mv)}
    res = be.generate(None, opts, os.path.join(d, "mateo_head2_s%d.glb" % seed))
    print("HEAD", seed, {k: res.get(k) for k in ("duration_ms", "stats", "warnings")}, flush=True)
