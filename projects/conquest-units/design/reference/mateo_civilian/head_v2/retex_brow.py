"""Brow texture fix on g3u (artist 2026-12-15 "Fix brows first"): taper the square inner ends into the skin, feather the
edges, flatten the brow strip out of the normal map. Brows only. Reads tex/base_fix.png (g3u), tex/mr_fix.png, tex/Image_2.png,
tex/brow_xz.npy; writes tex/base_brow.png, tex/nrm_brow.png. python -P retex_brow.py <dir>"""
import sys, os, numpy as np
from PIL import Image
from scipy import ndimage as nd
d = sys.argv[1]; T = lambda n: os.path.join(d, "tex", n)
a = np.asarray(Image.open(T("base_fix.png")).convert("RGB")).astype(np.float32) / 255
X, Z = np.load(T("brow_xz.npy")); box = X > 0
v = a.max(-1); s = (v - a.min(-1)) / np.maximum(v, 1e-6)
foot = np.load(T("brow_foot.npy")) > 0
brow = (box & (v < 0.30) & (Z > 0.181)) | foot
brow = nd.binary_fill_holes(nd.binary_closing(brow, iterations=5)) & (box | foot)
skin = box & ~nd.binary_dilation(brow, iterations=3) & (s > 0.3) & (v > 0.35)
# skin fill under the brows: normalised convolution of the nearby skin
sig = 30
wsum = nd.gaussian_filter(skin.astype(np.float32), sig)
fill = np.stack([nd.gaussian_filter(a[..., c] * skin, sig) for c in range(3)], -1) / np.maximum(wsum, 1e-4)[..., None]
# alpha: soft brow coverage (feathered edges) x inner-end taper by world |x|
cov = nd.gaussian_filter(brow.astype(np.float32), 2.5)
cov = np.clip((cov - 0.10) / 0.5, 0, 1)
t = np.clip((X - 0.016) / (0.034 - 0.016), 0, 1); t = t * t * (3 - 2 * t)
alpha = cov * (0.15 + 0.85 * t)
# the brow's own colour, slightly lifted toward a soft brown so the fade does not grey out
bcol = np.where(brow[..., None], a, np.array([0.20, 0.12, 0.08], np.float32))
bcol = np.stack([nd.gaussian_filter(bcol[..., c], 1.0) for c in range(3)], -1)
zone = box & (nd.binary_dilation(brow, iterations=6)) & (wsum > 0.002)
out = a.copy()
out[zone] = (fill * (1 - alpha[..., None]) + bcol * alpha[..., None])[zone]
Image.fromarray((np.clip(out, 0, 1) * 255 + 0.5).astype(np.uint8)).save(T("base_brow.png"))
# normal map (2048): blend the brow zone toward flat tangent-space normal
n = np.asarray(Image.open(T("Image_2.png")).convert("RGB")).astype(np.float32)
zw = nd.gaussian_filter(zone.astype(np.float32), 4)[::2, ::2]
n = n * (1 - 0.9 * zw[..., None]) + np.array([128, 128, 255], np.float32) * 0.9 * zw[..., None]
Image.fromarray(np.clip(n, 0, 255).astype(np.uint8)).save(T("nrm_brow.png"))
print("brow texels", int(brow.sum()), "zone", int(zone.sum()), "inner taper texels", int((brow & (t < 1)).sum()))
