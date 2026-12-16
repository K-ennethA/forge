"""short_post.py (service python): the illustrated finish on short_shot.py frames, then the video.

    python -P short_post.py <style.json> <shot.json> <frames_dir> [--video <out.mp4 via blender>] [--hold 2]

Per frame f_####.png (+ f_####_mask.png): mask ink for the head (as humanoid_toon_post.py), a soft bloom on the
glowing greens (bright, saturated green texels blurred and added), the shot's "flash" key (fade to the glow colour),
paper grain + print tint (fixed seed: the paper does not crawl). Writes p_####.png. --hold N repeats each rendered
frame N times in the numbering (frames rendered on twos -> p_0001, p_0002 from f_0001).
"""
import sys, json, os, glob
import numpy as np
from PIL import Image, ImageFilter

ST = json.load(open(sys.argv[1])); SH = json.load(open(sys.argv[2])); D = sys.argv[3]; a = sys.argv[4:]
PO = ST.get("post", {}); FX = SH.get("post", {})
ink = np.array([int(ST["ink"]["color"][i:i + 2], 16) for i in (1, 3, 5)], np.float32)
hold = int(a[a.index("--hold") + 1]) if "--hold" in a else 1


def curve(key, f):
    k = FX.get(key, [[1, 0]])
    if f <= k[0][0]:
        return k[0][1]
    for (f0, v0), (f1, v1) in zip(k, k[1:]):
        if f <= f1:
            u = (f - f0) / max(f1 - f0, 1e-6); u = u * u * (3 - 2 * u); return v0 + (v1 - v0) * u
    return k[-1][1]


paper = None
for fp in sorted(glob.glob(os.path.join(D, "f_[0-9][0-9][0-9][0-9].png"))):
    f = int(os.path.basename(fp)[2:6])
    im = np.asarray(Image.open(fp).convert("RGB"), np.float32); H, W = im.shape[:2]
    mp = fp[:-4] + "_mask.png"
    if os.path.exists(mp):
        m = Image.open(mp).convert("L").point(lambda v: 255 if v > 127 else 0)
        c = int(PO.get("close_px", 2)) * 2 + 1
        m = m.filter(ImageFilter.MaxFilter(c)).filter(ImageFilter.MinFilter(c))
        k = int(PO.get("mask_ink_px", 2)) * 2 + 1
        inner = np.asarray(m.filter(ImageFilter.MinFilter(k))) > 127
        band = (np.asarray(m) > 127) & ~inner
        soft = np.asarray(Image.fromarray((band * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.6)), np.float32)[..., None] / 255
        im = im * (1 - soft) + ink * soft
    # bloom on glowing greens
    r, g, b = im[..., 0], im[..., 1], im[..., 2]
    hot = np.clip((g - np.maximum(r, b) - 40) / 80, 0, 1) * np.clip((g - 150) / 80, 0, 1)
    if hot.max() > 0:
        src = Image.fromarray((im * hot[..., None]).clip(0, 255).astype(np.uint8))
        bl = np.asarray(src.filter(ImageFilter.GaussianBlur(FX.get("bloom_px", 9))), np.float32)
        im = im + bl * FX.get("bloom", 0.9)
    fl = curve("flash", f)
    if fl > 0:
        col = np.array(FX.get("flash_color", [210, 255, 225]), np.float32)
        im = im * (1 - fl) + col * fl
    if paper is None:
        rng = np.random.default_rng(7); gr = PO.get("grain", 0.03)
        fine = rng.normal(0, 1, (H, W)).astype(np.float32)
        blot = np.asarray(Image.fromarray(((rng.random((H // 16 + 1, W // 16 + 1)) * 255).astype(np.uint8))).resize((W, H), Image.BICUBIC), np.float32) / 255 - 0.5
        paper = (1 + gr * (0.5 * fine + PO.get("blot", 0.6) * blot))[..., None] * np.array(PO.get("tint", [1.0, 0.985, 0.95]), np.float32)
    im = np.clip(im * paper, 0, 255).round().astype(np.uint8)
    for h in range(hold):
        Image.fromarray(im).save(os.path.join(D, "p_%04d.png" % (f + h)))
print("POST done", D)
