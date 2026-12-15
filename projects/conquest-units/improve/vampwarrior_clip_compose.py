"""vampwarrior_clip_compose.py (venv python) -- <what> [tag] : review sheets for clips_v1.
  axis  : renders/axis_fix_jump_compare.png (+ axis_fix_walk_compare.png)
  sheet : renders/<clip>_sheet.png from renders/<clip>/sheet_*.png (8 frames x side / 3/4)
"""
import sys, os, json, glob
from PIL import Image, ImageDraw, ImageFont

VW = "C:/Users/kenne/OneDrive/Desktop/git/forge/projects/conquest-units/design/reference/vampwarrior"
CR = VW + "/clips_v1/renders"
what = sys.argv[1]
try:
    FONT = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 22)
    FONT_S = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 17)
except Exception:
    FONT = FONT_S = ImageFont.load_default()


def tile(p, w, h):
    im = Image.open(p).convert("RGB")
    im.thumbnail((w, h))
    return im


def grid(rows, w, h, title, out, rowlab, collab, lab_w=170):
    W = lab_w + w * max(len(r) for r in rows); H = 46 + 30 + h * len(rows)
    S = Image.new("RGB", (W, H), (30, 30, 30)); d = ImageDraw.Draw(S)
    d.text((10, 10), title, fill=(240, 240, 240), font=FONT)
    for ci, c in enumerate(collab):
        d.text((lab_w + ci * w + 8, 50), c, fill=(230, 210, 150), font=FONT_S)
    for ri, r in enumerate(rows):
        d.text((8, 76 + ri * h + h // 2 - 20), rowlab[ri], fill=(230, 230, 230), font=FONT_S)
        for ci, p in enumerate(r):
            if p and os.path.exists(p):
                S.paste(tile(p, w, h), (lab_w + ci * w, 76 + ri * h))
    S.save(out)
    print("WROTE", out, S.size)


if what == "axis":
    A = CR + "/axis"
    keys = ["1_crouch", "2_takeoff", "3_tuck_apex", "4_landing"]
    w, h = 300, 400
    rows, rl = [], []
    for view, vn in (("side", "side"), ("f34", "3/4 front")):
        rows.append([A + "/before_v1_jump_tuck_%s.png" % view] + [A + "/jump_%s_src_%s.png" % (k, view) for k in keys])
        rl.append("source mocap\nskeleton\n(%s)" % vn)
        rows.append([A + "/v1b_localx_jump_tuck_%s.png" % view] + [A + "/jump_%s_rig_%s.png" % (k, view) for k in keys])
        rl.append("rig_v1b\nretargeted\n(%s)" % vn)
    grid(rows, w, h, "Axis fix: CMU 13_19 forward jump retargeted onto rig_v1b. Column 1: BEFORE (rig_v1 jump_tuck hand pose, top) "
         "vs the same numbers about local X on rig_v1b (below)", CR + "/axis_fix_jump_compare.png", rl,
         ["before / local-X pose", "crouch", "takeoff", "tuck / apex", "landing"])
    rows, rl = [], []
    for view, vn in (("side", "side"), ("f34", "3/4 front")):
        rows.append([A + "/walk_%s_src_%s.png" % (k, view) for k in ("1_contact", "2_passing")] +
                    [A + "/walk_%s_rig_%s.png" % (k, view) for k in ("1_contact", "2_passing")])
        rl.append(vn)
    grid(rows, w, h, "Axis fix: CMU 16_15 walk retargeted onto rig_v1b (source | rig)", CR + "/axis_fix_walk_compare.png", rl,
         ["source contact", "source passing", "rig contact", "rig passing"])
elif what == "sheet":
    clip = sys.argv[2]
    D = CR + "/" + clip
    side = sorted(glob.glob(D + "/sheet_side_*.png")); f34 = sorted(glob.glob(D + "/sheet_f34_*.png"))
    front = sorted(glob.glob(D + "/sheet_front_*.png"))
    meta = json.load(open(D + "/sheet_meta.json")) if os.path.exists(D + "/sheet_meta.json") else {}
    w, h = 250, 360
    rows, rl = ([side, front, f34], ["side", "front", "3/4 front"]) if front else ([side, f34], ["side", "3/4 front"])
    grid(rows, w, h, meta.get("title", clip), CR + "/%s_sheet.png" % clip, rl,
         meta.get("labels", ["f%d" % i for i in range(len(side))]), lab_w=110)
elif what == "gif":
    clip = sys.argv[2]
    D = CR + "/" + clip
    side = sorted(glob.glob(D + "/gif_side_*.png")); f34 = sorted(glob.glob(D + "/gif_front_*.png")) or sorted(glob.glob(D + "/gif_f34_*.png"))
    frames = []
    for a, b in zip(side, f34):
        A = Image.open(a).convert("RGB"); Bm = Image.open(b).convert("RGB")
        S = Image.new("RGB", (A.width + Bm.width, A.height)); S.paste(A, (0, 0)); S.paste(Bm, (A.width, 0))
        frames.append(S.quantize(colors=200, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE))
    out = CR + "/%s.gif" % clip
    frames[0].save(out, save_all=True, append_images=frames[1:], duration=33, loop=0, disposal=1)
    print("WROTE", out, len(frames), "frames")
