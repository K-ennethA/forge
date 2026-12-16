"""Guardian body colour correction (service python -P palette.py). s11 base colour -> sheet targets (sheet_colours.json),
per rule an HSV window (soft) on the body's UV region (faces below the collar); Lab shift of the rule mean onto the
target, the spread kept by `detail` (the painted light/dark variation). Also writes an authored metal/rough map
(glTF: G = roughness, B = metallic) from the same rule weights so gold / gems / armour / suit separate in the light.
Out: tex/gd_body_base.png, tex/gd_body_mr.png, palette_report.json, palette_masks.png."""
import json, numpy as np
from PIL import Image, ImageDraw
Image.MAX_IMAGE_PIXELS = None
src = np.asarray(Image.open("tex/s11_Image_0.png").convert("RGB"), np.float32) / 255; S = src.shape[0]
d = np.load("tex/s11_uvtris.npz"); uv = d["uv"]; cen = d["cen"]
reg = Image.new("L", (S, S), 0); dr = ImageDraw.Draw(reg)
for t, c in zip(uv, cen):
    dr.polygon([(u * S, (1 - v) * S) for u, v in t], fill=1 if c[2] > 1.24 else (3 if (c[1] > 0.03 and c[2] > 0.82) else 2))
regA = np.asarray(reg); body = (regA >= 2).astype(np.float32); notail = (regA == 2).astype(np.float32)   # 3 = the old tail (deleted)
def srgb2lin(c): return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
def lin2srgb(c): c = np.clip(c, 0, 1); return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)
M_ = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]], np.float32); WP = np.array([0.95047, 1.0, 1.08883], np.float32)
def rgb2lab(rgb):
    xyz = srgb2lin(rgb) @ M_.T / WP; f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1).astype(np.float32)
def lab2rgb(lab):
    fy = (lab[..., 0] + 16) / 116; fx = fy + lab[..., 1] / 500; fz = fy - lab[..., 2] / 200; f = np.stack([fx, fy, fz], -1)
    xyz = np.where(f ** 3 > 0.008856, f ** 3, (f - 16 / 116) / 7.787) * WP; return lin2srgb(xyz @ np.linalg.inv(M_).T)
mx = src.max(-1); mn = src.min(-1); dd = mx - mn; Sat = np.where(mx > 0, dd / np.maximum(mx, 1e-6), 0)
r, g, b = src[..., 0], src[..., 1], src[..., 2]; H = np.zeros_like(mx); m = dd > 1e-6
hr = (mx == r) & m; hg = (mx == g) & m & ~hr; hb = m & ~hr & ~hg
H[hr] = ((g - b)[hr] / dd[hr]) % 6; H[hg] = (b - r)[hg] / dd[hg] + 2; H[hb] = (r - g)[hb] / dd[hb] + 4; H *= 60
def win(x, lo, hi, soft): return np.clip((x - (lo - soft)) / soft, 0, 1) * np.clip(((hi + soft) - x) / soft, 0, 1)
SC = json.load(open("sheet_colours.json"))
def hexrgb(h): return np.array([int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)], np.float32)
# name, hue lo/hi, sat lo/hi, val lo/hi, target hex, detail, (roughness, metallic)
RULES = [
 ("gems", 135, 200, 0.35, 1.0, 0.45, 1.0, SC["gem_green"]["hex"], 0.55, (0.18, 0.0)),
 ("green_lines", 95, 135, 0.30, 1.0, 0.18, 1.0, "#2E7D4F", 0.8, (0.5, 0.0)),
 ("gold", 28, 80, 0.30, 1.0, 0.28, 1.0, SC["gold"]["hex"], 0.40, (0.50, 0.75)),
 ("teal", 168, 212, 0.25, 1.0, 0.115, 0.45, "#0C383B", 0.50, (0.62, 0.05)),
 ("dark", 150, 260, 0.0, 1.0, 0.0, 0.125, "#0D2729", 0.8, (0.72, 0.0)),
]
lab = rgb2lab(src); out = src.copy(); claimed = np.zeros((S, S), np.float32)
rough = np.full((S, S), 0.6, np.float32); metal = np.zeros((S, S), np.float32); rep = {}; tiles = []
for name, h0, h1, s0, s1, v0, v1, tgt, det, (ro, me) in RULES:
    w = (notail if name == "gems" else body) * win(H, h0, h1, 8) * win(Sat, s0, s1, 0.05) * win(mx, v0, v1, 0.03) * (1 - claimed)
    if w.sum() < 50: rep[name] = "none"; continue
    mean = (lab * w[..., None]).sum((0, 1)) / w.sum(); t = rgb2lab(hexrgb(tgt))
    new = lab2rgb(t + (lab - mean) * det).astype(np.float32)
    out = out * (1 - w[..., None]) + new * w[..., None]; claimed = np.maximum(claimed, w)
    rough = rough * (1 - w) + ro * w; metal = metal * (1 - w) + me * w
    rep[name] = {"texels": int((w > 0.5).sum()), "src_mean": "#%02X%02X%02X" % tuple((lab2rgb(mean) * 255).round().astype(int)), "target": tgt}
    tiles.append((name, Image.fromarray((w * 255).astype(np.uint8)).resize((512, 512))))
    del new
Image.fromarray((np.clip(out, 0, 1) * 255).round().astype(np.uint8)).save("tex/gd_body_base.png")
mr = np.stack([np.zeros_like(rough), rough, metal], -1)
Image.fromarray((mr * 255).round().astype(np.uint8)).save("tex/gd_body_mr.png")
sh = Image.new("L", (512 * len(tiles), 530))
for i, (n, t) in enumerate(tiles): sh.paste(t, (512 * i, 18)); ImageDraw.Draw(sh).text((512 * i + 4, 2), n, fill=255)
sh.save("palette_masks.png"); json.dump(rep, open("palette_report.json", "w"), indent=1); print(json.dumps(rep))
