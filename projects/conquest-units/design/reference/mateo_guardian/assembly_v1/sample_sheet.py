"""Target colours from the sheet's drawn surfaces: per class an HSV window + a sheet region, flat-fill pixels only
(local gradient low, away from ink), median. python -P sample_sheet.py -> sheet_colours.json + sheet_classes.png."""
import json, numpy as np
from PIL import Image, ImageFilter
im = Image.open("../../mateo_guardian-character-sheet.png").convert("RGB"); A = np.asarray(im).astype(np.float32) / 255
mx = A.max(2); mn = A.min(2); d = mx - mn; S = np.where(mx > 0, d / np.maximum(mx, 1e-6), 0)
r, g, b = A[..., 0], A[..., 1], A[..., 2]; H = np.zeros_like(mx); m = d > 1e-6
hr = (mx == r) & m; hg = (mx == g) & m & ~hr; hb = m & ~hr & ~hg
H[hr] = ((g - b)[hr] / d[hr]) % 6; H[hg] = (b - r)[hg] / d[hg] + 2; H[hb] = (r - g)[hb] / d[hb] + 4; H *= 60
L = np.asarray(im.convert("L"), np.float32); gx = np.abs(np.asarray(Image.fromarray(L.astype(np.uint8)).filter(ImageFilter.FIND_EDGES), np.float32))
flat = np.asarray(Image.fromarray((gx < 12).astype(np.uint8) * 255).filter(ImageFilter.MinFilter(5))) > 0
bg = (np.abs(A - np.array([126, 125, 125]) / 255).max(2) < 0.06)
Y, X = np.mgrid[0:A.shape[0], 0:A.shape[1]]
def front(y0, y1): return (Y >= y0) & (Y < y1) & (X > 60) & (X < 560)
def anyv(y0, y1): return (Y >= y0) & (Y < y1)
C = {  # name: (hue lo, hi, sat lo, val lo, val hi, region)
 "gold": (35, 52, 0.55, 0.55, 1.0, anyv(300, 860)),
 "helm_gold": (35, 52, 0.55, 0.55, 1.0, anyv(20, 200)),
 "suit_teal": (175, 200, 0.35, 0.12, 0.24, anyv(300, 860)),
 "armour_teal_light": (175, 200, 0.45, 0.24, 0.40, anyv(200, 860)),
 "gem_green": (135, 160, 0.6, 0.45, 1.0, front(250, 400) & (np.abs(X - 312) < 30)),
 "knee_inset": (170, 200, 0.4, 0.2, 0.5, front(570, 630)),
 "tail": (130, 165, 0.5, 0.4, 1.0, ((X > 360) & (X < 470) & (Y > 160) & (Y < 320)) | ((X > 880) & (X < 1030) & (Y > 160) & (Y < 470)) | ((X > 1310) & (X < 1470) & (Y > 180) & (Y < 480))),
 "lens": (120, 160, 0.4, 0.6, 1.0, front(120, 160)),
 "brow_gem": (120, 180, 0.4, 0.3, 1.0, front(80, 120) & (np.abs(X - 312) < 18)),
 "feather": (160, 195, 0.4, 0.35, 1.0, front(30, 250) & (X > 375)),
 "disc_turq": (140, 190, 0.3, 0.25, 1.0, front(150, 230) & (X > 350) & (X < 395)),
 "black": (0, 360, 0.0, 0.0, 0.17, front(420, 520) & ((X < 130) | (X > 490))),
 "mask_black": (0, 360, 0.0, 0.0, 0.17, front(125, 170) & (np.abs(X - 312) < 45)),
 "skin": (15, 35, 0.4, 0.35, 0.75, front(170, 230)),
 "hair": (0, 360, 0.0, 0.0, 0.14, anyv(20, 120) & (X > 1380) & (X < 1540)),
 "ear_inner": (15, 40, 0.3, 0.2, 0.55, front(40, 110) & ((np.abs(X - 255) < 20) | (np.abs(X - 368) < 20))),
}
out = {}; vis = np.zeros_like(A)
for n, (h0, h1, s0, v0, v1, reg) in C.items():
    mk = reg & ~bg & (flat | (n in ("feather", "disc_turq", "brow_gem", "lens"))) & (H >= h0) & (H <= h1) & (S >= s0) & (mx >= v0) & (mx <= v1)
    if mk.sum() < 10: out[n] = None; print(n, "NONE"); continue
    px = (A[mk] * 255); med = np.median(px, 0).round().astype(int).tolist()
    out[n] = {"rgb": med, "hex": "#%02X%02X%02X" % tuple(med), "n": int(mk.sum()), "p25": np.percentile(px, 25, 0).round().astype(int).tolist(), "p75": np.percentile(px, 75, 0).round().astype(int).tolist()}
    vis[mk] = A[mk]; print(n, out[n])
json.dump(out, open("sheet_colours.json", "w"), indent=1)
Image.fromarray((vis * 255).astype(np.uint8)).save("sheet_classes.png")
