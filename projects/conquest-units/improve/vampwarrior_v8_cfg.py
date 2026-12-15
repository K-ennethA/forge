# vampwarrior v8 BODY FORMS stage: shared paths + the stage config (imported by every vampwarrior_v8_* script, in Blender
# and in the service venv). Every tunable lives in CFG; the report carries a digest of CFG + the input hashes.
import os, json, hashlib

HERE = os.path.dirname(os.path.abspath(__file__))
UNIT_DIR = os.path.normpath(os.path.join(HERE, ".."))
REF = os.path.join(UNIT_DIR, "design", "reference", "vampwarrior")
OUT = os.path.join(REF, "v8_forms")
WORK = os.path.join(OUT, "work")
RENDERS = os.path.join(OUT, "renders")
SHEET = os.path.join(UNIT_DIR, "design", "reference", "vampwarrior-character-sheet.png")
S7_GLB = os.path.join(REF, "proxy_v6_bald", "vamp_body6b_s7.glb")
REF_IMG = {"front": os.path.join(REF, "codex_body_v6_bald", "body_front.png"),
           "side_left": os.path.join(REF, "codex_body_v6_bald", "aligned_body_side_left.png"),
           "back": os.path.join(REF, "codex_body_v6_bald", "aligned_body_back.png")}
CAPE_MASK = {v: os.path.join(REF, "codex_body_v6_nocape", "cape_mask_%s.png" % v) for v in ("front", "side_left", "back")}
HYB_DIR = os.path.join(REF, "head_graft", "head7", "hybrid")
HYB_FIT_DEFAULT = os.path.join(HYB_DIR, "work", "s3", "hyb_fit.npz")
MPFB_BASE = os.path.join(HYB_DIR, "work", "s2", "mpfb_base.npz")
PALETTE = os.path.join(UNIT_DIR, "palettes", "vampwarrior", "default.json")
BLENDER = r"C:\Program Files\Blender Foundation\Blender 5.0\blender.exe"

CFG = {
    "stage": "v8_forms",
    # ---- frame: sheet units (1 u = 100 sheet px), z up, floor 0, front -y, x = mirror plane, y 0 = waist depth centre
    "frame": "sheet units (1 u = 100 px of the 1536x1024 sheet), z up, soles at z 0, front -y, x 0 = mirror plane, "
             "y 0 = the torso depth centre at the waist",
    # sheet front-view landmarks (px rows on the 1536x1024 sheet, measured; see vampwarrior_v8_register.py)
    "sheet_rows": {"floor": 907, "eye": 145.5, "chin": 180.0, "gem": 220.0, "belt_rings": 343.0, "crotch": 388.0,
                   "knee": 622.0},
    "sheet_iris_px": [212.4, 238.0],             # front view iris centres (x px, 5x zoom read) -> iris spacing 0.256 u
    "s7_neck_base_z": 6.72,                      # u: s7 neck base (glb z ~0.34 on the ortho grid) in the frame
    # ---- MPFB2 body (female, tall, long legs, slim waist); the A-pose is the bind pose
    "macro": {"gender": 1.0, "age": 0.42, "muscle": 0.55, "weight": 0.38, "proportions": 1.0, "height": 1.0,
              "cupsize": 0.62, "firmness": 0.75},
    "race": {"caucasian": 0.6, "asian": 0.3, "african": 0.1},
    "targets": {"torso/measure-waist-circ-decr": 0.45, "legs/upperlegs-height-incr": 0.25,
                "legs/lowerlegs-height-incr": 1.0, "legs/measure-lowerleg-height-incr": 0.6, "torso/torso-vshape-decr": 0.2,
                "neck/measure-neck-height-incr": 0.2},
    # ---- fit
    "fit_iters": 4,
    "fit_max_dist": 0.16,          # u: an s7 point further than this from the posed template is not a constraint
    "fit_normal_dot": 0.35,        # s7 normal . template normal must exceed this
    "fit_clear_covered": 0.012,    # u: covered skin sits this far inside s7's surface
    "fit_clear_plate": 0.030,      # u: skin under rigid plates (boots, bodice plates, gauntlets) sits this far inside
    "fit_smooth": 20.0,             # Laplacian weight on the displacement field
    "fit_cape_dilate": 2,          # face rings the cape label grows by
    # ---- head
    "head_blend_y": [5.66, 6.02],  # template y band (hm08 dm, f-frame) over which the neck goes body -> hybrid
    "head_body_band": 0.0,         # extra body-side band (u) -- 0: the shared loop needs none
    # ---- armour thickness (u) and clearances
    "thick": {"collar": 0.035, "bodice": 0.030, "belt": 0.030, "loin": 0.016, "gauntlet": 0.028, "boot": 0.030,
              "knee": 0.030, "pauldron": 0.035, "gem": 0.04},
}


def cfg_digest(extra=None):
    d = dict(CFG)
    if extra:
        d["_inputs"] = extra
    return hashlib.sha256(json.dumps(d, sort_keys=True).encode()).hexdigest()[:16]


def file_sha(p, n=12):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:n]


for _d in (OUT, WORK, RENDERS):
    os.makedirs(_d, exist_ok=True)
