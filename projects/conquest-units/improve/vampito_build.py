"""Vampito (RE-FORGE, v1 draft: a mosquito-vampire hovering with bat wings spread) -- the MODEL, from scratch off the
artist-approved Astra sheet, one headless run (firefly pattern, BUILD_CONTRACT).

    blender --background --factory-startup --python improve/vampito_build.py -- \
        [--preview <out.blend>]          (geometry + regions + palette + materials only: no bake, no rig -- fast look loop)
        [--digest-only <out.json>]       (the whole pipeline, saves NOTHING but the digest json: the twin determinism probe)
        [--set NAME=value ...]           (exploration override of a tunable constant; the committed build uses none)

Spec: design/review-log.md 2026-12-15 "NEW UNIT: Re-forge of Vampito (Astra sheet, artist-approved)" (binding reading)
+ the sheet design/reference/vampito-character-sheet.png (intake: design/reference/vampito/intake.json). Artist
(verbatim): "vampito approved"; earlier, still binding: "[it] fly/hover" (2026-09-25).
RE-FORGE: same conquest_character_id 'vampito'; it replaces game/characters/models/dark/vampito_forge.glb only after
artist approval (nothing is written into the Conquest checkout). Tier kept: crowd [3000, 12000] (forge improved/
vampito.json of the previous unit; roster vampito.tres, clips idle + walk). In-game height: OPEN (V1) -- the current
game model stands 1.10 m; the model stays in sheet units, the import scale is reported (scale policy 2026-09-25).
The previous improve/vampito_build.py (the mosquitopire wave) is REPLACED by this fresh firefly-pattern build.

UNITS: sheet units, 1 unit = 100 px of the sheet. Front view: z = (585 - y_px) / 100, x = (x_px - 275) / 100; side view
(faces image-LEFT = the unit's front, -Y): z = (585 - y_px) / 100, y = (x_px - 1119) / 100. Every measured constant cites
its view + rows ('runs' = the intake view_masks.png silhouette runs at those rows). FLOOR: the hovering unit's lowest
point, the abdomen tip, is z = 0 at rest (brief). DEPTHS: NO PROXY (sheet_proxy not run: meshgen down) -> every depth
below comes from the sheet's side view alone.

Pipeline (firefly order, BUILD_CONTRACT):
  1. BODY SHELL = one SDF (smooth unions): skull + snout, neck, thorax + shoulders + waist, the swollen abdomen (a lathe
     profile on a slightly leaning axis). Marching tets = the HIGH (bake source); collapse decimation = the LOW shell.
  2. REGIONS on the shell, every boundary iso-cut: bone head / pale thorax / blood-red abdomen by SDF ownership, and
     the three dark SEGMENT BANDS as painted colour bands (iso-cuts of the abdomen-axis field; no crease geometry).
  3. PARTS (vampito_parts.py, all closed): two red COMPOUND EYES (facet checker + a highlight puck), two thin black
     ANTENNAE, the TWIN curved BEAKS (bone -> grey -> blood-red tips), the FUR RUFF (4 rows of chunky leaf tufts round
     the neck and shoulders), two WINGS: bony upper arm + fore strut (flattened tubes meeting in the wrist peak), two
     thin finger struts, the MEMBRANE (a closed thin slab with 3 torn holes and a ragged trailing edge). The rest pose is
     mirror-symmetric: the +X half of every off-midline part is built and mirrored.
  4. palette (palettes.py regions -> Col / Glow), flat shaded, Smart UV, bake normal + AO from the HIGH (SDF shell + the
     DENSE twin of every part) AGAINST THE FLAT LOW (BUILD_CONTRACT step 5), seed 0; the cage from ALL parts; AO reach
     0.30 / 64 samples (batch lesson 2026-12-15).
  5. RIG: root > thorax > head; thorax > abdomen.0 > abdomen.1; thorax > wing.{L,R}.upper > wing.{L,R}.{fore,finger}.
     Clips idle (hover) + walk (hover-drift) = PLACEHOLDER to the answered intent (fly/hover). glb export.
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
import vampito_parts as VP   # noqa: E402

# =========================================================================== TUNABLE CONSTANTS
# (artist-facing names in the comments; sheet units = sheet px / 100; front -Y, floor z = 0 at the abdomen tip)
UNIT = "vampito"
CHAR_ID = "vampito"                   # roster id (Conquest game/characters/roster/vampito.tres) -- re-forge, same id
TIER = "crowd"                        # kept from the current unit (forge improved/vampito.json tier crowd [3000, 12000])
TRI_BUDGET = [3000, 12000]
CELL_MAX_H, CELL_MAX_FP = 1.8, 1.9    # Conquest regular-cell ceilings -- REPORT ONLY (scale policy 2026-09-25)
GAME_HEIGHT_M = 1.10                  # current game model height (review-log: height OPEN V1) -> import scale reported
SDF_STEP = 0.015                      # "surface finish": SDF sampling step of the shell (the bake high)
SDF_BAND = 0.16                       # > the largest smooth-union k (0.10) + 2 steps (BUILD_CONTRACT hazard)
BODY_TRIS = 2900                      # "body mesh detail": shell decimation target (before the colour cuts)
CUT_SNAP = 0.18                       # iso-cut: crossings this close to a vertex snap to it (no sliver triangles)
BAND_SNAP = 0.04                      # ... the thin abdomen bands snap less (a band is narrower than a shell edge)
# ---- head: skull ellipsoid + a short snout the beaks grow from
SKULL_C = (0.0, -0.385, 2.08)         # skull centre: front view head top z 2.32 (y 353) / skull sides x 252-300 at z 2.25;
SKULL_R = (0.22, 0.24, 0.245)         #   side view skull back y -0.14 (x 1105, rows z 2.07-2.15), front at the eye -0.63
SNOUT = ((0.0, -0.48, 2.00), 0.15, (0.0, -0.63, 1.96), 0.08)   # "snout": the face tapers to the beak root (side view
                                      #   x 1056-1060, y 385-390: the beaks leave the skull front-low)
NECK = ((0.0, -0.27, 1.70), 0.12, (0.0, -0.30, 1.92), 0.095)   # "neck": front x 263-287 (hw 0.12) at y 395
# ---- thorax: the pale bony chest (side view: it bulges forward of the abdomen, the body leans)
THORAX_C = (0.0, -0.27, 1.43)         # side runs z 1.27 y -0.42..-0.04, z 1.43 y -0.49..-0.05 (x 1070-1114)
THORAX_R = (0.33, 0.215, 0.29)        # "chest size": front hw 0.325 at z 1.27-1.43 (x 244-309); top under the ruff z 1.72
SHOULDER = ((0.30, -0.18, 1.66), 0.13)   # shoulder balls (+X, mirrored) the wing arms root in (hidden by the ruff)
WAIST = ((0.0, -0.13, 1.18), 0.18, (0.0, -0.085, 1.00), 0.165)   # "waist": front hw 0.18 at z 1.03 (x 258-294), side
                                      #   z 1.03 y -0.25..+0.08 (x 1094-1127)
# ---- abdomen: (z, half width) from the front view runs; depth = width x ABD_DEPTH; the axis leans forward with height
ABD_PROFILE = [(1.02, 0.12), (0.97, 0.20), (0.93, 0.225), (0.87, 0.243), (0.79, 0.262), (0.71, 0.276), (0.63, 0.281),
               (0.55, 0.281), (0.47, 0.275), (0.39, 0.262), (0.31, 0.240), (0.23, 0.205), (0.15, 0.160), (0.08, 0.105),
               (0.03, 0.055), (0.0, 0.0)]    # front runs: z 0.95 x 254-298, 0.71 248-304, 0.31 252-300, 0.07 266-286
ABD_DEPTH = 0.93                      # "abdomen depth": side half depth / front half width (side z 0.55 y -0.31..+0.23)
ABD_LEAN = -0.079                     # "abdomen lean": axis y per unit z (side centres z 0.95 -0.075, 0.55 -0.04, 0.07 0.0)
ABD_BANDS = [0.82, 0.59, 0.31]        # "segment bands": band centres along the axis (front column x 262-288: dark rows
ABD_BAND_HW = 0.018                   #   y 504 / 526 / 554) and half width (~3.5 px)
# ---- eyes: red compound domes (+X, mirrored)
EYE_C = (0.175, -0.53, 2.15)          # front eye centres x 258 / 292 at y 368; side eye centre x 1064, y 373
EYE_R = 0.105                         # "eye size": front eye 250-270 x 358-378 (~21 px)
EYE_AXIS = (0.62, -0.75, 0.12)        # the dome faces out + forward (seen round from the front AND the side)
EYE_HL = (0.40, 0.25, 0.024)          # "eye highlight": (up share, inward share of the dome, puck radius)
# ---- antennae (+X, mirrored): a quadratic arc from the skull top-front, bowing outward
ANT_PTS = [(0.07, -0.50, 2.27), (0.095, -0.58, 2.47), (0.13, -0.70, 2.63), (0.18, -0.83, 2.73), (0.24, -0.96, 2.78)]
                                      # "antenna curl" (+X; Catmull through these): FRONT bases x 268 / 282 at y 352, the
                                      #   line bends OUTWARD with height (x +-0.11 at z 2.55, tips x 252 / 300 at y 300);
                                      #   SIDE the line rises steeply then ARCHES FORWARD (tips x 1023-1040, y -0.96..-0.79
                                      #   at z 2.62-2.67). The tip z 2.78 splits the front (2.85) / side (2.65) heights.
ANT_R = (0.020, 0.012)                # "antenna thickness" root / tip (sheet line 3-4 px: never thinner than drawn)
# ---- twin beaks: side-view centre line (y, z), at x = +-BEAK_X (front: two parallel tusks x 266-284)
BEAK_X = 0.045
BEAK_PTS = [(-0.52, 2.00), (-0.64, 1.95), (-0.76, 1.885), (-0.86, 1.81), (-0.94, 1.73), (-1.00, 1.65), (-1.045, 1.56),
            (-1.075, 1.47), (-1.093, 1.38), (-1.10, 1.29), (-1.10, 1.21), (-1.098, 1.14)]   # side run centres z 1.83
                                      #   1034, 1.67 1021, 1.51 1012, 1.35 1009, 1.19 1008 (tip y 470)
BEAK_R = [0.050, 0.048, 0.045, 0.042, 0.039, 0.036, 0.033, 0.030, 0.026, 0.020, 0.012, 0.0]   # "beak thickness"
BEAK_REG = ["beak"] * 5 + ["beak_shade"] * 2 + ["beak_tip"] * 5    # bone -> grey -> red from z ~1.56 (front y 430)
# ---- fur ruff: rows of leaf tufts rooted on the body (z, count, length, droop deg, width, front gap deg)
RUFF_AXIS_Y = -0.24                   # the ruff rings centre on the neck / thorax line
RUFF_ROWS = [(1.96, 7, 0.20, 10.0, 0.18, 0.0), (1.86, 9, 0.28, 24.0, 0.22, 0.0), (1.75, 10, 0.32, 38.0, 0.24, 15.0),
             (1.63, 10, 0.29, 52.0, 0.25, 40.0), (1.50, 14, 0.40, 62.0, 0.26, 125.0), (1.38, 18, 0.40, 70.0, 0.27, 140.0),
             (1.26, 20, 0.34, 76.0, 0.25, 150.0)]
                                      # (z, count per HALF ring over 0-180 deg, length, droop deg, width, front gap deg);
                                      #   rows stagger by half a spacing. FRONT: ruff x 225-325 (hw 0.50) at y 395-445;
                                      #   SIDE: the mane runs z 1.12-1.95 and juts back to y +0.36 (behind the wing);
                                      #   the three lowest rows exist only at the back (the mane hanging down the back; the
                                      #   front view shows no fur below z 1.45 beyond the chest)
RUFF_LEN_FB = (0.70, 1.50)            # "ruff length" multiplier at the front / at the back (shorter over the chest)
RUFF_BACK_LIFT = 18.0                 # "mane jut": the back tufts droop this many deg less (they jut back, side view)
RUFF_THICK = 0.045                    # "tuft thickness" (chunky cards)
RUFF_SINK = 0.035                     # each tuft roots this far inside the body surface
RUFF_TIP = 0.40                       # the lighter grey tip share of each tuft
RUFF_JITTER = (0.12, 6.0, 8.0, 0.10)  # per-tuft variation: length share, azimuth deg, droop deg, width share
# ---- wings (+X, mirrored): the bone line in the frontal (x, z) plane; y = WING_Y[0] + WING_Y[1] (x - shoulder x)
WING_ROOT = (0.20, 1.60)              # the upper arm roots inside the shoulder / ruff
WING_S = (0.30, 1.66)                 # "shoulder joint"
WING_W = (1.61, 2.63)                 # "wrist peak" (bone centre): front peak tops x 100-124 / 428-451 at z 2.79 (apex z
                                      #   2.82 at x +-1.64 forms where the two bones' top edges meet)
WING_T = (2.43, 1.31)                 # "wing tip": front tips x 28 / 512 at y 452-455
WING_Y = (-0.06, 0.17)                # "wing sweep": the wing leans back outward (side view: wing at the peak y +0.08..
                                      #   +0.21, x 1127-1140; tips behind the body y +0.34, x 1153 at z 1.35)
ARM_R = [(0.0, 0.070), (0.06, 0.105), (0.16, 0.088), (0.40, 0.080), (0.70, 0.084), (0.90, 0.096), (1.0, 0.118)]
                                      # "upper arm thickness": ROUND bone radius by share root (0) .. shoulder knuckle
                                      #   (0.06) .. wrist knuckle (1): front arm band ~19 px across mid-arm (y 360-390),
                                      #   side strut 0.2 deep at the peak
STRUT_R = [(0.0, 0.115), (0.08, 0.100), (0.25, 0.080), (0.50, 0.058), (0.75, 0.036), (0.92, 0.018), (1.0, 0.0)]
                                      # "fore strut thickness" wrist -> tip (front: ~24 px wide at the wrist, a point at
                                      #   the tip x 28 / 512, y 453)
PEAK_H = 0.17                         # "wrist peak": the rounded knuckle apex stands this far above the wrist centre
PEAK_R = (0.112, 0.085, 0.050)        #   (sheet apex z 2.82): a round cone wrist -> apex, radii base / mid / apex
FINGERS = [(1.02, 1.47), (1.92, 1.35)]   # "finger struts": end points on the trailing edge (sheet: faint ribs fanning
FINGER_R = (0.018, 0.010)             #   down from the peak through the membrane, drawn DARK), radius root / end
TRAIL = [(0.22, 1.46), (0.60, 1.48), (1.00, 1.47), (1.30, 1.43), (1.60, 1.37), (1.95, 1.33), (2.25, 1.31), (2.36, 1.335)]
                                      # "trailing edge": front runs: membrane bottom z 1.47 at |x| 0.6-1.2 (y 442), z 1.35
                                      #   at |x| 1.75-2.25 (y 450), meeting the tip
MEM_TOP_END = 0.965                   # the membrane's top edge runs along the fore strut to this share toward the tip
MEM_THICK = 0.025                     # "membrane thickness" (a closed thin slab)
MEM_BACK = 0.06                       # the trailing edge hangs this much further back than the bone line
MEM_NU, MEM_NV = 20, 10               # "membrane detail": base columns along / rows across
MEM_RAG = 0.09                        # "ragged edge": notch depth (share of the membrane height) on the trailing edge
MEM_VEINS = [0.16, 0.34, 0.52, 0.71, 0.86]   # "vein lines": column shares of the dark veins (bone -> trailing edge;
MEM_VEIN_W = 0.006                    #   sheet: thin near-black lines, dark10 (44, 27, 29)), half width in u share
MEM_HOLES = [(1.55, 2.22, 0.20, 0.14, 13, 0.40, 3.0, 0.3), (1.78, 1.53, 0.17, 0.075, 13, 0.45, 7.0, 0.0)]
                                      # "tear holes" (x, z, radius x, radius z, outline points, jag, seed, rot): the
                                      #   sheet's two torn holes per wing -- A under the wrist peak (background visible
                                      #   x 100-140 / 410-450, y 348-375 -> |x| 1.35-1.75, z 2.10-2.37), B near the
                                      #   trailing edge (x 81-113 / 437-469, y 426-438 -> |x| 1.62-1.94, z 1.47-1.59)
MEM_BANDS = (0.22, 0.20)              # membrane colour bands: the red trailing band below v 0.22; the darker inner panel
                                      #   for u below 0.20 (sheet: trailing band (105, 57, 60), near the body (60, 41, 42),
                                      #   mid (69, 44, 46) -- medians of the drawn membrane pixels, both wings)
# ---- bake
BAKE_RES = (1024, 512)                # normal, AO texture sizes (crowd tier)
AO_DIST, AO_SAMPLES = 0.30, 64        # "AO reach / smoothness" (batch lesson 2026-12-15: 16 samples mottle crevices)
# ---- rig + clips (movement intent answered: "fly/hover"; the clips are PLACEHOLDERS to it). 24 fps, integer cycles.
HOVER_FRAC = 0.12                     # "hover height": both clips lift the thorax this share of the rest height
IDLE_N = 48                           # "idle loop": 2 s
IDLE_BEAT = (2, 20.0, 3.0, 0.6)       # "wing beat": cycles per loop, FLAP deg (bat-like up / down about the body axis
                                      #   Y), sweep deg (fore / aft about Z, small), fore / finger lag (rad)
IDLE_BOB = 0.025                      # thorax bob (units, 2 cyc: up on the forward stroke)
IDLE_ABD = (3.0, 1)                   # "abdomen sway" deg (side to side), cycles
IDLE_HEAD = 1.5                       # head nod deg
WALK_N = 36                           # "drift loop": 1.5 s
WALK_BEAT = (3, 26.0, 4.0, 0.7)       # faster, deeper flap
WALK_BOB = 0.02
WALK_LEAN = 12.0                      # "lean into the drift": nose-down pitch deg
WALK_HEAD_COUNTER = 0.6               # the head undoes this share of the lean (gaze stays level)
WALK_ABD_TRAIL = 6.0                  # the abdomen trails back deg
WALK_SWEEP_BACK = 5.0                 # the wings ride swept back this many deg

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
          "design/reference/vampito-character-sheet.png (Astra vampito-v2, artist-approved)", "tier": TIER,
          "tri_budget": TRI_BUDGET, "units": "sheet units: 1 unit = 100 px of the reference sheet; floor z = 0 at the "
          "abdomen tip (the hovering unit's lowest point)",
          "depth_source": "side view alone (no proxy: sheet_proxy.py not run, meshgen down)", "overrides": OVERRIDES}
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


def bm_from(V, F):
    bm = bmesh.new()
    for p in V:
        bm.verts.new(p)
    bm.verts.ensure_lookup_table()
    for f in F:
        bm.faces.new([bm.verts[i] for i in f])
    bm.verts.index_update()
    return bm


for o in list(bpy.data.objects):                 # factory scene: cube, camera, light never reach the outputs
    bpy.data.objects.remove(o, do_unlink=True)
for m in list(bpy.data.meshes):
    bpy.data.meshes.remove(m)

# =========================================================================== 1. body shell SDF
t_sdf = time.time()
_az = np.array([p[0] for p in ABD_PROFILE]); _ar = np.array([p[1] for p in ABD_PROFILE])
_dense = SD.catmull(np.stack([np.zeros_like(_az), _az, _ar], 1), 10)
AZ_, AR_ = _dense[:, 1], np.clip(_dense[:, 2], 0.0, None)
_o = np.argsort(AZ_, kind="stable"); AZ_, AR_ = AZ_[_o], AR_[_o]
AZ0, AZ1 = float(min(_az)), float(max(_az))


def abd_r(z):
    return np.interp(z, AZ_, AR_, left=0.0, right=0.0)


def sd_abdomen(P):
    yc = ABD_LEAN * P[:, 2]
    d = np.hypot(P[:, 0], (P[:, 1] - yc) / ABD_DEPTH) - abd_r(P[:, 2])
    return np.maximum(d, np.maximum(AZ0 - P[:, 2], P[:, 2] - AZ1))


def sd_head(P):
    d = SD.sd_ellipsoid(P, SKULL_C, SKULL_R)
    d = SD.smin(d, SD.sd_round_cone(P, SNOUT[0], SNOUT[2], SNOUT[1], SNOUT[3]), 0.06)
    return SD.smin(d, SD.sd_round_cone(P, NECK[0], NECK[2], NECK[1], NECK[3]), 0.06)


_SH_L = np.array(SHOULDER[0]); _SH_R = _SH_L * np.array([-1.0, 1.0, 1.0])


def sd_thorax(P):
    d = SD.sd_ellipsoid(P, THORAX_C, THORAX_R)
    d = SD.smin(d, np.minimum(SD.sd_sphere(P, _SH_L, SHOULDER[1]), SD.sd_sphere(P, _SH_R, SHOULDER[1])), 0.10)
    return SD.smin(d, SD.sd_round_cone(P, WAIST[0], WAIST[2], WAIST[1], WAIST[3]), 0.08)


def sd_body(P):
    return SD.smin(SD.smin(sd_thorax(P), sd_head(P), 0.08), sd_abdomen(P), 0.06)


PART_SDF = {"head": sd_head, "thorax": sd_thorax, "abdomen": sd_abdomen}
GROUP_REGION = {"head": "bone", "thorax": "thorax", "abdomen": "abdomen"}
GROUPS = list(PART_SDF)
g = SD.Grid((-0.48, -0.80, -0.03), (0.48, 0.34, 2.36), SDF_STEP, SDF_BAND)
g.apply(sd_thorax, (-0.45, -0.50, 0.95), (0.45, -0.03, 1.80), 0.0)
g.apply(sd_head, (-0.24, -0.72, 1.66), (0.24, -0.12, 2.34), 0.08)
g.apply(sd_abdomen, (-0.30, -0.36, -0.01), (0.30, 0.28, 1.03), 0.06)
HV, HF = SD.polygonise(g)
HF = [list(map(int, f)) for f in HF]
HV, HF, crumbs = keep_islands(HV, HF, 0.02)
report["sdf"] = {"step": SDF_STEP, "band": SDF_BAND, "grid": g.n.tolist(), "ops": g.ops, "high_tris": len(HF),
                 "high_verts": len(HV), "crumbs": crumbs, "seconds": round(time.time() - t_sdf, 1)}
print("SDF", json.dumps(report["sdf"]))


def surface_along(origin, direction, r_max=1.0):
    """the body surface point on the ray origin + t * direction (bisection on sd_body, origin inside)"""
    o = np.asarray(origin, float); d = unit(direction)
    a, b = 0.0, r_max
    for _ in range(40):
        m = 0.5 * (a + b)
        if sd_body((o + d * m)[None])[0] < 0:
            a = m
        else:
            b = m
    return o + d * 0.5 * (a + b)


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
print("RETOPO", json.dumps(report["retopo"]))

# =========================================================================== 3. region fields + iso cuts on the shell
DGR = np.stack([PART_SDF[gname](LV) for gname in GROUPS], 1)


def own_field(D, j):
    return np.delete(D, j, axis=1).min(1) - D[:, j]       # > 0 where group j owns the surface


def band_field(P):
    """position along the (leaning) abdomen axis: the segment bands are rings across it"""
    a = unit([0.0, ABD_LEAN, 1.0])
    return np.asarray(P, float) @ a


FIELDS = {"f_" + gname: own_field(DGR, j) for j, gname in enumerate(GROUPS)}
FIELDS["band"] = band_field(LV)
bm = bm_from(LV, LF)
LAY = {k: bm.verts.layers.float.new(k) for k in FIELDS}
for v in bm.verts:
    for k, arr in FIELDS.items():
        v[LAY[k]] = float(arr[v.index])


def iso_cut(key, tau, gate=None, snap=None):
    L = LAY[key]
    snap = CUT_SNAP if snap is None else snap
    eps = 1e-5 * max(1.0, abs(tau))
    on = lambda v: abs(v[L] - tau) <= eps
    side = lambda v: 0 if on(v) else (1 if v[L] > tau else -1)
    ok = (lambda a, b: True) if gate is None else gate
    for e in bm.edges:
        a, b = e.verts
        sa, sb = side(a), side(b)
        if sa * sb < 0 and ok(a, b):
            tt = (tau - a[L]) / (b[L] - a[L])
            if tt < snap:
                a[L] = tau
            elif tt > 1 - snap:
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
    pairs_ = []
    for f in bm.faces:
        vs = list(f.verts)
        sides = [side(v) for v in vs]
        if not (1 in sides and -1 in sides):
            continue
        cv = [v for v, s_ in zip(vs, sides) if s_ == 0]
        if len(cv) == 2:
            pairs_.append(cv)
    for cv in pairs_:
        bmesh.ops.connect_verts(bm, verts=cv)
    big = [f for f in bm.faces if len(f.verts) > 3]
    if big:
        bmesh.ops.triangulate(bm, faces=big)
    return {"field": key, "tau": round(float(tau), 4), "edge_splits": len(cuts), "face_connects": len(pairs_)}


TOL = 0.01
in_abd = lambda a, b: a[LAY["f_abdomen"]] > -TOL and b[LAY["f_abdomen"]] > -TOL
CUTS = [("f_head", 0.0, None, None), ("f_abdomen", 0.0, None, None)]
for zb in ABD_BANDS:
    CUTS += [("band", zb - ABD_BAND_HW, in_abd, BAND_SNAP), ("band", zb + ABD_BAND_HW, in_abd, BAND_SNAP)]
t = time.time()
cut_log = [iso_cut(k_, tau_, gate_, sn_) for k_, tau_, gate_, sn_ in CUTS]
bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3])
bm.verts.index_update(); bm.faces.index_update()
CV = np.array([v.co[:] for v in bm.verts])
CF = [[v.index for v in f.verts] for f in bm.faces]
FVAL = {k: np.array([np.mean([v[LAY[k]] for v in f.verts]) for f in bm.faces]) for k in LAY}
bm.free()
owner = np.argmax(np.stack([FVAL["f_" + gname] for gname in GROUPS], 1), 1)
shell_reg = np.array([GROUP_REGION[GROUPS[o]] for o in owner], dtype=object)
is_abd = owner == GROUPS.index("abdomen")
for zb in ABD_BANDS:
    shell_reg[is_abd & (np.abs(FVAL["band"] - zb) < ABD_BAND_HW)] = "abdomen_band"
report["iso_cuts"] = {"cuts": cut_log, "seconds": round(time.time() - t, 1), "shell_tris_after_cuts": len(CF)}


# =========================================================================== 4. parts (low + the dense bake twin)
def wing_y(x, v=1.0):
    return WING_Y[0] + WING_Y[1] * (x - WING_S[0]) + MEM_BACK * (1.0 - v)


def w3(p2, v=1.0):
    return np.array([p2[0], wing_y(p2[0], v), p2[1]])


WN = unit([-WING_Y[1], 1.0, 0.0])                       # the wing plane normal (+X wing)
_S2, _W2, _T2, _R2 = (np.array(p, float) for p in (WING_S, WING_W, WING_T, WING_ROOT))
DIR_IN = unit(_W2 - _S2); DIR_OUT = unit(_T2 - _W2)
WING_INFO = {}


def build_parts(dense):
    """every closed part, LOW (dense False) or its HIGH bake twin (dense True); same names, same order."""
    out = []

    def add(name, V, F, R, bone=None, kind=None, mirror=True, data=None):
        p = VP.Part(name + (".L" if mirror else ""), V, F, R, bone=bone)
        p.kind = kind; p.data = data
        out.append(p)
        if mirror:
            Vm, Fm = VP.mirror_x(V, F)
            q = VP.Part(name + ".R", Vm, Fm, R, bone=None if bone is None else bone.replace(".L", ".R"))
            q.kind = kind; q.data = data
            out.append(q)

    # ---- compound eyes + highlight pucks
    ax = unit(EYE_AXIS)
    V, F, R = VP.compound_eye(EYE_C, ax, EYE_R, dense)
    add("eye", V, F, R, bone="head")
    a_, u_, v_ = VP.frame_from_axis(ax, (0.0, 0.0, 1.0))
    hdir = unit(ax + u_ * EYE_HL[0] + np.array([-1.0, 0.0, 0.0]) * EYE_HL[1])
    hc = np.asarray(EYE_C) + hdir * (EYE_R - 0.004)
    hr = EYE_HL[2]
    V, F, R = VP.lathe([(0.0, -0.010), (hr, 0.0), (0.75 * hr, 0.006), (0.0, 0.009)], ["eye_hl"] * 3,
                       12 if dense else 6, hc, hdir)
    add("eye_hl", V, F, R, bone="head")
    # ---- antennae: Catmull-Rom through ANT_PTS (bending outward in front, arching forward from the side)
    Ca = np.asarray(ANT_PTS, float)
    ra = np.interp(np.linspace(0.0, 1.0, len(Ca)), [0.0, 1.0], ANT_R)
    V, F, R, _ = VP.curve_tube(Ca, ra, ["antenna"] * len(Ca), dense, sides=5, dense_sides=10, base_cap=0.8)
    add("antenna", V, F, R, bone="head")
    # ---- twin beaks
    Cb = np.array([(BEAK_X, y, z) for y, z in BEAK_PTS])
    V, F, R, _ = VP.curve_tube(Cb, BEAK_R, BEAK_REG, dense, sides=7, dense_sides=14, ref=(1.0, 0.0, 0.0), base_cap=0.8)
    add("beak", V, F, R, bone="head")
    # ---- fur ruff: per row a half ring of tufts on the +X side (azimuth 0 = front .. 180 = back), mirrored
    k_t = 0
    for ri, (zr, cnt, L0, droop, wd, gap) in enumerate(RUFF_ROWS):
        for j in range(cnt):
            az = 180.0 * (j + 0.25 + 0.5 * (ri % 2)) / cnt   # 0 = front .. 180 = back (+X half, mirrored); rows stagger
            if az < gap:
                continue
            jt = [VP._h01(k_t * 3 + ri, 11.0 + q) * 2 - 1 for q in range(4)]
            k_t += 1
            az_j = math.radians(az + RUFF_JITTER[1] * jt[1])
            rd = np.array([math.sin(az_j), -math.cos(az_j), 0.0])
            root = surface_along((0.0, RUFF_AXIS_Y, zr), rd) - rd * RUFF_SINK
            bfac = 0.5 * (1.0 - math.cos(az_j))
            L = L0 * (RUFF_LEN_FB[0] + (RUFF_LEN_FB[1] - RUFF_LEN_FB[0]) * bfac) * (1.0 + RUFF_JITTER[0] * jt[0])
            dr = math.radians(droop - RUFF_BACK_LIFT * bfac + RUFF_JITTER[2] * jt[2])
            d = rd * math.cos(dr) + np.array([0.0, 0.0, -math.sin(dr)])
            V, F, R = VP.tuft(root, d, L + RUFF_SINK, wd * (1.0 + RUFF_JITTER[3] * jt[3]), RUFF_THICK, 0.06 * L,
                              RUFF_TIP, ("fur", "fur_tip"), dense, seed=k_t)
            add("tuft.%d.%02d" % (ri, j), V, F, R, bone="thorax")
    # ---- wings: ROUND bone tubes (knuckle bulges at the shoulder and the wrist, tapering to the tip): upper arm
    #      (root -> shoulder -> wrist), fore strut (wrist -> tip), the rounded wrist PEAK knuckle between them
    def bone(pts2, prof, name, bone_, kind):
        pts2 = [np.asarray(p, float) for p in pts2]
        seg = np.array([np.linalg.norm(pts2[k + 1] - pts2[k]) for k in range(len(pts2) - 1)])
        cum = np.concatenate([[0.0], np.cumsum(seg)]) / seg.sum()
        sh = np.array([q[0] for q in prof]); rr = np.array([q[1] for q in prof])
        P2 = np.stack([np.interp(sh, cum, [p[0] for p in pts2]), np.interp(sh, cum, [p[1] for p in pts2])], 1)
        C = np.array([w3(p) for p in P2])
        V, F, R, _ = VP.curve_tube(C, rr, ["wing_bone"], dense, sides=8, dense_sides=16, ref=tuple(WN), base_cap=0.7)
        add(name, V, F, R, bone=bone_, kind=kind)
    bone([_R2, _S2, _W2], ARM_R, "wing_upper", "wing.L.upper", "upper")
    bone([_W2 - DIR_OUT * 0.03, _T2], STRUT_R, "wing_fore", "wing.L.fore", "fore")
    apex = _W2 + np.array([0.03, PEAK_H])
    bone([_W2 - (apex - _W2) * 0.20, apex], [(0.0, PEAK_R[0]), (0.55, PEAK_R[1]), (1.0, PEAK_R[2])], "wing_peak",
         "wing.L.upper", "upper")
    Lo = float(np.linalg.norm(_T2 - _W2))
    for fi, fe in enumerate(FINGERS):
        fe2 = np.array(fe)
        p0 = _W2 + (fe2 - _W2) * 0.06
        us_f = np.linspace(0.0, 1.0, 5)
        Cf = np.array([w3(p0 + (fe2 - p0) * x, 1.0 - 0.95 * x) for x in us_f])
        rf = FINGER_R[0] + (FINGER_R[1] - FINGER_R[0]) * us_f
        V, F, R, _ = VP.curve_tube(Cf, rf, ["wing_finger"] * len(Cf), dense, sides=5, dense_sides=10, base_cap=0.6)
        add("wing_finger%d" % fi, V, F, R, bone="wing.L.finger", kind="finger")
    # ---- membrane: bone line (root -> shoulder -> wrist -> along the fore strut) over the ragged trailing edge
    top2 = [np.array([0.24, 1.62]), _S2, _W2, _W2 + (_T2 - _W2) * MEM_TOP_END]
    bot2 = [np.array(p) for p in TRAIL]
    edges = sorted([u0 + sg_ * MEM_VEIN_W for u0 in MEM_VEINS for sg_ in (-1.0, 1.0)])
    base = [u0 for u0 in np.linspace(0.0, 1.0, MEM_NU + 1)
            if u0 in (0.0, 1.0) or min(abs(u0 - e) for e in edges) > 0.35 / MEM_NU]
    us_m = np.array(sorted(set([round(float(x), 6) for x in base + edges])))

    def reg_v(v, u):
        if any(abs(u - u0) < MEM_VEIN_W for u0 in MEM_VEINS):
            return "membrane_vein"
        if v < MEM_BANDS[0]:
            return "membrane_low"
        return "membrane_dark" if u < MEM_BANDS[1] else "membrane"
    holes = [VP.torn_hole(*h) for h in MEM_HOLES]
    V, F, R, UVp, info = VP.membrane(top2, bot2, us_m, MEM_NV, lambda x, z, v: wing_y(x, v), MEM_THICK, holes,
                                     MEM_RAG, 3.0, reg_v)
    add("membrane", V, F, R, bone="wing.L.upper", kind="membrane")
    if not dense:
        WING_INFO.update({"membrane": info, "wrist": w3(_W2).round(4).tolist(), "tip": w3(_T2).round(4).tolist(),
                          "shoulder": w3(_S2).round(4).tolist(), "upper_len": round(float(np.linalg.norm(_W2 - _S2)), 4),
                          "fore_len": round(Lo, 4)})
    return out


PARTS = build_parts(False)
PARTS_HI = build_parts(True)
assert [p.name for p in PARTS] == [p.name for p in PARTS_HI]
MIRRORED = [(p.name, p.name[:-2] + ".R") for p in PARTS if p.name.endswith(".L")]

# =========================================================================== 5. assemble + centre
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
REG = ["bone", "thorax", "abdomen", "abdomen_band", "eye", "eye_facet", "eye_hl", "beak", "beak_shade", "beak_tip",
       "antenna", "fur", "fur_tip", "wing_bone", "wing_finger", "membrane_dark", "membrane", "membrane_low",
       "membrane_vein"]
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

# facing landmark: the skull centre -> the beak tips on the midline (the beaks point forward-down)
anchor = np.array(SKULL_C) - SHIFT
landmark = np.array([0.0, BEAK_PTS[-1][0], BEAK_PTS[-1][1]]) - SHIFT
dvec = landmark - anchor
report["facing"] = {"rule": "skull centre -> twin beak tips on the midline (the beaks curve forward-down)",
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
report["tier_rationale"] = ("CROWD tier kept from the unit this re-forge replaces (forge improved/vampito.json); "
                            "window [%d, %d]" % tuple(TRI_BUDGET))
open_e = {name: VP.open_edges(F) for name, V, F, R, p in ISL}
report["open_edges"] = {"total": int(sum(open_e.values())), "open_parts": {k: v for k, v in open_e.items() if v > 0},
                        "closed_parts": len([v for v in open_e.values() if v == 0]),
                        "rule": "every part is a closed solid (rings between poles; the membrane a walled two-sheet "
                                "slab); the shell is a closed SDF surface"}
lo_a = VALL.min(0); hi_a = VALL.max(0)
H = float(hi_a[2] - lo_a[2]); fp = float(max(hi_a[0] - lo_a[0], hi_a[1] - lo_a[1]))
k_fit = min(CELL_MAX_H / H, CELL_MAX_FP / fp)
_pv = {p.name: p.V for p in PARTS}
_mirror_dev = max(float(np.abs(_pv[a] * np.array([-1.0, 1.0, 1.0]) - _pv[b]).max()) for a, b in MIRRORED)
_shv = CV
report["measure"] = {"bbox": [lo_a.round(4).tolist(), hi_a.round(4).tolist()], "height": round(H, 4),
                     "width_x": round(float(hi_a[0] - lo_a[0]), 4), "depth_y": round(float(hi_a[1] - lo_a[1]), 4),
                     "sheet_px_equivalent": {"height_px": round(100 * H, 1), "wingspan_px": round(100 * float(hi_a[0] - lo_a[0]), 1),
                                             "sheet_front": [491, 286], "sheet_side": [156, 286]},
                     "parts_mirror_x_dev_max": round(_mirror_dev, 9),
                     "shell_mirror_x_extent": [round(float(_shv[:, 0].min()), 4), round(float(_shv[:, 0].max()), 4)],
                     "ingame": {"height_m_current_game": GAME_HEIGHT_M, "import_scale_if_kept": round(GAME_HEIGHT_M / H, 5),
                                "rule": "in-game height OPEN (V1); the Conquest import scales the unit"},
                     "export_cell_fit_report_only": {"scale": round(k_fit, 5), "height_m": round(H * k_fit, 4),
                                                     "footprint_m": round(fp * k_fit, 4),
                                                     "bound_by": "height" if CELL_MAX_H / H <= CELL_MAX_FP / fp else "footprint"}}
report["wings"] = WING_INFO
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
low["conquest_source"] = "re-forge from scratch: design/reference/vampito-character-sheet.png (no sculpt)"
low["conquest_scale_policy"] = ("natural proportions in sheet units (1 = 100 sheet px); game scales at import (in-game "
                                "height OPEN, current game %.2f m; cell fit report-only)" % GAME_HEIGHT_M)
low["conquest_emission_channel"] = "Glow colour attribute (2nd colour set, glTF COLOR_1 + _GLOW) -> Emission Color (faint eyes)"


def _box(names, pad=0.05, extra=None):
    P = np.vstack([VALL[RANGE[n][0]:RANGE[n][1]] for n in names] + ([extra] if extra is not None else []))
    return [(P.min(0) - pad).tolist(), (P.max(0) + pad).tolist()]


_sh = VALL[RANGE["shell"][0]:RANGE["shell"][1]]
_head_sel = _sh[_sh[:, 2] + SHIFT[2] > 1.84]
_abd_sel = _sh[_sh[:, 2] + SHIFT[2] < 1.05]
_ruff_sel = _sh[(_sh[:, 2] + SHIFT[2] > 1.35) & (_sh[:, 2] + SHIFT[2] < 1.95)]
low["conquest_focus"] = json.dumps({
    "head": _box([n for n in RANGE if n.startswith(("eye", "beak", "antenna"))], extra=_head_sel),
    "wing": _box([n for n in RANGE if n.startswith(("wing", "membrane")) and n.endswith(".L")]),
    "abdomen": [(_abd_sel.min(0) - 0.05).tolist(), (_abd_sel.max(0) + 0.05).tolist()],
    "ruff": _box([n for n in RANGE if n.startswith("tuft")], extra=_ruff_sel),
    "views": {"head": [55.0, 8.0], "wing": [20.0, 10.0], "abdomen": [30.0, 5.0], "ruff": [150.0, 15.0]},
    "axis_xy": [float(-SHIFT[0]), float(-SHIFT[1])]})

if PREVIEW:
    for o in list(scene.objects):
        if o is not low:
            bpy.data.objects.remove(o, do_unlink=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=PREVIEW, copy=True, compress=True)
    print("PREVIEW", json.dumps({k: report.get(k) for k in ("sdf", "retopo", "tris", "measure", "facing", "open_edges",
                                                            "regions_area_share", "iso_cuts", "wings")}))
    sys.stdout.flush(); os._exit(0)

# =========================================================================== 6. bake normal + AO (high = SDF shell + dense parts)
try:
    import addon_utils
    addon_utils.enable("cycles", default_set=False, persistent=False)
except Exception:
    pass
PH_V, PH_F = [HV_s], [list(f) for f in HF]
o_ = len(HV_s)
for p in PARTS_HI:
    PH_V.append(p.V - SHIFT); PH_F += [[i + o_ for i in f] for f in p.F]; o_ += len(p.V)
PH_V = np.vstack(PH_V)
# cage from ALL parts (batch lesson 2026-12-15): the high (shell + every dense twin) sampled against the whole low
bvh_all = BVHTree.FromPolygons(VALL.tolist(), FALL)
_hs2 = np.arange(0, len(PH_V), max(1, len(PH_V) // 40000))
dev3 = np.array([bvh_all.find_nearest(Vector(PH_V[i]))[3] for i in _hs2])
BAKE_CAGE = max(0.02, round(3.0 * float(np.percentile(dev3, 99)), 4))
HIGH = new_obj(UNIT + "_high", PH_V, PH_F)
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.use_denoising = False
scene.cycles.seed = 0
if scene.world is None:
    scene.world = bpy.data.worlds.new("bake_world")
scene.world.light_settings.distance = AO_DIST      # local occlusion only (the wings / ruff never blot the body black)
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
for typ, node, samples in (("NORMAL", tn, 1), ("AO", ta, AO_SAMPLES)):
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
    "cage_extrusion": BAKE_CAGE, "cage_rule": "3 x the sampled high->low p99 distance over the shell AND every dense part "
                                              "twin (floor 0.02)",
    "high_to_low_all_parts_p99": round(float(np.percentile(dev3, 99)), 5),
    "ao": {"distance": AO_DIST, "samples": AO_SAMPLES},
    "resolution": {"normal": RN, "ao": RA},
    "high_tris": len(PH_F), "high_rule": "SDF shell (marching tets) + the DENSE twin of every closed part",
    "body_uv_texels_normal": int(alltex_n.sum()),
    "normal_baked_pct_of_body_texels": round(100 * float(cov_n[alltex_n].mean()), 2),
    "normal_detail_fraction_dev_gt_0.05": round(float((devn[cov_n & alltex_n] > 0.05).mean()), 4),
    "ao_baked_pct_of_body_texels": round(100 * float(cov_a[alltex_a].mean()), 2),
    "ao_mean": round(float(pa[cov_a & alltex_a, 0].mean()), 4),
    "ao_p05": round(float(np.percentile(pa[cov_a & alltex_a, 0], 5)), 4)})
# AO audit: are the darkest AO texels on HIDDEN faces (centroid inside the body shell SDF: tuft roots, eye backs, beak /
# antenna / arm roots)? p05 again over the texels of the visible faces only; the visible dark faces listed by part.
FCw = np.array([VALL[f].mean(0) for f in FALL]) + SHIFT
hidden_f = sd_body(FCw) < -0.004
ao_f = np.array([pa[min(RA - 1, int(UVl[ls_[fi]:ls_[fi] + lt_[fi]].mean(0)[1] * RA)) * RA
                    + min(RA - 1, int(UVl[ls_[fi]:ls_[fi] + lt_[fi]].mean(0)[0] * RA)), 0] for fi in range(nf)])
vis_tex = texels_of(~hidden_f, RA) & cov_a
nf_ = nf
_starts = sorted((v[0], k) for k, v in RANGE.items())
_st_v = np.array([a for a, _ in _starts])


def part_of(fi):
    return _starts[int(np.searchsorted(_st_v, FALL[fi][0], side="right")) - 1][1].split(".")[0]


# open-sky test on the low (all parts): the share of 32 fixed hemisphere rays from the face centroid that escape;
# 0 = the face is enclosed (inside another part / a closed crevice): it can never be seen
_gold = np.pi * (3.0 - np.sqrt(5.0))
_dirs = np.array([(math.cos(_gold * k) * math.sqrt(1 - (1 - (k + 0.5) / 32) ** 2), math.sin(_gold * k) *
                   math.sqrt(1 - (1 - (k + 0.5) / 32) ** 2), 1 - (k + 0.5) / 32) for k in range(32)])
FN_ = np.array([np.cross(VALL[f[1]] - VALL[f[0]], VALL[f[2]] - VALL[f[0]]) for f in FALL])
FN_ = FN_ / np.maximum(np.linalg.norm(FN_, axis=1), 1e-12)[:, None]
FCs = FCw - SHIFT
esc = np.zeros(nf)
for fi in range(nf):
    nrm = FN_[fi]
    a_, b_ = VP.frame_from_axis(nrm)[1:]
    o_ = Vector(FCs[fi] + nrm * 1e-3)
    hits = 0
    for d_ in _dirs:
        w_ = d_[0] * a_ + d_[1] * b_ + d_[2] * nrm
        if bvh_all.ray_cast(o_, Vector(w_), 20.0)[0] is None:
            hits += 1
    esc[fi] = hits / 32.0
enclosed = hidden_f | (esc == 0.0)
fa_ = np.array([p_.area for p_ in me.polygons])
dark = ao_f < 0.10
_dv = {}
for fi in np.nonzero(dark & ~enclosed)[0]:
    _dv[part_of(fi)] = _dv.get(part_of(fi), 0) + 1
open_tex = texels_of(esc >= 0.25, RA) & cov_a
bstats["ao_audit"] = {"faces_ao_lt_0.10": int(dark.sum()), "of_which_inside_body_sdf": int((dark & hidden_f).sum()),
                      "of_which_enclosed_no_sky_ray": int((dark & enclosed).sum()),
                      "dark_unenclosed_faces_by_part": _dv,
                      "dark_unenclosed_area_share_of_model": round(float(fa_[dark & ~enclosed].sum() / fa_.sum()), 4),
                      "dark_unenclosed_mean_sky_share": round(float(esc[dark & ~enclosed].mean()), 4) if (dark & ~enclosed).any() else 0.0,
                      "ao_p05_open_faces_sky_ge_0.25": round(float(np.percentile(pa[open_tex, 0], 5)), 4),
                      "ao_p05_visible_texels": round(float(np.percentile(pa[vis_tex, 0], 5)), 4),
                      "ao_p01_visible_texels": round(float(np.percentile(pa[vis_tex, 0], 1)), 4),
                      "hidden_texel_share_of_body": round(float(1.0 - vis_tex.sum() / max(1, (alltex_a & cov_a).sum())), 4)}
px[~cov_n, :3] = (0.5, 0.5, 1.0); img_n.pixels.foreach_set(px.ravel())
pa[~cov_a, :3] = 1.0; img_ao.pixels.foreach_set(pa.ravel())
bstats["pixel_sha"] = {"normal": sha(np.clip(np.rint(px[:, :3] * 255.0), 0, 255).astype(np.uint8)),
                       "ao": sha(np.clip(np.rint(pa[:, :1] * 255.0), 0, 255).astype(np.uint8))}
np.save(os.path.join(tempfile.gettempdir(), UNIT + ("_normal_twin.npy" if DIGEST_ONLY else "_normal_main.npy")), px[:, :3])
np.save(os.path.join(tempfile.gettempdir(), UNIT + ("_ao_twin.npy" if DIGEST_ONLY else "_ao_main.npy")), pa[:, :1])
bstats["seconds"] = round(time.time() - tb, 1)
report["bake"] = bstats
print("BAKE", json.dumps({k: v for k, v in bstats.items() if k not in ("NORMAL", "AO")}))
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
                     "provenance": "pixel-sampled from the sheet: the 6 palette swatches + drawn-surface medians (notes)"}
bpy.context.preferences.filepaths.save_version = 0
if not DIGEST_ONLY:
    set_tex_paths("//textures/")
    bpy.ops.wm.save_as_mainfile(filepath=OUT_IMPROVED, copy=True, compress=True, relative_remap=False)
    json.dump(report, open(OUT_IMPROVED[:-6] + ".json", "w"), indent=1, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o))
print("IMPROVED_SAVED", OUT_IMPROVED, round(time.time() - T0, 1))

# =========================================================================== 7. rig
rep = {"unit": UNIT, "source": OUT_IMPROVED, "fps": K.FPS}
scene.render.fps = K.FPS; scene.render.fps_base = 1.0
S0 = SHIFT


def P_(p):
    return np.asarray(p, float) - S0


_FMID = np.mean([np.array(f) for f in FINGERS], 0)
BONES = [("thorax", P_((0.0, -0.24, 1.15)), P_((0.0, -0.26, 1.75)), "root"),
         ("head", P_((0.0, -0.28, 1.84)), P_((0.0, -0.40, 2.36)), "thorax"),
         ("abdomen.0", P_((0.0, ABD_LEAN * 0.98, 0.98)), P_((0.0, ABD_LEAN * 0.50, 0.50)), "thorax"),
         ("abdomen.1", P_((0.0, ABD_LEAN * 0.50, 0.50)), P_((0.0, 0.0, 0.02)), "abdomen.0")]
WJ = {}
for side, sg in (("L", 1.0), ("R", -1.0)):
    m_ = np.array([sg, 1.0, 1.0])
    s3, wr3, t3, f3 = (w3(p) * m_ for p in (_S2, _W2, _T2, _FMID))
    WJ[side] = {"shoulder": s3, "wrist": wr3, "tip": t3, "finger": f3}
    BONES += [("wing.%s.upper" % side, P_(s3), P_(wr3), "thorax"),
              ("wing.%s.fore" % side, P_(wr3), P_(t3), "wing.%s.upper" % side),
              ("wing.%s.finger" % side, P_(wr3), P_(f3), "wing.%s.upper" % side)]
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
    e.use_connect = nm in ("abdomen.1",) or nm.endswith((".fore",))
    e.use_deform = True
bpy.ops.object.mode_set(mode="OBJECT")
DEFORM = [b[0] for b in BONES]
J_ = {n: j for j, n in enumerate(DEFORM)}


def seg_dist(P, a, b):
    ab = b - a
    t_ = np.clip(((P - a) @ ab) / max(float(ab @ ab), 1e-12), 0.0, 1.0)
    return np.linalg.norm(P - (a + t_[:, None] * ab), axis=1)


# ---- weights (<= 4 influences)
Wt = np.zeros((len(VALL), len(DEFORM)))
a_, b_ = RANGE["shell"]
Pw = VALL[a_:b_] + S0
w_head = smoothstep(1.74, 1.88, Pw[:, 2])
s_abd = np.clip(1.0 - band_field(Pw), 0.0, None)
Wv = K.vine_weights(np.clip(s_abd, 0.0, 1.0), 1.0, 2)
Wt[a_:b_, J_["head"]] = w_head
Wt[a_:b_, J_["thorax"]] = Wv[:, 0] * (1.0 - w_head)
Wt[a_:b_, J_["abdomen.0"]] = Wv[:, 1]
Wt[a_:b_, J_["abdomen.1"]] = Wv[:, 2]
for p in PARTS:
    a_, b_ = RANGE[p.name]
    side = "R" if p.name.endswith(".R") else "L"
    sg = 1.0 if side == "L" else -1.0
    P = VALL[a_:b_] + S0
    if p.kind == "fore":                      # rigid on the fore strut, blended to the upper arm round the wrist
        wj = WJ[side]
        along = (P - wj["wrist"]) @ unit(wj["tip"] - wj["wrist"])
        wf = smoothstep(-0.05, 0.12, along)
        Wt[a_:b_, J_["wing.%s.fore" % side]] = wf
        Wt[a_:b_, J_["wing.%s.upper" % side]] = 1.0 - wf
    elif p.kind == "finger":
        wj = WJ[side]
        along = np.linalg.norm(P - wj["wrist"], axis=1)
        wf = smoothstep(0.05, 0.25, along)
        Wt[a_:b_, J_["wing.%s.finger" % side]] = wf
        Wt[a_:b_, J_["wing.%s.upper" % side]] = 1.0 - wf
    elif p.kind == "membrane":                # distance blend: thorax near the body, then upper / fore / finger
        wj = WJ[side]
        Q = P * np.array([sg, 1.0, 1.0])      # +X frame
        jl = {k: v * np.array([sg, 1.0, 1.0]) for k, v in wj.items()}
        wt = smoothstep(0.50, 0.24, Q[:, 0])
        sig = 0.30
        wu = np.exp(-(seg_dist(Q, jl["shoulder"], jl["wrist"]) / sig) ** 2)
        wfo = np.exp(-(seg_dist(Q, jl["wrist"], jl["tip"]) / sig) ** 2)
        wfi = np.exp(-(seg_dist(Q, jl["wrist"], jl["finger"]) / sig) ** 2)
        ssum = np.maximum(wu + wfo + wfi, 1e-9)
        Wt[a_:b_, J_["thorax"]] = wt
        Wt[a_:b_, J_["wing.%s.upper" % side]] = (1.0 - wt) * wu / ssum
        Wt[a_:b_, J_["wing.%s.fore" % side]] = (1.0 - wt) * wfo / ssum
        Wt[a_:b_, J_["wing.%s.finger" % side]] = (1.0 - wt) * wfi / ssum
    else:
        Wt[a_:b_, J_[p.bone]] = 1.0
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
                  "rule": "shell: head above the neck band (z 1.74-1.88), abdomen.0/.1 by rigkit.vine_weights along "
                          "the abdomen axis (thorax = parent), thorax between; eyes / beaks / antennae head; ruff tufts "
                          "thorax; upper arm rigid wing.upper; fore strut fore (blended to upper round the wrist); finger "
                          "struts finger; membrane: thorax near the body (x < 0.50) then gaussian distance blend to the "
                          "upper / fore / finger bone segments (sigma 0.30)"}
low.parent = rig
low.matrix_parent_inverse = Matrix.Identity(4)
am = low.modifiers.new("Armature", "ARMATURE"); am.object = rig

# ---- clips (PLACEHOLDER to the answered intent "fly/hover"): closed-form periodic curves keyed every frame, every
#      deform bone, integer cycles per loop -> frame N+1 == frame 1
for pb in rig.pose.bones:
    pb.rotation_mode = "QUATERNION"
REST = {b.name: np.array(b.matrix_local)[:3, :3] for b in arm_data.bones}
AXV = {"X": (1.0, 0.0, 0.0), "Y": (0.0, 1.0, 0.0), "Z": (0.0, 0.0, 1.0)}
TAU = 2.0 * math.pi
HH = report["measure"]["height"]
HOVER = HOVER_FRAC * HH


def local_loc(bone, dw):
    return Vector(REST[bone].T @ np.asarray(dw, float))


def local_quat(bone, rots):
    """World-axis rotations (axis name, deg) applied in order -> the bone's basis quaternion."""
    Rw = Matrix.Identity(3)
    for axis, deg in rots:
        Rw = Matrix.Rotation(math.radians(deg), 3, Vector(AXV[axis])) @ Rw
    R0 = Matrix(REST[bone].tolist())
    q = (R0.transposed() @ Rw @ R0).to_quaternion()
    q.normalize()
    if q.w < 0:
        q.negate()
    return q


CLIPS = {"idle": IDLE_N, "walk": WALK_N}


def pose_at(clip, f):
    N = CLIPS[clip]
    u = f / N
    P = {}
    walk = clip == "walk"
    cyc, flap, sweep, lag = WALK_BEAT if walk else IDLE_BEAT
    ph = TAU * cyc * u
    bob = -(WALK_BOB if walk else IDLE_BOB) * math.cos(ph)             # the body rises through the downstroke
    if walk:
        P["thorax"] = ((0.0, 0.0, HOVER + bob), [("X", WALK_LEAN + 1.0 * math.sin(ph - 0.8))], None)
        P["head"] = (None, [("X", -WALK_HEAD_COUNTER * WALK_LEAN + 0.8 * math.sin(ph - 1.6))], None)
        P["abdomen.0"] = (None, [("X", -WALK_ABD_TRAIL + 1.5 * math.sin(ph - 1.2))], None)
        P["abdomen.1"] = (None, [("X", -0.5 * WALK_ABD_TRAIL + 1.5 * math.sin(ph - 2.0))], None)
    else:
        P["thorax"] = ((0.0, 0.0, HOVER + bob), [("X", 1.2 * math.sin(TAU * u + 0.4))], None)
        P["head"] = (None, [("X", IDLE_HEAD * math.sin(ph - 0.9))], None)
        sw = IDLE_ABD[0] * math.sin(TAU * IDLE_ABD[1] * u)
        P["abdomen.0"] = (None, [("Y", sw), ("X", 1.0 * math.sin(ph - 1.2))], None)
        P["abdomen.1"] = (None, [("Y", 1.4 * IDLE_ABD[0] * math.sin(TAU * IDLE_ABD[1] * u - 0.9))], None)
    back = WALK_SWEEP_BACK if walk else 0.0
    for side, sg in (("L", 1.0), ("R", -1.0)):
        # bat-like FLAP about the body axis Y (+ = the +X wing tip DOWN; the rest pose is the raised spread), a small
        # fore / aft sweep about Z (+ = the tip back); the fore strut + finger follow through with a lag
        fl = flap * math.sin(ph)
        su = sweep * math.sin(ph + 0.5 * math.pi) + back
        P["wing.%s.upper" % side] = (None, [("Z", sg * su), ("Y", sg * fl)], None)
        ff = 0.55 * flap * math.sin(ph - lag)
        P["wing.%s.fore" % side] = (None, [("Y", sg * ff)], None)
        P["wing.%s.finger" % side] = (None, [("Y", sg * 0.6 * ff)], None)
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
            for ch_ in ("location", "rotation_quaternion", "scale"):
                pb.keyframe_insert(ch_, frame=f + 1)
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
_tipL = RANGE["wing_fore.L"][1] - 1; _tipR = RANGE["wing_fore.R"][1] - 1
for cn, N in CLIPS.items():
    K.assign_action(rig, NEW_ACTS[cn])
    first = last = None
    minz, root_off, tl, tr = [], [], [], []
    for f in range(1, N + 2):
        scene.frame_set(f)
        C = eval_coords(low)
        samples.append(C[::7])
        if f == 1:
            first = C
        if f == N + 1:
            last = C
        minz.append(float(C[:, 2].min()))
        tl.append(C[_tipL].copy()); tr.append(C[_tipR].copy())
        root_off.append(float((rig.matrix_world @ rig.pose.bones["root"].head).length))
    tl = np.array(tl[:-1]); tr = np.array(tr[:-1])
    clip_rep[cn] = {"frames": [1, N + 1], "period_frames": N, "seconds": round(N / K.FPS, 3), "cyclic": True,
                    "seam_mm": round(float(np.linalg.norm(first - last, axis=1).max()) * 1000, 6),
                    "root_offset_max": round(max(root_off), 8), "min_z": round(min(minz), 4),
                    "wing_tip_p2p_xyz": {"L": (tl.max(0) - tl.min(0)).round(4).tolist(),
                                         "R": (tr.max(0) - tr.min(0)).round(4).tolist()},
                    "wing_tip_z_LR_corr": round(float(np.corrcoef(tl[:, 2], tr[:, 2])[0, 1]), 4),
                    "wing_span_min_max": [round(float((tl[:, 0] - tr[:, 0]).min()), 4), round(float((tl[:, 0] - tr[:, 0]).max()), 4)],
                    "status": "PLACEHOLDER"}
    print("CLIP", cn, json.dumps(clip_rep[cn]))
DIG["clip_samples"] = sha(np.concatenate(samples))
rep["clips"] = clip_rep
rep["hover"] = {"hover_frac_H": HOVER_FRAC, "hover_height_units": round(HOVER, 4), "rest_height_units": HH,
                "rule": "rest pose: the abdomen tip on the floor (z 0, contract feet_origin); both clips key "
                        "thorax.location z = HOVER_FRAC x H + the bob; the contract root never moves"}
rig.animation_data.action = None
for pb in rig.pose.bones:
    pb.location = (0, 0, 0); pb.rotation_quaternion = (1, 0, 0, 0); pb.scale = (1, 1, 1)
scene.frame_set(1)
scene.frame_start, scene.frame_end = 1, IDLE_N + 1
rep["bones"] = [{"name": b.name, "parent": b.parent.name if b.parent else None, "deform": b.use_deform,
                 "head": [round(v, 4) for v in b.head_local], "tail": [round(v, 4) for v in b.tail_local]} for b in arm_data.bones]
rep["bone_count"] = len(arm_data.bones)
rep["deform_bone_count"] = len(DEFORM)
rig["conquest_rig"] = ("vampito v1: root > thorax > head; thorax > abdomen.0 > abdomen.1; thorax > wing.{L,R}.upper > "
                       "wing.{L,R}.fore (the strut to the tip) + wing.{L,R}.finger (the finger struts)")
low["conquest_clips"] = ["idle", "walk"]
low["conquest_clip_status"] = ("PLACEHOLDER to the answered intent (fly/hover): idle = hover (2 s: slow bat-like up / "
                               "down wing flap 1 Hz, gentle bob, abdomen sway); walk = in-place hover-drift (1.5 s: "
                               "nose-down lean, faster deeper 2 Hz flap swept back, abdomen trailing)")
low["conquest_locomotion"] = "hover (flyer): rest pose with the abdomen tip on the floor; both clips lift HOVER_FRAC x H"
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

# =========================================================================== 8. glb + skins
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
              "structure": "armature identity + skinned 'vampito' (one opaque body material); natural sheet scale; "
                           "current game height %.2f m -> import scale %.5f; report-only cell fit %.5f"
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
