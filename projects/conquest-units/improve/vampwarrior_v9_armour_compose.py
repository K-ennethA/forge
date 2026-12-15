# vampwarrior v9 armour proof compose (service venv python, PIL): sheet crop | v8 | v9 comparison sheets per proof
# piece (clay + flat), full-view strips, the shipped-G4 comparison, posed close-ups v8 vs v9, and the deformation
# table per piece group vs v8 (vampwarrior_v8_deform.json vs vampwarrior_v9_deform.json).
#   python vampwarrior_v9_armour_compose.py [shipped_G4_png]
import os, sys, json
import numpy as np
from PIL import Image, ImageDraw
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vampwarrior_v9_armour_cfg as C

R = C.RENDERS; CL = os.path.join(R, "close"); V8C = os.path.join(R, "v8close"); PO = os.path.join(R, "poses")
CMP = os.path.join(R, "compare"); os.makedirs(CMP, exist_ok=True)
SHIP = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
    os.environ.get("TEMP", ""), "claude", "C--Users-kenne-OneDrive-Desktop-git-forge",
    "6cf4305c-aefd-45f5-a14b-df8f175d0fec", "scratchpad", "session_review", "img", "00_shipped_G4_front_idle.png")
sheet = Image.open(C.SHEET).convert("RGB")


def label(im, txt):
    d = ImageDraw.Draw(im); d.rectangle([0, 0, 7 * len(txt) + 10, 18], fill=(0, 0, 0)); d.text((5, 3), txt, fill=(255, 255, 255))
    return im


def fit(im, h):
    return im.resize((max(1, int(im.width * h / im.height)), h), Image.LANCZOS)


def row(ims, labels, h=600, out=None):
    ims = [label(fit(i.convert("RGB"), h), l) for i, l in zip(ims, labels)]
    c = Image.new("RGB", (sum(i.width for i in ims) + 6 * (len(ims) - 1), h), (30, 30, 30)); x = 0
    for i in ims:
        c.paste(i, (x, 0)); x += i.width + 6
    if out:
        c.save(out)
    return c


def stack(rows, out):
    W = max(r.width for r in rows); H = sum(r.height for r in rows) + 6 * (len(rows) - 1)
    c = Image.new("RGB", (W, H), (30, 30, 30)); y = 0
    for r in rows:
        c.paste(r, (0, y)); y += r.height + 6
    c.save(out)
    return out


CROPS = {"chest": [(140, 190, 280, 360, "sheet front chest"), (820, 190, 920, 370, "sheet side chest")],
         "gauntlet": [(30, 200, 170, 330, "sheet her right forearm"), (255, 280, 335, 480, "sheet her left forearm"),
                      (800, 330, 870, 480, "sheet side forearm")],
         "boot": [(225, 460, 320, 910, "sheet front boot"), (820, 470, 930, 910, "sheet side boot")]}
SHOTS = {"chest": ["chest_front", "chest_q34", "chest_side", "chest_low"], "gauntlet": ["gauntlet_out", "gauntlet_front"],
         "boot": ["boot_front", "boot_side", "boot_q34", "knee_q34", "foot_q34"]}
made = []
for piece, shots in SHOTS.items():
    sc = [sheet.crop(c[:4]) for c in CROPS[piece]]
    rows = [row(sc, [c[4] for c in CROPS[piece]], 520)]
    for mode in ("clay", "flat"):
        for ver, d in (("v8", V8C), ("v9", CL)):
            fs = [os.path.join(d, "%s_%s_%s.png" % (ver, mode, k)) for k in shots]
            rows.append(row([Image.open(f) for f in fs], ["%s %s %s" % (ver, mode, k) for k in shots], 520))
    out = os.path.join(CMP, "cmp_%s.png" % piece)
    stack(rows, out); made.append(out)

# full views: sheet | v8 flat | v9 flat ; v9 clay strip ; shipped G4 vs v9
SV = {"front": (30, 100, 440, 908), "back": (444, 108, 754, 908), "side": (810, 110, 1022, 902)}
v8r = os.path.join(C.V8, "renders")


def figcrop(im, tol=14):
    a = np.asarray(im.convert("RGB")).astype(int); bg = a[2, 2]
    m = np.abs(a - bg).max(2) > tol; ys, xs = np.nonzero(m)
    return im.crop((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))


ims, labs = [], []
for v in ("front", "side", "back"):
    ims += [sheet.crop(SV[v]), figcrop(Image.open(os.path.join(v8r, "v8_flat_%s.png" % v))),
            figcrop(Image.open(os.path.join(R, "v9_flat_%s.png" % v)))]
    labs += ["SHEET " + v, "v8 " + v, "v9 " + v]
row(ims, labs, 800, os.path.join(CMP, "v9_vs_v8_vs_sheet.png")); made.append(os.path.join(CMP, "v9_vs_v8_vs_sheet.png"))
row([figcrop(Image.open(os.path.join(R, "v9_clay_%s.png" % v))) for v in ("front", "side", "back", "q34")],
    ["v9 clay " + v for v in ("front", "side", "back", "q34")], 800, os.path.join(CMP, "v9_clay_views.png"))
if os.path.exists(SHIP):
    row([Image.open(SHIP), figcrop(Image.open(os.path.join(R, "v9_flat_front.png"))),
         figcrop(Image.open(os.path.join(v8r, "v8_flat_front.png")))], ["shipped G4", "v9 flat", "v8 flat"], 800,
        os.path.join(CMP, "v9_vs_shipped_G4.png"))
    made.append(os.path.join(CMP, "v9_vs_shipped_G4.png"))

# posed close-ups v8 vs v9
prow = []
for p_, ks in (("elbow_120", ["gauntlet_out", "gauntlet_front"]), ("spell_thrust", ["gauntlet_front", "gauntlet_out"]),
               ("wrist_twist_60", ["gauntlet_out"]), ("run_knee_90", ["knee_side_l", "boot_side_l"]),
               ("arms_overhead", ["chest_front", "chest_q34"]), ("torso_twist_30", ["chest_front", "chest_q34"])):
    fs, ls = [], []
    for ver in ("v8", "v9"):
        for k in ks:
            f = os.path.join(PO, "%s_clay_%s_%s.png" % (ver, k, p_))
            if os.path.exists(f):
                fs.append(Image.open(f)); ls.append("%s %s %s" % (ver, p_, k))
    if fs:
        prow.append(row(fs, ls, 420))
if prow:
    stack(prow, os.path.join(CMP, "poses_v8_vs_v9.png")); made.append(os.path.join(CMP, "poses_v8_vs_v9.png"))

# ---- deformation table per proof group (her right side + the chest)
d8 = json.load(open(os.path.join(C.V8, "vampwarrior_v8_deform.json")))
f9 = os.path.join(C.OUT, "vampwarrior_v9_deform.json")
GROUPS = {"chest": (["bodice", "gem"], ["bodice_band_lower", "bodice_band_upper", "bodice_bust.R", "bodice_bust.L",
                                         "gem_setting", "gem"]),
          "gauntlet.R": (["gauntlet.R"], ["gauntlet.R", "glove_plate.R"]),
          "gauntlet.L": (["gauntlet.L"], ["gauntlet.L", "glove_plate.L"]),
          "boot.R": (["boot.R", "knee_plate.R"], ["boot.R", "thigh_plate.R", "knee_plate.R", "shin_plate.R",
                                                    "ankle_plate.R", "boot_cuff_trim.R"]),
          "boot.L": (["boot.L", "knee_plate.L"], ["boot.L", "thigh_plate.L", "knee_plate.L", "shin_plate.L",
                                                    "ankle_plate.L", "boot_cuff_trim.L"])}
table = {}
if os.path.exists(f9):
    d9 = json.load(open(f9))
    for g, (n8, n9) in GROUPS.items():
        table[g] = {}
        for pose in d8["poses"]:
            out = {}
            for ver, d, names in (("v8", d8, n8), ("v9", d9, n9)):
                P = d["poses"][pose]
                avs = sum(P["armour_vs_skin"].get(n, 0) for n in names)
                ava_in, ava_out = 0, 0
                for k, c in P["armour_vs_armour"].items():
                    a, b = k.split("|")
                    if a in names and b in names:
                        ava_in += c
                    elif a in names or b in names:
                        ava_out += c
                st = [P["stretch"][n] for n in names if n in P["stretch"]]
                out[ver] = {"vs_skin": avs, "within_group": ava_in, "vs_other_armour": ava_out,
                            "stretch_p99": max(s["p99"] for s in st), "stretch_max": max(s["max"] for s in st)}
            table[g][pose] = out
    json.dump(table, open(os.path.join(C.OUT, "v9_vs_v8_deform_table.json"), "w"), indent=1)
    lines = ["group | pose | v8 skinX/inX/otherX/p99/max | v9 skinX/inX/otherX/p99/max"]
    for g, t in table.items():
        for pose, o in t.items():
            a, b = o["v8"], o["v9"]
            lines.append("%s | %s | %d/%d/%d/%.3f/%.3f | %d/%d/%d/%.3f/%.3f" % (
                g, pose, a["vs_skin"], a["within_group"], a["vs_other_armour"], a["stretch_p99"], a["stretch_max"],
                b["vs_skin"], b["within_group"], b["vs_other_armour"], b["stretch_p99"], b["stretch_max"]))
    open(os.path.join(C.OUT, "v9_vs_v8_deform_table.txt"), "w").write("\n".join(lines) + "\n")
    print("\n".join(lines))
print("COMPOSE", json.dumps(made))
