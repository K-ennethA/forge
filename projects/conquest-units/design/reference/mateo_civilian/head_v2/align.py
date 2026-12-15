"""Matte the bald head views off the grey background and align them: same canvas, the skull top and the neck cut
on the same rows (bbox height equalised to the front), centred on x. The right profile = the left mirrored."""
import sys, os, numpy as np
from PIL import Image, ImageOps
from scipy import ndimage as nd
d = sys.argv[1]; N = 1024; TOP, BOT = 80, 960
def matte(p):
    a = np.asarray(Image.open(p).convert("RGB")).astype(float)
    bg = np.median(np.concatenate([a[:20].reshape(-1, 3), a[-20:].reshape(-1, 3), a[:, :20].reshape(-1, 3), a[:, -20:].reshape(-1, 3)]), 0)
    dist = np.linalg.norm(a - bg, axis=2)
    lab, _ = nd.label(dist < 18)
    border = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))) - {0}
    m = ~np.isin(lab, list(border))
    m = nd.binary_opening(m, iterations=2); lab2, n = nd.label(m)
    if n > 1: m = lab2 == (np.bincount(lab2.ravel())[1:].argmax() + 1)
    m = nd.binary_fill_holes(m)
    rgba = np.dstack([a, m * 255]).astype(np.uint8)
    return Image.fromarray(rgba, "RGBA"), m
out = {}
for k in ("head_front", "head_side_left", "head_back"):
    im, m = matte(os.path.join(d, k + ".png"))
    ys, xs = np.where(m); y0, y1, x0, x1 = ys.min(), ys.max(), xs.min(), xs.max()
    cx = (x0 + x1) / 2 if k != "head_side_left" else xs[ys > y1 - 30].mean()   # side: centre on the neck
    s = (BOT - TOP) / (y1 - y0 + 1)
    im = im.crop((0, y0, im.width, y1 + 1)); im = im.resize((round(im.width * s), BOT - TOP), Image.LANCZOS)
    can = Image.new("RGBA", (N, N), (128, 128, 128, 0)); can.alpha_composite(im, (round(N / 2 - cx * s), TOP))
    out[k] = can; print(k, "bbox", (x0, y0, x1, y1), "scale", round(s, 4))
out["head_front"].save(os.path.join(d, "aligned_front.png"))
out["head_side_left"].save(os.path.join(d, "aligned_side_left.png"))
ImageOps.mirror(out["head_side_left"]).save(os.path.join(d, "aligned_side_right.png"))
out["head_back"].save(os.path.join(d, "aligned_back.png"))
W = Image.new("RGB", (N * 4, N), (60, 60, 60))
for i, k in enumerate(("aligned_front", "aligned_side_left", "aligned_side_right", "aligned_back")):
    W.paste(Image.open(os.path.join(d, k + ".png")), (i * N, 0), Image.open(os.path.join(d, k + ".png")))
for y in (TOP, BOT): W.paste((255, 255, 0), (0, y, N * 4, y + 2))
W.resize((N, N // 4)).save(os.path.join(d, "aligned_check.png"))
