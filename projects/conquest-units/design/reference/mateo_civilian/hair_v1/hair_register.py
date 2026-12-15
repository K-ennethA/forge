"""Register Astra's on-head hair images back onto the underlay camera frame (uniform scale + shift, found by matching the
skin / neck silhouette below the hair), apply the same transform to the hair-only images, matte them.
python -P hair_register.py <hair_v1_dir> <round_dir> -> <round>/reg_haironly_{front,side_left,side_right,back}.png (RGBA, 1024),
<round>/reg_check.png, <round>/reg.json"""
import sys, os, json, numpy as np
from PIL import Image, ImageOps
from scipy import ndimage as nd
d, r = sys.argv[1], sys.argv[2]; N = 1024
def load(p, size=N): return np.asarray(Image.open(p).convert("RGB").resize((size, size), Image.LANCZOS)).astype(np.float32)
def fg(a, thr=30):
    bg = np.median(np.concatenate([a[:12].reshape(-1, 3), a[:, :12].reshape(-1, 3), a[:, -12:].reshape(-1, 3)]), 0)
    m = np.abs(a - bg).sum(-1) > thr; lab, n = nd.label(m)
    if n > 1: m = lab == (np.bincount(lab.ravel())[1:].argmax() + 1) if False else m
    return m, bg
def warp(a, s, tx, ty, fill):
    h, w = a.shape[:2]; im = Image.fromarray(a.astype(np.uint8)) if a.ndim == 3 else Image.fromarray((a * 255).astype(np.uint8))
    im2 = im.resize((round(w * s), round(h * s)), Image.LANCZOS)
    out = Image.new(im.mode, (N, N), fill); out.paste(im2, (round(tx), round(ty))); return np.asarray(out).astype(np.float32)
res = {}
outs = {}
for v in ("front", "side_left", "back"):
    U = load(os.path.join(d, "underlay", "tex_%s.png" % v)); O = load(os.path.join(r, "onhead_%s.png" % v)); H = load(os.path.join(r, "haironly_%s.png" % v))
    mU, _ = fg(U); mO, bgO = fg(O); hair = O.max(-1) < 70
    skinO = mO & ~nd.binary_dilation(hair, iterations=6)
    hairU_zone = np.zeros_like(mU); hairU_zone[: int(0.55 * N)] = True   # compare only the lower head (jaw, ears, neck)
    tgt = mU & ~hairU_zone
    best = None
    for s in np.arange(0.90, 1.101, 0.01):
        sm = warp(skinO.astype(np.float32), s, 0, 0, 0) > 127 if False else None
        im = Image.fromarray((skinO * 255).astype(np.uint8)); im2 = np.asarray(im.resize((round(N * s), round(N * s)), Image.NEAREST)) > 127
        for ty in range(-60, 61, 3):
            for tx in range(-60, 61, 3):
                ox, oy = round(N * (1 - s) / 2 + tx), round(N * (1 - s) / 2 + ty)
                can = np.zeros((N, N), bool)
                ys0, xs0 = max(oy, 0), max(ox, 0); ys1, xs1 = min(oy + im2.shape[0], N), min(ox + im2.shape[1], N)
                can[ys0:ys1, xs0:xs1] = im2[ys0 - oy:ys1 - oy, xs0 - ox:xs1 - ox]
                c = can & ~hairU_zone; iou = (c & tgt).sum() / max((c | tgt).sum(), 1)
                if best is None or iou > best[0]: best = (iou, s, ox, oy)
    if v == "back" and "front" in res:   # the back shows almost no skin: reuse the front's transform (same generation frame)
        best = (best[0], res["front"]["scale"], res["front"]["ox"], res["front"]["oy"])
    iou, s, ox, oy = best; print(v, "IoU %.3f scale %.2f shift %d %d" % (iou, s, ox, oy), flush=True)
    res[v] = dict(iou=float(iou), scale=float(s), ox=int(ox), oy=int(oy))
    # matte the hair-only image (fg vs its grey) and warp it into the underlay frame
    mH, bgH = fg(H, 24); mH = nd.binary_opening(mH, iterations=1)
    rgba = np.dstack([H, mH * 255.0]).astype(np.uint8)
    im = Image.fromarray(rgba, "RGBA").resize((round(N * s), round(N * s)), Image.LANCZOS)
    out = Image.new("RGBA", (N, N), (128, 128, 128, 0)); out.alpha_composite(im, (ox, oy)) if ox >= 0 and oy >= 0 else out.paste(im, (ox, oy), im)
    outs[v] = out
    # check: hair over underlay
    chk = Image.fromarray(U.astype(np.uint8)).convert("RGBA"); chk.alpha_composite(out); outs[v + "_chk"] = chk.convert("RGB")
def flat(im):  # Pixal3D inputs on flat grey
    g = Image.new("RGBA", im.size, (128, 128, 128, 255)); g.alpha_composite(im); return g.convert("RGB")
for v in ("front", "side_left", "back"): flat(outs[v]).save(os.path.join(r, "reg_haironly_%s.png" % v))
ImageOps.mirror(flat(outs["side_left"])).save(os.path.join(r, "reg_haironly_side_right.png"))
c = Image.new("RGB", (N * 3, N)); [c.paste(outs[v + "_chk"], (i * N, 0)) for i, v in enumerate(("front", "side_left", "back"))]
c.resize((N * 3 // 2, N // 2)).save(os.path.join(r, "reg_check.png"))
json.dump(res, open(os.path.join(r, "reg.json"), "w"), indent=1)
