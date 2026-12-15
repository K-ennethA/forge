"""Vineweave (small plant creature) -- the MODEL, re-forged from the artist-approved sheet (firefly pattern), one headless run.

    blender --background --factory-startup --python improve/vineweave_build.py -- \
        [--preview <out.blend>]          (geometry + regions + palette + materials only: no bake, no rig -- fast look loop)
        [--digest-only <out.json>]       (the whole pipeline, saves NOTHING but the digest json: the twin determinism probe)
        [--set NAME=value ...]           (exploration override of a tunable constant; the committed build uses none)

Spec: design/review-log.md 2026-12-15 "NEW UNIT: Re-forge batch of the oldest models" (VINEWEAVE bullet) + the sheet
design/reference/vineweave-character-sheet.png (intake: design/reference/vineweave/intake.json). RE-FORGE of the
existing unit: same conquest_character_id, the current game model's tier (hero, 20-35k tris: Conquest
vineweave_forge.glb = 30000 tris) and in-game height (roster model_scale 0.93019 x glb height 5.2711 = 4.903 u -> the
import scale this model needs is reported); nothing is written into the Conquest checkout. The previous forge build
(the 2026-09-25 sculpt retopo) is replaced; the sheet wins.

UNITS: 'sheet units' -- 1 unit = 100 px of the sheet. z = (floor_y - y_px) / 100 (front / back floor 697, side 698);
front view x = (x_px - 251.5) / 100 (image right = +X = the unit's left); side view (faces image-left = -Y):
y = (x_px - 1029.5) / 100, i.e. Y = 0 is the sheet's side axis (the centre of the feet's floor contact).
DEPTHS: the Pixal3D proxy FAILED its gate (intake.json proxy: mean IoU 0.83 but side length +9.3% -> "proxy unreliable,
work from the sheet"), so every depth below is read off the SIDE VIEW alone (cited per constant).

Pipeline (firefly order):
  1. SHELL = one SDF: the leaf-bundle body (elliptic sections: front-view half width x side-view front / back, a pointed
     leaf hem), 8 raised LEAF PLATES wrapped round it (4 above the band, 4 below: overlapping leaves with free edges),
     thin neck, egg cranium, the heart-shaped MASK plate (front-view outline polygon, curved like the side view, rounded
     edges, two recessed eye sockets), woody shoulder stubs, two root legs with bark grooves + splayed root toes ->
     marching tets (HIGH) -> collapse decimation (LOW; the eye zone densified).
  2. REGIONS on the shell: part ownership (core / leaves / neck / head / mask / bark), the light leaf rims along every
     leaf edge, the eye sockets -- every boundary iso-cut into the mesh.
  3. PARTS (closed): six drooping TENDRILS (3 per shoulder: round vine -> lime leaf blade / blunt lime cap), the woody
     VINE BAND (two twisted strands + a knot front and back), the two glowing EYES (lime disc + dark rim puck).
  4. palette -> Col / Glow, flat shaded, Smart UV, bake normal + AO from the HIGH against the FLAT low.
  5. RIG root > body > neck > head; root > leg.{L,R}; body > tendril.{L,R}.{in,mid,out}.{0,1,2}.
     Clips idle + walk = PLACEHOLDER (movement intent not given yet).
REST POSE SYMMETRIC: the sheet's side view swings the tendrils back / curls the leaf tips forward (posing) -> built as
symmetric hanging tendrils (the front view's drape, mirrored).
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
import vineweave_parts as VP  # noqa: E402

# =========================================================================== TUNABLE CONSTANTS
# (artist-facing names in the comments; sheet units = sheet px / 100; front -Y, floor z = 0; Y = 0 = the feet axis)
UNIT = "vineweave"
CHAR_ID = "vineweave"                 # roster id (Conquest game/characters/roster/vineweave.tres) -- re-forge, same id
TIER = "hero"                         # kept from the current game model (vineweave_forge.glb: 30000 tris; forge
TRI_BUDGET = [20000, 35000]           #   rigged/vineweave.json tier hero, window 20000-35000) -- the brief: keep tier + height
CELL_MAX_H, CELL_MAX_FP = 1.8, 1.9    # Conquest hero ceilings -- REPORT ONLY (scale policy 2026-09-25)
GAME_HEIGHT = 4.9032                  # in-game height KEPT: roster model_scale 0.93019 x current glb height 5.2711 (game
                                      #   units) -> the import model_scale this model needs is reported
SDF_STEP = 0.015                      # "surface finish": SDF sampling step of the shell (the bake high)
SDF_BAND = 0.12                       # > the largest smooth-union k (0.07) + 2 steps (BUILD_CONTRACT hazard)
BODY_TRIS = 11500                     # "body mesh detail": shell decimation target (before the colour cuts)
LEAF_EDGE_SUBDIV = 1                  # "leaf-edge detail": midpoint-split rounds of the low along every leaf plate edge
HEM_EDGE_ZONE = 0.03                  # "hem edge band": height above the cut that is densified + smoothed
HEM_SMOOTH_ITERS = 2                  # "hem edge smoothing": Laplacian passes (lambda 0.5, re-snapped to the high)
LEAF_EDGE_ZONE = 0.025                #   + its rim cut (|outline + RIM_W/2| < ZONE, where that leaf is the surface), new vertices snapped onto the high
FACE_SUBDIV = 1                       # "eye-zone detail": midpoint-split rounds of the low round the eye sockets
CUT_SNAP = 0.18                       # iso-cut: crossings this close to a vertex snap to it (no sliver triangles)
# ---- leaf-bundle body: (z, half width X [front view], front Y, back Y [side view]); the side extents are the sheet's
#      minus ~0.04 (the leaf plates add it back at the front / back; the sides show the bare core)
BODY_PROFILE = [(0.40, 0.620, -0.35, 0.50),   # below the hem tips: the section must exist under the plates' tips
                (0.60, 0.640, -0.36, 0.52),   #   (it ended at z 0.60 -> a field jump = ragged hem tips); the hem cuts it
                (0.80, 0.665, -0.37, 0.55),   # front y 614-620 hw 0.67
                (0.98, 0.670, -0.36, 0.58),   # front y 602 hw 0.67 ; side y 600: -0.38 / +0.64
                (1.15, 0.655, -0.42, 0.60),   # front y 584 hw 0.65 ; side y 582-588 back +0.66
                (1.35, 0.595, -0.46, 0.62),   # front y 560 hw 0.59 ; side y 558: -0.52 / +0.66
                (1.55, 0.540, -0.48, 0.59),   # front y 542 hw 0.54 ; side y 546: -0.52 / +0.62
                (1.75, 0.500, -0.50, 0.57),   # front y 524 hw 0.50 ; side y 528: -0.54 / +0.62
                (1.95, 0.475, -0.51, 0.59),   # under the vine band
                (2.15, 0.470, -0.53, 0.63),   # front y 482 hw 0.47 (the waist) ; side y 486: -0.56 / +0.67
                (2.35, 0.505, -0.52, 0.65),   # front y 464 hw 0.505 ; side y 462: -0.56 / +0.69
                (2.55, 0.585, -0.52, 0.65),   # front y 446 hw 0.585 ; side y 444: -0.56 / +0.69
                (2.75, 0.620, -0.50, 0.63),   # front y 416 hw 0.63 (shoulders) ; side y 420: -0.54 / +0.67
                (2.92, 0.610, -0.45, 0.61),   # front y 404 hw 0.61 ; side y 408: -0.49 / +0.65
                (3.04, 0.525, -0.39, 0.56),   # front y 392 hw 0.525 ; side y 396: -0.43 / +0.60
                (3.12, 0.420, -0.33, 0.50),   # front y 386 ; side y 384: -0.40 / +0.56
                (3.18, 0.240, -0.20, 0.36),
                (3.215, 0.0, -0.05, 0.22)]    # top pole (the neck rises from it)
HEM_HI, HEM_LO = 0.92, 0.62           # "leaf hem": notch height between leaf tips / tip height (front y 605 crotch notch
                                      #   z 0.92; tips front y 632-638 at x -0.58 / +0.58, back y 636 at x -0.6 / +0.6)
HEM_TIPS = (-60.0, 60.0, -120.0, 120.0)   # hem tip angles (deg from the front toward +X; parametric on the section)
HEM_EDGE_K = 0.03                     # "hem edge softness": smooth-max rounding of the hem's cut edge (a hard crease
                                      #   marched / decimated into a serrated bottom silhouette)
HEM_W, HEM_P = 38.0, 1.3              # tip half width (deg) / pointedness
# ---- leaf plates: (name, set, layer t, (left edge deg at z_a, at z_b), (right edge deg at z_a, at z_b)); set 'U' sits
#      above the band (z_a 3.10 -> z_b LEAF_SPLIT), 'L' below it (LEAF_SPLIT -> 0.70). Angles: 0 = front, +90 = +X (unit's
#      left, image right on the front view), 180 = back. The sides (|theta| ~70-110) show the darker core (side view:
#      core stripe between y -0.26 and +0.40). Top layers last.
LEAVES = [("UB", "U", 0.025, (-68.0, -68.0), (25.0, 25.0)),      # upper front, under
          ("UD", "U", 0.025, (112.0, 112.0), (205.0, 205.0)),    # upper back, under
          ("UA", "U", 0.045, (-48.0, 8.0), (68.0, 68.0)),        # upper front, top: free edge from the left shoulder
                                                                 #   diagonally to the band centre (front y 386 -> 488)
          ("UC", "U", 0.045, (150.0, 150.0), (248.0, 248.0)),    # upper back, top: back view seam
          ("LB", "L", 0.025, (-68.0, -68.0), (68.0, 68.0)),      # lower front, under (hem tip at -60; runs under LA's
                                                                 #   whole width so no core shows at LA's free edge)
          ("LD", "L", 0.025, (112.0, 112.0), (220.0, 220.0)),    # lower back, under (hem tip at +120)
          ("LA", "L", 0.045, (-40.0, 45.0), (68.0, 68.0)),       # lower front, top: free edge diagonal from the band to
                                                                 #   the lower-right hem tip (front y 530 -> 632)
          ("LC", "L", 0.045, (200.0, 128.0), (248.0, 248.0))]    # lower back, top (hem tip at -120)
LEAF_SPLIT = 1.89                     # the upper / lower leaf sets meet under the vine band
LEAF_OVER = 0.05                      # each set runs this far past the split (hidden under the band)
LEAF_EDGE_K = 0.045                   # "leaf edge softness": smooth-max rounding of each leaf plate's free edge (a hard
                                      #   step decimated into a saw-tooth along the rims)
RIM_W = 0.035                         # "leaf rim": light rim width along every leaf edge (side view: yellow-green lines)
# ---- neck + head (cranium egg + mask plate)
NECK_Y = 0.10                         # side view y 372: neck x 1028-1052 -> y -0.01..+0.23
NECK_A, NECK_B = (0.0, NECK_Y, 3.05), (0.0, NECK_Y, 3.45)
NECK_R = (0.115, 0.10)                # front y 374: hw 0.12 ; side half depth 0.12
NECK_K = 0.06
HEAD_PROFILE = [(3.32, 0.10, 0.02, 0.20),     # (z, half width X, front Y, back Y) of the cranium egg: back view rows
                (3.40, 0.25, -0.12, 0.24),    #   (hw 0.27 at y 360, 0.45 y 348, 0.555 y 336 ...) x side view back
                (3.50, 0.42, -0.22, 0.33),    #   edge (y 348 +0.33, 336 +0.45, 324 +0.54, 300 +0.61, 270 +0.56,
                (3.62, 0.53, -0.31, 0.45),    #   252 +0.39); the front sits behind the mask (side: mask back face
                (3.75, 0.59, -0.33, 0.54),    #   ~-0.25); width ~0.9 of the mask's (back view: the mask's top
                (3.90, 0.63, -0.34, 0.59),    #   corners peek out round the cranium)
                (4.05, 0.645, -0.34, 0.61),
                (4.20, 0.645, -0.34, 0.58),
                (4.32, 0.615, -0.32, 0.53),
                (4.42, 0.55, -0.25, 0.45),
                (4.50, 0.40, -0.20, 0.33),
                (4.555, 0.0, -0.10, 0.15)]    # top pole: side view y 246 cranium -0.10..+0.28
HEAD_K = 0.05
# mask outline (front view, right half x >= 0, chin -> side -> top lobe -> notch): L/R-averaged half widths per row
# (front y 254-372) + the top edge per column (front x 176-328)
MASK_OUTLINE = [(0.0, 3.275), (0.18, 3.29), (0.255, 3.31), (0.33, 3.35), (0.39, 3.39), (0.445, 3.43), (0.49, 3.47),
                (0.53, 3.51), (0.56, 3.55), (0.585, 3.59), (0.61, 3.63), (0.625, 3.67), (0.648, 3.73), (0.67, 3.79),
                (0.685, 3.87), (0.70, 3.95), (0.712, 4.01), (0.725, 4.09), (0.733, 4.17), (0.728, 4.25), (0.712, 4.33),
                (0.69, 4.39), (0.66, 4.43), (0.625, 4.475), (0.58, 4.51), (0.52, 4.535), (0.45, 4.537), (0.38, 4.52),
                (0.30, 4.497), (0.20, 4.472), (0.10, 4.458), (0.0, 4.455)]
MASK_YF0, MASK_ZC, MASK_CURV = -0.56, 3.85, 0.41   # "mask curve": front face y = YF0 + CURV (z - ZC)^2 (side view: front
                                      #   -0.56 at z 3.6-4.0, -0.46 at z 4.46, -0.36 at the top lobe, -0.47 at the chin)
MASK_DISH = 0.04                      # "dished face": the mask's side edges stand this far forward of its centre line
MASK_T = 0.22                         # "mask thickness" (side view y 246: mask plate -0.43..-0.23 at the top)
MASK_ROUND = 0.07                     # "rounded edges": edge radius of the plate
MASK_K = 0.03
EYE_X, EYE_Z = 0.245, 3.97            # eye centres (front lime-disc centroids x 226.6 / 275.5 px, y 299.8 / 300.0 px)
EYE_R = 0.12                          # "eye size": glowing lime disc radius (lime area -> r 11.9 px)
EYE_RIM = 0.022                       # dark rim ring width round the disc (drawn ring r ~13-14 px)
EYE_H = 0.018                         # disc dome height over the socket floor
SOCKET_R, SOCKET_D, SOCKET_K = 0.165, 0.035, 0.02   # "eye sockets": recess radius (drawn shaded ring ~17 px) / depth / blend
# ---- shoulder stubs (woody), tendril roots
STUB_Y = 0.12                         # side view: the stub + tendril root at y 0.0..+0.4 (side 3x crop x 210-330)
STUB_A, STUB_B = (0.42, STUB_Y, 2.72), (0.95, STUB_Y, 2.665)   # front y 420-440: stubs from the body edge to x 0.97
STUB_R = (0.115, 0.09)
KNOB_R = 0.105                        # the knob at the stub end the tendrils grow from
STUB_K = 0.07
# ---- root legs + toes (front: legs x [-0.41,-0.18] / [+0.18,+0.45] at y 650-680; side: y -0.15..+0.12)
LEG_X, LEG_Y = 0.30, -0.015
LEG_TOP, LEG_BOT = 0.95, 0.15
LEG_R = (0.13, 0.125)
LEG_K = 0.04
GROOVE_A, GROOVE_N, GROOVE_TWIST = 0.012, 7, 1.6   # "bark grooves" on legs + stubs: depth, count round, twist per unit
TOES = [((0.10, -1.0), 0.44), ((0.75, -0.66), 0.30), ((-0.55, -0.83), 0.30), ((0.15, 1.0), 0.17)]
                                      # "splayed root toes": (direction in XY for the LEFT foot (+X = outward), length);
                                      #   side view foot y -0.49..+0.14 at y 690; front foot x 0.06..0.56
TOE_R = (0.085, 0.035)
TOE_Z = (0.12, 0.035)
TOE_K = 0.05
# ---- tendrils: per strand (front-view control points (x, z) for the LEFT side, y, radius root/end, end type, where the
#      lime starts). Front view runs: inner [0.88-1.07], middle [1.19-1.40], outer [1.39-2.12]; tips z 0.55-1.07
TENDRILS = {"in": {"pts": [(0.90, 2.68), (1.02, 2.62), (1.07, 2.40), (1.05, 2.12), (1.01, 1.85), (0.96, 1.58),
                           (0.96, 1.30), (0.94, 1.05), (0.90, 0.80), (0.88, 0.62)],
                   "y": 0.05, "r": (0.125, 0.070), "end": "blunt", "lime_len": 0.19},      # blunt lime cap y 612-640
            "mid": {"pts": [(0.90, 2.70), (1.05, 2.66), (1.16, 2.48), (1.21, 2.18), (1.28, 1.90), (1.27, 1.66),
                            (1.27, 1.48), (1.31, 1.30), (1.36, 1.07)],
                    "y": 0.21, "r": (0.10, 0.055), "end": "leaf", "leaf_z": 1.47, "leaf_w": 0.115},   # leaf y 547-590
            "out": {"pts": [(0.90, 2.70), (1.06, 2.68), (1.20, 2.56), (1.29, 2.30), (1.35, 2.03), (1.45, 1.85),
                            (1.53, 1.60), (1.60, 1.32), (1.69, 1.08), (1.83, 0.90), (1.97, 0.72), (2.08, 0.56)],
                    "y": 0.12, "r": (0.115, 0.064), "end": "leaf", "leaf_z": 1.02, "leaf_w": 0.15}}  # blade y 595-642
TEND_ST, TEND_SEG = 44, 12            # "tendril detail": stations along / segments round each strand (low; 12 puts
                                      #   a vertex on the leaf midrib line)
TEND_BULB_R = 0.09                    # "inner tendril bulb": radius of the round lime end cap (drawn r ~9 px)
TEND_TAPER_P = 1.2                    # "tendril taper": r = end + (root - end) (1 - s)^P  (root / end ~1.8x, sheet:
                                      #   thick at the shoulder knob, thin toward the tips)
TEND_BOW = 0.07                       # "tendril S-bow": front-view sideways offset BOW sin(2 pi s) -- out, then back in;
                                      #   zero at the root and the tip (the tips stay where the sheet puts them)
LEAF_T = 0.03                         # leaf blade half thickness
LEAF_CURL = 0.22                      # "leaf tip curl": the blade's spine bends outward by CURL x blade length x u^2
LEAF_RIB = (0.25, 0.5)                # "midrib": the blade's off-centre section points pulled to the rib (width x0.25)
                                      #   and the blade thinned (x0.5) away from it -> a raised centre ridge
# ---- chest vine stalks (front view, the unit's RIGHT side = image left: three thin dark-green strands from the band
#      up the chest front to the shoulder / neck, lying on the leaf body; px from the front 3x crop, x = (px - 251.5)/100)
STALKS = [{"pts": [(0.085, 1.97), (-0.12, 2.25), (-0.35, 2.54), (-0.48, 2.90), (-0.55, 3.20)], "r": (0.040, 0.020)},
          {"pts": [(-0.015, 2.00), (-0.25, 2.44), (-0.365, 2.97), (-0.28, 3.24)], "r": (0.035, 0.018)},
          {"pts": [(-0.05, 2.27), (-0.25, 2.62), (-0.415, 2.94), (-0.58, 3.17)], "r": (0.028, 0.015)}]
STALK_ST, STALK_SEG = 28, 7
STALK_SINK = 0.55                     # strand centre sits this fraction of its radius off the leaf surface
# ---- vine band (front y 486-520 incl. the leaf overlap; front x +-0.64, side y -0.66 / +0.71)
BAND_Z = 1.89                         # drawn band rows 504-518 (brown) at the front -> z 1.79-1.93
BAND_OFF = 0.035                      # ring line this far outside the core
BAND_AMP, BAND_R = 0.055, 0.085       # "band twist": helix radius / strand radius
BAND_TWISTS = 7                       # full twists round the waist
BAND_ST, BAND_SEG = 144, 7
KNOT_R = (0.12, 0.13)                 # "band knots" front + back (radius across / tall)
# ---- bake
BAKE_RES = (1024, 512)
BAKE_CAGE_MAX = 0.05
# ---- rig
LEG_W_Z = (0.98, 0.78)                # leg-owned shell: body -> leg blend (z)
HEAD_W_Z = (3.30, 3.48)               # neck -> head blend (z)
NECK_W_Z = (3.17, 3.04)               # body -> neck blend (z, the neck's foot)
TEND_BONES = 3
# ---- clips: PLACEHOLDER (movement intent not given yet). 24 fps; integer cycles per loop (frame N+1 == frame 1)
IDLE_N = 48                           # "idle loop": 2 s
IDLE_BOB = 0.025                      # breath bob (units, 1 cyc)
IDLE_SWAY = 1.2                       # body sway roll deg (1 cyc)
IDLE_HEAD = (2.0, 1.5)                # head nod / tilt deg (1 cyc, lagging)
IDLE_TEND = {"X": (2.0, 6.0, 1, 0.7), "Y": (1.5, 4.0, 1, 0.6)}   # tendril sway (root deg, tip deg, cyc, lag per bone)
WALK_N = 24                           # "walk loop": 1 s
WALK_LEG = 16.0                       # leg swing deg (1 cyc, L/R opposite)
WALK_LIFT = 0.07                      # foot lift on the forward swing (units)
WALK_BOB = 0.035                      # body bob (2 cyc)
WALK_ROLL = 2.5                       # body roll deg (1 cyc)
WALK_PITCH = 3.0                      # forward lean deg
WALK_TEND = (6.0, 4.0)                # tendril swing deg (opposite the legs) / trail-back deg
WALK_TEND_WAVE = (2.0, 8.0, 1, 0.8)   # travelling wave down each tendril (root, tip deg, cyc, lag)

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
report = {"unit": UNIT, "conquest_character_id": CHAR_ID, "source": "none: from scratch, sheet "
          "design/reference/vineweave-character-sheet.png (re-forge of the existing unit)", "tier": TIER,
          "tri_budget": TRI_BUDGET, "units": "sheet units: 1 unit = 100 px of the sheet; floor z = 0; Y 0 = feet axis",
          "depths": "proxy unreliable (intake proxy gate FAIL: side length +9.3%): depths from the side view alone",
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


for o in list(bpy.data.objects):                 # factory scene: cube, camera, light never reach the outputs
    bpy.data.objects.remove(o, do_unlink=True)
for m in list(bpy.data.meshes):
    bpy.data.meshes.remove(m)


# =========================================================================== 1. shell SDF
def section_table(profile, n_per=10):
    a = SD.catmull(np.array(profile, float), n_per)
    a = a[np.argsort(a[:, 0], kind="stable")]
    return a[:, 0], np.clip(a[:, 1], 0.0, None), 0.5 * (a[:, 2] + a[:, 3]), np.clip(0.5 * (a[:, 3] - a[:, 2]), 0.0, None)


BZ, BRX, BYC, BRY = section_table(BODY_PROFILE)
HZ, HRX, HYC, HRY = section_table(HEAD_PROFILE)


def body_at(z):
    z = np.asarray(z, float)
    return (np.interp(z, BZ, BRX, left=0.0, right=0.0), np.interp(z, BZ, BYC), np.interp(z, BZ, BRY, left=0.0, right=0.0))


def theta_deg(P):
    """parametric angle round the body section: 0 = front (-Y), +90 = +X, +-180 = back."""
    rx, yc, ry = body_at(P[:, 2])
    return np.degrees(np.arctan2(P[:, 0] / np.maximum(rx, 1e-3), -(P[:, 1] - yc) / np.maximum(ry, 1e-3)))


def hem_z(th):
    tip = np.zeros_like(th)
    for t0 in HEM_TIPS:
        d = np.abs((th - t0 + 180.0) % 360.0 - 180.0)
        tip = np.maximum(tip, np.clip(1.0 - d / HEM_W, 0.0, 1.0) ** HEM_P)
    return HEM_HI - (HEM_HI - HEM_LO) * tip


def sd_elliptic(P, Z, RX, YC, RY):
    z = P[:, 2]
    rx = np.interp(z, Z, RX, left=0.0, right=0.0); yc = np.interp(z, Z, YC); ry = np.interp(z, Z, RY, left=0.0, right=0.0)
    k = rx / np.maximum(ry, 1e-6)
    d = np.hypot(P[:, 0], (P[:, 1] - yc) * np.where(ry > 1e-6, k, 1.0)) - rx
    return np.maximum(d, np.maximum(Z[0] - z, z - Z[-1]))


def sd_core(P):
    """leaf-bundle core cut by the pointed hem; the hem fades to its notch height toward the axis (the angle is
    undefined there: without the fade the bottom cap is a pinwheel of spikes)."""
    hem, rn = hem_eff(P)
    return SD.smax(sd_elliptic(P, BZ, BRX, BYC, BRY), hem - P[:, 2], HEM_EDGE_K)


def hem_eff(P):
    """-> (hem cut height, normalised section radius) per point."""
    rx, yc, ry = body_at(P[:, 2])
    rn = np.hypot(P[:, 0] / np.maximum(rx, 1e-3), (P[:, 1] - yc) / np.maximum(ry, 1e-3))
    return HEM_HI - (HEM_HI - hem_z(theta_deg(P))) * smoothstep(0.55, 0.85, rn), rn


def hem_edge_zone(P):
    """vertices along the hem's free bottom edge (outer wall within the zone above the cut, or the cut's rim)."""
    hem, rn = hem_eff(P)
    return (P[:, 2] < HEM_HI + 0.1) & (np.abs(P[:, 2] - hem) < HEM_EDGE_ZONE) & (rn > 0.93) & (rn < 1.2)


def leaf_edges(leaf, z):
    nm, st, t, le, re = leaf
    za, zb = (3.10, LEAF_SPLIT) if st == "U" else (LEAF_SPLIT, 0.70)
    u = np.clip((z - za) / (zb - za), 0.0, 1.0)
    return le[0] + (le[1] - le[0]) * u, re[0] + (re[1] - re[0]) * u


def leaf_outline(leaf, P):
    """< 0 inside leaf's angular interval (and its z set); approx arc-length distance to the leaf edge."""
    nm, st, t, le, re = leaf
    z = P[:, 2]
    l, r = leaf_edges(leaf, z)
    mid, hw = 0.5 * (l + r), 0.5 * (r - l)
    th = theta_deg(P)
    d = np.abs((th - mid + 180.0) % 360.0 - 180.0) - hw
    rx, yc, ry = body_at(z)
    d = np.radians(d) * np.maximum(0.5 * (rx + ry), 0.2)
    zc = (z - (LEAF_SPLIT + LEAF_OVER)) if st == "L" else ((LEAF_SPLIT - LEAF_OVER) - z)
    return np.maximum(d, zc)


def sd_leaf(leaf):
    return lambda P: SD.smax(sd_core(P) - leaf[2], leaf_outline(leaf, P), LEAF_EDGE_K)


def sd_leafbody(P):
    c = sd_core(P)
    d = c.copy()
    for lf in LEAVES:
        d = np.minimum(d, SD.smax(c - lf[2], leaf_outline(lf, P), LEAF_EDGE_K))
    return d


def sd_neck(P):
    return SD.sd_round_cone(P, NECK_A, NECK_B, NECK_R[0], NECK_R[1])


def sd_cranium(P):
    return sd_elliptic(P, HZ, HRX, HYC, HRY)


_mo = np.array(MASK_OUTLINE, float)
MASK_POLY = np.vstack([_mo, (_mo[::-1] * np.array([-1.0, 1.0]))[1:-1]])     # closed CCW-ish polygon (x, z)


def sd_poly2(Q, poly):
    """signed distance of 2D points Q (n, 2) to the closed polygon (negative inside)."""
    d = np.full(len(Q), np.inf)
    s = np.ones(len(Q))
    m = len(poly)
    for i in range(m):
        a, b = poly[i], poly[(i + 1) % m]
        e = b - a
        w = Q - a
        t = np.clip((w @ e) / float(e @ e), 0.0, 1.0)
        bb = w - np.outer(t, e)
        d = np.minimum(d, np.einsum("ij,ij->i", bb, bb))
        c1 = Q[:, 1] >= a[1]; c2 = Q[:, 1] < b[1]; c3 = e[0] * w[:, 1] > e[1] * w[:, 0]
        flip = (c1 & c2 & c3) | (~c1 & ~c2 & ~c3)
        s = np.where(flip, -s, s)
    return s * np.sqrt(d)


def mask_yf(x, z):
    return MASK_YF0 + MASK_CURV * (z - MASK_ZC) ** 2 - MASK_DISH * (np.asarray(x) / 0.73) ** 2


def sd_mask(P):
    d2 = sd_poly2(P[:, [0, 2]], MASK_POLY)
    dy = np.abs(P[:, 1] - (mask_yf(P[:, 0], P[:, 2]) + 0.5 * MASK_T)) - 0.5 * MASK_T
    q0, q1 = d2 + MASK_ROUND, dy + MASK_ROUND
    return np.hypot(np.maximum(q0, 0.0), np.maximum(q1, 0.0)) + np.minimum(np.maximum(q0, q1), 0.0) - MASK_ROUND


EYE_C = {}
for side, sg in (("L", 1.0), ("R", -1.0)):
    ex = sg * EYE_X
    yf = float(mask_yf(ex, EYE_Z))
    # outward normal of the front face y = yf(x, z): gradient of (yf - y) = (dyf/dx, -1, dyf/dz)
    nrm = unit([-2.0 * MASK_DISH * ex / 0.73 ** 2, -1.0, 2.0 * MASK_CURV * (EYE_Z - MASK_ZC)])
    EYE_C[side] = {"surface": np.array([ex, yf, EYE_Z]), "normal": nrm}
SOCK_RS = (SOCKET_R ** 2 + SOCKET_D ** 2) / (2.0 * SOCKET_D)   # socket sphere through the rim circle + the recess floor


def sock_rise(r):
    """height of the socket floor above its deepest point at radius r."""
    return SOCK_RS - math.sqrt(max(SOCK_RS ** 2 - r * r, 0.0))


def sd_sockets(P):
    """two shallow spherical recesses: big spheres IN FRONT of the mask that dip SOCKET_D into it."""
    ds = [np.linalg.norm(P - (e["surface"] + e["normal"] * (SOCK_RS - SOCKET_D)), axis=1) - SOCK_RS for e in EYE_C.values()]
    return np.minimum(*ds)


def sd_stubs(P):
    ds = []
    for sg in (1.0, -1.0):
        a = np.array([sg * STUB_A[0], STUB_A[1], STUB_A[2]]); b = np.array([sg * STUB_B[0], STUB_B[1], STUB_B[2]])
        d = SD.sd_round_cone(P, a, b, STUB_R[0], STUB_R[1])
        d = np.minimum(d, np.linalg.norm(P - (b + np.array([sg * 0.02, 0.0, 0.0])), axis=1) - KNOB_R)
        ph = np.arctan2(P[:, 2] - b[2], P[:, 1] - b[1])
        d = d + GROOVE_A * (0.5 + 0.5 * np.cos(GROOVE_N * ph + GROOVE_TWIST * 2 * math.pi * P[:, 0]))
        ds.append(d)
    return np.minimum(*ds)


def sd_legs(P):
    ds = []
    for sg in (1.0, -1.0):
        d = SD.sd_round_cone(P, (sg * LEG_X, LEG_Y, LEG_TOP), (sg * LEG_X, LEG_Y, LEG_BOT), LEG_R[0], LEG_R[1])
        ph = np.arctan2(P[:, 1] - LEG_Y, P[:, 0] - sg * LEG_X)
        d = d + GROOVE_A * (0.5 + 0.5 * np.cos(GROOVE_N * ph + GROOVE_TWIST * 2 * math.pi * P[:, 2]))
        ds.append(d)
    return np.minimum(*ds)


def toe_segments():
    out = []
    for sg in (1.0, -1.0):
        c = np.array([sg * LEG_X, LEG_Y])
        for (dx, dy), ln in TOES:
            dv = unit([sg * dx, dy])
            a = np.array([*(c + dv * 0.05), TOE_Z[0]]); b = np.array([*(c + dv * ln), TOE_Z[1]])
            out.append((a, b))
    return out


TOE_SEG = toe_segments()


def sd_toes(P):
    d = np.full(len(P), 1e9)
    for a, b in TOE_SEG:
        d = np.minimum(d, SD.sd_round_cone(P, a, b, TOE_R[0], TOE_R[1]))
    return d


PART_SDF = {"core": sd_core}
for lf in LEAVES:
    PART_SDF["leaf_" + lf[0]] = sd_leaf(lf)
PART_SDF.update({"neck": sd_neck, "cranium": sd_cranium, "mask": sd_mask, "stub": sd_stubs, "leg": sd_legs, "toe": sd_toes})
GROUPS = list(PART_SDF)
t_sdf = time.time()
g = SD.Grid((-1.15, -0.78, 0.0), (1.15, 0.92, 4.62), SDF_STEP, SDF_BAND)
g.apply(sd_leafbody, (-0.72, -0.60, 0.45), (0.72, 0.75, 3.25), 0.0)
g.apply(sd_neck, (-0.13, -0.03, 2.92), (0.13, 0.23, 3.57), NECK_K)
g.apply(sd_cranium, (-0.66, -0.32, 3.30), (0.66, 0.63, 4.57), HEAD_K)
g.apply(sd_mask, (-0.76, -0.66, 3.24), (0.76, -0.10, 4.58), MASK_K)
g.apply(sd_sockets, (-0.45, -0.70, 3.75), (0.45, -0.35, 4.19), SOCKET_K, mode="subtract")
g.apply(sd_stubs, (-1.10, -0.02, 2.52), (1.10, 0.26, 2.84), STUB_K)
g.apply(sd_legs, (-0.47, -0.17, 0.0), (0.47, 0.14, 1.10), LEG_K)
_tp = np.array([p for ab in TOE_SEG for p in ab])
g.apply(sd_toes, _tp.min(0) - 0.09, _tp.max(0) + 0.09, TOE_K)
g.floor(0.0)                                      # flat soles on the floor (sheet: the root toes stand on the floor line)
HV, HF = SD.polygonise(g)
HF = [list(map(int, f)) for f in HF]
HV, HF, crumbs = keep_islands(HV, HF, 0.02)
report["sdf"] = {"step": SDF_STEP, "grid": g.n.tolist(), "ops": g.ops, "high_tris": len(HF), "high_verts": len(HV),
                 "crumbs": crumbs, "seconds": round(time.time() - t_sdf, 1)}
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
_tris0 = tri_count_F(LF)


def _in_eye_zone(v):
    return abs(v.co.x) < EYE_X + SOCKET_R + 0.06 and abs(v.co.z - EYE_Z) < SOCKET_R + 0.06 and v.co.y < -0.30


_edge_near = None                      # set per round: per-vertex flags of the leaf-edge zone (indices of that round's LV)


def _in_leaf_edge_zone(v):
    return v.index < len(_edge_near) and bool(_edge_near[v.index])


for inbox in [_in_eye_zone] * FACE_SUBDIV + [_in_leaf_edge_zone] * LEAF_EDGE_SUBDIV:
    if inbox is _in_leaf_edge_zone:
        _edge_near = np.zeros(len(LV), bool)
        for lf in LEAVES:
            _edge_near |= ((np.abs(leaf_outline(lf, LV) + 0.5 * RIM_W) < LEAF_EDGE_ZONE)
                           & (PART_SDF["leaf_" + lf[0]](LV) < 0.01))     # only where that leaf is the visible surface
        _edge_near |= hem_edge_zone(LV)                                   # + the hem's free bottom edge
    bm = bmesh.new()
    for p in LV:
        bm.verts.new(p)
    bm.verts.ensure_lookup_table()
    for f in LF:
        bm.faces.new([bm.verts[i] for i in f])
    bm.verts.index_update()                          # (the leaf-edge zone reads v.index)
    if inbox is _in_leaf_edge_zone:                  # edges INSIDE the leaf-edge band only (keeps the tri cost down)
        sel = [e for e in bm.edges if inbox(e.verts[0]) and inbox(e.verts[1])]
    else:
        sel = [e for e in bm.edges if inbox(e.verts[0]) or inbox(e.verts[1])]
    n0 = len(bm.verts)
    bmesh.ops.subdivide_edges(bm, edges=sel, cuts=1, use_grid_fill=True)
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3])
    bm.verts.index_update()
    for v in bm.verts:
        if v.index >= n0:
            v.co = bvh_hi.find_nearest(v.co)[0]
    if inbox is _in_leaf_edge_zone:                  # light Laplacian smooth of the hem edge band, snapped back to the high
        bm.verts.index_update()
        _hz = hem_edge_zone(np.array([v.co[:] for v in bm.verts]))
        _hv = [v for v in bm.verts if _hz[v.index]]
        for _it in range(HEM_SMOOTH_ITERS):
            _new = [(v, sum((e.other_vert(v).co for e in v.link_edges), Vector()) / max(len(v.link_edges), 1)) for v in _hv]
            for v, c in _new:
                v.co = bvh_hi.find_nearest(v.co.lerp(c, 0.5))[0]
    bm.verts.index_update(); bm.faces.index_update()
    LV = np.array([v.co[:] for v in bm.verts]); LF = [[v.index for v in f.verts] for f in bm.faces]
    bm.free()
dev = np.array([bvh_hi.find_nearest(Vector(p))[3] for p in LV])
bvh_lo = BVHTree.FromPolygons(LV.tolist(), LF)
_hs = np.arange(0, len(HV), max(1, len(HV) // 20000))
dev2 = np.array([bvh_lo.find_nearest(Vector(HV[i]))[3] for i in _hs])
report["retopo"] = {"method": "SDF marching tetrahedra (step %.3f) -> collapse decimation (deterministic) -> %d midpoint-"
                              "split rounds round the eye sockets, new vertices snapped onto the high" % (SDF_STEP, FACE_SUBDIV),
                    "decimated_tris": _tris0, "after_eye_densify_tris": tri_count_F(LF), "specks": specks,
                    "low_to_high": {"mean": round(float(dev.mean()), 5), "p99": round(float(np.percentile(dev, 99)), 5),
                                    "max": round(float(dev.max()), 5)},
                    "high_to_low_sampled": {"p99": round(float(np.percentile(dev2, 99)), 5), "max": round(float(dev2.max()), 5)},
                    "low_bbox": [LV.min(0).round(4).tolist(), LV.max(0).round(4).tolist()],
                    "high_bbox": [HV.min(0).round(4).tolist(), HV.max(0).round(4).tolist()],
                    "seconds": round(time.time() - t, 1)}
print("RETOPO", json.dumps(report["retopo"]))


# =========================================================================== iso-cut machinery (any bmesh)
def make_bm(V, F, fields):
    bm_ = bmesh.new()
    for p in V:
        bm_.verts.new(p)
    bm_.verts.ensure_lookup_table()
    for f in F:
        bm_.faces.new([bm_.verts[i] for i in f])
    bm_.verts.index_update()
    lay = {k: bm_.verts.layers.float.new(k) for k in fields}
    for v in bm_.verts:
        for k, arr in fields.items():
            v[lay[k]] = float(arr[v.index])
    return bm_, lay


def iso_cut(bm_, LAY, key, tau, gate=None):
    L = LAY[key]
    eps = 1e-5 * max(1.0, abs(tau))
    on = lambda v: abs(v[L] - tau) <= eps
    side = lambda v: 0 if on(v) else (1 if v[L] > tau else -1)
    ok = (lambda a, b: True) if gate is None else gate
    for e in bm_.edges:
        a, b = e.verts
        sa, sb = side(a), side(b)
        if sa * sb < 0 and ok(a, b):
            tt = (tau - a[L]) / (b[L] - a[L])
            if tt < CUT_SNAP:
                a[L] = tau
            elif tt > 1 - CUT_SNAP:
                b[L] = tau
    cuts = [e for e in bm_.edges if side(e.verts[0]) * side(e.verts[1]) < 0 and ok(e.verts[0], e.verts[1])]
    for e in cuts:
        a, b = e.verts
        tt = (tau - a[L]) / (b[L] - a[L])
        vals = {k: a[LAY[k]] * (1 - tt) + b[LAY[k]] * tt for k in LAY}
        _, nv = bmesh.utils.edge_split(e, a, tt)
        for k in LAY:
            nv[LAY[k]] = vals[k]
        nv[L] = tau
    pairs = []
    for f in bm_.faces:
        vs = list(f.verts)
        sides = [side(v) for v in vs]
        if not (1 in sides and -1 in sides):
            continue
        cv = [v for v, s_ in zip(vs, sides) if s_ == 0]
        if len(cv) == 2:
            pairs.append(cv)
    for cv in pairs:
        bmesh.ops.connect_verts(bm_, verts=cv)
    big = [f for f in bm_.faces if len(f.verts) > 3]
    if big:
        bmesh.ops.triangulate(bm_, faces=big)
    return {"field": key, "tau": round(float(tau), 4), "edge_splits": len(cuts), "face_connects": len(pairs)}


def bm_out(bm_, LAY):
    bmesh.ops.triangulate(bm_, faces=[f for f in bm_.faces if len(f.verts) > 3])
    bm_.verts.index_update(); bm_.faces.index_update()
    V = np.array([v.co[:] for v in bm_.verts])
    F = [[v.index for v in f.verts] for f in bm_.faces]
    FV = {k: np.array([np.mean([v[LAY[k]] for v in f.verts]) for f in bm_.faces]) for k in LAY}
    bm_.free()
    return V, F, FV


# =========================================================================== 3. shell regions
DGR = np.stack([PART_SDF[gname](LV) for gname in GROUPS], 1)


def own_field(D, j):
    return np.delete(D, j, axis=1).min(1) - D[:, j]       # > 0 where group j owns the surface


def socket_field(P):
    out = np.full(len(P), -1.0)
    for e in EYE_C.values():
        out = np.maximum(out, SOCKET_R - np.hypot(P[:, 0] - e["surface"][0], P[:, 2] - e["surface"][2]))
    return np.where(P[:, 1] < -0.30, out, -1.0)


FIELDS = {"f_" + gname: own_field(DGR, j) for j, gname in enumerate(GROUPS)}
for lf in LEAVES:
    FIELDS["o_" + lf[0]] = leaf_outline(lf, LV)
FIELDS["socket"] = socket_field(LV)
bm, LAY = make_bm(LV, LF, FIELDS)
TOL = 0.01
t = time.time()
cut_log = []
for gname in GROUPS:
    if gname in ("core", "toe"):
        continue                                    # (core = the remainder; toe / leg share the bark colour)
    cut_log.append(iso_cut(bm, LAY, "f_" + gname, 0.0))
for lf in LEAVES:
    key = "f_leaf_" + lf[0]
    gate = (lambda kk: (lambda a, b: a[LAY[kk]] > -TOL and b[LAY[kk]] > -TOL))(key)
    cut_log.append(iso_cut(bm, LAY, "o_" + lf[0], -RIM_W, gate))
in_mask = lambda a, b: a[LAY["f_mask"]] > -TOL and b[LAY["f_mask"]] > -TOL
cut_log.append(iso_cut(bm, LAY, "socket", 0.0, in_mask))
CV, CF, FVAL = bm_out(bm, LAY)
owner = np.argmax(np.stack([FVAL["f_" + gname] for gname in GROUPS], 1), 1)
GROUP_REGION = {"core": "core", "neck": "neck", "cranium": "head", "mask": "mask", "stub": "bark", "leg": "bark",
                "toe": "bark"}
for lf in LEAVES:
    GROUP_REGION["leaf_" + lf[0]] = "leaf" if lf[2] >= 0.04 else "leaf_shade"
shell_reg = np.array([GROUP_REGION[GROUPS[o]] for o in owner], dtype=object)
for lf in LEAVES:
    j = GROUPS.index("leaf_" + lf[0])
    shell_reg[(owner == j) & (FVAL["o_" + lf[0]] > -RIM_W)] = "leaf_rim"
shell_reg[(owner == GROUPS.index("mask")) & (FVAL["socket"] > 0)] = "socket"
report["iso_cuts"] = {"shell": cut_log, "seconds": round(time.time() - t, 1), "shell_tris_after_cuts": len(CF)}

# =========================================================================== 4. parts: tendrils, vine band, eyes
PARTS = []
TEND_INFO, TSPINE = {}, {}


def tendril_spine(spec, sg, n):
    pts = np.array([(sg * x, spec["y"], z) for x, z in spec["pts"]])
    dense = SD.catmull(pts, 12)
    return SD.resample(dense, n)


def tendril_part(nm, spec, sg, n_st, n_seg):
    C = tendril_spine(spec, sg, n_st)
    al = SD.arclen(C); L = float(al[-1]); s = al / L
    C[:, 0] += sg * TEND_BOW * np.sin(2.0 * math.pi * s)          # the S-bow (front view), ends fixed
    r = spec["r"][1] + (spec["r"][0] - spec["r"][1]) * (1.0 - s) ** TEND_TAPER_P
    a, b = r.copy(), r.copy()
    shape, regions2 = None, None
    if spec["end"] == "blunt":
        # a round bulb at the end: a sphere of TEND_BULB_R whose far pole is the tendril tip (the tip stays put)
        dz = al - (L - TEND_BULB_R)
        rb = TEND_BULB_R * np.sqrt(np.clip(1.0 - (dz / TEND_BULB_R) ** 2, 0.0, 1.0))
        rb[dz > 0] = TEND_BULB_R * np.sqrt(np.clip(1.0 - (dz[dz > 0] / TEND_BULB_R) ** 2, 0.04, 1.0))
        a = np.maximum(a, rb); b = np.maximum(b, rb)
        lime0 = 1.0 - spec["lime_len"] / L
        cap1 = 0.0
    else:
        iz = np.nonzero(C[:, 2] <= spec["leaf_z"])[0]
        s0 = float(s[iz[0]]) if len(iz) else 0.85
        u = np.clip((s - s0) / (1.0 - s0), 0.0, 1.0)
        C[:, 0] += sg * LEAF_CURL * (1.0 - s0) * L * u ** 2            # the blade curls outward (flame shape)
        # pointed leaf / flame: rounded, wide base -> long point
        wshape = np.sin(np.pi * np.clip(u, 0, 1) ** 0.62) ** 0.85
        r_end = float(np.interp(s0, s, r))
        a = np.where(u > 0, np.maximum(r_end * (1.0 - u) ** 2, spec["leaf_w"] * wshape), r)
        b = np.where(u > 0, (r_end + (LEAF_T - r_end) * np.clip(u / 0.25, 0, 1)) * (1.0 - u) ** 0.35, r)
        a[-1] = max(a[-1], 0.006); b[-1] = max(b[-1], 0.004)
        lime0 = s0 - 0.02
        cap1 = 0.02
        tb = np.clip(u / 0.15, 0.0, 1.0)

        def shape(i, ph, tb=tb):
            c = abs(math.cos(ph))
            kw, kb = (1.0, LEAF_RIB[1]) if c >= 0.6 else (LEAF_RIB[0], 1.0)
            return 1.0 + (kw - 1.0) * tb[i], 1.0 + (kb - 1.0) * tb[i]

        def regions2(sm, ph, s0=s0, lime0=lime0):
            if sm < lime0:
                return "tendril"
            return "leaf_rib" if (sm > s0 + 0.04 and abs(math.cos(ph)) < 0.3) else "tendril_tip"
    reg = lambda sm: "tendril_tip" if sm >= lime0 else "tendril"
    V, F, R, S = VP.sweep(C, a, b, n_seg, reg, side_ref=(0.0, 1.0, 0.0), cap0=0.0, cap1=cap1, shape=shape,
                          regions2=regions2)
    return V, F, R, S, C, L, lime0


for side, sg in (("L", 1.0), ("R", -1.0)):
    for tn, spec in TENDRILS.items():
        nm = "tendril.%s.%s" % (side, tn)
        V, F, R, S, C, L, lime0 = tendril_part(nm, spec, sg, TEND_ST, TEND_SEG)
        p = VP.Part(nm, V, F, R)
        p.chain = (nm, S * L, L, "body", TEND_BONES)
        PARTS.append(p)
        TSPINE[nm] = C
        TEND_INFO[nm] = {"length": round(L, 4), "tip": C[-1].round(4).tolist(), "lime_from_s": round(float(lime0), 3),
                         "tris": p.tris()}


def band_ring(u):
    rx, yc, ry = (float(v) for v in body_at(np.array([BAND_Z])))
    x, y = rx * math.sin(u), yc - ry * math.cos(u)
    n2 = unit([math.sin(u) / rx, -math.cos(u) / ry])
    return np.array([x + BAND_OFF * n2[0], y + BAND_OFF * n2[1], BAND_Z]), np.array([n2[0], n2[1], 0.0])


def band_strand(k, n):
    pts = []
    for i in range(n):
        u = 2.0 * math.pi * i / n
        c, n3 = band_ring(u)
        ph = BAND_TWISTS * u + k * math.pi
        pts.append(c + BAND_AMP * (math.cos(ph) * n3 + math.sin(ph) * np.array([0.0, 0.0, 1.0])))
    return np.array(pts)


for k_, reg_ in ((0, "band"), (1, "band2")):
    V, F, R = VP.loop_tube(band_strand(k_, BAND_ST), BAND_R, BAND_SEG, reg_)
    PARTS.append(VP.Part("band.%d" % k_, V, F, R, bone="body"))
KNOT_PROF = [(0.0, 1.0), (0.55, 0.86), (0.88, 0.5), (1.0, 0.0), (0.88, -0.5), (0.55, -0.86), (0.0, -1.0)]
for nm, u in (("front", 0.0), ("back", math.pi)):
    c, n3 = band_ring(u)
    prof = [(r * KNOT_R[0], h * KNOT_R[0]) for r, h in KNOT_PROF]
    V, F, R = VP.lathe2(prof, ["band"] * (len(prof) - 1), [2 * math.pi * i / 12 for i in range(12)],
                        c + n3 * 0.02, n3, (0.0, 0.0, 1.0), su=KNOT_R[1] / KNOT_R[0])
    PARTS.append(VP.Part("knot.%s" % nm, V, F, R, bone="body"))


def stalk_part(spec, n_st, n_seg):
    """a thin vine strand lying on the leaf body: front-view (x, z) points projected onto the shell from the front."""
    xz = SD.resample(SD.catmull(np.array([(x, 0.0, z) for x, z in spec["pts"]]), 12), n_st)
    al = SD.arclen(xz); s = al / al[-1]
    r = spec["r"][0] + (spec["r"][1] - spec["r"][0]) * s
    ys, last = [], None
    for (x, _, z), rr in zip(xz, r):
        hit = bvh_hi.ray_cast(Vector((x, -5.0, z)), Vector((0.0, 1.0, 0.0)))
        if hit[0] is not None and hit[0].y < 0.2:
            last = hit[0].y - STALK_SINK * rr
        ys.append(last)
    ys = np.array([v if v is not None else next(q for q in ys if q is not None) for v in ys], float)
    ys = np.convolve(np.pad(ys, 2, mode="edge"), np.ones(5) / 5.0, mode="valid")
    C = np.c_[xz[:, 0], ys, xz[:, 2]]
    V, F, R, S = VP.sweep(C, r, r, n_seg, lambda sm: "stalk", side_ref=(0.0, 1.0, 0.0), cap0=0.0, cap1=0.6 * r[-1])
    return V, F, R


STALK_INFO = {}
for k_, spec in enumerate(STALKS):
    V, F, R = stalk_part(spec, STALK_ST, STALK_SEG)
    PARTS.append(VP.Part("stalk.%d" % k_, V, F, R, bone="body"))
    STALK_INFO["stalk.%d" % k_] = {"root": V[0].round(3).tolist(), "tris": PARTS[-1].tris()}


def front_hit(x, z):
    hit = bvh_hi.ray_cast(Vector((x, -5.0, z)), Vector((0.0, 1.0, 0.0)))
    assert hit[0] is not None, ("eye ray missed the shell", x, z)
    return np.array(hit[0][:]), np.array(hit[1][:])


_rim_h = sock_rise(EYE_R + EYE_RIM) + 0.006           # the puck stands just proud of the curved socket floor
EYE_PROF = [(0.0, _rim_h + EYE_H), (0.06, _rim_h + EYE_H * 0.85), (EYE_R * 0.93, _rim_h + EYE_H * 0.3), (EYE_R, _rim_h),
            (EYE_R + EYE_RIM, _rim_h), (EYE_R + EYE_RIM, -0.05), (0.0, -0.05)]
EYE_REG = ["eye_glow", "eye_glow", "eye_glow", "eye_rim", "eye_rim", "eye_rim"]
EYE_INFO = {}
for side, sg in (("L", 1.0), ("R", -1.0)):
    hc, hn = front_hit(sg * EYE_X, EYE_Z)
    ax_ = unit(0.6 * np.array([0.0, -1.0, 0.0]) + 0.4 * hn)
    V, F, R = VP.lathe2(EYE_PROF, EYE_REG, [2 * math.pi * i / 24 for i in range(24)], hc, ax_, (0.0, 0.0, 1.0))
    PARTS.append(VP.Part("eye.%s" % side, V, F, R, bone="head"))
    EYE_INFO["eye.%s" % side] = {"centre": hc.round(4).tolist(), "axis": ax_.round(4).tolist()}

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
REG = ["core", "leaf", "leaf_shade", "leaf_rim", "neck", "head", "mask", "socket", "eye_glow", "eye_rim", "bark",
       "band", "band2", "tendril", "tendril_tip", "leaf_rib", "stalk"]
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
    mat.use_backface_culling = True                  # opaque closed solids: single-sided (glTF doubleSided false)
    return mat


def repaint(obs, pal):
    out = {}
    for o in obs:
        out[o.name] = PAL.paint(o.data, pal)
        for s_ in o.material_slots:
            PAL.apply_material(s_.material, pal)
    return out


def glow_gate(pal, allowed=("eye_glow",)):
    """glow only where the sheet glows: the eyes ("luminous eyes"); emission scale <= 0.8 (below the white clip)."""
    em = {n: float(v.get("emission_scale", 1.0)) for n, v in pal["regions"].items() if "emission" in v}
    return {"emitting_regions": em, "allowed": list(allowed),
            "pass": set(em) <= set(allowed) and "eye_glow" in em and max(em.values()) <= 0.8}


MAT_BODY = make_mat(UNIT + "_body")
pal_default = PAL.load(UNIT, "default")
report["glow_gate"] = glow_gate(pal_default)
assert report["glow_gate"]["pass"], report["glow_gate"]

low = new_obj(UNIT, VALL, FALL)
me = low.data
me.materials.append(MAT_BODY)
shade = jitter(VALL, FALL)
PAL.store_regions(me, REG, rid, shade)
report["regions_faces"] = repaint([low], pal_default)
me.update()
fa = np.empty(len(me.polygons)); me.polygons.foreach_get("area", fa)
report["regions_area_share"] = {n: round(float(fa[rid == j].sum() / fa.sum()), 4) for j, n in enumerate(REG)}
me["conquest_islands"] = json.dumps({k: list(v) for k, v in RANGE.items()})

# facing landmark: the cranium centre at eye height -> the mask's front face on the midline
_hy = float(np.interp(EYE_Z, HZ, HYC))
anchor = np.array([0.0, _hy, EYE_Z]) - SHIFT
landmark = np.array([0.0, float(mask_yf(0.0, EYE_Z)), EYE_Z]) - SHIFT
dvec = landmark - anchor
report["facing"] = {"rule": "cranium centre at eye height -> the mask front face on the midline",
                    "anchor": anchor.round(4).tolist(), "landmark": landmark.round(4).tolist(),
                    "angle_from_minusY_deg": round(math.degrees(math.atan2(dvec[0], -dvec[1])), 3)}

low.data.shade_flat()
bpy.context.view_layer.objects.active = low
for o in scene.objects:
    o.select_set(o is low)
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.uv.smart_project(angle_limit=math.radians(66.0), island_margin=0.004, area_weight=0.0, correct_aspect=True,
                         scale_to_bounds=False)
bpy.ops.uv.select_all(action="SELECT")
bpy.ops.uv.pack_islands(rotate=True, margin=0.004)
bpy.ops.object.mode_set(mode="OBJECT")

tris_main = tri_count_F(FALL)
report["tris"] = {"total": tris_main, "shell": tri_count_F(CF),
                  "tendrils_all": sum(p.tris() for p in PARTS if p.name.startswith("tendril")),
                  "band_strands": sum(p.tris() for p in PARTS if p.name.startswith("band")),
                  "knots": sum(p.tris() for p in PARTS if p.name.startswith("knot")),
                  "eyes": sum(p.tris() for p in PARTS if p.name.startswith("eye")),
                  "chest_stalks": sum(p.tris() for p in PARTS if p.name.startswith("stalk")),
                  "per_part": {p.name: p.tris() for p in PARTS}}
report["tier_rationale"] = ("HERO tier kept from the current game model (vineweave_forge.glb: 30000 tris; forge rigged/"
                            "vineweave.json tier hero); window [%d, %d]" % tuple(TRI_BUDGET))
open_e = {name: VP.open_edges(F) for name, V, F, R, p in ISL}
report["open_edges"] = {"closed_parts": {k: v for k, v in open_e.items() if v == 0},
                        "open_parts": {k: v for k, v in open_e.items() if v > 0},
                        "rule": "every piece is a closed solid (SDF shell; swept tendrils with pole caps; closed band "
                                "loops; lathed knots / eyes with poles)"}
lo_a = VALL.min(0); hi_a = VALL.max(0)
H = float(hi_a[2] - lo_a[2]); fp = float(max(hi_a[0] - lo_a[0], hi_a[1] - lo_a[1]))
k_fit = min(CELL_MAX_H / H, CELL_MAX_FP / fp)
report["measure"] = {"bbox": [lo_a.round(4).tolist(), hi_a.round(4).tolist()], "height": round(H, 4),
                     "width_x": round(float(hi_a[0] - lo_a[0]), 4), "depth_y": round(float(hi_a[1] - lo_a[1]), 4),
                     "sheet_px_equivalent": {"height_px": round(100 * H, 1), "width_px": round(100 * float(hi_a[0] - lo_a[0]), 1)},
                     "sheet_heights": {"front": 4.56, "back": 4.58, "side": 4.65},
                     "in_game_height_kept": GAME_HEIGHT,
                     "import_model_scale_for_kept_height": round(GAME_HEIGHT / H, 5),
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
low["conquest_source"] = "from scratch: design/reference/vineweave-character-sheet.png (re-forge; no sculpt)"
low["conquest_scale_policy"] = ("natural proportions in sheet units (1 = 100 sheet px); game scales at import: model_scale "
                                "%.5f keeps the current in-game height %.3f (cell fit report-only)" % (GAME_HEIGHT / H, GAME_HEIGHT))
low["conquest_emission_channel"] = "Glow colour attribute (2nd colour set, glTF COLOR_1) -> Emission Color; Col -> Base Color"
# focus boxes for the close-ups (world, after the centre shift) = the sheet's four detail panels + the ortho axis
_bx = lambda lo, hi: [(np.array(lo) - SHIFT).tolist(), (np.array(hi) - SHIFT).tolist()]
low["conquest_focus"] = json.dumps({"mask": _bx((-0.78, -0.75, 3.22), (0.78, 0.0, 4.62)),
                                    "leaf_body": _bx((-0.85, -0.75, 1.20), (0.85, 0.75, 3.30)),
                                    "tendrils": _bx((0.55, -0.30, 0.45), (2.20, 0.45, 2.85)),
                                    "root_feet": _bx((-0.70, -0.55, 0.0), (0.70, 0.30, 1.05)),
                                    "views": {"mask": [0.0, 3.0], "leaf_body": [20.0, 6.0], "tendrils": [-15.0, 4.0],
                                              "root_feet": [20.0, 10.0]},
                                    "axis_xy": [float(-SHIFT[0]), float(-SHIFT[1])]})

if PREVIEW:
    for o in list(scene.objects):
        if o is not low:
            bpy.data.objects.remove(o, do_unlink=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=PREVIEW, copy=True, compress=True)
    print("PREVIEW", json.dumps({k: report.get(k) for k in ("sdf", "retopo", "tris", "measure", "facing",
                                                            "open_edges", "regions_area_share", "glow_gate")}))
    print("TENDRILS", json.dumps(TEND_INFO))
    sys.stdout.flush(); os._exit(0)

# =========================================================================== 6. bake normal + AO (HIGH = SDF shell + dense parts)
try:
    import addon_utils
    addon_utils.enable("cycles", default_set=False, persistent=False)
except Exception:
    pass
HIGH_PARTS = []
for side, sg in (("L", 1.0), ("R", -1.0)):
    for tn, spec in TENDRILS.items():
        V_, F_, _, _, _, _, _ = tendril_part("hi", spec, sg, TEND_ST * 2, TEND_SEG)   # same section count: the leaf
        #   midrib section is built per section angle, so a 2x-segment high had a different blade shape -> serrated bake
        HIGH_PARTS.append(("tendril.%s.%s" % (side, tn), V_, F_))
for k_ in (0, 1):
    V_, F_, _ = VP.loop_tube(band_strand(k_, BAND_ST * 2), BAND_R, BAND_SEG * 2, "band")
    HIGH_PARTS.append(("band.%d" % k_, V_, F_))
for p_ in PARTS:
    if p_.name.startswith(("knot", "eye", "stalk")):
        HIGH_PARTS.append((p_.name, p_.V, p_.F))         # the knots / eye pucks bake against themselves
PH_V, PH_F = [HV_s], [list(f) for f in HF]
o_ = len(HV_s)
for _n, V_, F_ in HIGH_PARTS:
    PH_V.append(np.asarray(V_) - SHIFT); PH_F += [[i + o_ for i in f] for f in F_]; o_ += len(V_)
HIGH = new_obj(UNIT + "_high", np.vstack(PH_V), PH_F)
# cage from EVERY part (sibling lanes: a shell-only cage misses the dense parts' sag -> black texels = dents)
_bvh_low = BVHTree.FromPolygons(VALL.tolist(), FALL)
_part_p99 = {"shell": round(float(np.percentile(dev2, 99)), 5)}
for _n, V_, F_ in HIGH_PARTS:
    _vs = (np.asarray(V_) - SHIFT)[::max(1, len(V_) // 3000)]
    _part_p99[_n] = round(float(np.percentile([_bvh_low.find_nearest(Vector(q))[3] for q in _vs], 99)), 5)
BAKE_CAGE = round(min(BAKE_CAGE_MAX, max(0.02, 1.5 * max(_part_p99.values()))), 4)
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
tn_ = nt_.nodes.new("ShaderNodeTexImage"); tn_.image = img_n; tn_.location = (-900, -600)
ta_ = nt_.nodes.new("ShaderNodeTexImage"); ta_.image = img_ao; ta_.location = (-900, 0)
low.visible_camera = low.visible_diffuse = low.visible_glossy = low.visible_shadow = False
low.visible_transmission = low.visible_volume_scatter = False
me.shade_flat()                                    # BUILD_CONTRACT step 5: bake against the FLAT low (never smooth)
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
            xs, ys = np.meshgrid(np.arange(max(x0_, 0), min(x1_, res)), np.arange(max(y0_, 0), min(y1_, res)))
            if xs.size == 0:
                continue
            q = np.stack([xs.ravel() + 0.5, ys.ravel() + 0.5], 1)
            a, b, c = p

            def ed(u_, v_):
                return (v_[0] - u_[0]) * (q[:, 1] - u_[1]) - (v_[1] - u_[1]) * (q[:, 0] - u_[0])
            d1, d2, d3 = ed(a, b), ed(b, c), ed(c, a)
            ins = ((d1 >= 0) & (d2 >= 0) & (d3 >= 0)) | ((d1 <= 0) & (d2 <= 0) & (d3 <= 0))
            m[ys.ravel()[ins], xs.ravel()[ins]] = True
    return m.ravel()


tb = time.time()
for o in scene.objects:
    o.select_set(o is HIGH or o is low)
bpy.context.view_layer.objects.active = low
bstats = {}
for typ, node, samples in (("NORMAL", tn_, 1), ("AO", ta_, 16)):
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
all_faces = np.ones(nf, bool)
alltex_n = texels_of(all_faces, RN)
alltex_a = texels_of(all_faces, RA)
_miss_n = alltex_n & ~cov_n
_miss_a = alltex_a & ~cov_a
bstats.update({
    "reference": "FLAT low (me.shade_flat() before bpy.ops.object.bake; BUILD_CONTRACT step 5)",
    "cage_extrusion": BAKE_CAGE, "cage_rule": "1.5 x the worst part's high->low p99 (floor 0.02, ceiling %.3f)"
                                              % BAKE_CAGE_MAX, "part_high_to_low_p99": _part_p99,
    "missed_texels_filled_flat": {"normal": int(_miss_n.sum()), "ao": int(_miss_a.sum())},
    "resolution": {"normal": RN, "ao": RA},
    "high_tris": len(PH_F), "high_rule": "SDF shell (marching tets, bark grooves + leaf plate steps + eye sockets) + "
                                         "dense tendrils (2x stations / segments) + dense band strands + knots + eye pucks",
    "uv_texels_normal": int(alltex_n.sum()),
    "normal_baked_pct_of_texels": round(100 * float(cov_n[alltex_n].mean()), 2),
    "normal_detail_fraction_dev_gt_0.05": round(float((devn[cov_n & alltex_n] > 0.05).mean()), 4),
    "ao_baked_pct_of_texels": round(100 * float(cov_a[alltex_a].mean()), 2),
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
print("BAKE", json.dumps({k: bstats[k] for k in ("cage_extrusion", "part_high_to_low_p99", "normal_baked_pct_of_texels",
                                                 "ao_baked_pct_of_texels", "ao_mean", "ao_p05", "seconds")}))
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
nt_.links.new(nt_.nodes["col"].outputs["Color"], ia); nt_.links.new(ta_.outputs["Color"], ib)
nt_.links.new(oc, bsdf.inputs["Base Color"])
nmap = nt_.nodes.new("ShaderNodeNormalMap"); nmap.location = (-300, -600)
nt_.links.new(tn_.outputs["Color"], nmap.inputs["Color"]); nt_.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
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
                     "provenance": "pixel-sampled from the sheet: the six palette swatches (intake.json swatches) + "
                                   "direct medians of the drawn surfaces (see palettes/vineweave/default.json notes)"}
report["tendrils"] = TEND_INFO
report["eyes"] = EYE_INFO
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


_byc = float(body_at(np.array([2.0]))[1])
BONES = [("body", P_((0, _byc, 0.95)), P_((0, _byc, 3.00)), "root"),
         ("neck", P_(NECK_A), P_((0.0, NECK_Y, 3.40)), "body"),
         ("head", P_((0.0, NECK_Y, 3.40)), P_((0.0, NECK_Y, 4.50)), "neck"),
         ("leg.L", P_((LEG_X, LEG_Y, LEG_TOP)), P_((LEG_X, LEG_Y, 0.05)), "root"),
         ("leg.R", P_((-LEG_X, LEG_Y, LEG_TOP)), P_((-LEG_X, LEG_Y, 0.05)), "root")]
CHAIN_PTS = {}
for nm, C_ in sorted(TSPINE.items()):
    al = SD.arclen(C_)
    tt = np.linspace(0, al[-1], TEND_BONES + 1)
    CHAIN_PTS[nm] = [P_([np.interp(x, al, C_[:, k]) for k in range(3)]) for x in tt]
for chain, pts in sorted(CHAIN_PTS.items()):
    for k in range(len(pts) - 1):
        BONES.append(("%s.%d" % (chain, k), pts[k], pts[k + 1], "body" if k == 0 else "%s.%d" % (chain, k - 1)))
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
    e.use_connect = nm.startswith("tendril") and not nm.endswith(".0")
    e.use_deform = True
bpy.ops.object.mode_set(mode="OBJECT")
DEFORM = [b[0] for b in BONES]
J = {n: j for j, n in enumerate(DEFORM)}

# ---- weights (<= 4 influences)
Wt = np.zeros((len(VALL), len(DEFORM)))
a_, b_ = RANGE["shell"]
Pw = VALL[a_:b_] + S0
D_sh = np.stack([PART_SDF[gname](Pw) for gname in GROUPS], 1)
own_v = np.argmin(D_sh, 1)
gn = np.array(GROUPS, dtype=object)[own_v]
zz = Pw[:, 2]
is_mask = gn == "mask"
is_hn = np.isin(gn, ["cranium", "neck"])
is_leg = np.isin(gn, ["leg", "toe"])
wh = smoothstep(HEAD_W_Z[0], HEAD_W_Z[1], zz)
wb = smoothstep(NECK_W_Z[0], NECK_W_Z[1], zz)
wl = smoothstep(LEG_W_Z[0], LEG_W_Z[1], zz)
w_head = np.where(is_mask, 1.0, np.where(is_hn, wh, 0.0))
w_body_hn = np.where(is_hn, wb * (1.0 - wh), 0.0)
w_neck = np.where(is_hn, 1.0 - w_head - w_body_hn, 0.0)
w_neck = np.where(~is_mask & ~is_hn & ~is_leg, 0.5 * smoothstep(3.08, 3.21, zz), w_neck)   # the body's top pole
sideL = smoothstep(-0.05, 0.05, Pw[:, 0])
w_leg = np.where(is_leg, wl, 0.0)
Wt[a_:b_, J["head"]] = w_head
Wt[a_:b_, J["neck"]] = np.clip(w_neck, 0.0, None)
Wt[a_:b_, J["leg.L"]] = w_leg * sideL
Wt[a_:b_, J["leg.R"]] = w_leg * (1.0 - sideL)
Wt[a_:b_, J["body"]] = np.clip(1.0 - Wt[a_:b_].sum(1), 0.0, None)
for p in PARTS:
    a_, b_ = RANGE[p.name]
    if getattr(p, "chain", None):
        chain, s_arc, L_, parent, nb = p.chain
        Wv = K.vine_weights(np.clip(s_arc, 0, L_), L_, nb)
        Wt[a_:b_, J[parent]] += Wv[:, 0]
        for k in range(nb):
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
                  "rule": "shell: mask rigid on head; cranium / neck blend body -> neck -> head by z; leg / toe-owned "
                          "shell blends body -> leg below the hem (L/R by x); leaves / core / stubs body; band + knots "
                          "body; eyes head; tendrils rigkit.vine_weights arc-length hats (root blends from 'body')"}
low.parent = rig
low.matrix_parent_inverse = Matrix.Identity(4)
am = low.modifiers.new("Armature", "ARMATURE"); am.object = rig

# ---- clips: PLACEHOLDER idle + walk (closed-form periodic, every deform bone keyed every frame, LINEAR, cyclic)
for pb in rig.pose.bones:
    pb.rotation_mode = "QUATERNION"
REST = {b.name: np.array(b.matrix_local)[:3, :3] for b in arm_data.bones}
AXV = {"X": (1.0, 0.0, 0.0), "Y": (0.0, 1.0, 0.0), "Z": (0.0, 0.0, 1.0)}
TAU = 2.0 * math.pi


def local_loc(bone, dw):
    return Vector(REST[bone].T @ np.asarray(dw, float))


def local_quat(bone, rots):
    Rw = Matrix.Identity(3)
    for axis, deg in rots:
        Rw = Matrix.Rotation(math.radians(deg), 3, Vector(AXV[axis])) @ Rw
    R0 = Matrix(REST[bone].tolist())
    q = (R0.transposed() @ Rw @ R0).to_quaternion()
    q.normalize()
    if q.w < 0:
        q.negate()
    return q


# the stance dip: a leg swung about its hip would push the toes under the floor -> lift by the measured dip
_sh0 = RANGE["shell"][0]
_leg_v = {s_: VALL[_sh0:RANGE["shell"][1]][(Wt[_sh0:RANGE["shell"][1], J["leg." + s_]] > 0.5)] for s_ in ("L", "R")}
_hip = {s_: np.array(arm_data.bones["leg." + s_].head_local) for s_ in ("L", "R")}


def leg_dip(side, deg):
    a = math.radians(deg)
    Rx = np.array([[1, 0, 0], [0, math.cos(a), -math.sin(a)], [0, math.sin(a), math.cos(a)]])
    Q = (_leg_v[side] - _hip[side]) @ Rx.T + _hip[side]
    return max(0.0, float(_leg_v[side][:, 2].min() - Q[:, 2].min()))


CHAINS = sorted(CHAIN_PTS)
CH_PHASE = {c: (0.0 if ".L." in c else 1.3) + {"in": 0.0, "mid": 0.9, "out": 1.7}[c.split(".")[-1]] for c in CHAINS}


def pose_at(clip, f):
    N = IDLE_N if clip == "idle" else WALK_N
    u = f / N
    P = {}
    if clip == "idle":
        P["body"] = ((0.0, 0.0, IDLE_BOB * (0.5 - 0.5 * math.cos(TAU * u))), [("Y", IDLE_SWAY * math.sin(TAU * u))], None)
        P["neck"] = (None, [("X", 0.5 * IDLE_HEAD[0] * math.sin(TAU * u - 0.6))], None)
        P["head"] = (None, [("X", IDLE_HEAD[0] * math.sin(TAU * u - 1.0)), ("Y", IDLE_HEAD[1] * math.sin(TAU * u + 0.8))], None)
        for s_ in ("L", "R"):
            P["leg." + s_] = (None, [], None)
        for c in CHAINS:
            sg = 1.0 if ".L." in c else -1.0
            for k in range(TEND_BONES):
                ax_, ay_ = IDLE_TEND["X"], IDLE_TEND["Y"]
                rx = K.vine_wave(u, k, TEND_BONES, ax_[0], ax_[1], ax_[3], ax_[2], CH_PHASE[c])
                ry = K.vine_wave(u, k, TEND_BONES, ay_[0], ay_[1], ay_[3], ay_[2], CH_PHASE[c] + 1.1)
                P["%s.%d" % (c, k)] = (None, [("X", rx), ("Y", sg * ry)], None)
    else:
        P["body"] = ((0.0, 0.0, WALK_BOB * (0.5 - 0.5 * math.cos(TAU * 2 * u))),
                     [("X", WALK_PITCH), ("Y", WALK_ROLL * math.sin(TAU * u))], None)   # +X rot = top leans to -Y
        P["neck"] = (None, [("X", -0.5 * WALK_PITCH)], None)
        P["head"] = (None, [("X", -0.5 * WALK_PITCH + 1.5 * math.sin(TAU * 2 * u - 1.2)),
                            ("Y", -0.6 * WALK_ROLL * math.sin(TAU * u - 0.4))], None)
        for s_, sg in (("L", 1.0), ("R", -1.0)):
            ang = -sg * WALK_LEG * math.sin(TAU * u)               # L forward (negative X rotation) on the first half
            swing = max(0.0, sg * math.cos(TAU * u))               # the leg moving forward is the one lifted
            lift = leg_dip(s_, ang) + WALK_LIFT * swing
            P["leg." + s_] = ((0.0, 0.0, lift), [("X", ang)], None)
        for c in CHAINS:
            sg = 1.0 if ".L." in c else -1.0
            for k in range(TEND_BONES):
                sw = (sg * WALK_TEND[0] * math.sin(TAU * u) + WALK_TEND[1]) if k == 0 else 0.0   # opposite the leg
                wv = K.vine_wave(u, k, TEND_BONES, WALK_TEND_WAVE[0], WALK_TEND_WAVE[1], WALK_TEND_WAVE[3],
                                 WALK_TEND_WAVE[2], CH_PHASE[c] * 0.3)
                P["%s.%d" % (c, k)] = (None, [("X", sw + wv)], None)
    return P


CLIPS = {"idle": IDLE_N, "walk": WALK_N}
NEW_ACTS = {}
key_rows = []
for cn, N in CLIPS.items():
    act = bpy.data.actions.new(cn)
    act.use_fake_user = True
    K.assign_action(rig, act)
    for f in range(N + 1):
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


HH = report["measure"]["height"]
TV = np.concatenate([np.arange(*RANGE[p.name]) for p in PARTS if p.name.startswith("tendril")])


def body_sd(Pw_rest):
    Q = Pw_rest + SHIFT
    return np.minimum(sd_core(Q), sd_legs(Q))


pen_rest = int((body_sd(VALL[TV]) < -0.01).sum())
bl_rest = {b.name: Matrix(b.matrix_local) for b in arm_data.bones}
samples = []
clip_rep = {}
for cn, N in CLIPS.items():
    K.assign_action(rig, NEW_ACTS[cn])
    first = last = None
    minz, rootoff, pen = [], [], 0
    for f in range(1, N + 2):
        scene.frame_set(f)
        C = eval_coords(low)
        samples.append(C[::7])
        if f == 1:
            first = C
        if f == N + 1:
            last = C
        if f <= N:
            minz.append(float(C[:, 2].min()))
            if (f - 1) % 4 == 0:                    # tendril vertices inside the body / legs (body frame, rest SDF)
                M3 = np.array(bl_rest["body"] @ rig.pose.bones["body"].matrix.inverted())
                pen = max(pen, int((body_sd(C[TV] @ M3[:3, :3].T + M3[:3, 3]) < -0.01).sum()))
        rootoff.append(float((rig.matrix_world @ rig.pose.bones["root"].head).length))
    clip_rep[cn] = {"frames": [1, N + 1], "period_frames": N, "seconds": round(N / K.FPS, 3), "cyclic": True,
                    "status": "PLACEHOLDER (movement intent not given by the artist)",
                    "seam_mm": round(float(np.linalg.norm(first - last, axis=1).max()) * 1000, 6),
                    "root_offset_max": round(max(rootoff), 8),
                    "clearance_min_z": round(min(minz), 4), "lowest_point_range": [round(min(minz), 4), round(max(minz), 4)],
                    "tendril_into_body_verts_max": pen, "tendril_into_body_verts_rest": pen_rest}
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
rig["conquest_rig"] = ("vineweave v1: root > body > neck > head; root > leg.{L,R}; body > tendril.{L,R}.{in,mid,out}."
                       "{0,1,2} (one 3-bone chain per tendril)")
low["conquest_clips"] = ["idle", "walk"]
low["conquest_clip_status"] = ("PLACEHOLDER clips (artist movement intent not given yet; the current game model ships idle "
                               "only): idle = 2 s breath bob + body sway + head nod / tilt + tendrils swaying in travelling "
                               "waves; walk = 1 s in-place root-leg walk (alternating legs with a lifted forward swing, "
                               "body bob / roll / lean, tendrils swinging opposite the legs)")
low["conquest_locomotion"] = "walker (two short root legs); clips in place, Conquest glides"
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
              "structure": "armature identity + skinned 'vineweave' (one opaque material); natural scale; report-only "
                           "cell fit %.5f; import model_scale %.5f keeps the current in-game height" % (k_fit, GAME_HEIGHT / H)}
geo0 = geometry_digest([low])
rep["skins"] = {"default": {"file": OUT_RIGGED, "palette": PAL.table(pal_default), "glow_gate": report["glow_gate"]}}
# the game's existing Emberroot skin (Conquest game/skins/content/vineweave_emberroot.tres), re-mapped onto the new regions
pal_e = PAL.load(UNIT, "emberroot")
gg_e = glow_gate(pal_e, allowed=("eye_glow", "tendril_tip"))
assert gg_e["pass"], gg_e
counts_e = repaint([low], pal_e)
out_e = OUT_RIGGED[:-6] + "__emberroot.blend"
bpy.ops.wm.save_as_mainfile(filepath=out_e, copy=True, compress=True, relative_remap=False)
rep["skins"]["emberroot"] = {"file": out_e, "palette": PAL.table(pal_e), "palette_files": pal_e["files"], "glow_gate": gg_e,
                             "region_faces": counts_e, "geometry_colour_uv_digest": geometry_digest([low])}
repaint([low], pal_default)
rep["skins"]["repaint_proof"] = {"rule": "a skin is a pure palette swap: same regions/faces/vertices; default restored",
                                 "default_digest_before": geo0, "default_digest_after_restore": geometry_digest([low])}
rep["improved_report"] = OUT_IMPROVED[:-6] + ".json"
rep["seconds"] = round(time.time() - T0, 1)
json.dump(rep, open(OUT_RIGGED[:-6] + ".json", "w"), indent=1, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o))
print("RIG_DONE", json.dumps({k: rep[k] for k in ("bone_count", "weights", "digest", "seconds")}))
print("SKINS", json.dumps({k: v.get("geometry_colour_uv_digest", v.get("default_digest_after_restore")) for k, v in rep["skins"].items()
                           if isinstance(v, dict)}))
print("GLB", json.dumps(rep["glb"]["carries"]))
sys.stdout.flush()
os._exit(0)
