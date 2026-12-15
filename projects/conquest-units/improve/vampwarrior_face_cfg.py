# vampwarrior face v3 (AUTHORED route, artist-approved 2026-10-27): shared paths + config for every vampwarrior_face_* script
# (imported in Blender and in the service venv). The face is an MPFB2 human with the v8 body's SAME macros / race / targets
# plus face dials (the Wren house way), so the head subset plugs into the v8 join (vampwarrior_v8_body.py section 5)
# through the shared hm08 neck loop. Outputs: design/reference/vampwarrior/face_v3/.
import os, json, hashlib

HERE = os.path.dirname(os.path.abspath(__file__))
UNIT_DIR = os.path.normpath(os.path.join(HERE, ".."))
REF = os.path.join(UNIT_DIR, "design", "reference", "vampwarrior")
OUT = os.path.join(REF, "face_v3")
WORK = os.path.join(OUT, "work")
RENDERS = os.path.join(OUT, "renders")
REVIEW = os.path.join(OUT, "review")
SHEET = os.path.join(UNIT_DIR, "design", "reference", "vampwarrior-character-sheet.png")
HYB_DIR = os.path.join(REF, "head_graft", "head7", "hybrid")
MPFB_BASE = os.path.join(HYB_DIR, "work", "s2", "mpfb_base.npz")
TOPO_FIT = os.path.join(HYB_DIR, "work_v2", "s3", "hyb_fit.npz")     # topology ONLY (hm08 subset, lip rip, index sets)
HELPER_FACES = {k: os.path.join(HYB_DIR, "work_v2", "s3", "hm_helper-%s_faces.npy" % k)
                for k in ("upper-teeth", "lower-teeth", "tongue")}
V8_WORK = os.path.join(REF, "v8_forms", "work")                     # read-only (another agent owns it)
BLENDER = r"C:\Program Files\Blender Foundation\Blender 5.0\blender.exe"

# ---- the v8 body's MPFB settings (copied from vampwarrior_v8_cfg.CFG; checked equal at build time)
V8_MACRO = {"gender": 1.0, "age": 0.42, "muscle": 0.55, "weight": 0.38, "proportions": 1.0, "height": 1.0,
            "cupsize": 0.62, "firmness": 0.75}
V8_RACE = {"caucasian": 0.6, "asian": 0.3, "african": 0.1}
V8_TARGETS = {"torso/measure-waist-circ-decr": 0.45, "legs/upperlegs-height-incr": 0.25,
              "legs/lowerlegs-height-incr": 1.0, "legs/measure-lowerleg-height-incr": 0.6,
              "torso/torso-vshape-decr": 0.2, "neck/measure-neck-height-incr": 0.2}

# ---- face dials toward the sheet face panel (clean graphic face: narrow tapered jaw to a soft point, high cheekbones
# without hollows, small straight nose, almond eyes with a sharp upper lid + slightly hooded outer corner, angled brows,
# small mouth, pointed ears)
FACE_TARGETS = {
    "eyes/l-eye-scale-incr": 1.0, "eyes/r-eye-scale-incr": 1.0,
    "eyes/l-eye-trans-out": 0.6, "eyes/r-eye-trans-out": 0.6,
    "eyes/l-eye-bag-decr": 1.0, "eyes/r-eye-bag-decr": 1.0,
    "eyes/l-eye-height2-incr": 0.2, "eyes/r-eye-height2-incr": 0.2,
    "eyes/l-eye-corner2-up": 0.35, "eyes/r-eye-corner2-up": 0.35,
    "eyes/l-eye-eyefold-down": 0.35, "eyes/r-eye-eyefold-down": 0.35,
    "head/head-oval": 0.45, "head/head-invertedtriangular": 0.8,
    "chin/chin-width-decr": 0.6, "chin/chin-triangle": 0.3, "chin/chin-bones-decr": 0.7, "chin/chin-prominent-decr": 0.3,
    
    "mouth/mouth-scale-depth-decr": 0.5, "mouth/mouth-trans-backward": 0.4, "mouth/mouth-lowerlip-volume-decr": 0.6, "mouth/mouth-angles-up": 0.4,
    "cheek/l-cheek-bones-incr": 0.35, "cheek/r-cheek-bones-incr": 0.35,
    "nose/nose-scale-horiz-decr": 0.6, "nose/nose-volume-decr": 0.5, "nose/nose-point-width-decr": 0.8,
    "nose/nose-scale-depth-decr": 0.4, "nose/nose-width1-decr": 0.3, "nose/nose-width2-decr": 0.3, "nose/nose-width3-decr": 0.3,
    "nose/nose-flaring-decr": 0.5, "nose/nose-nostrils-width-decr": 0.5, "nose/nose-hump-decr": 0.6,
    "mouth/mouth-scale-horiz-decr": 0.5, "mouth/mouth-upperlip-volume-decr": 0.5,
    "nose/nose-trans-up": 1.0, "mouth/mouth-trans-up": 1.0, "chin/chin-height-decr": 1.0, "nose/nose-scale-vert-decr": 0.5,
    "eyes/l-eye-corner1-up": 0.0, "eyes/r-eye-corner1-up": 0.0,
    "eyebrows/eyebrows-angle-down": 0.35,
    "ears/l-ear-shape-pointed": 1.0, "ears/r-ear-shape-pointed": 1.0,
    "ears/l-ear-scale-incr": 0.6, "ears/r-ear-scale-incr": 0.6,
    "ears/l-ear-scale-vert-incr": 0.5, "ears/r-ear-scale-vert-incr": 0.5,
}

# ---- sheet face panel ratios (pupil spacing = 1; measured on the 249 px panel crop at x3, see face_v3/ref)
SHEET_RATIO = {"eye_open_h": 0.16, "eye_open_w": 0.50, "mouth_w": 0.57, "eye_chin": 1.51, "eye_nose": 0.43,
               "eye_mouth": 0.83}
SKIN_SRGB = (176, 164, 156)        # the sheet's PALE SKIN swatch (#B0A49C)


def load_overrides():
    """optional face_v3/work/face_overrides.json: {"FACE_TARGETS": {...}} merged over the defaults (probe iterations)."""
    p = os.path.join(WORK, "face_overrides.json")
    t = dict(FACE_TARGETS)
    if os.path.exists(p):
        o = json.load(open(p))
        t.update(o.get("FACE_TARGETS", {}))
        for k in [k for k, v in t.items() if v is None]:
            del t[k]
    return t


def digest(d):
    return hashlib.sha256(json.dumps(d, sort_keys=True).encode()).hexdigest()[:16]


for _d in (OUT, WORK, RENDERS, REVIEW):
    os.makedirs(_d, exist_ok=True)
