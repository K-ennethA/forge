"""vampwarrior_v10_review.py -- <spec.json> (venv python) : labelled review sheets from the v10 renders (for Codex + the artist).
spec: {"dir": render dir, "out_dir": abs, "tile": 360,
       "sheets": {"name": {"views": [...], "cols": [[scene, mode, label], ...]}}}
One row per view, one column per (scene, mode); a label strip on every tile."""
import sys, json, os
from PIL import Image, ImageDraw
SP = json.load(open(sys.argv[1])); T = SP.get("tile", 360); os.makedirs(SP["out_dir"], exist_ok=True)
for name, sh in SP["sheets"].items():
    V, Cs = sh["views"], sh["cols"]
    S = Image.new("RGB", (T * len(Cs), T * len(V)), (0, 0, 0)); d = ImageDraw.Draw(S)
    for r, v in enumerate(V):
        for c, (scene, mode, label) in enumerate(Cs):
            p = os.path.join(SP["dir"], "%s_%s_%s.png" % (scene, mode, v))
            if os.path.exists(p):
                S.paste(Image.open(p).convert("RGB").resize((T, T), Image.LANCZOS), (c * T, r * T))
            d.rectangle([c * T, r * T, c * T + T - 1, r * T + 15], fill=(0, 0, 0))
            d.text((c * T + 4, r * T + 2), "%s | %s" % (label, v), fill=(255, 255, 0))
            d.line([c * T, r * T, c * T, r * T + T], fill=(60, 60, 60))
    out = os.path.join(SP["out_dir"], name + ".png"); S.save(out); print("sheet", out, S.size)
