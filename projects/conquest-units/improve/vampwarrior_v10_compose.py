"""vampwarrior_v10_compose.py -- <spec.json> (venv python) : side-by-side sheets of render pairs + a per-pair image difference.
spec: {"dir": render dir, "out": abs png prefix, "pairs": [[sceneA, sceneB], ...], "modes": [...], "views": [...], "tile": 500,
       "metrics": abs json | null, "crop_fg": true}
Sheet per (pair, mode): one row per view: A | B | |A-B| x4. Metric: mean abs diff (0-255) over pixels that are foreground in A or B,
and the share of those pixels differing by > 24 levels."""
import sys, json, os, numpy as np
from PIL import Image, ImageDraw
SP = json.load(open(sys.argv[1]))
T = SP.get("tile", 500); M = {}
for a, b in SP["pairs"]:
    for mode in SP["modes"]:
        rows = []
        for v in SP["views"]:
            pa = os.path.join(SP["dir"], "%s_%s_%s.png" % (a, mode, v)); pb = os.path.join(SP["dir"], "%s_%s_%s.png" % (b, mode, v))
            if not (os.path.exists(pa) and os.path.exists(pb)):
                continue
            A = np.asarray(Image.open(pa).convert("RGB")).astype(np.int16); B = np.asarray(Image.open(pb).convert("RGB")).astype(np.int16)
            fg = (A.max(2) > 8) | (B.max(2) > 8)
            d = np.abs(A - B).max(2)
            M["%s|%s|%s|%s" % (a, b, mode, v)] = {"mad": float(d[fg].mean()) if fg.any() else 0.0, "frac_gt24": float((d[fg] > 24).mean()) if fg.any() else 0.0}
            dv = np.clip(d * 4, 0, 255).astype(np.uint8)
            row = Image.new("RGB", (T * 3, T + 18), "black")
            for k, im in enumerate((Image.fromarray(A.astype(np.uint8)), Image.fromarray(B.astype(np.uint8)), Image.fromarray(dv).convert("RGB"))):
                row.paste(im.resize((T, T)), (k * T, 18))
            dr = ImageDraw.Draw(row)
            dr.text((4, 2), "%s | %s | %s" % (a.upper(), mode, v), fill=(255, 255, 0)); dr.text((T + 4, 2), b.upper(), fill=(255, 255, 0))
            dr.text((2 * T + 4, 2), "|diff| x4  mad %.2f  >24: %.2f%%" % (M["%s|%s|%s|%s" % (a, b, mode, v)]["mad"], 100 * M["%s|%s|%s|%s" % (a, b, mode, v)]["frac_gt24"]), fill=(255, 255, 0))
            rows.append(row)
        if rows:
            S = Image.new("RGB", (T * 3, sum(r.height for r in rows)), "black"); y = 0
            for r in rows:
                S.paste(r, (0, y)); y += r.height
            S.save("%s_%s_vs_%s_%s.png" % (SP["out"], a, b, mode))
if SP.get("metrics"):
    json.dump(M, open(SP["metrics"], "w"), indent=1)
for k, v in M.items():
    print(k, "mad %.2f  gt24 %.3f%%" % (v["mad"], 100 * v["frac_gt24"]))
