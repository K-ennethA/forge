# vampwarrior v8 compose (service venv python, PIL): strips + sheet side-by-side + shipped-G4 comparison + pose contact
# sheet from the stills in v8_forms/renders/ (made by vampwarrior_v8_render.py / vampwarrior_v8_deform.py).
#   python vampwarrior_v8_compose.py [shipped_render_dir]
import os, sys, json
import numpy as np
from PIL import Image, ImageDraw
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vampwarrior_v8_cfg as C

R = C.RENDERS
SHIP = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
    os.environ.get("TEMP", ""), "claude", "C--Users-kenne-OneDrive-Desktop-git-forge",
    "6cf4305c-aefd-45f5-a14b-df8f175d0fec", "scratchpad", "R4", "regress", "r_shipped")


def label(im, txt):
    d = ImageDraw.Draw(im); d.rectangle([0, 0, 8 * len(txt) + 10, 18], fill=(0, 0, 0)); d.text((5, 3), txt, fill=(255, 255, 255))
    return im


def strip(files, out, labels=None, h=900):
    ims = []
    for k, f in enumerate(files):
        im = Image.open(f).convert("RGB")
        im = im.resize((int(im.width * h / im.height), h))
        ims.append(label(im, labels[k]) if labels else im)
    W = sum(i.width for i in ims)
    c = Image.new("RGB", (W, h), (40, 40, 40)); x = 0
    for i in ims:
        c.paste(i, (x, 0)); x += i.width
    c.save(out)
    return out


def fig_crop(im, bg_tol=14):
    a = np.asarray(im.convert("RGB")).astype(int)
    bg = a[2, 2]
    m = np.abs(a - bg).max(2) > bg_tol
    ys, xs = np.nonzero(m)
    return im.crop((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))


V4 = ["front", "side", "back", "q34"]
for mode in ("clay", "flat"):
    strip([os.path.join(R, "v8_%s_%s.png" % (mode, v)) for v in V4], os.path.join(R, "v8_%s_views.png" % mode),
          ["%s %s" % (mode, v) for v in V4])
strip([os.path.join(R, "v8_wire_%s.png" % v) for v in ("front", "q34")], os.path.join(R, "v8_wire_views.png"),
      ["wire front", "wire 3/4"])
strip([os.path.join(R, "v8_clay_neck_%s.png" % v) for v in ("front", "side", "back", "q34")],
      os.path.join(R, "v8_neck_closeups.png"), ["neck front", "neck side", "neck back", "neck 3/4"], h=700)

strip([os.path.join(R, "v8_nocollar_clay_neck_%s.png" % v) for v in ("front", "side", "back", "q34")],
      os.path.join(R, "v8_neck_join_collar_hidden.png"), ["neck join (collar hidden) " + v for v in ("front", "side", "back", "3/4")], h=700)

# ---- sheet side-by-side: each sheet view next to the build's view, both scaled to the same figure height
sheet = Image.open(C.SHEET).convert("RGB")
SV = {"front": (30, 100, 440, 908), "back": (444, 108, 754, 908), "side": (810, 110, 1022, 902)}
FH = 800
cols = []
for v in ("front", "back", "side"):
    s_ = sheet.crop(SV[v]); s_ = s_.resize((int(s_.width * FH / s_.height), FH))
    b_ = fig_crop(Image.open(os.path.join(R, "v8_flat_%s.png" % v)))
    b_ = b_.resize((int(b_.width * FH / b_.height), FH))
    if v == "side":                      # the sheet side faces image left = her left profile mirrored? keep as rendered
        pass
    cols += [label(s_, "SHEET " + v), label(b_, "v8 " + v)]
W = sum(c.width for c in cols) + 10 * len(cols)
c = Image.new("RGB", (W, FH), (39, 39, 38)); x = 0
for im in cols:
    c.paste(im, (x, 0)); x += im.width + 10
c.save(os.path.join(R, "v8_vs_sheet.png"))

# ---- the shipped G4 vs v8 (whole model, same height)
pairs = [("v_front.png", "v8_flat_front.png", "front"), ("v_side.png", "v8_flat_side.png", "side"),
         ("v_back.png", "v8_flat_back.png", "back"), ("v_threequarter.png", "v8_flat_q34.png", "3/4")]
cols = []
for s, n, v in pairs:
    ps = os.path.join(SHIP, s)
    if not os.path.exists(ps):
        continue
    a_ = fig_crop(Image.open(ps)); a_ = a_.resize((int(a_.width * FH / a_.height), FH))
    b_ = fig_crop(Image.open(os.path.join(R, n))); b_ = b_.resize((int(b_.width * FH / b_.height), FH))
    cols += [label(a_, "SHIPPED G4 " + v), label(b_, "v8 " + v)]
if cols:
    W = sum(c.width for c in cols) + 10 * len(cols)
    c = Image.new("RGB", (W, FH), (30, 30, 30)); x = 0
    for im in cols:
        c.paste(im, (x, 0)); x += im.width + 10
    c.save(os.path.join(R, "v8_vs_shipped_G4.png"))

# ---- pose contact sheet (clay)
D = os.path.join(R, "deform")
poses = ["rest", "arms_overhead", "spell_thrust", "elbow_120", "wrist_twist_60", "torso_twist_30", "run_knee_90",
         "head_turn_60"]
tiles = []
for p in poses:
    for v in ("front", "q34"):
        f = os.path.join(D, "pose_%s_%s.png" % (p, v))
        if os.path.exists(f):
            tiles.append(label(Image.open(f).convert("RGB").resize((350, 450)), "%s %s" % (p, v)))
if tiles:
    cw = 8
    rows = (len(tiles) + cw - 1) // cw
    c = Image.new("RGB", (350 * cw, 450 * rows), (40, 40, 40))
    for k, t in enumerate(tiles):
        c.paste(t, ((k % cw) * 350, (k // cw) * 450))
    c.save(os.path.join(R, "v8_pose_contact_sheet.png"))
print("COMPOSE done", R)
