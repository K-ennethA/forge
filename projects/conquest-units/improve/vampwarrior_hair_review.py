"""vampwarrior_hair_review.py <render_dir> <out_png> [title]
Compose the hair-on-model review sheet: row 1 = the sheet's FRONT / BACK / SIDE figures + face panel (crops of the artist
sheet), row 2 = textured renders (front, back, side_left, 3/4, head close-up), row 3 = the same in clay.
Expects <render_dir>/{tex,clay}_{front,back,side_left,q34,head}.png (vampwarrior_hair_render.py)."""
import sys, os
from PIL import Image, ImageDraw
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vampwarrior_hair_common import *

rd, outp = sys.argv[1], sys.argv[2]; title = sys.argv[3] if len(sys.argv) > 3 else ""
CW, CH = 400, 600
sheet = Image.open(SHEET).convert("RGB")
crops = [("sheet FRONT", (30, 90, 420, 930)), ("sheet BACK", (420, 90, 760, 930)), ("sheet SIDE", (760, 90, 1060, 930)),
         ("sheet face", (1225, 268, 1478, 522))]


def fit(im, w, h, bg=(40, 40, 40)):
    im = im.copy(); im.thumbnail((w, h), Image.LANCZOS)
    c = Image.new("RGB", (w, h), bg); c.paste(im, ((w - im.width) // 2, (h - im.height) // 2)); return c


views = ["front", "back", "side_left", "q34", "head"]
W = CW * 5; H = CH * 3 + 40
S = Image.new("RGB", (W, H), (30, 30, 30)); d = ImageDraw.Draw(S)
d.text((8, 8), title, fill=(255, 255, 120))
for k, (lab, box) in enumerate(crops):
    S.paste(fit(sheet.crop(box), CW, CH), (k * CW, 40)); d.text((k * CW + 6, 44), lab, fill=(255, 255, 0))
for r, mode in enumerate(("tex", "clay")):
    for k, v in enumerate(views):
        p = os.path.join(rd, "%s_%s.png" % (mode, v))
        if os.path.exists(p):
            S.paste(fit(Image.open(p).convert("RGB"), CW, CH), (k * CW, 40 + CH * (r + 1)))
        d.text((k * CW + 6, 44 + CH * (r + 1)), "%s %s" % (mode, v), fill=(255, 255, 0))
S.save(outp)
print("REVIEW", outp, S.size)
