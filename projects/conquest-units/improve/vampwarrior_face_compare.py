# vampwarrior face v3: review boards (service venv). The sheet face panel (head-only crop) scaled to the render's pupil
# spacing, aligned on the pupil row, plus its mirror; guide rows at the pupil / mouth / chin of the sheet.
#   python vampwarrior_face_compare.py <render_dir> <tag> <out_dir>
import sys, os, json
from PIL import Image, ImageDraw, ImageOps
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vampwarrior_face_cfg as C
d, tag, out = sys.argv[1:4]
os.makedirs(out, exist_ok=True)
RES, SCL = 900, 2.35                       # render res / ortho scale (pupil spacings) of the "face" frame
sp_px = RES / SCL; pupil_row = RES / 2 - 0.55 * sp_px
panel = Image.open(os.path.join(C.OUT, "ref", "sheet_face_panel.png")).convert("RGB")
PUP = ((92, 86), (162, 84)); MOUTH_ROW, CHIN_ROW = 146, 193     # panel px (measured, face_v3/ref)
k = sp_px / (PUP[1][0] - PUP[0][0])
big = panel.resize((int(panel.width * k), int(panel.height * k)), Image.LANCZOS)
cx = 0.5 * (PUP[0][0] + PUP[1][0]) * k; cy = 0.5 * (PUP[0][1] + PUP[1][1]) * k
ref = Image.new("RGB", (RES, RES), (40, 40, 42))
ref.paste(big, (int(RES / 2 - cx), int(pupil_row - cy)))
rows = [pupil_row, pupil_row + (MOUTH_ROW - 85) * k, pupil_row + (CHIN_ROW - 85) * k]


def board(names, fn):
    ims = [("sheet panel", ref), ("sheet mirrored", ImageOps.mirror(ref))]
    ims += [(n, Image.open(os.path.join(d, "%s_%s.png" % (tag, n))).convert("RGB")) for n in names]
    W = Image.new("RGB", (RES * len(ims), RES + 30), (18, 18, 20)); dr = ImageDraw.Draw(W)
    for i, (n, im) in enumerate(ims):
        W.paste(im.resize((RES, RES)), (i * RES, 30)); dr.text((i * RES + 6, 8), n, fill=(240, 220, 120))
    for r in rows:
        dr.line([(0, 30 + r), (W.width, 30 + r)], fill=(0, 200, 220), width=1)
    W.resize((W.width // 2, W.height // 2), Image.LANCZOS).save(os.path.join(out, fn))


board(["tface", "cface"], "compare_face.png")
board(["blink_t", "blink_c", "jaw_t", "jaw_c"], "compare_poses.png")
# turnaround board (head frame)
ims = [Image.open(os.path.join(d, "%s_%s.png" % (tag, n))).convert("RGB") for n in ("t0", "t35", "t90", "c0", "c35", "c90")]
W = Image.new("RGB", (RES * 3, RES * 2), (18, 18, 20))
for i, im in enumerate(ims):
    W.paste(im.resize((RES, RES)), ((i % 3) * RES, (i // 3) * RES))
W.resize((W.width // 2, W.height // 2), Image.LANCZOS).save(os.path.join(out, "turnaround.png"))
print("boards", out)
