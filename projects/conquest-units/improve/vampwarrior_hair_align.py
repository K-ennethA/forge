"""vampwarrior_hair_align.py <sheet_dir> : hair_{front,side_left,back}.png (hair-only sheets on grey, the underlay cameras)
-> aligned_hair_{front,side_left,side_right,back}.png for Pixal3D (side + back scaled so their hair top / bottom rows match the
front's, x kept in the camera frame where possible; side_right = side_left mirrored) + imgreg.json: the hair silhouette's
world bbox from the known cameras (front rows/cols -> z/x, side cols -> y), used as the initial registration."""
import sys, os, json
import numpy as np
from PIL import Image
from scipy import ndimage
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vampwarrior_hair_common import *

d = sys.argv[1]


def subject(a):
    bg = np.median(np.concatenate([a[:8].reshape(-1, 3), a[:, :8].reshape(-1, 3), a[:, -8:].reshape(-1, 3)]), 0)
    m = np.abs(a.astype(int) - bg).sum(2) > 24
    m = ndimage.binary_opening(m, iterations=1)
    lab, n = ndimage.label(m)
    if n > 1:
        sizes = ndimage.sum(m, lab, range(1, n + 1)); m = np.isin(lab, np.nonzero(sizes > 0.001 * m.size)[0] + 1)
    ys, xs = np.nonzero(m)
    return m, int(ys.min()), int(ys.max()), int(xs.min()), int(xs.max()), bg


imgs = {}
for v in ("front", "side_left", "back"):
    im = Image.open(os.path.join(d, "hair_%s.png" % v)).convert("RGB")
    if im.size != (IMG_W, IMG_H):
        im = im.resize((IMG_W, IMG_H), Image.LANCZOS)
    imgs[v] = np.asarray(im)
info = {}
_, t0, b0, fx0, fx1, _ = subject(imgs["front"])
for v, a in imgs.items():
    m, t, b, x0, x1, bg = subject(a)
    s = (b0 - t0) / float(b - t)
    im = Image.fromarray(a).resize((round(IMG_W * s), round(IMG_H * s)), Image.LANCZOS)
    cx = (x0 + x1) / 2.0
    # front/back: centre on the canvas (the hairstyle is symmetric); side: keep the camera's horizontal frame (scaled about the centre)
    tx = IMG_W / 2.0 - cx * s if v != "side_left" else IMG_W / 2.0 - IMG_W / 2.0 * s
    out = Image.new("RGB", (IMG_W, IMG_H), tuple(int(c) for c in bg))
    out.paste(im, (round(tx), round(t0 - t * s)))
    out.save(os.path.join(d, "aligned_hair_%s.png" % v))
    if v == "side_left":
        out.transpose(Image.FLIP_LEFT_RIGHT).save(os.path.join(d, "aligned_hair_side_right.png"))
    info[v] = dict(top=t, bot=b, x0=x0, x1=x1, scale=s)
sl = info["side_left"]; ss = sl["scale"]
side_y0 = col_to_y_side(IMG_W / 2 + (sl["x0"] - IMG_W / 2) * 1.0)
side_y1 = col_to_y_side(IMG_W / 2 + (sl["x1"] - IMG_W / 2) * 1.0)
reg = dict(z_top=row_to_z(t0), z_bot=row_to_z(b0), x0=col_to_x_front(fx0), x1=col_to_x_front(fx1), y0=side_y0, y1=side_y1,
           side_height_ratio=(sl["bot"] - sl["top"]) / float(b0 - t0), views=info)
jdump(reg, os.path.join(d, "imgreg.json"))
print(json.dumps(reg, indent=1))
