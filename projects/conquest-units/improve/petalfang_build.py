"""Petalfang (RE-FORGE, v1 draft) -- the MODEL, from scratch off the artist-approved Astra sheet, one headless run.

    blender --background --factory-startup --python improve/petalfang_build.py -- \
        [--preview <out.blend>]          (geometry + regions + palette + materials only: no bake, no rig -- fast look loop)
        [--digest-only <out.json>]       (the whole pipeline, saves NOTHING but the digest json: the twin determinism probe)
        [--set NAME=value ...]           (exploration override of a tunable constant; the committed build uses none)

Spec: design/review-log.md 2026-12-15 "NEW UNIT: Re-forge batch of the oldest models" (PETALFANG bullet) + the sheet
design/reference/petalfang-character-sheet.png (intake: design/reference/petalfang/intake.json). Artist (verbatim):
"petalfang is meant to be like a flower with the vines encircling it, and the mouth as a snakelike componenet" / "only
thing i will say for petal fang is if the snakelike head was more flower like  the bird of paradise flower".
RE-FORGE: same conquest_character_id 'petalfang'; it replaces game/characters/models/forest/petalfang_forge.glb only after
artist approval (nothing is written into the Conquest checkout). Tier kept: crowd [3000, 5000] (forge improved/petalfang
.json of the old unit; the game glb is 4978 tris). In-game height kept: 1.083 m (roster model_scale 1.42461 x the
current glb height 0.7602) -> the import scale is reported, the model stays in sheet units (scale policy 2026-09-25).

UNITS: sheet units, 1 unit = 100 px of the sheet. Front view: z = (544 - y_px) / 100, x = (x_px - 235.5) / 100; side
view (faces image-LEFT = the unit's front, -Y): z = (543 - y_px) / 100, y = (x_px - 994) / 100. Every measured constant
cites its view + px. DEPTHS: the intake proxy FAILED its gate ("proxy unreliable, work from the sheet", mean IoU 0.75,
side length +10.3 %, sha 07e32d5f) -> every depth below comes from the sheet's side view alone; no proxy number is used.

Pipeline (firefly order, BUILD_CONTRACT):
  1. BODY SHELL = one SDF: the rosette core (a bowl, solid of revolution off the front-view half widths), the slim
     S-curved neck-stem (side view), the bird-of-paradise SPATHE head (two tapered round cones = the beak / snake jaw +
     a skull ellipsoid), smooth unions. Marching tets = the HIGH (bake source); collapse decimation = the LOW shell.
  2. REGIONS on the shell by part ownership + fields, every boundary iso-cut: rosette / neck / spathe (grey-green) /
     beak_top (yellow-orange upper edge) / blush (red-pink base of the head + the neck top).
  3. PARTS (petalfang_parts.py, all closed): 8 outer + 3..5 inner rosette LEAVES (wrapped on the bowl, light midrib),
     8 thick thorny VINES (tubes: green base -> three gradient bands -> red-orange tip, ivory claw tip, 5 ivory thorn
     spikes each), the crest PETALS (orange + blue-violet blades), red eyes, ivory fangs. The rest pose is mirror-
     symmetric: the +X half of every off-midline part is built and mirrored (the sheet's side view sweeps its vines
     slightly asymmetrically -- built symmetric, reported).
  4. palette (palettes.py regions -> Col / Glow), flat shaded, Smart UV, bake normal + AO from the HIGH (+ parts)
     AGAINST THE FLAT LOW (BUILD_CONTRACT step 5), seed 0.
  5. RIG: root > rosette > neck.0 > neck.1 > neck.2 > head > jaw; rosette > vine.{L,R}.{A,B,C,D}.{0,1,2}. Clips idle +
     walk = PLACEHOLDER (movement intent unanswered: OPEN-QUESTIONS R1). glb export.
"""
import bpy, bmesh, sys, os, math, json, time, hashlib, ast, tempfile
import numpy as np
from mathutils import Matrix, Vector, Quaternion
from mathutils.bvhtree import BVHTree

T0 = time.time()
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, ".."))
sys.path.insert(0, HERE)
import rigkit as K           # noqa: E402  (read-only use)
import palettes as PAL       # noqa: E402  (read-only use)
import magmoo_sdf as SD      # noqa: E402  (read-only use)
import petalfang_parts as PP  # noqa: E402

# =========================================================================== TUNABLE CONSTANTS
# (artist-facing names in the comments; sheet units = sheet px / 100; front -Y, floor z = 0)
UNIT = "petalfang"
CHAR_ID = "petalfang"                 # roster id (Conquest game/characters/roster/petalfang.tres) -- re-forge, same id
TIER = "crowd"                        # kept from the current unit (forge improved/petalfang.json tier crowd;
TRI_BUDGET = [3000, 5000]             #   Conquest petalfang_forge.glb = 4978 tris) -- the brief: keep tier + height
CELL_MAX_H, CELL_MAX_FP = 1.8, 1.9    # Conquest regular-cell ceilings -- REPORT ONLY (scale policy 2026-09-25)
GAME_HEIGHT_M = 1.0830                # in-game height KEPT: roster model_scale 1.42461 x petalfang_forge.glb height 0.7602
SDF_STEP = 0.015                      # "surface finish": SDF sampling step of the shell (the bake high)
SDF_BAND = 0.14                       # > the largest smooth-union k (0.10) + 2 steps (BUILD_CONTRACT hazard)
BODY_TRIS = 1250                      # "body mesh detail": shell decimation target (before the colour cuts)
CUT_SNAP = 0.18                       # iso-cut: crossings this close to a vertex snap to it (no sliver triangles)
# ---- rosette core: (z, radius) -- the bowl under the leaves = the front view's half widths minus the leaf (~0.05):
#      front rows y 544/538/532/526/520/514/508/502 -> hw 0.07/0.30/0.47/0.57/0.65/0.70/0.78/0.82 (z 0 .. 0.42)
CORE_PROFILE = [(0.00, 0.05), (0.03, 0.19), (0.06, 0.27), (0.12, 0.42), (0.18, 0.52), (0.24, 0.60), (0.30, 0.655),
                (0.36, 0.71), (0.42, 0.74), (0.48, 0.72), (0.53, 0.60), (0.57, 0.38), (0.59, 0.0)]
CORE_DEPTH = 0.82                     # "rosette depth": side/front half widths (side rows y 528/516/504: 0.44/0.58/0.73 vs
                                      #   front rows y 526/520/508: 0.57/0.65/0.78, both minus the ~0.06 the leaves add)
# ---- neck-stem: centre line (y, z) off the side view (row centres: z 0.75 y -0.12 / 0.99 -0.08 / 1.23 +0.09 /
#      1.35 +0.19 / 1.47 +0.24 / 1.59 +0.26 / 1.71 +0.21), radius per point (front widths 0.21 at y 454, 0.18 at y 394,
#      0.24 at y 382; side widths 0.16-0.22)
NECK_PTS = [(-0.08, 0.40), (-0.12, 0.76), (-0.06, 1.04), (0.08, 1.25), (0.20, 1.42), (0.24, 1.58), (0.17, 1.73),
            (0.06, 1.85)]
NECK_R = [0.13, 0.105, 0.095, 0.09, 0.09, 0.09, 0.095, 0.10]
NECK_K = 0.10                         # neck -> rosette blend
# ---- spathe head (bird-of-paradise bud = the snake jaw): side view beak tip x 872 y 348 -> (y -1.22, z 1.95); top edge
#      z 2.07 to y -0.60, 2.01 to -0.86; bottom edge 1.89 at -1.16, 1.83 at -0.88, 1.77 at -0.54; back of head y +0.30
#      (row z 1.83); head top z 2.13. Front view head half width 0.27 (rows y 334-352).
BEAK = [((-0.05, 1.95), 0.17), ((-0.60, 1.94), 0.135), ((-1.22, 1.95), 0.02)]   # (y, z), radius: back -> mid -> tip
HEAD_XS = 1.30                        # "head width": lateral stretch of the beak (front hw 0.27 / side half-height ~0.2)
SKULL_C, SKULL_R = (0.0, -0.05, 1.95), (0.27, 0.24, 0.19)  # "skull": back of the head under the crest (side rows y
                                                           #   342-348: back edge y +0.03..+0.13)
JAW = [((-0.20, 1.85), 0.10), ((-1.10, 1.905), 0.02)]       # "snake jaw": lower mandible under the beak (side bottom edge
                                                           #   z 1.83 at y -0.88, 1.77 at -0.54)
HEAD_K = 0.07                         # beak -> skull and head -> neck blend
TOP_FRAC = 0.70                       # "beak edge band": the yellow-orange upper edge starts this share of the half-height
                                      #   above the beak centre line (side view: a yellow-orange edge along the top, the
                                      #   flanks grey-green; front view: the beak meets the viewer grey-green)
Y_BLUSH = -0.22                       # "blush": the red-pink base of the head starts behind this y (side view: red from x 972)
HEAD_BLUSH_Z = 1.92                   #   ... and only below this z: the blush is the base of the head where it meets the
                                      #   neck; the skull above stays grey-green (side view rows y 350-360 red, 336-346 grey)
NECK_BLUSH_Z = 1.66                   # the blush runs down the neck to here (side view: neck green below y 377)
EYE = (0.17, -0.42, 2.05, 0.055)      # "eyes": (x, y, z, radius) -- side x 949 y 342; front x 223 / 257 at y 338 (x is
                                      #   found on the head surface at (y, z); the constant x is the sheet reading)
FANGS = [(0.045, -1.10, 0.13), (0.07, -0.96, 0.14)]   # "fangs": (x, y, length) per pair -- side x 879 / 895, tips y 365
FANG_R = 0.022
# ---- crest petals (+X side; x = 0 petals sit on the midline): base (x, y), tip (x, y, z), half width, thickness, region,
#      blade facing (deg from -Y toward +X), bow. Front view tips: blue centre x 242 y 238 (z 3.06), orange x 258 / 300
#      y 244 / 250 (x +-0.25 / +-0.6), blue sides x 160 / 316 y 304 (x +-0.76, z 2.40); side view tips: orange x 990
#      y 228 (y -0.04, z 3.15), blue x 1016 y 240, orange x 1027 y 252, blue x 1071 y 256 (y +0.77, z 2.31).
PETALS = {"centre": ((0.00, 0.04), (0.00, 0.22, 3.05), 0.090, 0.035, "crest_blue", 90.0, (0.0, 0.06, 0.0)),
          "inner": ((0.03, -0.15), (0.25, -0.04, 3.08), 0.12, 0.022, "crest_orange", 55.0, (0.04, -0.22, 0.0)),
          "outer": ((0.04, 0.00), (0.58, 0.33, 2.92), 0.11, 0.022, "crest_orange", 55.0, (0.06, 0.0, 0.03)),
          "back": ((0.04, 0.06), (0.40, 0.57, 2.55), 0.10, 0.022, "crest_orange", 40.0, (0.03, 0.0, 0.08)),
          "side": ((0.04, 0.10), (0.76, 0.77, 2.33), 0.065, 0.020, "crest_blue", 20.0, (0.03, 0.0, 0.10))}
PETAL_ST = 8                          # stations per petal (incl. the two poles)
# ---- rosette leaves
LEAF_AZ = [0.0, 36.0, 72.0, 108.0, 144.0, 180.0]     # "outer leaves": azimuths (deg from the front toward +X; mirrored) ->
                                              #   8 leaves sitting BETWEEN the vines
LEAF_TIP = (0.98, 0.60)               # outer leaf tip (rho, z): front view leaf tips x 135 / 336 at y 484 (+-0.98, z 0.60)
LEAF_RIM = (0.86, 0.52)               # where the leaf leaves the bowl rim
LEAF_W, LEAF_T = 0.42, 0.035          # "leaf width" (half, max) / thickness
LEAF_ST = 8
INNER_AZ = [0.0, 72.0, 144.0]         # "inner leaves": 5 round the neck (the front one = the sheet's centre leaf)
INNER_PTS = [(0.03, 0.40), (0.12, 0.51), (0.22, 0.59), (0.32, 0.64), (0.40, 0.66)]   # (rho, z): front centre leaf tip
INNER_W, INNER_T, INNER_CURV = 0.27, 0.03, 1.0 / 0.30                                #   y 479 (z 0.65), half width 0.2
INNER_ST = 7
COLLAR = [(0.0, 0.70), (0.12, 0.685), (0.26, 0.645), (0.38, 0.585), (0.40, 0.52), (0.0, 0.47)]   # "collar": (r, z)
COLLAR_C, COLLAR_SEG = (0.0, -0.10), 10   # centre (x, y) under the neck base / ring segments -- a green dome closing the
                                          #   gap between the core top and the inner-leaf undersides (gate review
                                          #   2026-12-15: no dark slit under the inner-leaf lips at the neck base)
# ---- vines: template centre line (rho, z) in each vine's radial plane, off the front view's outer vine (x 75-150,
#      y 394-478: centres (0.80, 0.66) (1.03, 0.90) (1.20, 1.14) (1.47, 1.38), curl top x 63 y 394, claw x 45-54 y 406)
VINE_TEMPLATE = [(0.30, 0.32), (0.62, 0.52), (0.90, 0.76), (1.12, 1.00), (1.32, 1.22), (1.50, 1.39), (1.68, 1.48),
                 (1.83, 1.43), (1.90, 1.31), (1.86, 1.20)]
# per vine pair: (azimuth deg from the front toward +X, reach scale, height scale, stem bow) -- 4 pairs = the ring of 8.
#   stem bow (units): the stem bulges outward (+) / stays upright (-) below the curl, the curl itself unchanged
#   A: side view front vine claw x 860 (y -1.34) -> reach 0.87; front view inner tip x 150 (x 0.94 = 1.63 sin 35)
#   B: front view outer claw x 50 (x 1.86 = 1.98 sin 70); side view tall front vine x 938-953 (y -0.48 at z 0.8-1.4)
#   C: side view short back vine x 1016-1029 y 438-468 (top z 1.05) -> reach 0.45, height 0.62, azimuth 112 (mostly
#      hidden behind B's stem in the front view)
#   D: side view back vine curl x 1138-1145 y 408-414 (y +1.5, top z 1.38); front view middle curl x 106-108 y 400
#      (x 1.30 = 1.98 sin 140) -> reach 1.05; its stem runs flat behind B's stem (side view stem y +0.65 at z 0.5,
#      +1.0 at 0.9) -> bow +0.15, top z 1.36; A rises upright before it curls (front view stem x 0.45-0.6 at y 436-478) -> bow -0.12
VINES = {"A": (35.0, 0.87, 0.80, -0.12), "B": (70.0, 1.04, 1.0, 0.0), "C": (112.0, 0.45, 0.62, 0.0),
         "D": (140.0, 1.05, 0.84, 0.15)}
VINE_R = (0.15, 0.04)                  # "vine thickness": radius at the root / at the claw (front view vine 0.26-0.30 wide
                                      #   at y 442-478, 0.10 at the curl; thicker than the old model, brief)
VINE_TAPER = 0.8                      # radius falls as (1 - u)^taper toward the claw: a tapering stem
VINE_FLARE, VINE_FLARE_U = 2.3, 0.30  # "leaf base": the stem base is VINE_FLARE x wider across (tangential) and narrows to
                                      #   round by this arc share -- each vine grows out of the rosette as a leaf that
                                      #   narrows into a stem (sheet: vine bases are the outer rosette leaves)
VINE_SIDES, VINE_ST = 8, 13           # ring sides / stations (the last = the claw tip): round stems, not planks
VINE_ST_POW = 1.35                    # station spacing: denser toward the curl
CLAW_U = 0.94                         # the last 6 % of the vine is the ivory claw (sheet: ivory hook at every tip)
VINE_BANDS_U = [0.58, 0.66, 0.74, 0.82]   # "gradient": green -> b1 -> b2 -> b3 -> red-orange tip at these arc shares of
                                          #   each vine (sheet: green for the lower ~2/3, red-orange only in the top third;
                                          #   band tones = front view vine medians (147,126,54) (171,110,53) (196,105,61)
                                          #   (228,112,69))
THORN_U = [0.30, 0.42, 0.54, 0.66, 0.78]  # "thorns": arc fractions along each vine (5 per vine; sheet 4-6)
THORN_L, THORN_HALF = 0.12, 0.032     # thorn length / base half size (sheet thorns 10-15 px long, side view x 1098-1112)
THORN_TILT = 25.0                     # thorns lean this far toward the tip
THORN_TURN = 137.5                    # thorns spiral round the vine by this (golden angle: no two in a row)
# ---- bake
BAKE_RES = (1024, 512)                # normal, AO texture sizes (crowd tier)
# ---- rig + clips (PLACEHOLDER: movement intent not given; OPEN-QUESTIONS R1). 24 fps, integer cycles per loop.
NECK_BONES, VINE_BONES = 3, 3
OWN_BLEND = 0.04                      # shell weights: ownership fields are blended over +- this (no hard seams)
IDLE_N = 96                           # "idle loop": 4 s
IDLE_NECK = {"X": (1.5, 3.0, 1, 0.5), "Y": (1.2, 2.0, 1, 0.6)}   # neck sway (root deg, tip deg, cyc, lag)
IDLE_HEAD = 2.0                       # head counter-nod deg (the gaze stays roughly level)
IDLE_JAW = 1.5                        # jaw flex deg (2 cyc)
IDLE_VINE = {"T": (2.0, 6.0, 1, 0.7), "R": (1.0, 3.0, 2, 0.8)}   # vine curl (about the tangential axis) / side sway
VINE_PHASE = {"A": 0.0, "B": 1.6, "C": 3.1, "D": 4.5}            # per-vine phase; R runs RL_OFF behind L
RL_OFF = 0.9
WALK_N = 48                           # "walk loop": 2 s (placeholder shuffle in place)
WALK_BOB = 0.025                      # rosette lift (units, 2 cyc, >= 0: never below the floor)
WALK_LEAN = 4.0                       # forward lean deg of the rosette
WALK_NECK = 3.0                       # neck leans into the move deg (the head counters)
WALK_VINE = (6.0, 12.0)               # vine "rowing" curl root / tip deg, 2 cyc, alternating groups

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
PREVIEW = argv[argv.index("--preview") + 1] if "--preview" in argv else None
DIGEST_ONLY = argv[argv.index("--digest-only") + 1] if "--digest-only" in argv else None
OVERRIDES = {}
for i_, a_ in enumerate(argv):
    if a_ == "--set":
        k_, v_ = argv[i_ + 1].split("=", 1)
        assert k_ in globals() and k_.isupper(), "unknown constant " + k_
        globals()[k_] = OVERRIDES[k_] = ast.literal_eval(v_)
OUT_IMPROVED = os.path.join(ROOT, "improved", UNIT + ".blend")
OUT_RIGGED = os.path.join(ROOT, "rigged", UNIT + ".blend")
OUT_GLB = os.path.join(ROOT, "rigged", UNIT + ".glb")
TEX_DIR = os.path.join(ROOT, "improved", "textures")
report = {"unit": UNIT, "conquest_character_id": CHAR_ID, "source": "none: re-forge from scratch off the sheet "
          "design/reference/petalfang-character-sheet.png (Astra petalfang-v6, artist-approved)", "tier": TIER,
          "tri_budget": TRI_BUDGET, "units": "sheet units: 1 unit = 100 px of the reference sheet; floor z = 0",
          "depth_source": "side view alone (intake proxy unreliable: mean IoU 0.75, side length +10.3 %, sha 07e32d5f)",
          "overrides": OVERRIDES}
scene = bpy.context.scene
DIG = {}


def sha(a):
    return hashlib.sha256(np.ascontiguousarray(np.round(np.asarray(a, float), 6)).astype(np.float32).tobytes()).hexdigest()[:16]


def smoothstep(e0, e1, x):
    t = np.clip((np.asarray(x, float) - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def unit(v):
    v = np.asarray(v, float)
    return v / max(np.linalg.norm(v), 1e-12)


def mesh_arrays(me):
    n = len(me.vertices)
    co = np.empty(n * 3); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
    lt = np.empty(len(me.polygons), dtype=np.int64); me.polygons.foreach_get("loop_total", lt)
    lv = np.empty(len(me.loops), dtype=np.int64); me.loops.foreach_get("vertex_index", lv)
    ls = np.concatenate([[0], np.cumsum(lt)[:-1]])
    return co, [lv[a:a + b].tolist() for a, b in zip(ls, lt)]


def tri_count_F(F):
    return int(sum(len(f) - 2 for f in F))


def new_obj(name, V, F):
    me = bpy.data.meshes.new(name)
    me.from_pydata(np.asarray(V).tolist(), [], [list(map(int, f)) for f in F])
    me.update()
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    return ob


def evaluated_arrays(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    me_l = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    V, F = mesh_arrays(me_l)
    bpy.data.meshes.remove(me_l)
    return V, F


def keep_islands(V, F, min_frac):
    n = len(V)
    par = np.arange(n)

    def find(a):
        while par[a] != a:
            par[a] = par[par[a]]; a = par[a]
        return a
    for f in F:
        r0 = find(f[0])
        for v in f[1:]:
            r1 = find(v)
            if r1 != r0:
                par[r1] = r0
    roots = np.array([find(i) for i in range(n)])
    _, inv, cnt = np.unique(roots, return_inverse=True, return_counts=True)
    keep_v = (cnt >= min_frac * n)[inv]
    remap = -np.ones(n, dtype=np.int64); remap[keep_v] = np.arange(int(keep_v.sum()))
    F2 = [[int(remap[v]) for v in f] for f in F if keep_v[f[0]]]
    return V[keep_v], F2, {"pieces": int(len(cnt)), "dropped_verts": int((~keep_v).sum())}


def e_r(az_deg):
    a = math.radians(az_deg)
    return np.array([math.sin(a), -math.cos(a), 0.0])


def e_t(az_deg):
    return np.cross([0.0, 0.0, 1.0], e_r(az_deg))


def radial_curve(pts, az_deg):
    """(rho, z) points in the radial plane at azimuth az -> 3D"""
    er = e_r(az_deg)
    return np.array([er * r + np.array([0.0, 0.0, z]) for r, z in pts])


def resample_u(C, u):
    s = SD.arclen(C)
    t = np.asarray(u) * s[-1]
    return np.stack([np.interp(t, s, C[:, k]) for k in range(3)], 1)


for o in list(bpy.data.objects):                 # factory scene: cube, camera, light never reach the outputs
    bpy.data.objects.remove(o, do_unlink=True)
for m in list(bpy.data.meshes):
    bpy.data.meshes.remove(m)

# =========================================================================== 1. body shell SDF
t_sdf = time.time()
CZ = np.array([p[0] for p in CORE_PROFILE]); CR = np.array([p[1] for p in CORE_PROFILE])


def core_r(z):
    return np.interp(z, CZ, CR, left=CR[0], right=0.0)


def sd_core(P):
    rho = np.hypot(P[:, 0], P[:, 1] / CORE_DEPTH)
    d = rho - core_r(P[:, 2])
    return np.maximum(d, np.maximum(-P[:, 2], P[:, 2] - CZ[-1]))


_ncp = np.array([(0.0, y, z) for y, z in NECK_PTS])
_ncr = np.array(NECK_R)
NECK_C = SD.catmull(_ncp, 6)
NECK_RD = np.interp(SD.arclen(NECK_C) / SD.arclen(NECK_C)[-1],
                    SD.arclen(_ncp) / SD.arclen(_ncp)[-1], _ncr)


def sd_neck(P):
    d = np.full(len(P), 1e9)
    for i in range(len(NECK_C) - 1):
        d = np.minimum(d, SD.sd_round_cone(P, NECK_C[i], NECK_C[i + 1], NECK_RD[i], NECK_RD[i + 1]))
    return d


BEAK_P = [np.array([0.0, y, z]) for (y, z), _ in BEAK]
BEAK_RR = [r for _, r in BEAK]


def sd_beak(P):
    Q = P.copy(); Q[:, 0] = Q[:, 0] / HEAD_XS
    return np.minimum(SD.sd_round_cone(Q, BEAK_P[0], BEAK_P[1], BEAK_RR[0], BEAK_RR[1]),
                      SD.sd_round_cone(Q, BEAK_P[1], BEAK_P[2], BEAK_RR[1], BEAK_RR[2]))


JAW_P = [np.array([0.0, y, z]) for (y, z), _ in JAW]


def sd_head(P):
    Q = P.copy(); Q[:, 0] = Q[:, 0] / HEAD_XS
    jaw = SD.sd_round_cone(Q, JAW_P[0], JAW_P[1], JAW[0][1], JAW[1][1])
    return SD.smin(SD.smin(sd_beak(P), jaw, 0.04), SD.sd_ellipsoid(P, SKULL_C, SKULL_R), HEAD_K)


PART_SDF = {"core": sd_core, "neck": sd_neck, "head": sd_head}
GROUP_REGION = {"core": "rosette", "neck": "neck", "head": "spathe"}
GROUPS = list(PART_SDF)
_xmax = max(CR.max(), SKULL_R[0], BEAK_RR[0] * HEAD_XS) + 0.06
g = SD.Grid((-_xmax, -max(1.30, _xmax), 0.0), (_xmax, max(_xmax * CORE_DEPTH, SKULL_C[1] + SKULL_R[1] + 0.06), 2.20),
           SDF_STEP, SDF_BAND)
g.apply(sd_core, (-CR.max(), -CR.max(), 0.0), (CR.max(), CR.max(), CZ[-1]), 0.0)
g.apply(sd_neck, NECK_C.min(0) - _ncr.max(), NECK_C.max(0) + _ncr.max(), NECK_K)
_hlo = np.minimum(np.array(SKULL_C) - SKULL_R, np.array([-BEAK_RR[0] * HEAD_XS, -1.25, 1.75]))
_hhi = np.maximum(np.array(SKULL_C) + SKULL_R, np.array([BEAK_RR[0] * HEAD_XS, 0.15, 2.15]))
g.apply(sd_head, _hlo, _hhi, HEAD_K)
HV, HF = SD.polygonise(g)
HF = [list(map(int, f)) for f in HF]
HV, HF, crumbs = keep_islands(HV, HF, 0.02)
report["sdf"] = {"step": SDF_STEP, "band": SDF_BAND, "grid": g.n.tolist(), "ops": g.ops, "high_tris": len(HF),
                 "high_verts": len(HV), "crumbs": crumbs, "seconds": round(time.time() - t_sdf, 1)}
print("SDF", json.dumps(report["sdf"]))

# =========================================================================== 2. low shell: collapse decimation
t = time.time()
tmp = new_obj("dec_src", HV, HF)
dm = tmp.modifiers.new("dec", "DECIMATE"); dm.decimate_type = "COLLAPSE"; dm.use_collapse_triangulate = True
dm.ratio = min(1.0, BODY_TRIS / len(HF))
LV, LF = evaluated_arrays(tmp)
bpy.data.objects.remove(tmp, do_unlink=True)
LV, LF, specks = keep_islands(LV, LF, 0.01)
bvh_hi = BVHTree.FromPolygons(HV.tolist(), HF)
dev = np.array([bvh_hi.find_nearest(Vector(p))[3] for p in LV])
bvh_lo = BVHTree.FromPolygons(LV.tolist(), LF)
_hs = np.arange(0, len(HV), max(1, len(HV) // 20000))
dev2 = np.array([bvh_lo.find_nearest(Vector(HV[i]))[3] for i in _hs])
report["retopo"] = {"method": "SDF marching tetrahedra (step %.3f) -> collapse decimation (deterministic)" % SDF_STEP,
                    "decimated_tris": tri_count_F(LF), "specks": specks,
                    "bbox_high": [HV.min(0).round(4).tolist(), HV.max(0).round(4).tolist()],
                    "bbox_low": [LV.min(0).round(4).tolist(), LV.max(0).round(4).tolist()],
                    "low_to_high": {"mean": round(float(dev.mean()), 5), "p99": round(float(np.percentile(dev, 99)), 5),
                                    "max": round(float(dev.max()), 5)},
                    "high_to_low_sampled": {"p99": round(float(np.percentile(dev2, 99)), 5), "max": round(float(dev2.max()), 5)},
                    "seconds": round(time.time() - t, 1)}
BAKE_CAGE = max(0.02, round(3.0 * float(np.percentile(dev2, 99)), 4))

# =========================================================================== 3. region fields + iso cuts on the shell
DGR = np.stack([PART_SDF[gname](LV) for gname in GROUPS], 1)


def own_field(D, j):
    return np.delete(D, j, axis=1).min(1) - D[:, j]       # > 0 where group j owns the surface


_by = np.array([-1.22, -0.86, -0.50, 0.0, 0.35]); _bh = np.array([0.02, 0.09, 0.145, 0.20, 0.15])
_cy = np.array([-1.22, -0.60, -0.05, 0.40]); _cz = np.array([1.955, 1.94, 1.95, 1.95])


def top_field(P):
    """> 0 on the beak's upper edge band (yellow-orange): z above the centre line by TOP_FRAC x the half-height"""
    return (P[:, 2] - np.interp(P[:, 1], _cy, _cz)) - TOP_FRAC * np.interp(P[:, 1], _by, _bh)


FIELDS = {"f_" + gname: own_field(DGR, j) for j, gname in enumerate(GROUPS)}
FIELDS["top"] = top_field(LV)
FIELDS["y"] = LV[:, 1].copy()
FIELDS["z"] = LV[:, 2].copy()
bm = bmesh.new()
for p in LV:
    bm.verts.new(p)
bm.verts.ensure_lookup_table()
for f in LF:
    bm.faces.new([bm.verts[i] for i in f])
bm.verts.index_update()
LAY = {k: bm.verts.layers.float.new(k) for k in FIELDS}
for v in bm.verts:
    for k, arr in FIELDS.items():
        v[LAY[k]] = float(arr[v.index])


def iso_cut(key, tau, gate=None):
    L = LAY[key]
    eps = 1e-5 * max(1.0, abs(tau))
    on = lambda v: abs(v[L] - tau) <= eps
    side = lambda v: 0 if on(v) else (1 if v[L] > tau else -1)
    ok = (lambda a, b: True) if gate is None else gate
    for e in bm.edges:
        a, b = e.verts
        sa, sb = side(a), side(b)
        if sa * sb < 0 and ok(a, b):
            tt = (tau - a[L]) / (b[L] - a[L])
            if tt < CUT_SNAP:
                a[L] = tau
            elif tt > 1 - CUT_SNAP:
                b[L] = tau
    cuts = [e for e in bm.edges if side(e.verts[0]) * side(e.verts[1]) < 0 and ok(e.verts[0], e.verts[1])]
    for e in cuts:
        a, b = e.verts
        tt = (tau - a[L]) / (b[L] - a[L])
        vals = {k: a[LAY[k]] * (1 - tt) + b[LAY[k]] * tt for k in LAY}
        _, nv = bmesh.utils.edge_split(e, a, tt)
        for k in LAY:
            nv[LAY[k]] = vals[k]
        nv[L] = tau
    pairs = []
    for f in bm.faces:
        vs = list(f.verts)
        sides = [side(v) for v in vs]
        if not (1 in sides and -1 in sides):
            continue
        cv = [v for v, s_ in zip(vs, sides) if s_ == 0]
        if len(cv) == 2:
            pairs.append(cv)
    for cv in pairs:
        bmesh.ops.connect_verts(bm, verts=cv)
    big = [f for f in bm.faces if len(f.verts) > 3]
    if big:
        bmesh.ops.triangulate(bm, faces=big)
    return {"field": key, "tau": round(float(tau), 4), "edge_splits": len(cuts), "face_connects": len(pairs)}


TOL = 0.01
in_head = lambda a, b: a[LAY["f_head"]] > -TOL and b[LAY["f_head"]] > -TOL
in_neck = lambda a, b: a[LAY["f_neck"]] > -TOL and b[LAY["f_neck"]] > -TOL
in_beak = lambda a, b: in_head(a, b) and a[LAY["y"]] < Y_BLUSH + 0.02 and b[LAY["y"]] < Y_BLUSH + 0.02
in_back = lambda a, b: in_head(a, b) and a[LAY["y"]] > Y_BLUSH - 0.02 and b[LAY["y"]] > Y_BLUSH - 0.02
CUTS = [("f_neck", 0.0, None), ("f_head", 0.0, None), ("y", Y_BLUSH, in_head), ("top", 0.0, in_beak),
        ("z", NECK_BLUSH_Z, in_neck), ("z", HEAD_BLUSH_Z, in_back)]
t = time.time()
cut_log = [iso_cut(k_, tau_, gate_) for k_, tau_, gate_ in CUTS]
bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3])
bm.verts.index_update(); bm.faces.index_update()
CV = np.array([v.co[:] for v in bm.verts])
CF = [[v.index for v in f.verts] for f in bm.faces]
FVAL = {k: np.array([np.mean([v[LAY[k]] for v in f.verts]) for f in bm.faces]) for k in LAY}
bm.free()
owner = np.argmax(np.stack([FVAL["f_" + gname] for gname in GROUPS], 1), 1)
shell_reg = np.array([GROUP_REGION[GROUPS[o]] for o in owner], dtype=object)
is_head = owner == GROUPS.index("head")
is_neck = owner == GROUPS.index("neck")
shell_reg[is_head & (FVAL["y"] > Y_BLUSH) & (FVAL["z"] < HEAD_BLUSH_Z)] = "blush"
shell_reg[is_head & (FVAL["y"] < Y_BLUSH) & (FVAL["top"] > 0.0)] = "beak_top"
shell_reg[is_neck & (FVAL["z"] > NECK_BLUSH_Z)] = "blush"
report["iso_cuts"] = {"cuts": cut_log, "seconds": round(time.time() - t, 1), "shell_tris_after_cuts": len(CF)}


# =========================================================================== 4. parts
def head_surface(x, y, z0, z1):
    """bisect sd_head along a vertical (x, y) line between z0 (inside) and z1 (outside) -> the surface z"""
    a, b = z0, z1
    for _ in range(40):
        m = 0.5 * (a + b)
        if sd_head(np.array([[x, y, m]]))[0] < 0:
            a = m
        else:
            b = m
    return 0.5 * (a + b)


def head_side(y, z):
    a, b = 0.0, 0.6
    for _ in range(40):
        m = 0.5 * (a + b)
        if sd_head(np.array([[m, y, z]]))[0] < 0:
            a = m
        else:
            b = m
    return 0.5 * (a + b)


PARTS = []                      # PP.Part with .bone (rigid) or .chain = (chain, s per vertex, parent)
MIRRORED = []                   # (name of the +X part, name of its mirror)


def add(name, V, F, R, bone=None, chain=None, mirror=True):
    p = PP.Part(name + (".L" if mirror else ""), V, F, R, bone=bone)
    p.chain = chain
    PARTS.append(p)
    if mirror:
        Vm, Fm = PP.mirror_x(V, F)
        q = PP.Part(name + ".R", Vm, Fm, R, bone=bone)
        q.chain = None if chain is None else (chain[0].replace(".L.", ".R."), chain[1], chain[2])
        PARTS.append(q)
        MIRRORED.append((p.name, q.name))


def leaf_region(k, j):
    return "leaf_rib" if j in (1, 2) else "leaf"


# ---- outer leaves: spine on the bowl (core surface + lift) then out over the rim to the tip
_lz = np.array([0.015, 0.05, 0.11, 0.18, 0.25, 0.32, 0.39, 0.45])
LEAF_LIFT = 0.55 * LEAF_T + 0.008
for az in LEAF_AZ:
    ka = 1.0 / math.sqrt(math.sin(math.radians(az)) ** 2 + (math.cos(math.radians(az)) / CORE_DEPTH) ** 2)
    _lpts = [(float(core_r(z)) * ka + LEAF_LIFT, float(z)) for z in _lz] + [(LEAF_RIM[0] * ka, LEAF_RIM[1]),
                                                                             (LEAF_TIP[0] * ka, LEAF_TIP[1])]
    C = SD.catmull(radial_curve(_lpts, az), 8)
    C = resample_u(C, np.linspace(0, 1, LEAF_ST))
    u = np.linspace(0, 1, LEAF_ST)
    T_ = np.array([unit(t_) for t_ in np.gradient(C, axis=0)])
    Wd = np.array([e_t(az)] * LEAF_ST)
    Nd = np.array([unit(np.cross(Wd[i], T_[i])) for i in range(LEAF_ST)])
    hw = LEAF_W * np.sin(np.pi * u ** 0.62)
    th = LEAF_T * np.sin(np.pi * u) ** 0.5
    rho = np.hypot(C[:, 0], C[:, 1])
    curv = np.minimum(1.0 / np.maximum(rho, 1e-3), 0.9 / np.maximum(hw, 1e-3))
    V, F, R = PP.blade(C, Wd, Nd, hw, th, curv, PP.LEAF_SECTION, leaf_region)
    mid = az in (0.0, 180.0)
    add("leaf.%03d" % int(az), V, F, R, bone="rosette", mirror=not mid)
# ---- inner leaves round the neck
for az in INNER_AZ:
    C = SD.catmull(radial_curve(INNER_PTS, az), 8)
    C = resample_u(C, np.linspace(0, 1, INNER_ST))
    u = np.linspace(0, 1, INNER_ST)
    T_ = np.array([unit(t_) for t_ in np.gradient(C, axis=0)])
    Wd = np.array([e_t(az)] * INNER_ST)
    Nd = np.array([unit(np.cross(Wd[i], T_[i])) for i in range(INNER_ST)])
    hw = INNER_W * np.sin(np.pi * u ** 0.75)
    th = INNER_T * np.sin(np.pi * u) ** 0.5
    V, F, R = PP.blade(C, Wd, Nd, hw, th, np.full(INNER_ST, INNER_CURV), PP.LEAF_SECTION, leaf_region)
    mid = az in (0.0, 180.0)
    add("inner_leaf.%03d" % int(az), V, F, R, bone="rosette", mirror=not mid)
V, F, R = PP.lathe([(r_, z_) for r_, z_ in COLLAR], ["rosette"] * (len(COLLAR) - 1), COLLAR_SEG,
                   (COLLAR_C[0], COLLAR_C[1], 0.0), (0.0, 0.0, 1.0), up_hint=(0.0, 1.0, 0.0))
add("collar", V, F, R, bone="rosette", mirror=False)

# ---- vines (+X side built, mirrored)
VINE_INFO, VINE_CL = {}, {}
for vn, (az, kr, kz, bow) in sorted(VINES.items()):
    nt0 = len(VINE_TEMPLATE) - 1
    pts = [(VINE_TEMPLATE[0][0] + (r - VINE_TEMPLATE[0][0]) * kr + bow * math.sin(math.pi * min(i / nt0 / 0.6, 1.0)),
            VINE_TEMPLATE[0][1] + (z - VINE_TEMPLATE[0][1]) * kz) for i, (r, z) in enumerate(VINE_TEMPLATE)]
    Cd = SD.catmull(radial_curve(pts, az), 12)
    L_ = float(SD.arclen(Cd)[-1])
    u_st = CLAW_U * (1.0 - (1.0 - np.linspace(0, 1, VINE_ST - 1)) ** VINE_ST_POW)
    u_st = np.concatenate([u_st, [1.0]])
    C = resample_u(Cd, u_st)
    radii = VINE_R[1] + (VINE_R[0] - VINE_R[1]) * (1.0 - u_st / CLAW_U) ** VINE_TAPER
    radii[-1] = 0.0
    flare = 1.0 + (VINE_FLARE - 1.0) * np.clip(1.0 - u_st / VINE_FLARE_U, 0.0, 1.0) ** 2
    band = np.searchsorted(np.array(VINE_BANDS_U), 0.5 * (u_st + np.concatenate([[0.0], u_st[:-1]])))
    names_ = ["vine", "vine_b1", "vine_b2", "vine_b3", "vine_tip"]
    segreg = ["vine"] + [names_[int(band[i])] for i in range(1, VINE_ST - 1)] + ["thorn"]
    V, F, R, S_, (Tt, Ut, Wt), s_st = PP.tube(C, radii, VINE_SIDES, segreg, stretch=flare, stretch_dir=e_t(az))
    sdc = sd_core(Cd)
    s_dense = SD.arclen(Cd)
    s_exit = float(s_dense[np.argmax(sdc > 0)]) if (sdc > 0).any() else 0.0
    chain = "vine.L." + vn
    add("vine." + vn, V, F, R, chain=(chain, S_, "rosette"))
    VINE_CL[chain] = {"C": Cd, "L": L_, "s_exit": s_exit}
    VINE_CL[chain.replace(".L.", ".R.")] = {"C": Cd * np.array([-1.0, 1.0, 1.0]), "L": L_, "s_exit": s_exit}
    # thorns: ivory spikes spiralling round the vine, leaning toward the tip
    for k, ut in enumerate(THORN_U):
        sa = ut * L_
        i = int(np.clip(np.searchsorted(s_st, sa) - 1, 0, len(s_st) - 2))
        w = (sa - s_st[i]) / max(s_st[i + 1] - s_st[i], 1e-9)
        c = C[i] * (1 - w) + C[i + 1] * w
        r = radii[i] * (1 - w) + radii[i + 1] * w
        th_ = math.radians(k * THORN_TURN)
        n_ = unit(math.cos(th_) * Ut[i] + math.sin(th_) * Wt[i])
        ax = unit(math.cos(math.radians(THORN_TILT)) * n_ + math.sin(math.radians(THORN_TILT)) * Tt[i])
        Vt, Ft, Rt = PP.pyramid(c + n_ * r * 0.55, ax, THORN_L + r * 0.45, THORN_HALF, up_hint=Tt[i])
        add("thorn.%s.%d" % (vn, k), Vt, Ft, Rt, chain=(chain, np.full(len(Vt), sa), "rosette"))
    VINE_INFO[vn] = {"azimuth_deg": az, "reach_scale": kr, "height_scale": kz, "stem_bow": bow, "length": round(L_, 4),
                     "exit_arc": round(s_exit, 4), "tip": C[-1].round(4).tolist(), "curl_top_z": round(float(C[:, 2].max()), 4),
                     "tris": PP.Part("t", V, F, R).tris()}

# ---- crest petals (on the head bone)
PETAL_INFO = {}
for pn, ((bx, by), tip, pw, pt, reg, face_az, bow) in PETALS.items():
    zt = head_surface(bx, by, 1.95, 2.4)
    base = np.array([bx, by, zt - 0.06])
    tip = np.array(tip, float)
    axis = unit(tip - base)
    mid = 0.5 * (base + tip) + np.array(bow, float)
    s = np.linspace(0, 1, PETAL_ST)[:, None]
    C = (1 - s) ** 2 * base + 2 * (1 - s) * s * mid + s ** 2 * tip
    T_ = np.array([unit(t_) for t_ in np.gradient(C, axis=0)])
    nref = np.array([math.sin(math.radians(face_az)), -math.cos(math.radians(face_az)), 0.0])
    Nd = np.array([unit(nref - T_[i] * np.dot(T_[i], nref)) for i in range(PETAL_ST)])
    Wd = np.array([unit(np.cross(Nd[i], T_[i])) for i in range(PETAL_ST)])
    u = np.linspace(0, 1, PETAL_ST)
    hw = pw * np.sin(np.pi * u ** 0.6)
    th = pt * np.sin(np.pi * u ** 0.6)
    V, F, R = PP.blade(C, Wd, Nd, hw, th, np.zeros(PETAL_ST), PP.PETAL_SECTION, lambda k, j, reg=reg: reg)
    add("petal." + pn, V, F, R, bone="head", mirror=abs(tip[0]) > 1e-6)
    PETAL_INFO[pn] = {"base": base.round(4).tolist(), "tip": tip.tolist(), "length": round(float(SD.arclen(C)[-1]), 4),
                      "region": reg}
# ---- eyes + fangs
ex, ey, ez, er_ = EYE
xs = head_side(ey, ez)
V, F, R = PP.lathe([(0.0, er_), (er_ * 0.75, er_ * 0.6), (er_, 0.0), (er_ * 0.75, -er_ * 0.6), (0.0, -er_)],
                   ["eye"] * 4, 8, (xs - er_ * 0.35, ey, ez), (1.0, 0.0, 0.0))
add("eye", V, F, R, bone="head")
for k, (fx, fy, fl) in enumerate(FANGS):
    zb = head_surface(fx, fy, 1.95, 1.6)
    axis = unit((0.0, 0.25, -1.0))
    V, F, R = PP.lathe([(0.0, 0.03), (FANG_R, 0.0), (0.0, -fl)], ["fang", "fang"], 6, (fx, fy, zb + 0.012), -axis)
    add("fang.%d" % k, V, F, R, bone="jaw")
report["head_parts"] = {"eye_surface_x": round(xs, 4), "petals": PETAL_INFO,
                        "fangs": [{"x": fx, "y": fy, "root_z": round(head_surface(fx, fy, 1.95, 1.6), 4), "length": fl}
                                  for fx, fy, fl in FANGS]}

# =========================================================================== 6. assemble + centre
ISL = [("shell", CV, CF, list(shell_reg), None)] + [(p.name, p.V, p.F, p.R, p) for p in PARTS]
allV = np.vstack([i[1] for i in ISL])
lo0, hi0 = allV.min(0), allV.max(0)
SHIFT = np.array([(lo0[0] + hi0[0]) / 2, (lo0[1] + hi0[1]) / 2, lo0[2]])
report["centre_shift"] = SHIFT.round(6).tolist()
VALL, FALL, RNAME, RANGE = [], [], [], {}
nv_ = 0
for name, V, F, R, p in ISL:
    RANGE[name] = (nv_, nv_ + len(V))
    VALL.append(V - SHIFT)
    FALL += [[i + nv_ for i in f] for f in F]
    RNAME += list(R)
    nv_ += len(V)
VALL = np.vstack(VALL)
HV_s = HV - SHIFT
REG = ["rosette", "leaf", "leaf_rib", "neck", "spathe", "beak_top", "blush", "eye", "fang", "crest_orange", "crest_blue",
       "vine", "vine_b1", "vine_b2", "vine_b3", "vine_tip", "thorn"]
assert set(RNAME) <= set(REG), sorted(set(RNAME) - set(REG))
rid = np.array([REG.index(r) for r in RNAME], dtype=np.int32)


def jitter(V, F):
    FCc = np.array([np.mean(V[f], 0) for f in F])
    j = (np.sin(FCc @ np.array([12.9898, 78.233, 37.719]) * 43.7585) * 43758.5453) % 1.0
    return 0.96 + 0.08 * j


def make_mat(name):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    vc = nt.nodes.new("ShaderNodeVertexColor"); vc.layer_name = "Col"; vc.location = (-600, 300); vc.name = "col"
    vg = nt.nodes.new("ShaderNodeVertexColor"); vg.layer_name = "Glow"; vg.location = (-600, -300); vg.name = "glow"
    nt.links.new(vg.outputs["Color"], bsdf.inputs["Emission Color"])
    nt.links.new(vc.outputs["Color"], bsdf.inputs["Base Color"])
    mat.use_backface_culling = True                  # opaque closed body: single-sided (glTF doubleSided false)
    return mat


def repaint(obs, pal):
    out = {}
    for o in obs:
        out[o.name] = PAL.paint(o.data, pal)
        for s_ in o.material_slots:
            PAL.apply_material(s_.material, pal)
    return out


MAT_BODY = make_mat(UNIT + "_body")
pal_default = PAL.load(UNIT, "default")
low = new_obj(UNIT, VALL, FALL)
me = low.data
me.materials.append(MAT_BODY)
PAL.store_regions(me, REG, rid, jitter(VALL, FALL))
report["regions_faces"] = repaint([low], pal_default)
me.update()
fa = np.empty(len(me.polygons)); me.polygons.foreach_get("area", fa)
report["regions_area_share"] = {n: round(float(fa[rid == j].sum() / fa.sum()), 4) for j, n in enumerate(REG)}
me["conquest_islands"] = json.dumps({k: list(v) for k, v in RANGE.items()})

# facing landmark: the back of the skull -> the beak (spathe) tip on the midline
anchor = np.array(SKULL_C, float) - SHIFT
landmark = np.array([0.0, BEAK[2][0][0], BEAK[2][0][1]]) - SHIFT
dvec = landmark - anchor
report["facing"] = {"rule": "skull centre -> spathe (beak) tip on the midline: the snake jaw points forward",
                    "anchor": anchor.round(4).tolist(), "landmark": landmark.round(4).tolist(),
                    "angle_from_minusY_deg": round(math.degrees(math.atan2(dvec[0], -dvec[1])), 3)}

# ---- flat + UV
me.shade_flat()
bpy.context.view_layer.objects.active = low
for o in scene.objects:
    o.select_set(o is low)
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.uv.smart_project(angle_limit=math.radians(66.0), island_margin=0.004, area_weight=0.0,
                         correct_aspect=True, scale_to_bounds=False)
bpy.ops.uv.select_all(action="SELECT")
bpy.ops.uv.pack_islands(rotate=True, margin=0.004)
bpy.ops.object.mode_set(mode="OBJECT")

tris_main = tri_count_F(FALL)
_pt = {}
for p in PARTS:
    k_ = p.name.split(".")[0]
    _pt[k_] = _pt.get(k_, 0) + p.tris()
report["tris"] = {"total": tris_main, "shell": tri_count_F(CF), "by_kind": _pt, "per_part": {p.name: p.tris() for p in PARTS}}
report["tier_rationale"] = ("CROWD tier kept from the unit this re-forge replaces (forge improved/petalfang.json; the game "
                            "glb is 4978 tris); window [%d, %d]" % tuple(TRI_BUDGET))
open_e = {name: PP.open_edges(F) for name, V, F, R, p in ISL}
report["open_edges"] = {"total": int(sum(open_e.values())), "open_parts": {k: v for k, v in open_e.items() if v > 0},
                        "closed_parts": len([v for v in open_e.values() if v == 0]),
                        "rule": "every part is a closed solid (rings between poles); the shell is a closed SDF surface"}
lo_a = VALL.min(0); hi_a = VALL.max(0)
H = float(hi_a[2] - lo_a[2]); fp = float(max(hi_a[0] - lo_a[0], hi_a[1] - lo_a[1]))
k_fit = min(CELL_MAX_H / H, CELL_MAX_FP / fp)
_pv = {p.name: p.V for p in PARTS}
_mirror_dev = max(float(np.abs(_pv[a] * np.array([-1.0, 1.0, 1.0]) - _pv[b]).max()) for a, b in MIRRORED)
report["measure"] = {"bbox": [lo_a.round(4).tolist(), hi_a.round(4).tolist()], "height": round(H, 4),
                     "width_x": round(float(hi_a[0] - lo_a[0]), 4), "depth_y": round(float(hi_a[1] - lo_a[1]), 4),
                     "sheet_px_equivalent": {"height_px": round(100 * H, 1), "width_px": round(100 * float(hi_a[0] - lo_a[0]), 1),
                                             "sheet_front": [307, 377], "sheet_side_length_px": 291},
                     "parts_mirror_x_dev_max": round(_mirror_dev, 9),
                     "ingame_kept": {"height_m": GAME_HEIGHT_M, "import_scale": round(GAME_HEIGHT_M / H, 5),
                                     "rule": "the Conquest import scales the unit to its kept in-game height"},
                     "export_cell_fit_report_only": {"scale": round(k_fit, 5), "height_m": round(H * k_fit, 4),
                                                     "footprint_m": round(fp * k_fit, 4),
                                                     "bound_by": "height" if CELL_MAX_H / H <= CELL_MAX_FP / fp else "footprint"}}
low["conquest_unit"] = UNIT
low["conquest_character_id"] = CHAR_ID
low["conquest_tier"] = TIER
low["conquest_tri_budget"] = TRI_BUDGET
low["conquest_max_height"] = CELL_MAX_H
low["conquest_max_footprint"] = CELL_MAX_FP
low["conquest_yaw_fix_deg"] = 0.0
low["conquest_front_anchor"] = anchor.tolist()
low["conquest_front_landmark"] = landmark.tolist()
low["conquest_facing_rule"] = report["facing"]["rule"]
low["conquest_source"] = "re-forge from scratch: design/reference/petalfang-character-sheet.png (no sculpt)"
low["conquest_scale_policy"] = ("natural proportions in sheet units (1 = 100 sheet px); game scales at import to the kept "
                                "in-game height %.3f m (cell fit report-only)" % GAME_HEIGHT_M)
low["conquest_ingame_height_m"] = GAME_HEIGHT_M
low["conquest_emission_channel"] = "Glow colour attribute (2nd colour set, glTF COLOR_1) -> Emission Color (all zero: no glow)"
# focus boxes for the close-up renders (world, after the centre shift)


def _box(names, pad=0.05):
    P = np.vstack([VALL[RANGE[n][0]:RANGE[n][1]] for n in names])
    return [(P.min(0) - pad).tolist(), (P.max(0) + pad).tolist()]


_head_names = [n for n in RANGE if n.startswith(("petal", "eye", "fang"))]
_hv = VALL[RANGE["shell"][0]:RANGE["shell"][1]]
_hsel = _hv[_hv[:, 2] + SHIFT[2] > 1.70]
_hb = _box(_head_names)
_hb = [np.minimum(_hb[0], _hsel.min(0) - 0.05).tolist(), np.maximum(_hb[1], _hsel.max(0) + 0.05).tolist()]
_vine_names = ["vine.B.L"] + ["thorn.B.%d.L" % k for k in range(len(THORN_U))]
_ros_names = [n for n in RANGE if n.startswith(("leaf", "inner_leaf"))]
low["conquest_focus"] = json.dumps({"head": _hb, "vine": _box(_vine_names), "rosette": _box(_ros_names),
                                    "views": {"head": [60.0, 8.0], "vine": [80.0, 12.0], "rosette": [25.0, 28.0]},
                                    "axis_xy": [float(-SHIFT[0]), float(-SHIFT[1])]})

if PREVIEW:
    for o in list(scene.objects):
        if o is not low:
            bpy.data.objects.remove(o, do_unlink=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=PREVIEW, copy=True, compress=True)
    print("PREVIEW", json.dumps({k: report.get(k) for k in ("sdf", "retopo", "tris", "measure", "facing", "open_edges",
                                                            "regions_area_share")}))
    sys.stdout.flush(); os._exit(0)

# =========================================================================== 7. bake normal + AO (high = SDF shell + parts)
try:
    import addon_utils
    addon_utils.enable("cycles", default_set=False, persistent=False)
except Exception:
    pass
PH_V, PH_F = [HV_s], [list(f) for f in HF]
o_ = len(HV_s)
for name, V, F, R, p in ISL[1:]:
    PH_V.append(V - SHIFT); PH_F += [[i + o_ for i in f] for f in F]; o_ += len(V)
HIGH = new_obj(UNIT + "_high", np.vstack(PH_V), PH_F)
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.use_denoising = False
scene.cycles.seed = 0
bk = scene.render.bake
bk.use_selected_to_active = True; bk.cage_extrusion = BAKE_CAGE; bk.max_ray_distance = BAKE_CAGE * 2.0
bk.margin = 16; bk.use_clear = False
RN, RA = BAKE_RES
img_n = bpy.data.images.new(UNIT + "_normal", RN, RN, alpha=False)
img_n.colorspace_settings.name = "Non-Color"; img_n.generated_color = (0.0, 0.0, 0.0, 1.0)
img_ao = bpy.data.images.new(UNIT + "_ao", RA, RA, alpha=False)
img_ao.colorspace_settings.name = "Non-Color"; img_ao.generated_color = (1.0, 0.0, 1.0, 1.0)
nt_ = MAT_BODY.node_tree
tn = nt_.nodes.new("ShaderNodeTexImage"); tn.image = img_n; tn.location = (-900, -600)
ta = nt_.nodes.new("ShaderNodeTexImage"); ta.image = img_ao; ta.location = (-900, 0)
low.visible_camera = low.visible_diffuse = low.visible_glossy = low.visible_shadow = False
low.visible_transmission = low.visible_volume_scatter = False
me.shade_flat()                                  # BUILD_CONTRACT step 5: bake against the FLAT low (what the game draws)
nf = len(me.polygons)
UVn = np.empty(len(me.loops) * 2); me.uv_layers.active.data.foreach_get("uv", UVn)
lt_ = np.empty(nf, dtype=np.int64); me.polygons.foreach_get("loop_total", lt_)
ls_ = np.concatenate([[0], np.cumsum(lt_)[:-1]])
UVl = UVn.reshape(-1, 2)


def texels_of(mask_faces, res):
    m = np.zeros((res, res), bool)
    for fi in np.nonzero(mask_faces)[0]:
        poly = UVl[ls_[fi]:ls_[fi] + lt_[fi]] * res
        for j in range(1, len(poly) - 1):
            p = np.array([poly[0], poly[j], poly[j + 1]])
            x0_, y0_ = np.floor(p.min(0)).astype(int); x1_, y1_ = np.ceil(p.max(0)).astype(int)
            xs_, ys_ = np.meshgrid(np.arange(max(x0_, 0), min(x1_, res)), np.arange(max(y0_, 0), min(y1_, res)))
            if xs_.size == 0:
                continue
            q = np.stack([xs_.ravel() + 0.5, ys_.ravel() + 0.5], 1)
            a, b, c = p

            def ed(u_, v_):
                return (v_[0] - u_[0]) * (q[:, 1] - u_[1]) - (v_[1] - u_[1]) * (q[:, 0] - u_[0])
            d1, d2, d3 = ed(a, b), ed(b, c), ed(c, a)
            ins = ((d1 >= 0) & (d2 >= 0) & (d3 >= 0)) | ((d1 <= 0) & (d2 <= 0) & (d3 <= 0))
            m[ys_.ravel()[ins], xs_.ravel()[ins]] = True
    return m.ravel()


tb = time.time()
for o in scene.objects:
    o.select_set(o is HIGH or o is low)
bpy.context.view_layer.objects.active = low
bstats = {}
for typ, node, samples in (("NORMAL", tn, 1), ("AO", ta, 16)):
    nt_.nodes.active = node
    scene.cycles.samples = samples
    t = time.time()
    r_ = bpy.ops.object.bake(type=typ, use_selected_to_active=True, cage_extrusion=BAKE_CAGE, margin=16, use_clear=False)
    bstats[typ] = {"result": sorted(r_), "seconds": round(time.time() - t, 1)}
px = np.empty(RN * RN * 4, dtype=np.float32); img_n.pixels.foreach_get(px); px = px.reshape(-1, 4)
pa = np.empty(RA * RA * 4, dtype=np.float32); img_ao.pixels.foreach_get(pa); pa = pa.reshape(-1, 4)
devn = np.linalg.norm(px[:, :3] - np.array([0.5, 0.5, 1.0]), axis=1)
cov_n = px[:, 2] > 0.25
cov_a = np.abs(pa[:, 0] - pa[:, 1]) < 0.02
body_faces = np.ones(nf, bool)
alltex_n = texels_of(body_faces, RN)
alltex_a = texels_of(body_faces, RA)
bstats.update({
    "reference": "FLAT low (BUILD_CONTRACT step 5)",
    "cage_extrusion": BAKE_CAGE, "cage_rule": "3 x the sampled high->low p99 distance (floor 0.02)",
    "resolution": {"normal": RN, "ao": RA},
    "high_tris": len(PH_F), "high_rule": "SDF shell (marching tets) + every closed part",
    "body_uv_texels_normal": int(alltex_n.sum()),
    "normal_baked_pct_of_body_texels": round(100 * float(cov_n[alltex_n].mean()), 2),
    "normal_detail_fraction_dev_gt_0.05": round(float((devn[cov_n & alltex_n] > 0.05).mean()), 4),
    "ao_baked_pct_of_body_texels": round(100 * float(cov_a[alltex_a].mean()), 2),
    "ao_mean": round(float(pa[cov_a & alltex_a, 0].mean()), 4),
    "ao_p05": round(float(np.percentile(pa[cov_a & alltex_a, 0], 5)), 4)})
px[~cov_n, :3] = (0.5, 0.5, 1.0); img_n.pixels.foreach_set(px.ravel())
pa[~cov_a, :3] = 1.0; img_ao.pixels.foreach_set(pa.ravel())
bstats["pixel_sha"] = {"normal": sha(np.clip(np.rint(px[:, :3] * 255.0), 0, 255).astype(np.uint8)),
                       "ao": sha(np.clip(np.rint(pa[:, :1] * 255.0), 0, 255).astype(np.uint8))}
np.save(os.path.join(tempfile.gettempdir(), UNIT + ("_normal_twin.npy" if DIGEST_ONLY else "_normal_main.npy")), px[:, :3])
np.save(os.path.join(tempfile.gettempdir(), UNIT + ("_ao_twin.npy" if DIGEST_ONLY else "_ao_main.npy")), pa[:, :1])
bstats["seconds"] = round(time.time() - tb, 1)
report["bake"] = bstats
DIG["bake_normal"] = bstats["pixel_sha"]["normal"]; DIG["bake_ao"] = bstats["pixel_sha"]["ao"]
if not DIGEST_ONLY:
    os.makedirs(TEX_DIR, exist_ok=True)
    for img, nm in ((img_n, UNIT + "_normal.png"), (img_ao, UNIT + "_ao.png")):
        img.filepath_raw = os.path.join(TEX_DIR, nm); img.file_format = "PNG"; img.save(); img.pack()
bsdf = nt_.nodes["Principled BSDF"]
mul = nt_.nodes.new("ShaderNodeMix"); mul.data_type = "RGBA"; mul.blend_type = "MULTIPLY"; mul.location = (-300, 300)
mul.inputs["Factor"].default_value = 1.0
ia = [i for i in mul.inputs if i.identifier == "A_Color"][0]; ib = [i for i in mul.inputs if i.identifier == "B_Color"][0]
oc = [o for o in mul.outputs if o.identifier == "Result_Color"][0]
nt_.links.new(nt_.nodes["col"].outputs["Color"], ia); nt_.links.new(ta.outputs["Color"], ib)
nt_.links.new(oc, bsdf.inputs["Base Color"])
nmap = nt_.nodes.new("ShaderNodeNormalMap"); nmap.location = (-300, -600)
nt_.links.new(tn.outputs["Color"], nmap.inputs["Color"]); nt_.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
scene.render.engine = "BLENDER_EEVEE"
hm_ = HIGH.data
bpy.data.objects.remove(HIGH, do_unlink=True); bpy.data.meshes.remove(hm_)
low.visible_camera = low.visible_diffuse = low.visible_glossy = low.visible_shadow = True
low.visible_transmission = low.visible_volume_scatter = True


def set_tex_paths(rel_prefix):
    for img, nm in ((img_n, UNIT + "_normal.png"), (img_ao, UNIT + "_ao.png")):
        img.filepath = rel_prefix + nm


def geometry_digest(obs):
    h = hashlib.sha256()
    for o in obs:
        me_ = o.data
        co = np.empty(len(me_.vertices) * 3); me_.vertices.foreach_get("co", co)
        lv = np.empty(len(me_.loops), dtype=np.int64); me_.loops.foreach_get("vertex_index", lv)
        h.update(np.round(co, 6).astype(np.float32).tobytes()); h.update(lv.tobytes())
        for nm in ("Col", "Glow"):
            cd = np.empty(len(me_.loops) * 4, dtype=np.float32); me_.color_attributes[nm].data.foreach_get("color", cd)
            h.update(np.round(cd, 5).tobytes())
        uv = np.empty(len(me_.loops) * 2); me_.uv_layers.active.data.foreach_get("uv", uv)
        h.update(np.round(uv, 6).astype(np.float32).tobytes())
    return h.hexdigest()[:16]


DIG["geometry_colour_uv"] = geometry_digest([low])
report["digest_geometry_colour_uv"] = DIG["geometry_colour_uv"]
report["palette"] = {"default": PAL.table(pal_default), "files": pal_default["files"],
                     "provenance": "pixel-sampled from the sheet: the 8 palette swatches + drawn-surface medians (notes)"}
report["vines"] = VINE_INFO
bpy.context.preferences.filepaths.save_version = 0
if not DIGEST_ONLY:
    set_tex_paths("//textures/")
    bpy.ops.wm.save_as_mainfile(filepath=OUT_IMPROVED, copy=True, compress=True, relative_remap=False)
    json.dump(report, open(OUT_IMPROVED[:-6] + ".json", "w"), indent=1, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o))
print("IMPROVED_SAVED", OUT_IMPROVED, round(time.time() - T0, 1))

# =========================================================================== 8. rig
rep = {"unit": UNIT, "source": OUT_IMPROVED, "fps": K.FPS}
scene.render.fps = K.FPS; scene.render.fps_base = 1.0
S0 = SHIFT


def P_(p):
    return np.asarray(p, float) - S0


# neck chain: from where the neck leaves the rosette core to the head junction
_ns = SD.arclen(NECK_C)
_n_exit = float(_ns[np.argmax(sd_core(NECK_C) > 0)])
_n_top = float(_ns[-2])
NECK_JOINTS = [P_([np.interp(x, _ns, NECK_C[:, k]) for k in range(3)])
               for x in np.linspace(_n_exit, _n_top, NECK_BONES + 1)]
HEAD_TOP = P_(np.array(SKULL_C) + np.array([0.0, 0.0, 0.35]))
BONES = [("rosette", P_((0.0, 0.0, 0.0)), P_((0.0, 0.0, 0.45)), "root")]
for k in range(NECK_BONES):
    BONES.append(("neck.%d" % k, NECK_JOINTS[k], NECK_JOINTS[k + 1], "rosette" if k == 0 else "neck.%d" % (k - 1)))
BONES.append(("head", NECK_JOINTS[-1], HEAD_TOP, "neck.%d" % (NECK_BONES - 1)))
BONES.append(("jaw", P_((0.0, -0.25, 1.86)), P_((0.0, -1.10, 1.92)), "head"))
CHAIN_PTS = {}
for chain, info in sorted(VINE_CL.items()):
    Cd_, L_, s0 = info["C"], info["L"], info["s_exit"]
    sd_ = SD.arclen(Cd_)
    CHAIN_PTS[chain] = [P_([np.interp(x, sd_, Cd_[:, k]) for k in range(3)]) for x in np.linspace(s0, L_, VINE_BONES + 1)]
    for k in range(VINE_BONES):
        BONES.append(("%s.%d" % (chain, k), CHAIN_PTS[chain][k], CHAIN_PTS[chain][k + 1],
                      "rosette" if k == 0 else "%s.%d" % (chain, k - 1)))
arm_data = bpy.data.armatures.new(UNIT + "_rig")
rig = bpy.data.objects.new(UNIT + "_rig", arm_data)
scene.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig
for o in scene.objects:
    o.select_set(o is rig)
bpy.ops.object.mode_set(mode="EDIT")
eb = arm_data.edit_bones.new("root"); eb.head = (0, 0, 0); eb.tail = (0, 0, 0.4); eb.use_deform = False; eb.roll = 0.0
for (nm, h, t_, p) in BONES:
    e = arm_data.edit_bones.new(nm)
    e.head = Vector(h); e.tail = Vector(t_); e.roll = 0.0
    e.parent = arm_data.edit_bones[p]
    e.use_connect = (nm.startswith(("neck", "vine")) and not nm.endswith(".0")) or nm == "head"
    e.use_deform = True
bpy.ops.object.mode_set(mode="OBJECT")
DEFORM = [b[0] for b in BONES]
J = {n: j for j, n in enumerate(DEFORM)}

# ---- weights (<= 4 influences)
Wt = np.zeros((len(VALL), len(DEFORM)))
a_, b_ = RANGE["shell"]
Pw = VALL[a_:b_] + S0
Dsh = np.stack([PART_SDF[gname](Pw) for gname in GROUPS], 1)
own = np.stack([smoothstep(-OWN_BLEND, OWN_BLEND, own_field(Dsh, j)) for j in range(len(GROUPS))], 1)
own[own.sum(1) < 1e-6, :] = np.eye(len(GROUPS))[np.argmax(np.stack([own_field(Dsh, j) for j in range(len(GROUPS))], 1),
                                                          1)[own.sum(1) < 1e-6]]
own /= own.sum(1, keepdims=True)
w_core, w_neck, w_head = own[:, 0], own[:, 1], own[:, 2]
# neck: arc parameter of the nearest dense neck point -> hat weights along the chain (parent = rosette)
dn = np.linalg.norm(Pw[:, None, :] - NECK_C[None, :, :], axis=2)
s_n = _ns[np.argmin(dn, 1)]
Wn = K.vine_weights(np.clip(s_n - _n_exit, 0, _n_top - _n_exit), _n_top - _n_exit, NECK_BONES)
Wt[a_:b_, J["rosette"]] = w_core + w_neck * Wn[:, 0]
for k in range(NECK_BONES):
    Wt[a_:b_, J["neck.%d" % k]] = w_neck * Wn[:, k + 1]
w_jaw = w_head * smoothstep(0.0, 0.05, np.interp(Pw[:, 1], _cy, _cz) - Pw[:, 2]) * smoothstep(-0.30, -0.50, Pw[:, 1])
Wt[a_:b_, J["head"]] = w_head - w_jaw
Wt[a_:b_, J["jaw"]] = w_jaw
for p in PARTS:
    a_, b_ = RANGE[p.name]
    if p.chain is not None:
        chain, s_arc, parent = p.chain
        info = VINE_CL[chain]
        Leff = info["L"] - info["s_exit"]
        Wv = K.vine_weights(np.clip(s_arc - info["s_exit"], 0, Leff), Leff, VINE_BONES)
        Wt[a_:b_, J[parent]] += Wv[:, 0]
        for k in range(VINE_BONES):
            Wt[a_:b_, J["%s.%d" % (chain, k)]] += Wv[:, k + 1]
    else:
        Wt[a_:b_, J[p.bone]] = 1.0
Wt = np.where(Wt > 1e-4, Wt, 0.0)
if (Wt > 0).sum(1).max() > 4:
    idx_ = np.argsort(-Wt, 1, kind="stable")[:, 4:]
    np.put_along_axis(Wt, idx_, 0.0, 1)
Wt /= np.maximum(Wt.sum(1), 1e-30)[:, None]
low.vertex_groups.clear()
for j, n in enumerate(DEFORM):
    vg = low.vertex_groups.new(name=n)
    for i in np.nonzero(Wt[:, j] > 0)[0]:
        vg.add([int(i)], float(Wt[i, j]), "REPLACE")
infl = (Wt > 0).sum(1)
DIG["weights"] = sha(Wt)
rep["weights"] = {"max_influences": int(infl.max()), "unweighted": int((infl == 0).sum()),
                  "sum_dev_max": float(np.abs(Wt.sum(1) - 1.0).max()),
                  "per_bone_dominant": {n: int((np.argmax(Wt, 1) == j).sum()) for j, n in enumerate(DEFORM)},
                  "rule": "shell: rosette / neck / head ownership fields blended over +-%.2f, the neck share spread "
                          "along the neck chain (rigkit.vine_weights on the neck arc), the beak's lower half ahead of "
                          "y -0.3 blends to the jaw; leaves rosette; petals + eyes head; fangs jaw; vines + thorns: "
                          "vine_weights along their chain from where the vine leaves the rosette (the buried root stays "
                          "on the rosette)" % OWN_BLEND}
low.parent = rig
low.matrix_parent_inverse = Matrix.Identity(4)
am = low.modifiers.new("Armature", "ARMATURE"); am.object = rig

# ---- clips (PLACEHOLDER): closed-form periodic curves keyed every frame, every deform bone, integer cycles per loop
for pb in rig.pose.bones:
    pb.rotation_mode = "QUATERNION"
REST = {b.name: np.array(b.matrix_local)[:3, :3] for b in arm_data.bones}
AXV = {"X": (1.0, 0.0, 0.0), "Y": (0.0, 1.0, 0.0), "Z": (0.0, 0.0, 1.0)}
TAU = 2.0 * math.pi
VINE_CHAINS = sorted(VINE_CL)


def local_loc(bone, dw):
    return Vector(REST[bone].T @ np.asarray(dw, float))


def local_quat(bone, rots):
    """World-axis rotations (axis name or a world vector, deg) applied in order -> the bone's basis quaternion."""
    Rw = Matrix.Identity(3)
    for axis, deg in rots:
        av = Vector(AXV[axis]) if isinstance(axis, str) else Vector(tuple(float(c) for c in axis))
        Rw = Matrix.Rotation(math.radians(deg), 3, av) @ Rw
    R0 = Matrix(REST[bone].tolist())
    q = (R0.transposed() @ Rw @ R0).to_quaternion()
    q.normalize()
    if q.w < 0:
        q.negate()
    return q


def wave(u, k, n, spec, phase):
    a0, a1, cyc, lag = spec
    return K.vine_wave(u, k, n, a0, a1, lag, cyc, phase)


def vine_axes(chain):
    side, vn = chain.split(".")[1], chain.split(".")[2]
    az = VINES[vn][0] * (1.0 if side == "L" else -1.0)
    return e_t(az), np.array([0.0, 0.0, 1.0]), vn, side


CLIPS = {"idle": IDLE_N, "walk": WALK_N}
WALK_GROUP = {"L.A": 0, "R.B": 0, "L.C": 0, "R.D": 0, "R.A": 1, "L.B": 1, "R.C": 1, "L.D": 1}


def pose_at(clip, f):
    N = CLIPS[clip]
    u = f / N
    P = {}
    if clip == "idle":
        P["rosette"] = (None, [("Y", 0.6 * math.sin(TAU * u + 0.4)), ("X", 0.5 * math.sin(TAU * u + 2.0))], None)
        nx = 0.0
        for k in range(NECK_BONES):
            ax_ = wave(u, k, NECK_BONES, IDLE_NECK["X"], 0.0)
            ay_ = wave(u, k, NECK_BONES, IDLE_NECK["Y"], 1.3)
            nx += ax_
            P["neck.%d" % k] = (None, [("X", ax_), ("Y", ay_)], None)
        P["head"] = (None, [("X", -0.6 * nx + IDLE_HEAD * math.sin(TAU * 2 * u - 0.7))], None)
        P["jaw"] = (None, [("X", IDLE_JAW * (0.5 - 0.5 * math.cos(TAU * 2 * u)))], None)
        for chain in VINE_CHAINS:
            et, ez, vn, side = vine_axes(chain)
            ph = VINE_PHASE[vn] + (RL_OFF if side == "R" else 0.0)
            sg = 1.0 if side == "L" else -1.0
            for k in range(VINE_BONES):
                P["%s.%d" % (chain, k)] = (None, [(et, wave(u, k, VINE_BONES, IDLE_VINE["T"], ph)),
                                                 (ez, sg * wave(u, k, VINE_BONES, IDLE_VINE["R"], ph + 1.1))], None)
    else:
        lift = WALK_BOB * (0.5 - 0.5 * math.cos(TAU * 2 * u))
        P["rosette"] = ((0.0, 0.0, lift), [("X", -WALK_LEAN + 1.0 * math.sin(TAU * 2 * u)),
                                           ("Y", 1.5 * math.sin(TAU * u))], None)
        for k in range(NECK_BONES):
            P["neck.%d" % k] = (None, [("X", -WALK_NECK / NECK_BONES + 0.8 * math.sin(TAU * 2 * u - 0.6 - 0.5 * k)),
                                       ("Y", -0.8 * math.sin(TAU * u + 0.3 * k))], None)
        P["head"] = (None, [("X", WALK_LEAN + WALK_NECK - 0.8 * math.sin(TAU * 2 * u - 1.2))], None)
        P["jaw"] = (None, [("X", 0.0)], None)
        for chain in VINE_CHAINS:
            et, ez, vn, side = vine_axes(chain)
            grp = WALK_GROUP[side + "." + vn]
            for k in range(VINE_BONES):
                amp = WALK_VINE[0] + (WALK_VINE[1] - WALK_VINE[0]) * k / max(VINE_BONES - 1, 1)
                P["%s.%d" % (chain, k)] = (None, [(et, amp * math.sin(TAU * 2 * u + math.pi * grp - 0.6 * k))], None)
    return P


NEW_ACTS = {}
key_rows = []
for cn, N in CLIPS.items():
    act = bpy.data.actions.new(cn)
    act.use_fake_user = True
    K.assign_action(rig, act)
    for f in range(N + 1):                     # frames 1..N+1; frame N+1 == frame 1
        P = pose_at(cn, f % N)
        for bn in DEFORM:
            loc, rots, sc = P.get(bn, (None, [], None))
            pb = rig.pose.bones[bn]
            pb.location = local_loc(bn, loc) if loc is not None else Vector((0.0, 0.0, 0.0))
            pb.rotation_quaternion = local_quat(bn, rots) if rots else Quaternion()
            pb.scale = sc if sc is not None else (1.0, 1.0, 1.0)
            for ch in ("location", "rotation_quaternion", "scale"):
                pb.keyframe_insert(ch, frame=f + 1)
            key_rows.append(list(pb.location) + list(pb.rotation_quaternion) + list(pb.scale))
    for fc in K.action_fcurves(act):
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"
    act.use_frame_range = True
    act.frame_start, act.frame_end = 1, N + 1
    act.use_cyclic = True
    act["loop_seconds"] = N / K.FPS
    NEW_ACTS[cn] = act
DIG["keys"] = sha(np.array(key_rows))


def eval_coords(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    m_ = ev.to_mesh()
    co = np.empty(len(m_.vertices) * 3); m_.vertices.foreach_get("co", co)
    ev.to_mesh_clear()
    M_ = np.array(ob.matrix_world)
    return co.reshape(-1, 3) @ M_[:3, :3].T + M_[:3, 3]


samples = []
clip_rep = {}
for cn, N in CLIPS.items():
    K.assign_action(rig, NEW_ACTS[cn])
    first = last = None
    minz, root_off, tipmove = [], [], []
    rest_tips = {c: Vector(arm_data.bones["%s.%d" % (c, VINE_BONES - 1)].tail_local) for c in VINE_CHAINS}
    for f in range(1, N + 2):
        scene.frame_set(f)
        C = eval_coords(low)
        samples.append(C[::7])
        if f == 1:
            first = C
        if f == N + 1:
            last = C
        minz.append(float(C[:, 2].min()))
        root_off.append(float((rig.matrix_world @ rig.pose.bones["root"].head).length))
        tipmove.append(max((rig.pose.bones["%s.%d" % (c, VINE_BONES - 1)].tail - rest_tips[c]).length for c in VINE_CHAINS))
    clip_rep[cn] = {"frames": [1, N + 1], "period_frames": N, "seconds": round(N / K.FPS, 3), "cyclic": True,
                    "seam_mm": round(float(np.linalg.norm(first - last, axis=1).max()) * 1000, 6),
                    "root_offset_max": round(max(root_off), 8), "min_z": round(min(minz), 4),
                    "vine_tip_travel_max": round(max(tipmove), 4), "status": "PLACEHOLDER"}
    print("CLIP", cn, json.dumps(clip_rep[cn]))
DIG["clip_samples"] = sha(np.concatenate(samples))
rep["clips"] = clip_rep
rig.animation_data.action = None
for pb in rig.pose.bones:
    pb.location = (0, 0, 0); pb.rotation_quaternion = (1, 0, 0, 0); pb.scale = (1, 1, 1)
scene.frame_set(1)
scene.frame_start, scene.frame_end = 1, IDLE_N + 1
rep["bones"] = [{"name": b.name, "parent": b.parent.name if b.parent else None, "deform": b.use_deform,
                 "head": [round(v, 4) for v in b.head_local], "tail": [round(v, 4) for v in b.tail_local]} for b in arm_data.bones]
rep["bone_count"] = len(arm_data.bones)
rep["deform_bone_count"] = len(DEFORM)
rig["conquest_rig"] = ("petalfang v1: root > rosette > neck.0 > neck.1 > neck.2 > head > jaw; "
                       "rosette > vine.{L,R}.{A,B,C,D}.{0,1,2} (one chain per vine)")
low["conquest_clips"] = ["idle", "walk"]
low["conquest_clip_status"] = ("PLACEHOLDER (movement intent unanswered, OPEN-QUESTIONS R1): idle = neck sway + head "
                               "counter-nod + jaw flex + vine curl waves (4 s); walk = in-place shuffle: rosette bob + "
                               "lean, vines rowing in two alternating groups (2 s)")
for m in list(bpy.data.materials):
    if m.users == 0:
        bpy.data.materials.remove(m)
DIG_ALL = hashlib.sha256(json.dumps(DIG, sort_keys=True).encode()).hexdigest()[:16]
rep["digest"] = {"parts": DIG, "combined": DIG_ALL}
if DIGEST_ONLY:
    json.dump({"digest": rep["digest"], "tris": report["tris"]["total"], "seconds": round(time.time() - T0, 1)},
              open(DIGEST_ONLY, "w"), indent=1)
    print("DIGEST", DIG_ALL, json.dumps(DIG))
    sys.stdout.flush(); os._exit(0)
os.makedirs(os.path.dirname(OUT_RIGGED), exist_ok=True)
set_tex_paths("//../improved/textures/")
bpy.ops.wm.save_as_mainfile(filepath=OUT_RIGGED, copy=True, compress=True, relative_remap=False)

# =========================================================================== 9. glb + skins
for o in scene.objects:
    o.select_set(o in (rig, low))
bpy.context.view_layer.objects.active = rig
K.assign_action(rig, NEW_ACTS["idle"])
t = time.time()
import export_glb as _EG; _EG.add_glow_attr([o for o in scene.objects if o.select_get() and o.type == "MESH"])
bpy.ops.export_scene.gltf(filepath=OUT_GLB, export_format="GLB", use_selection=True, export_yup=True, export_apply=False,
                          export_animations=True, export_animation_mode="ACTIONS", export_materials="EXPORT",
                          export_skins=True, export_def_bones=False, export_attributes=True)
rig.animation_data.action = None


def glb_carries(path):
    import struct
    data = open(path, "rb").read()
    L = struct.unpack("<I", data[12:16])[0]
    js = json.loads(data[20:20 + L])
    prims = [(m.get("name"), p) for m in js.get("meshes", []) for p in m["primitives"]]
    return {"materials": [{"name": m.get("name"), "alphaMode": m.get("alphaMode", "OPAQUE"),
                           "doubleSided": m.get("doubleSided", False),
                           "textures": sorted(k for k in m.get("pbrMetallicRoughness", {}) if k.endswith("Texture"))
                           + (["normalTexture"] if "normalTexture" in m else [])} for m in js.get("materials", [])],
            "primitives": [{"mesh": n, "material": js["materials"][p["material"]]["name"] if "material" in p else None,
                            "colour_sets": sorted(k for k in p["attributes"] if k.startswith("COLOR"))} for n, p in prims],
            "nodes": sorted(n.get("name") for n in js.get("nodes", [])),
            "animations": [a.get("name") for a in js.get("animations", [])], "skins": len(js.get("skins", [])),
            "joints": len(js["skins"][0]["joints"]) if js.get("skins") else 0,
            "extensionsUsed": js.get("extensionsUsed", [])}


rep["glb"] = {"path": OUT_GLB, "bytes": os.path.getsize(OUT_GLB), "seconds": round(time.time() - t, 1),
              "carries": glb_carries(OUT_GLB),
              "structure": "armature identity + skinned 'petalfang' (one opaque body material); natural sheet scale; "
                           "kept in-game height %.3f m -> import scale %.5f; report-only cell fit %.5f"
                           % (GAME_HEIGHT_M, GAME_HEIGHT_M / H, k_fit)}
geo0 = geometry_digest([low])
rep["skins"] = {"default": {"file": OUT_RIGGED, "palette": PAL.table(pal_default)},
                "extra": [s_ for s_ in PAL.list_skins(UNIT) if s_ != "default"]}
for skin in [s_ for s_ in PAL.list_skins(UNIT) if s_ != "default"]:
    pal_s = PAL.load(UNIT, skin)
    counts_s = repaint([low], pal_s)
    out_s = OUT_RIGGED[:-6] + "__%s.blend" % skin
    bpy.ops.wm.save_as_mainfile(filepath=out_s, copy=True, compress=True, relative_remap=False)
    rep["skins"][skin] = {"file": out_s, "palette": PAL.table(pal_s), "region_faces": counts_s,
                          "geometry_colour_uv_digest": geometry_digest([low])}
repaint([low], pal_default)
rep["skins"]["repaint_proof"] = {"rule": "a skin is a pure palette swap: same regions/faces/vertices; default restored",
                                 "default_digest_before": geo0, "default_digest_after_restore": geometry_digest([low])}
rep["improved_report"] = OUT_IMPROVED[:-6] + ".json"
rep["seconds"] = round(time.time() - T0, 1)
json.dump(rep, open(OUT_RIGGED[:-6] + ".json", "w"), indent=1, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o))
print("RIG_DONE", json.dumps({k: rep[k] for k in ("bone_count", "weights", "digest", "seconds")}))
print("GLB", json.dumps(rep["glb"]["carries"]))
sys.stdout.flush()
os._exit(0)
