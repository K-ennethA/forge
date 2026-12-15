"""vampwarrior_v10b_compose.py -- <spec.json> (venv python) : BEFORE (v10) vs AFTER (v10b) sheets for the artist + per-view diff metrics.
spec: {"dir": render dir, "sheets": [{"out", "views": [...], "cols": [[scene, mode, label], ...], "tile": 520, "crop": "fg"|"none"}],
       "metrics": {"pairs": [[a, b]], "modes": [...], "views": [...], "out": json}}"""
import sys, os, json, numpy as np
from PIL import Image, ImageDraw
SP = json.load(open(sys.argv[1])); D = SP["dir"]


def im(scene, mode, view):
    return Image.open(os.path.join(D, "%s_%s_%s.png" % (scene, mode, view))).convert("RGB")


for sh in SP["sheets"]:
    T = sh.get("tile", 520); rows = []
    for v in sh["views"]:
        ims = [im(s, m, v) for s, m, _ in sh["cols"]]
        if sh.get("crop") == "fg":
            A = np.zeros(ims[0].size[::-1], bool)
            for x in ims:
                A |= np.asarray(x).max(2) > 12
            ys, xs = np.nonzero(A); m = 20
            y0, y1, x0, x1 = max(ys.min() - m, 0), min(ys.max() + m, A.shape[0]), max(xs.min() - m, 0), min(xs.max() + m, A.shape[1])
            h = y1 - y0; w = x1 - x0; s_ = max(h, w); cx = (x0 + x1) // 2; cy = (y0 + y1) // 2
            box = (cx - s_ // 2, cy - s_ // 2, cx - s_ // 2 + s_, cy - s_ // 2 + s_)
            ims = [x.crop(box) for x in ims]
        row = Image.new("RGB", (T * len(ims), T + 20), "black"); dr = ImageDraw.Draw(row)
        for k, (x, (_, _, lab)) in enumerate(zip(ims, sh["cols"])):
            row.paste(x.resize((T, T), Image.LANCZOS), (k * T, 20)); dr.text((k * T + 6, 4), "%s | %s" % (lab, v), fill=(255, 255, 0))
        rows.append(row)
    S = Image.new("RGB", (rows[0].width, sum(r.height for r in rows)), "black"); y = 0
    for r in rows:
        S.paste(r, (0, y)); y += r.height
    S.save(sh["out"]); print("sheet", sh["out"], S.size)
if SP.get("metrics"):
    M = {}; mt = SP["metrics"]
    for a, b in mt["pairs"]:
        for mode in mt["modes"]:
            for v in mt["views"]:
                A = np.asarray(im(a, mode, v)).astype(np.int16); B = np.asarray(im(b, mode, v)).astype(np.int16)
                fg = (A.max(2) > 8) | (B.max(2) > 8); d = np.abs(A - B).max(2)
                M["%s|%s|%s|%s" % (a, b, mode, v)] = {"mad": round(float(d[fg].mean()), 3), "frac_gt24": round(float((d[fg] > 24).mean()), 5),
                                                      "px_gt24": int((d > 24).sum())}
    json.dump(M, open(mt["out"], "w"), indent=1); print("metrics", len(M))
