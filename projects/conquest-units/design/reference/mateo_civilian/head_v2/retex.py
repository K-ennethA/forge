"""Light texture pass on g3 (Astra 2026-12-15): skin salmon -> warm brown, irises copper -> warm dark brown, brows softer + matte.
python -P retex.py <dir>; writes tex/base_fix.png, tex/mr_fix.png. Shape untouched."""
import sys, os, numpy as np
from PIL import Image
from scipy import ndimage as nd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from hsvlib import rgb2hsv, hsv2rgb
d = sys.argv[1]; T = lambda n: os.path.join(d, "tex", n)
a = np.asarray(Image.open(T("Image_0.png")).convert("RGB")).astype(np.float32) / 255
mr = np.asarray(Image.open(T("Image_1.png")).convert("RGB")).copy()
eye = np.load(T("mask_eye.npy")) > 0; brow = np.load(T("mask_brow.npy")) > 0
hsv = rgb2hsv(a); h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
# 1 skin: hue 15deg -> ~22deg, a touch less saturation; weight fades out for dark / grey / off-hue texels
w = np.clip((s - 0.30) / 0.2, 0, 1) * np.clip((v - 0.30) / 0.15, 0, 1) * (np.abs(h - 0.045) < 0.035)
iris = eye & (s > 0.55) & (v < 0.58) & (v > 0.12) & (h < 0.09)
iris = nd.binary_opening(iris, iterations=1)
w = w * ~iris
hsv[..., 0] = h + w * 0.012; hsv[..., 1] = s * (1 + 0.02 * w); hsv[..., 2] = v * (1 - 0.15 * w)
# 2 irises: warm dark brown (H ~25deg, S 0.65, darker)
hi = hsv[iris]; hi[:, 0] = 0.07; hi[:, 1] = np.minimum(hi[:, 1], 0.68); hi[:, 2] = hi[:, 2] * 0.62; hsv[iris] = hi
out = hsv2rgb(hsv)
# 3 brows: dark texels in the brow region -> brown-black (not pure black), edges feathered, matte
bd = brow & (v < 0.38)
soft = nd.gaussian_filter(bd.astype(np.float32), 2.0) * brow
blur = np.stack([nd.gaussian_filter(out[..., c], 2.0) for c in range(3)], -1)
ring = (soft > 0.02) & (soft < 0.98)
out[ring] = out[ring] * 0.4 + blur[ring] * 0.6
tint = np.array([0.20, 0.12, 0.08], np.float32)
out[bd] = out[bd] * 0.55 + tint * 0.45
mr[..., 1] = np.where(soft > 0.05, np.maximum(mr[..., 1], (200 + 50 * soft).astype(np.uint8)), mr[..., 1])  # glTF G = roughness
Image.fromarray((np.clip(out, 0, 1) * 255 + 0.5).astype(np.uint8)).save(T("base_fix.png"))
Image.fromarray(mr).save(T("mr_fix.png"))
print("skin texels", int((w > 0.5).sum()), "iris texels", int(iris.sum()), "brow texels", int(bd.sum()))
