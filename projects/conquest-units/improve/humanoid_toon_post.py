"""humanoid_toon_post.py (service python): the board finish on toon renders from humanoid_toon.py.

    python -P humanoid_toon_post.py <style.json> <frame.png> [<frame.png> ...]   (writes <frame>_post.png)

1. Mask ink: for each <frame>_mask.png (white = meshes Line Art cannot read), close small holes, then draw an ink band
   of post.mask_ink_px just inside the mask edge (silhouette, hairline, jaw over the collar) in the ink colour.
2. Paper: multiplies a fixed-seed paper grain (fine noise + soft blotches, post.grain 0-1) over the whole frame and a
   slight warm print tint, so fills and background read printed rather than digital.
"""
import sys, json, os
import numpy as np
from PIL import Image, ImageFilter

ST = json.load(open(sys.argv[1])); PO = ST.get("post", {})
ink = np.array([int(ST["ink"]["color"][i:i + 2], 16) for i in (1, 3, 5)], np.float32)
for f in sys.argv[2:]:
    im = np.asarray(Image.open(f).convert("RGB"), np.float32)
    H, W = im.shape[:2]
    mp = f[:-4] + "_mask.png"
    if os.path.exists(mp):
        m = Image.open(mp).convert("L").point(lambda v: 255 if v > 127 else 0)
        c = int(PO.get("close_px", 2)) * 2 + 1
        m = m.filter(ImageFilter.MaxFilter(c)).filter(ImageFilter.MinFilter(c))
        k = int(PO.get("mask_ink_px", 2)) * 2 + 1
        inner = np.asarray(m.filter(ImageFilter.MinFilter(k))) > 127
        band = (np.asarray(m) > 127) & ~inner
        soft = np.asarray(Image.fromarray((band * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.6)), np.float32)[..., None] / 255
        im = im * (1 - soft) + ink * soft
    rng = np.random.default_rng(7)
    g = PO.get("grain", 0.04)
    fine = rng.normal(0, 1, (H, W)).astype(np.float32)
    blot = np.asarray(Image.fromarray(((rng.random((H // 16 + 1, W // 16 + 1)) * 255).astype(np.uint8))).resize((W, H), Image.BICUBIC), np.float32) / 255 - 0.5
    mul = 1 + g * (0.5 * fine + PO.get("blot", 0.6) * blot)
    im = im * mul[..., None] * np.array(PO.get("tint", [1.0, 0.985, 0.95]), np.float32)
    Image.fromarray(np.clip(im, 0, 255).round().astype(np.uint8)).save(f[:-4] + "_post.png")
    print("POST", f[:-4] + "_post.png")
