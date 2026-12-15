"""vampwarrior_rig_compose.py (venv python) -- <spec.json> : labelled contact sheets for review.
spec: {"out": png, "title": str, "cell": [w, h], "rows": [{"label": str, "cells": [[path, caption], ...]}], "crop"?: [l, t, r, b] fractions}
"""
import sys, json
from PIL import Image, ImageDraw

sp = json.load(open(sys.argv[1]))
cw, ch = sp.get("cell", [400, 400])
rows = sp["rows"]
ncol = max(len(r["cells"]) for r in rows)
LW = 150 if any(r.get("label") for r in rows) else 0
TH = 30
W = LW + ncol * cw; H = TH + len(rows) * (ch + 18)
img = Image.new("RGB", (W, H), (28, 28, 28))
d = ImageDraw.Draw(img)
d.text((6, 8), sp.get("title", ""), fill=(255, 255, 0))
for ri, r in enumerate(rows):
    y = TH + ri * (ch + 18)
    d.text((6, y + ch // 2), r.get("label", ""), fill=(255, 255, 255))
    for ci, (p, cap) in enumerate(r["cells"]):
        try:
            im = Image.open(p).convert("RGB")
        except Exception:
            continue
        cr = r.get("crop", sp.get("crop"))
        if cr:
            w0, h0 = im.size
            im = im.crop((int(cr[0] * w0), int(cr[1] * h0), int(cr[2] * w0), int(cr[3] * h0)))
        im.thumbnail((cw, ch))
        x = LW + ci * cw
        img.paste(im, (x + (cw - im.size[0]) // 2, y + 16))
        d.text((x + 4, y + 2), cap, fill=(255, 255, 0))
img.save(sp["out"])
print("COMPOSED", sp["out"], img.size)
