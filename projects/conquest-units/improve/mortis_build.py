"""Mortis (Conquest 'necromancer') re-forge -- the MODEL, from scratch off the artist's sheet, one headless run.

    blender --background --factory-startup --python improve/mortis_build.py -- \
        [--preview <out.blend>]          (geometry + regions + palette + materials only: no bake, no rig -- fast look loop)
        [--digest-only <out.json>]       (the whole pipeline, saves NOTHING but the digest json: the twin determinism probe)
        [--set NAME=value ...]           (exploration override of a tunable constant; the committed build uses none)

Spec: design/review-log.md 2026-12-15 "NEW UNIT: Re-forge of Mortis + Mycothrall (Astra sheets, artist-approved)" + the sheet
design/reference/mortis-character-sheet.png (intake: design/reference/mortis/intake.json). Artist (verbatim): "lets add more
arms for mortis, and a green aura should be around the floating book either in drawing or add in blender." / "for mortis
they are a cloaked necromancer we should be more sure of their human appearance under the robe, not seeing arms or legs was
more of an art limitation". Binding reading: a HUMAN in a hooded deep-purple robe (dark red front panel, gold trim), pale
human face with glowing green eyes, wide sleeves with pale bony hands raised either side of the floating book (not touching),
two dark leather boots standing on skeletal palms, ~10-12 bone-ivory skeletal forearms rising from a dark faceted grave slab
with faint green runes, an open floating book at chest height with a GREEN AURA (mint ring + glow + drifting wisps).

RE-FORGE: same conquest_character_id ('necromancer'), the current game model's tier (hero, 25-40k: the shipped
dark/mortis_forge.glb is 38640 tris, old report tier 'hero' [25000, 40000]); it replaces the game model only after artist
approval (nothing is written into the Conquest checkout). The shipped glb carries one clip ('idle'); this draft ships idle +
walk as PLACEHOLDERS (movement intent is an open artist question).

NO 3D PROXY (intake.json has no `proxy` block: GPU busy) -> every DEPTH comes from the sheet's side view alone.

UNITS: sheet units, 1 unit = 100 px. Front view: x = (x_px - 215) / 100; side view (faces image-LEFT = the front, -Y):
y = (x_px - 950) / 100; both views z = (818 - y_px) / 100 (floor = the slab's underside, y 818). The build is made in these
sheet coordinates and centred at the end (bbox centre on X/Y, min z 0); conquest_focus.axis_xy carries the sheet axis.

Pipeline:
  1. ROBE SHELL = one SDF: an elliptic-section LOFT body (front half-width + side front/back extents per height from the
     sheet masks, drape folds that grow toward the hem, the hem height per azimuth), the hood (outer ellipsoid + a cowl onto
     the shoulders, hollowed, the face opening cut as a pointed arch), the sleeves (upper arm + forearm cones and a lofted
     hanging bell). Marching tets at SDF_STEP = the HIGH; collapse decimation = the LOW.
  2. REGIONS iso-cut into the shell: red front panel + its gold trims + the brown collar V, gold hem band, dark hem
     underside / hood lining / sleeve openings, gold hood rim / cuffs / sleeve-opening trims.
  3. SDF CLOSED PARTS (own small grids, decimated): the pale human head (brow, nose, cheekbones, jaw; brows + lips cut in),
     two human hands, two boots, the skeletal forearms (6 built for +X, mirrored).
  4. PARAMETRIC PARTS (mortis_parts.py): eyes (glowing sclera, iris, pupil) + highlight pucks, the faceted grave slab,
     rune strokes + grave-glow pools, the book (covers, spine, page blocks with script quads), the aura ring, the glow
     shell (translucent), the wisps.
  5. palette -> Col / Glow, flat shaded, Smart UV, bake normal + AO from the HIGH (shell + every dense part) against the
     FLAT low (BUILD_CONTRACT step 5).
  6. RIG + PLACEHOLDER clips (idle, walk), glb.
"""
import bpy, bmesh, sys, os, math, json, time, hashlib, ast, tempfile, colorsys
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
import mortis_parts as MP    # noqa: E402

# =========================================================================== TUNABLE CONSTANTS
# (artist-facing names in the comments; sheet units = sheet px / 100; front -Y, floor z = 0 at the slab's underside)
UNIT = "mortis"
CHAR_ID = "necromancer"               # roster id (Conquest game/characters/roster/necromancer.tres)
TIER = "hero"
TRI_BUDGET = [25000, 40000]           # the shipped model's tier: hero (mortis_forge.glb 38640 tris; old report [25000, 40000])
CELL_MAX_H, CELL_MAX_FP = 1.8, 1.9    # Conquest cell ceilings -- REPORT ONLY (scale policy 2026-09-25: import scale sets height)
SDF_STEP = 0.02                       # "robe surface finish": SDF sampling step of the robe shell (the bake high)
SDF_BAND = 0.20                       # >= the largest smooth-union k (0.12) + 2 steps (BUILD_CONTRACT kit hazard)
BODY_TRIS = 13800                     # "robe mesh detail": the shell's decimation target (before the colour cuts)
CUT_SNAP = 0.18                       # iso-cut: crossings this close to a vertex snap to it (no sliver triangles)
# ---- robe body loft: (z, half-width from the FRONT view, front y and back y from the SIDE view); sheet mask rows
# (view_masks.png, front axis 215 / side axis 950): z 1.88 front [-1.37, 1.22] side [-1.02, 1.42]; z 2.18 [-1.25, 1.09]
# [-0.94, 1.34]; z 2.48 [-1.13, 1.02] [-0.82, 1.27]; z 2.98 [-0.93, 0.86] [-0.66, 1.12]; z 3.48 [-0.73, 0.71]
# [-0.54, 0.93]; z 3.98 [-0.59, 0.59] [-0.44, 0.81]; z 4.48 body edge 0.45-0.5 (the sleeve gap) [-0.34, 0.70];
# z 4.98 side [-0.27, 0.74]. SHOULDERS (v2, artist: "be more sure of their human appearance"): front crop x 155-277 at
# y 230 (z 5.88 -> +-0.61), x 145-290 at y 240 (z 5.78 -> +-0.72), shoulder points x +-0.80 at y 260 (z 5.58); the hood
# sits ON them (side: hood back y 1033 -> 0.83 meets the shoulder line at y 220, z 5.98); chest front (side) y ~0.0
ROBE = [(1.50, 1.32, -1.03, 1.44), (1.88, 1.30, -1.02, 1.42), (2.18, 1.18, -0.94, 1.34), (2.48, 1.07, -0.82, 1.27),
        (2.98, 0.89, -0.66, 1.12), (3.48, 0.73, -0.54, 0.93), (3.98, 0.60, -0.44, 0.81), (4.48, 0.50, -0.34, 0.70),
        (4.98, 0.54, -0.27, 0.72), (5.30, 0.64, -0.20, 0.72), (5.55, 0.72, -0.14, 0.72), (5.75, 0.71, -0.09, 0.71),
        (5.88, 0.61, -0.05, 0.68), (5.98, 0.44, -0.01, 0.62), (6.05, 0.30, 0.03, 0.55)]
ROBE_TOP = 6.05
HEM_Z = (1.60, 0.23)                  # "hem height": z = HEM_Z[0] + HEM_Z[1] sin^2(azimuth): front centre (the panel's V
                                      #   point) front crop y 657 -> z 1.61; the sides y 635 -> z 1.83; back (side view) 1.56
FOLD_A = 0.035                        # "drape folds": radial fold depth (fraction of the radius) at the hem ...
FOLD_Z = (4.20, 1.90)                 #   ... fading in from FOLD_Z[0] down to full depth at FOLD_Z[1]
FOLD_N = ((9, 0.6), (14, 0.4))        #   fold count round the robe (cosine harmonics from the front: mirror-symmetric)
# ---- hood: outer ellipsoid (front view hood +-0.37 at z 6.3, top y 133 -> z 6.85; side view back 0.80, rim front -0.10)
HOOD_C, HOOD_R = (0.0, 0.31, 6.42), (0.35, 0.45, 0.45)
HOOD_IN_C, HOOD_IN_R = (0.0, 0.25, 6.32), (0.255, 0.34, 0.42)     # "hood cavity": a rounded bowl (no flat shelf) the head sits in
COWL = ((0.0, 0.30, 6.30), 0.36, (0.0, 0.32, 6.02), 0.40)        # the hood's drape resting on the shoulders (round cone)
# "face opening": pointed-arch half-width per z (front cls rows: gold rim top y 150 -> z 6.68 at x 0; +-0.20 at z 6.48;
#   +-0.30 at z 6.28 / 6.08; the rims converge down the chest to the V point at z ~5.78). Cut only above OPEN_Z0.
OPEN_W = [(6.00, 0.0), (6.04, 0.10), (6.10, 0.175), (6.20, 0.235), (6.32, 0.24), (6.48, 0.19), (6.58, 0.14),
          (6.64, 0.095), (6.68, 0.05), (6.70, 0.0)]
OPEN_K = 0.045                        # "hood rim roll": smooth radius of the opening cut (a rolled hem, no serrated crease)
OPEN_Z0, OPEN_Y = 5.90, 0.25          # the cut reaches back to y OPEN_Y (inside the hood hollow)
HOOD_TRIM = 0.05                      # (v1 band width; v2 the rim is a gold piping tube, see RIM_R)
RIM_R, RIM_N = 0.030, 64              # "hood rim piping": gold tube radius / samples round the face opening
# ---- sleeves (+X; mirrored): upper arm + forearm cones and the hanging bell (lofted)
SHOULDER, ELBOW, CUFF = (0.64, 0.20, 5.66), (1.00, 0.22, 4.85), (1.00, -0.02, 5.10)   # sleeves hang from the shoulder points
ARM_R = (0.17, 0.19, 0.18, 0.21)      # upper arm r at shoulder / elbow, forearm r at elbow / cuff (flared cuff)
# "sleeve bell" (z, centre x, centre y, half-width x, half-depth y): front mask z 4.55 x 0.56-1.35; z 4.18 0.69-1.24;
#   z 3.88 0.85-1.20; z 3.58 1.05-1.17; tip y 470 -> z 3.48 at x 1.13; side view: the bell's front edge (gold line) at
#   y -0.08..0.05 from the cuff (z 5.33) down to the tip (side crop y 450-470 -> z 3.48-3.68)
DRAPE = [(3.45, 1.13, 0.06, 0.03, 0.03), (3.60, 1.11, 0.10, 0.09, 0.12), (3.85, 1.04, 0.15, 0.17, 0.20),
         (4.20, 0.98, 0.18, 0.28, 0.27), (4.55, 0.95, 0.18, 0.37, 0.30), (4.85, 0.96, 0.15, 0.36, 0.28),
         (5.10, 0.95, 0.08, 0.25, 0.22)]
DRAPE_Z = (3.45, 5.15)
SLEEVE_OPEN = (20.0, 30.0, 11.0)      # "sleeve opening": centre azimuth (deg from the front, + outward), half-width, gold
                                      #   trim width: front cls row y 370: outer purple / gold / dark opening / gold / purple
CUFF_TRIM = 0.07                      # "cuff" gold ring width at the wrist
CUFF_CAP = 0.03                       # "cuff mouth depth": the dark sleeve mouth stops this far past the cuff plane; the blend
                                      #   fins beyond it read as robe cloth (2026-12-15: they showed as jagged dark patches)
CUFF_RAD = 0.03                       # "cuff reach": cuff ring / dark end stay within the forearm radius + this
                                      #   (2026-12-15: without it they bled onto the sleeve bell as jagged dark patches)
ROBE_K = 0.10                         # smooth-union radius robe <-> hood / sleeves
# ---- front panel (red) + gold trims: red half-width per z (front cls rows: y 390 z 4.28 +-0.06; y 470 z 3.48 +-0.16;
#   y 570 z 2.48 +-0.33; y 610 z 2.08 +-0.40); the collar V above the book (brown, y 230-245 z 5.73-5.88)
PANEL_W = [(1.50, 0.48), (2.08, 0.40), (2.48, 0.33), (3.48, 0.16), (4.28, 0.06), (5.30, 0.045), (5.75, 0.03),
           (5.90, 0.09), (6.10, 0.16)]
PANEL_TRIM = 0.085                    # "panel trim" gold stripe width (front cls: 3 chars = 0.09)
COLLAR_Z = 5.45                       # the panel is brown collar above this height
HEM_TRIM = 0.09                       # "hem band" gold height
# ---- head (closed SDF part): face crop: chin y 210 -> z 6.08, eyes y 177 -> z 6.41 at x -0.09 / +0.10, mouth y 200 ->
#   z 6.18, face x -0.15..0.17; side: forehead y 0.0 at z 6.48, nose tip y -0.06 at z 6.36, chin y 0.02 at z 6.13
#   v2 (face panel x 1163-1392 y 28-200, 3x zoom of the front): nose tip y 192 -> z 6.26, mouth y 202 -> z 6.16, chin
#   y 211 -> z 6.07 (side chin 6.16: use 6.09); cheekbones +-0.17 at z 6.32; jaw +-0.125 at the mouth; crown z 6.65
HEAD_STEP, HEAD_TRIS = 0.006, 2800
CRANIUM = ((0.0, 0.20, 6.42), (0.165, 0.20, 0.23))
JAW = ((0.0, 0.12, 6.27), 0.115, (0.0, 0.052, 6.145), 0.048)     # gaunt jaw taper to a short chin
BROW_RIDGE = ((0.0, 0.035, 6.462), (0.125, 0.040, 0.030))
FACE = ((0.0, 0.105, 6.325), (0.140, 0.100, 0.175))              # the long oval of the face (front), jaw +-0.125 at the mouth
CHEEK = ((0.094, 0.060, 6.345), (0.030, 0.022, 0.017))           # high cheekbones, flush with the face oval (v3: no bumps)
NOSE = ((0.0, 0.015, 6.43), 0.013, (0.0, -0.0267, 6.2983), 0.016)  # thin straight nose (v3: 15% shorter)
NECK = ((0.0, 0.21, 6.16), 0.064, (0.0, 0.24, 5.92), 0.074)      # ends in the cavity's shadow
NECK_SHADOW_Z = 6.085                 # below this the neck reads in the hood's shadow (region skin_shadow)
SKIN_AO = 0.45                        # "face AO strength": skin texels keep this share of the baked occlusion
EYE_C, EYE_R = (0.088, 0.062, 6.405), 0.031           # "eyes": eyeball centre (+X) / radius
SOCKET_R = 0.038
IRIS = (0.62, 0.30)                   # "iris": iris / pupil radius as a fraction of the eye radius (front cap)
GLINT = (0.35, 0.35, 0.22)            # "eye highlight": up / inward offset (x eye r) and puck radius (x eye r)
BROW = (6.462, 0.25, 0.011, 0.028, 0.14)    # "eyebrows": z at x 0.085, rise per unit |x| (angry V), half-thickness, x range
LIP = (6.165, 0.040, 0.0065)          # "lips": z, half-width, half-height (a faint paler-pink line, not a dark crease)
# ---- human hands (+X; mirrored) v2: front upper crop (x 90-340, y 120-330, 3x): wrist px (320, 307) -> x 1.05, z 5.11;
#   middle fingertip px (303, 243) -> x 0.88, z 5.75; side: wrist px (943, 287) -> y -0.07, z 5.31; tip px (895, 235) ->
#   y -0.55, z 5.83: ~0.66 long (about head height), open, long thin fingers, palms in toward the book
HAND_LEN, HAND_W = 0.64, 0.22
HAND_ALONG = (-0.10, -0.55, 0.80)  # v3: leaning a little outward of the book edge
HAND_PALM_N = (-0.77, -0.64, 0.0)     # v3: palms yawed 40 deg from palms-in toward the camera (open hands read from the front)
HAND_CURL = (0.22, 0.18, 0.26, 0.34)
HAND_SPREAD = 1.5
HAND_R = 0.80                         # finger thickness scale (bony, long human fingers)
WRIST_SHOW = 0.10                     # visible wrist out of the cuff
HAND_STEP, HAND_TRIS = 0.0050, 1350
# ---- boots (+X; mirrored) v2: front lower crop (x 60-370, y 600-780, 3x): boot x 140-182 -> -0.75..-0.33, shaft
#   x 155-175 (centre -0.50), from under the hem y 640 (z 1.78) to the sole y 712 (z 1.06); side: toe px 878 -> y -0.72,
#   heel px 948 -> -0.02, sole y 717 -> z 1.01, foot height 0.2, shaft y -0.33..-0.07
BOOT_X, BOOT_SOLE_Z = 0.48, 1.06
BOOT_TOE_OUT = 14.0                   # "toe-out" deg (sheet front: the toes point out from the shaft)
BOOT_STEP, BOOT_TRIS = 0.009, 700
# ---- arms of the dead (+X; mirrored -> 12): (name, base xy on the slab, wrist xyz, hand along, palm normal, hand length,
#   finger curls (index..pinky, rad), spread). Front view arms x 0.15 / 0.65-0.95 / 1.0-1.2 (tall, gripping the hem) /
#   1.1-1.32 (small); side view y -1.08..-0.83 (tall front) / -0.64 / under the boot / 0.17-0.42 / 0.97-1.22 (tall back)
#   v2 (front lower crop x 60-370 y 600-780, 3x; side crop x 800-1110): open clawing hands 0.32-0.35 tall, fingers
#   splayed ~0.25; forearms bent and leaning out; the support palm lies palm-UP under each sole, fingers back (side:
#   forearm px 880-897 from the slab up to z 1.03, hand along +Y to px 940)
#   + a forearm bend (offset of the forearm's middle, outward-radial units; < 0 bows inward). v3: hands x1.3, the ring
#   pulled in ~15% (a crowd, overlapping), bones ~2x (radius + ulna read as one chunky limb, knobbed wrist)
ARMS = [("support", (0.48, -0.70), (0.48, -0.62, 0.96), (0.0, 1.0, 0.10), (0.0, 0.0, 1.0), 0.55, (0.30, 0.25, 0.30, 0.35), 1.2, 0.0),
        ("front", (0.12, -0.68), (0.18, -0.84, 1.08), (0.18, -0.28, 1.0), (-0.20, -0.95, 0.10), 0.52, (0.30, 0.22, 0.30, 0.40), 1.9, 0.07),
        ("side_grip", (0.98, 0.10), (1.25, 0.17, 1.62), (-0.10, 0.0, 1.0), (-1.0, 0.0, 0.0), 0.50, (1.05, 1.15, 1.15, 1.05), 1.1, 0.10),
        ("front_mid", (0.60, -0.44), (0.76, -0.62, 1.14), (0.40, -0.25, 1.0), (-0.50, -0.85, 0.10), 0.54, (0.30, 0.22, 0.35, 0.45), 2.0, 0.09),
        ("far", (0.90, -0.16), (1.06, -0.30, 1.04), (0.45, -0.20, 1.0), (0.10, -1.0, 0.15), 0.47, (0.40, 0.45, 0.50, 0.60), 1.8, -0.06),
        ("back_grip", (0.64, 0.84), (0.86, 1.10, 1.52), (0.05, 0.15, 1.0), (-0.50, -0.85, 0.0), 0.50, (1.05, 1.15, 1.15, 1.05), 1.1, 0.08)]
ARM_BONE_R = 0.050                    # "bone thickness": radius / ulna rod radius (sheet forearm ~11 px wide)
ARM_STEP, ARM_TRIS = 0.0060, 700
DEAD_FINGER_R = 1.5                   # "dead finger bones": knuckled finger thickness scale
DEAD_HAND_W = 0.85                    # "dead hand spread": palm width as a share of the hand length (splayed claws)
# ---- grave slab (front mask z 0.78 [-1.47, 1.29], z 0.68 [-1.51, 1.39], z 0.28 [-1.35, 1.27], z 0.08 [-1.25, 1.17];
#   side z 0.68 [-1.42, 1.39], z 0.08 [-1.14, 1.15]): rings (z, r) top rim -> underside
SLAB = [(0.77, 1.38), (0.66, 1.44), (0.46, 1.41), (0.27, 1.30), (0.10, 1.20), (0.0, 1.12)]
SLAB_N, SLAB_JIT = 14, 0.07           # "slab facets": facets per ring / radius jitter
RUNE_R = 0.012                        # rune stroke half-width
RUNES = [(14.0, 0.78, 0, 0.12), (48.0, 1.02, 1, 0.13), (88.0, 0.95, 2, 0.12), (128.0, 1.00, 0, 0.12),
         (160.0, 0.72, 1, 0.11)]      # "runes": (azimuth deg from the front, radius, glyph, size), mirrored
# ---- book (spine front-back along Y; front view spread x -0.85..0.80, z 4.98-5.48; side view y -1.58..-0.35)
BOOK_C = (0.0, -1.00, 5.0)            # book centre (x, y) + reference z
BOOK_TILT = 12.0                      # "book tilt": pitch toward the viewer (deg about X; the open pages read from the front)
BOOK_L, BOOK_W = 1.10, 0.76           # "book size": spine length (Y) / one page's width (X)
BOOK_Z = (5.22, 5.31)                 # page-block top at the gutter / at the outer edge (the open V)
PAGE_T, COVER_T, COVER_OVER = 0.06, 0.024, -0.015   # v3: thick page block, cover inset under it
PAGE_NU, PAGE_NV = 16, 20             # page top grid (script quads)
SCRIPT = (0.42, 3)                    # "book script": glyph density / every Nth row is a line of script
# ---- aura (front view ring +-0.76 at z 4.73-4.98, side y -1.6..-0.35 at z 4.98-5.16)
AURA_Z, AURA_R, AURA_RY, AURA_T = 4.93, 0.75, 0.62, 0.020
# ---- wisps (+X; mirrored): (centre, length, heading deg in XY from +X, tilt deg, curl); front crop wisps x -1.1..-0.65 at
#   z 5.88-6.23, side wisps y -0.9..-0.5 z 6.03-6.16, y -1.5..-1.0 z 5.5-5.83, y -1.0..-0.65 z 4.63-4.86
WISPS = [((0.86, -0.62, 6.05), 0.44, 30.0, 25.0, 1.0), ((0.60, -1.32, 5.64), 0.36, -40.0, -20.0, -1.0),
         ((0.42, -0.84, 4.72), 0.30, 160.0, 15.0, 1.0)]
WISP_R, WISP_SEG = 0.022, 6
# ---- bake
BAKE_RES = (2048, 1024)               # normal, AO (hero tier)
AO_DIST, AO_SAMPLES = 0.30, 64          # "AO reach / smoothness" (v3: 16 samples at reach 10 mottled the sleeve-robe crevice)
BAKE_CAGE_MAX = 0.04                  # cage ceiling (thin finger bones sit close together)
# ---- rig + clips (PLACEHOLDER: movement intent not given). 24 fps, integer cycles per loop (frame N+1 == frame 1)
IDLE_N, WALK_N = 96, 48
IDLE_BREATH = 0.8                     # spine pitch deg (2 cyc)
IDLE_HEAD = 1.2                       # head nod deg (2 cyc, lagging the breath)
IDLE_HAND = (1.5, 2.5, 5.0)           # upper / fore / hand deg (the channelling sway, 2 cyc, L/R a quarter off)
IDLE_BOOK = (0.045, 3.0)              # book bob z (units, 2 cyc) / yaw deg (1 cyc)
IDLE_WISP = (25.0, 0.03)              # wisp orbit deg (1 cyc) / bob z (3 cyc)
IDLE_DEAD = (3.5, 2.5)                # dead arm sway deg X / Y (1-2 cyc, phase per arm)
WALK_DEAD = (7.0, 3.0)                # walk: the dead pump (2 cyc, L/R opposite)
WALK_LEAN, WALK_BOB = 3.0, 0.02       # walk: spine lean deg / body bob z
EXTRA_SKINS = []                      # extra palettes/mortis/<skin>.json to emit (the brief names none)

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
report = {"unit": UNIT, "conquest_character_id": CHAR_ID, "source": "none: from scratch off the sheet "
          "design/reference/mortis-character-sheet.png (re-forge of the shipped dark/mortis_forge.glb)", "tier": TIER,
          "tri_budget": TRI_BUDGET, "units": "sheet units: 1 unit = 100 px of the reference sheet; floor z = 0 at the "
          "grave slab's underside (sheet y 818)", "depth_source": "no proxy: every depth from the sheet's side view alone",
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


def decimate(V, F, target, name="dec_src"):
    tmp = new_obj(name, V, F)
    dm = tmp.modifiers.new("dec", "DECIMATE"); dm.decimate_type = "COLLAPSE"; dm.use_collapse_triangulate = True
    dm.ratio = min(1.0, target / max(len(F), 1))
    LV, LF = evaluated_arrays(tmp)
    m_ = tmp.data
    bpy.data.objects.remove(tmp, do_unlink=True); bpy.data.meshes.remove(m_)
    return LV, LF


def p99_lo_hi(LV, LF, HV, n=6000):
    """high -> low distance p99 (sampled high vertices) and low -> high p99"""
    bvh_lo = BVHTree.FromPolygons(LV.tolist(), LF)
    hs = np.arange(0, len(HV), max(1, len(HV) // n))
    d_hl = np.array([bvh_lo.find_nearest(Vector(HV[i]))[3] for i in hs])
    return float(np.percentile(d_hl, 99))


for o in list(bpy.data.objects):                 # factory scene: cube, camera, light never reach the outputs
    bpy.data.objects.remove(o, do_unlink=True)
for m in list(bpy.data.meshes):
    bpy.data.meshes.remove(m)


# =========================================================================== generic iso-cutter (firefly's, on any mesh)
def cut_mesh(V, F, fields, cuts):
    """fields: name -> per-vertex array; cuts: [(field, tau, gate)], gate = None or [(field, lo)] (both edge ends above lo).
    Returns CV, CF, FVAL (face means), VVAL (per vertex), log."""
    bm = bmesh.new()
    for p in V:
        bm.verts.new(p)
    bm.verts.ensure_lookup_table()
    for f in F:
        bm.faces.new([bm.verts[i] for i in f])
    bm.verts.index_update()
    LAY = {k: bm.verts.layers.float.new(k) for k in fields}
    for v in bm.verts:
        for k, arr in fields.items():
            v[LAY[k]] = float(arr[v.index])

    def iso_cut(key, tau, gate):
        L = LAY[key]
        eps = 1e-5 * max(1.0, abs(tau))
        on = lambda v: abs(v[L] - tau) <= eps
        side = lambda v: 0 if on(v) else (1 if v[L] > tau else -1)
        if gate is None:
            ok = lambda a, b: True
        else:
            gl = [(LAY[gk], lo) for gk, lo in gate]
            ok = lambda a, b: all(a[l_] > lo and b[l_] > lo for l_, lo in gl)
        for e in bm.edges:
            a, b = e.verts
            sa, sb = side(a), side(b)
            if sa * sb < 0 and ok(a, b):
                tt = (tau - a[L]) / (b[L] - a[L])
                if tt < CUT_SNAP:
                    a[L] = tau
                elif tt > 1 - CUT_SNAP:
                    b[L] = tau
        cuts_ = [e for e in bm.edges if side(e.verts[0]) * side(e.verts[1]) < 0 and ok(e.verts[0], e.verts[1])]
        for e in cuts_:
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
        return {"field": key, "tau": round(float(tau), 4), "edge_splits": len(cuts_), "face_connects": len(pairs)}
    log = [iso_cut(k_, t_, g_) for k_, t_, g_ in cuts]
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3])
    # sliver guard (v2: a collinear cut triangle failed uv_health): collapse the shortest edge of any ~zero-area face
    n_col = 0
    for _ in range(4):
        bad = [f for f in bm.faces if f.is_valid and f.calc_area() < 1e-7]
        if not bad:
            break
        done = set()
        for f in bad:
            if not f.is_valid:
                continue
            e = min(f.edges, key=lambda e_: e_.calc_length())
            if e.index in done or not e.is_valid:
                continue
            done.add(e.index)
            bmesh.ops.collapse(bm, edges=[e], uvs=False)
            n_col += 1
        bm.edges.index_update()
        bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3])
    log.append({"sliver_collapses": n_col})
    bm.verts.index_update(); bm.faces.index_update()
    CV = np.array([v.co[:] for v in bm.verts])
    CF = [[v.index for v in f.verts] for f in bm.faces]
    FVAL = {k: np.array([np.mean([v[LAY[k]] for v in f.verts]) for f in bm.faces]) for k in LAY}
    VVAL = {k: np.array([v[LAY[k]] for v in bm.verts]) for k in LAY}
    bm.free()
    return CV, CF, FVAL, VVAL, log


# =========================================================================== SDF helpers
def profile(knots, cols):
    """Catmull-Rom smoothed knot table -> z-sorted dense arrays (z first column)."""
    K_ = np.array(knots, float)
    dense = SD.catmull(K_, 10)
    o_ = np.argsort(dense[:, 0], kind="stable")
    return [dense[o_, c] for c in range(K_.shape[1])]


def sd_ell2(qx, qy, rx, ry):
    """IQ-style bound ellipse distance in a horizontal slice"""
    k0 = np.hypot(qx / rx, qy / ry)
    k1 = np.hypot(qx / (rx * rx), qy / (ry * ry))
    return np.where(k1 > 1e-12, k0 * (k0 - 1.0) / np.maximum(k1, 1e-12), -np.minimum(rx, ry)), k0


def sd_capped_cyl(P, a, b, r):
    a = np.asarray(a, float); b = np.asarray(b, float)
    ba = b - a; pa = P - a
    baba = float(ba @ ba); paba = pa @ ba
    x = np.linalg.norm(pa * baba - np.outer(paba, ba), axis=1) - r * baba
    y = np.abs(paba - baba * 0.5) - baba * 0.5
    x2 = x * x; y2 = y * y * baba
    d = np.where(np.maximum(x, y) < 0.0, -np.minimum(x2, y2), np.where(x > 0, x2, 0.0) + np.where(y > 0, y2, 0.0))
    return np.sign(d) * np.sqrt(np.abs(d)) / baba


def prim_sd(P, pr):
    if pr[0] == "cone":
        return SD.sd_round_cone(P, pr[1], pr[2], pr[3], pr[4])
    if pr[0] == "sphere":
        return SD.sd_sphere(P, pr[1], pr[2])
    if pr[0] == "ell":
        return SD.sd_ellipsoid(P, pr[1], pr[2])
    raise ValueError(pr[0])


def prim_box(pr):
    if pr[0] == "cone":
        r = max(pr[3], pr[4])
        a, b = np.asarray(pr[1], float), np.asarray(pr[2], float)
        return np.minimum(a, b) - r, np.maximum(a, b) + r
    if pr[0] == "sphere":
        return np.asarray(pr[1], float) - pr[2], np.asarray(pr[1], float) + pr[2]
    r = np.asarray(pr[2], float)
    return np.asarray(pr[1], float) - r, np.asarray(pr[1], float) + r


def sdf_part(prims, step, k, band=None, subtract=(), floor_z=None):
    """small SDF grid of a primitive list -> (HV, HF) the dense surface (largest islands)"""
    lo = np.min([prim_box(p)[0] for p in prims], 0) - 0.02
    hi = np.max([prim_box(p)[1] for p in prims], 0) + 0.02
    band = band or max(2.5 * step + k, 0.03)
    g_ = SD.Grid(lo, hi, step, band)
    for pr in prims:
        b0, b1 = prim_box(pr)
        g_.apply(lambda P, pr=pr: prim_sd(P, pr), b0, b1, k)
    for pr, ks in subtract:
        b0, b1 = prim_box(pr)
        g_.apply(lambda P, pr=pr: prim_sd(P, pr), b0, b1, ks, mode="subtract")
    if floor_z is not None:
        g_.apply(lambda P: P[:, 2] - floor_z, lo, np.array([hi[0], hi[1], floor_z]), 0.0, mode="subtract")
    V_, F_ = SD.polygonise(g_)
    F_ = [list(map(int, f)) for f in F_]
    V_, F_, cr = keep_islands(V_, F_, 0.02)
    return V_, F_, {"grid": g_.n.tolist(), "high_tris": len(F_), "crumbs": cr}


# =========================================================================== 1. robe shell SDF
t_sdf = time.time()
RZ, RRX, RYF, RYB = profile(ROBE, 4)
RCY, RRY = 0.5 * (RYF + RYB), 0.5 * (RYB - RYF)
DZ, DCX, DCY, DRX, DRY = profile(DRAPE, 5)
_ow = np.array(OPEN_W, float)
_pw = np.array(PANEL_W, float)


def robe_cy(z):
    return np.interp(z, RZ, RCY)


def robe_theta(P):
    """azimuth from the robe's front (-Y side of its own centre), + toward +X (mirror-symmetric uses |theta|)"""
    return np.arctan2(P[:, 0], -(P[:, 1] - robe_cy(P[:, 2])))


def hem_z(P):
    return HEM_Z[0] + HEM_Z[1] * np.sin(robe_theta(P)) ** 2


def fold_mod(P):
    th = robe_theta(P)
    f = sum(w * np.cos(n * th) for n, w in FOLD_N)
    return 1.0 + FOLD_A * f * smoothstep(FOLD_Z[0], FOLD_Z[1], P[:, 2])


def sd_body(P):
    z = P[:, 2]
    m = fold_mod(P)
    rx = np.interp(z, RZ, RRX) * m; ry = np.interp(z, RZ, RRY) * m
    d, _ = sd_ell2(P[:, 0], P[:, 1] - robe_cy(z), rx, ry)
    return np.maximum(d, np.maximum(hem_z(P) - z, z - ROBE_TOP))


def body_k0(P):
    z = P[:, 2]
    m = fold_mod(P)
    rx = np.interp(z, RZ, RRX) * m; ry = np.interp(z, RZ, RRY) * m
    return sd_ell2(P[:, 0], P[:, 1] - robe_cy(z), rx, ry)[1]


def sd_hood_outer(P):
    return SD.smin(SD.sd_ellipsoid(P, HOOD_C, HOOD_R), SD.sd_round_cone(P, COWL[0], COWL[2], COWL[1], COWL[3]), 0.08)


def sd_hood_in(P):
    return SD.sd_ellipsoid(P, HOOD_IN_C, HOOD_IN_R)


def sd_open(P):
    w = np.interp(P[:, 2], _ow[:, 0], _ow[:, 1], left=-0.5, right=-0.5)    # nothing cut (no trim seam) past the arch
    return np.maximum(np.maximum(np.abs(P[:, 0]) - w, OPEN_Z0 - P[:, 2]), P[:, 1] - OPEN_Y)


def mx(P):
    Q = P.copy(); Q[:, 0] = np.abs(Q[:, 0])
    return Q


FORE_DIR = unit(np.subtract(CUFF, ELBOW))


def sd_arm(P):
    Q = mx(P)
    fore = np.maximum(SD.sd_round_cone(Q, ELBOW, CUFF, ARM_R[2], ARM_R[3]), (Q - np.asarray(CUFF)) @ FORE_DIR)
    return np.minimum(SD.sd_round_cone(Q, SHOULDER, ELBOW, ARM_R[0], ARM_R[1]), fore)


def drape_frame(Q):
    z = Q[:, 2]
    return np.interp(z, DZ, DCX), np.interp(z, DZ, DCY), np.interp(z, DZ, DRX), np.interp(z, DZ, DRY)


def sd_drape(P):
    Q = mx(P)
    cx, cy, rx, ry = drape_frame(Q)
    d, _ = sd_ell2(Q[:, 0] - cx, Q[:, 1] - cy, np.maximum(rx, 0.02), np.maximum(ry, 0.02))
    return np.maximum(d, np.maximum(DRAPE_Z[0] - Q[:, 2], Q[:, 2] - DRAPE_Z[1]))


def drape_theta(P):
    Q = mx(P)
    cx, cy, rx, ry = drape_frame(Q)
    return np.degrees(np.arctan2((Q[:, 0] - cx) / np.maximum(rx, 0.02), -(Q[:, 1] - cy) / np.maximum(ry, 0.02)))


def drape_front(P):
    Q = mx(P)
    cx, cy, rx, ry = drape_frame(Q)
    return -(Q[:, 1] - cy) / np.maximum(ry, 0.02)


PART_SDF = {"body": sd_body, "hood": sd_hood_outer, "arm": sd_arm, "drape": sd_drape}
GROUPS = list(PART_SDF)
XMAX = 1.46
g = SD.Grid((-XMAX, -1.10, 1.52), (XMAX, 1.50, 6.92), SDF_STEP, SDF_BAND)
g.apply(sd_body, (-1.40, -1.10, 1.55), (1.40, 1.50, ROBE_TOP), 0.0)
g.apply(sd_hood_outer, (-0.50, -0.20, 5.35), (0.50, 0.80, 6.90), ROBE_K)
g.apply(sd_arm, (-1.25, -0.40, 4.62), (1.25, 0.50, 5.75), ROBE_K)
g.apply(sd_drape, (-1.40, -0.25, 3.40), (1.40, 0.55, 5.20), ROBE_K)
g.apply(sd_hood_in, np.subtract(HOOD_IN_C, HOOD_IN_R), np.add(HOOD_IN_C, HOOD_IN_R), 0.03, mode="subtract")
g.apply(sd_open, (-0.32, -0.40, OPEN_Z0), (0.32, OPEN_Y, 6.75), OPEN_K, mode="subtract")
HV, HF = SD.polygonise(g)
HF = [list(map(int, f)) for f in HF]
HV, HF, crumbs = keep_islands(HV, HF, 0.02)
report["sdf"] = {"step": SDF_STEP, "grid": g.n.tolist(), "ops": g.ops, "high_tris": len(HF), "high_verts": len(HV),
                 "crumbs": crumbs, "seconds": round(time.time() - t_sdf, 1)}
print("SDF", json.dumps(report["sdf"])); sys.stdout.flush()

# =========================================================================== 2. low shell: collapse decimation
t = time.time()
LV, LF = decimate(HV, HF, BODY_TRIS)
LV, LF, specks = keep_islands(LV, LF, 0.01)
bvh_hi = BVHTree.FromPolygons(HV.tolist(), HF)
dev = np.array([bvh_hi.find_nearest(Vector(p))[3] for p in LV])
bvh_lo = BVHTree.FromPolygons(LV.tolist(), LF)
_hs = np.arange(0, len(HV), max(1, len(HV) // 20000))
dev2 = np.array([bvh_lo.find_nearest(Vector(HV[i]))[3] for i in _hs])
report["retopo"] = {"method": "SDF marching tetrahedra (step %.3f) -> collapse decimation (deterministic)" % SDF_STEP,
                    "decimated_tris": tri_count_F(LF), "specks": specks,
                    "low_to_high": {"mean": round(float(dev.mean()), 5), "p99": round(float(np.percentile(dev, 99)), 5),
                                    "max": round(float(dev.max()), 5)},
                    "high_to_low_sampled": {"p99": round(float(np.percentile(dev2, 99)), 5), "max": round(float(dev2.max()), 5)},
                    "bbox_low_vs_high": [np.round(LV.max(0) - LV.min(0), 4).tolist(), np.round(HV.max(0) - HV.min(0), 4).tolist()],
                    "seconds": round(time.time() - t, 1)}

# =========================================================================== 3. region fields + iso cuts on the shell
DGR = np.stack([PART_SDF[gname](LV) for gname in GROUPS], 1)


def own_field(D, j):
    return np.delete(D, j, axis=1).min(1) - D[:, j]       # > 0 where group j owns the surface


FIELDS = {"f_" + gname: own_field(DGR, j) for j, gname in enumerate(GROUPS)}
FIELDS["front"] = robe_cy(LV[:, 2]) - LV[:, 1]                       # > 0 on the robe's front half
FIELDS["panel"] = np.abs(LV[:, 0]) - np.interp(LV[:, 2], _pw[:, 0], _pw[:, 1])
FIELDS["hem"] = LV[:, 2] - hem_z(LV)
FIELDS["k0"] = body_k0(LV)
FIELDS["z"] = LV[:, 2].copy()
FIELDS["lin"] = sd_hood_in(LV) - 0.02                              # < 0 on the hood cavity (the bowl the head sits in)
FIELDS["y"] = LV[:, 1].copy()
FIELDS["open"] = sd_open(LV)
FIELDS["dth"] = drape_theta(LV)
FIELDS["dfront"] = drape_front(LV)
FIELDS["cuff"] = (mx(LV) - np.asarray(CUFF)) @ FORE_DIR
FIELDS["cuffn"] = 0.32 - np.linalg.norm(mx(LV) - np.asarray(CUFF), axis=1)   # > 0 near the cuff only (not the shoulder)
_cd = mx(LV) - np.asarray(CUFF)
FIELDS["cuffr"] = (ARM_R[3] + CUFF_RAD) - np.linalg.norm(_cd - np.outer(_cd @ FORE_DIR, FORE_DIR), axis=1)  # > 0 on the forearm
FIELDS["cuffd"] = (ARM_R[3] + CUFF_RAD) - np.linalg.norm(_cd, axis=1)   # > 0 round the cuff cap: the bell's slit stops here
TOL = 0.01
oc, ohw, otw = SLEEVE_OPEN
G_BODY = [("f_body", -TOL)]
CUTS = [("f_" + gname, 0.0, None) for gname in GROUPS if gname != "body"]
CUTS += [("panel", 0.0, G_BODY + [("front", 0.05)]), ("panel", PANEL_TRIM, G_BODY + [("front", 0.05)]),
         ("z", COLLAR_Z, G_BODY + [("front", 0.05)]),
         ("hem", HEM_TRIM, G_BODY), ("k0", 0.965, G_BODY + [("hem", -0.5)]),
         ("lin", 0.0, None),
         ("cuff", -CUFF_TRIM, [("f_arm", -TOL), ("cuffn", 0.0)]), ("cuff", -0.012, [("f_arm", -TOL), ("cuffn", 0.0)]),
         ("cuffr", 0.0, [("f_arm", -TOL), ("cuffn", 0.0)]), ("cuff", CUFF_CAP, [("f_arm", -TOL), ("cuffn", 0.0)])]
CUTS += [("dth", oc + s_ * hw_, [("f_drape", -TOL), ("dfront", -0.25)])
         for s_, hw_ in ((-1, ohw + otw), (-1, ohw), (1, ohw), (1, ohw + otw))]
CUTS += [("cuffd", 0.0, [("f_drape", -TOL), ("dfront", -0.25)])]
t = time.time()
CV, CF, FVAL, VVAL, cut_log = cut_mesh(LV, LF, FIELDS, CUTS)
owner = np.argmax(np.stack([FVAL["f_" + gname] for gname in GROUPS], 1), 1)
shell_reg = np.array(["robe"] * len(CF), dtype=object)
is_ = {gname: owner == j for j, gname in enumerate(GROUPS)}
# body: panel / collar / trims / hem band / underside
fr = FVAL["front"] > 0.05
pnl = is_["body"] & fr & (FVAL["panel"] < 0.0)
ptr = is_["body"] & fr & (FVAL["panel"] >= 0.0) & (FVAL["panel"] < PANEL_TRIM)
shell_reg[pnl & (FVAL["z"] < COLLAR_Z)] = "panel"
shell_reg[pnl & (FVAL["z"] >= COLLAR_Z)] = "collar"
shell_reg[ptr] = "trim"
shell_reg[is_["body"] & (FVAL["hem"] < HEM_TRIM)] = "trim"
shell_reg[is_["body"] & (FVAL["hem"] < HEM_TRIM) & (FVAL["k0"] < 0.965)] = "robe_lining"
# hood: lining inside, gold round the face opening
shell_reg[FVAL["lin"] < 0.0] = "robe_lining"
# arm: cuff ring + dark cuff end
_nc = (FVAL["cuffn"] > 0.0) & (FVAL["cuffr"] > 0.0)
shell_reg[is_["arm"] & _nc & (FVAL["cuff"] > -CUFF_TRIM)] = "trim"
shell_reg[is_["arm"] & _nc & (FVAL["cuff"] > -0.012)] = "robe_lining"
shell_reg[is_["arm"] & _nc & (FVAL["cuff"] > CUFF_CAP)] = "robe"
# drape: the opening (dark) framed by gold
dth = FVAL["dth"]; dfr = (FVAL["dfront"] > -0.25) & (FVAL["cuffd"] <= 0.0)   # (the slit stops at the cuff rim)
shell_reg[is_["drape"] & dfr & (np.abs(dth - oc) < ohw + otw)] = "trim"
shell_reg[is_["drape"] & dfr & (np.abs(dth - oc) < ohw)] = "robe_lining"
report["iso_cuts"] = {"cuts": cut_log, "seconds": round(time.time() - t, 1), "shell_tris_after_cuts": len(CF)}
SHELL_OWNER_V = np.argmax(np.stack([VVAL["f_" + gname] for gname in GROUPS], 1), 1)
print("SHELL", json.dumps({"tris": len(CF), "cut_s": report["iso_cuts"]["seconds"]})); sys.stdout.flush()

# =========================================================================== 4. SDF closed parts
PARTS = []                      # MP.Part with .bone
HIGHS = []                      # (name, V, F) dense twins for the bake
SDF_PARTS = {}
t_parts = time.time()


def add_sdf_part(name, prims, step, k, tris, regions_fn, bone, subtract=(), floor_z=None, mirror=None):
    hv, hf, info = sdf_part(prims, step, k, subtract=subtract, floor_z=floor_z)
    lv, lf = decimate(hv, hf, tris, name)
    lv, lf, _ = keep_islands(lv, lf, 0.01)
    lv, lf, R = regions_fn(lv, lf)
    info["low_tris"] = tri_count_F(lf)
    info["high_to_low_p99"] = round(p99_lo_hi(lv, lf, hv), 5)
    SDF_PARTS[name] = info
    PARTS.append(MP.Part(name, lv, lf, R, bone=bone)); HIGHS.append((name, hv, hf))
    if mirror:
        mv, mf = MP.mirror_x(lv, lf)
        PARTS.append(MP.Part(mirror[0], mv, mf, list(R), bone=mirror[1]))
        hmv, hmf = MP.mirror_x(hv, hf)
        HIGHS.append((mirror[0], hmv, hmf))


# ---- head
def cone(a, r1, b, r2):
    return ("cone", a, b, r1, r2)


def mxp(c):
    return (-c[0],) + tuple(c[1:])


_nz = NOSE[2][2]
_hd = [("ell",) + CRANIUM, ("ell",) + FACE, cone(*JAW), ("ell",) + BROW_RIDGE, cone(*NOSE), cone(*NECK),
       ("ell", CHEEK[0], CHEEK[1]), ("ell", mxp(CHEEK[0]), CHEEK[1]),
       ("sphere", (0.016, -0.014, _nz - 0.002), 0.011), ("sphere", (-0.016, -0.014, _nz - 0.002), 0.011)]
_sock = [(("sphere", (EYE_C[0], EYE_C[1] - 0.05, EYE_C[2]), SOCKET_R), 0.02),
         (("sphere", (-EYE_C[0], EYE_C[1] - 0.05, EYE_C[2]), SOCKET_R), 0.02)]


def head_regions(lv, lf):
    ax = np.abs(lv[:, 0])
    fields = {"brow": BROW[2] - np.abs(lv[:, 2] - (BROW[0] + BROW[1] * (ax - EYE_C[0]))),
              "browx": np.minimum(ax - BROW[3], BROW[4] - ax),
              "lip": np.minimum(LIP[2] - np.abs(lv[:, 2] - LIP[0]), LIP[1] - ax),
              "fy": 0.10 - lv[:, 1], "zz": lv[:, 2] - NECK_SHADOW_Z}
    cuts = [("brow", 0.0, [("browx", -0.01), ("fy", 0.0)]), ("browx", 0.0, [("brow", -0.01), ("fy", 0.0)]),
            ("lip", 0.0, [("fy", 0.0)]), ("zz", 0.0, None)]
    cv, cf, fv, _, _ = cut_mesh(lv, lf, fields, cuts)
    R = np.array(["skin"] * len(cf), dtype=object)
    R[(fv["brow"] > 0) & (fv["browx"] > 0) & (fv["fy"] > 0)] = "brow"
    R[(fv["lip"] > 0) & (fv["fy"] > 0)] = "lip"
    R[fv["zz"] < 0] = "skin_shadow"
    return cv, cf, list(R)


add_sdf_part("head", _hd, HEAD_STEP, 0.03, HEAD_TRIS, head_regions, "head", subtract=_sock)

# ---- human hands (+X built, -X mirrored)
HAND_WRIST = np.asarray(CUFF) + FORE_DIR * WRIST_SHOW
_hp, HAND_TIPS = MP.hand_prims(HAND_WRIST, HAND_ALONG, HAND_PALM_N, HAND_LEN, HAND_W, HAND_CURL, HAND_SPREAD, False,
                               thumb_curl=0.35, thumb_open=50.0, r_scale=HAND_R)
_hp.append(("cone", np.asarray(CUFF) - FORE_DIR * 0.12, HAND_WRIST + unit(HAND_ALONG) * 0.03, 0.046, 0.040))   # wrist
add_sdf_part("hand.L", _hp, HAND_STEP, 0.018, HAND_TRIS, lambda v, f: (v, f, ["skin"] * len(f)), "arm.L.hand",
             mirror=("hand.R", "arm.R.hand"))

# ---- boots
_bt = [cone((BOOT_X, -0.20, 1.92), 0.135, (BOOT_X, -0.20, 1.26), 0.125),
       ("ell", (BOOT_X, -0.40, BOOT_SOLE_Z + 0.10), (0.135, 0.33, 0.105)),
       ("sphere", (BOOT_X, -0.62, BOOT_SOLE_Z + 0.075), 0.085),
       ("ell", (BOOT_X, -0.10, BOOT_SOLE_Z + 0.09), (0.125, 0.115, 0.09))]
_bc, _bs = math.cos(math.radians(BOOT_TOE_OUT)), math.sin(math.radians(BOOT_TOE_OUT))


def _toe_out(p_):
    """turn a point about the shaft axis (BOOT_X, -0.20) so the toe (-Y) swings out to +X"""
    q_ = np.asarray(p_, float) - np.array([BOOT_X, -0.20, 0.0])
    return tuple(np.array([q_[0] * _bc - q_[1] * _bs, q_[0] * _bs + q_[1] * _bc, q_[2]]) + np.array([BOOT_X, -0.20, 0.0]))


_bt = [(pr[0], _toe_out(pr[1]), _toe_out(pr[2]), pr[3], pr[4]) if pr[0] == "cone" else (pr[0], _toe_out(pr[1])) + pr[2:]
       for pr in _bt]


def boot_regions(lv, lf):
    fields = {"z": lv[:, 2].copy()}
    cuts = [("z", BOOT_SOLE_Z + 0.035, None), ("z", 1.30, None), ("z", 1.345, None), ("z", 1.45, None), ("z", 1.495, None)]
    cv, cf, fv, _, _ = cut_mesh(lv, lf, fields, cuts)
    z = fv["z"]
    R = np.array(["boot"] * len(cf), dtype=object)
    R[z < BOOT_SOLE_Z + 0.035] = "boot_sole"
    R[((z > 1.30) & (z < 1.345)) | ((z > 1.45) & (z < 1.495))] = "boot_strap"
    return cv, cf, list(R)


add_sdf_part("boot.L", _bt, BOOT_STEP, 0.05, BOOT_TRIS, boot_regions, "body", floor_z=BOOT_SOLE_Z,
             mirror=("boot.R", "body"))

# ---- arms of the dead
ARM_INFO = {}
for k_arm, (nm, base, wrist, along, palm_n, hl, curl, spread, bend) in enumerate(ARMS):
    W_ = np.asarray(wrist, float)
    B_ = np.array([base[0], base[1], SLAB[0][0] - 0.07])
    pr_, tips_ = MP.hand_prims(W_, along, palm_n, hl, DEAD_HAND_W * hl, curl, spread, True,
                               thumb_curl=0.5, thumb_open=45.0, r_scale=DEAD_FINGER_R)
    fa = unit(W_ - B_)
    out_ = np.array([B_[0], B_[1], 0.0]); out_ = unit(out_ - fa * float(out_ @ fa))
    M_ = 0.5 * (B_ + W_) + out_ * bend                # the forearm's bend (a bowed radius + ulna pair)
    sd_ = unit(np.cross(fa, np.asarray(palm_n, float)) if np.linalg.norm(np.cross(fa, palm_n)) > 1e-3 else np.cross(fa, [1, 0, 0]))
    for s_ in (-1.0, 1.0):                         # radius + ulna rods, a gap between, knobbed at the wrist
        r0_ = ARM_BONE_R * (1.0 if s_ > 0 else 0.9)
        pr_.append(("cone", B_ + sd_ * s_ * 0.026, M_ + sd_ * s_ * 0.022, r0_, r0_ * 0.85))
        pr_.append(("cone", M_ + sd_ * s_ * 0.022, W_ - fa * 0.03 + sd_ * s_ * 0.022, r0_ * 0.85, ARM_BONE_R * 0.85))
        pr_.append(("sphere", W_ - fa * 0.035 + sd_ * s_ * 0.022, ARM_BONE_R * 1.30))
    add_sdf_part("dead.L.%d" % k_arm, pr_, ARM_STEP, 0.010, ARM_TRIS, lambda v, f: (v, f, ["bone"] * len(f)),
                 "dead.L.%d" % k_arm, mirror=("dead.R.%d" % k_arm, "dead.R.%d" % k_arm))
    ARM_INFO[nm] = {"base": B_.round(4).tolist(), "wrist": W_.round(4).tolist(),
                    "top_z": round(float(max(np.max([prim_box(p)[1][2] for p in pr_]), 0)), 3)}
report["sdf_parts"] = SDF_PARTS
report["sdf_parts_seconds"] = round(time.time() - t_parts, 1)
print("SDF_PARTS", round(time.time() - t_parts, 1)); sys.stdout.flush()

# =========================================================================== 5. parametric parts
# ---- eyes: glowing sclera, iris ring, pupil (front cap toward -Y), highlight puck
for side, sg in (("L", 1.0), ("R", -1.0)):
    c_ = np.array([sg * EYE_C[0], EYE_C[1], EYE_C[2]])
    prof = []
    for a in np.linspace(0.0, math.pi, 13):
        prof.append((EYE_R * math.sin(a), EYE_R * math.cos(a)))        # h along the -Y axis: the FRONT pole first
    prof[0] = (0.0, EYE_R); prof[-1] = (0.0, -EYE_R)
    regs = []
    for k in range(12):
        a_mid = (k + 0.5) * math.pi / 12
        s_ = math.sin(a_mid)
        front_ = a_mid < math.pi / 2
        regs.append("pupil" if (front_ and s_ < IRIS[1]) else ("iris" if (front_ and s_ < IRIS[0]) else "eye_glow"))
    V, F, R = MP.lathe(prof, regs, 16, c_, (0.0, -1.0, 0.0))
    PARTS.append(MP.Part("eye." + side, V, F, R, bone="head"))
    gl_c = c_ + np.array([-sg * GLINT[1] * EYE_R, -EYE_R * 0.93, GLINT[0] * EYE_R])
    V, F, R = MP.lathe([(0.0, 0.004), (GLINT[2] * EYE_R, 0.002), (GLINT[2] * EYE_R, -0.003), (0.0, -0.005)],
                       ["eye_glint"] * 3, 8, gl_c, unit(gl_c - c_))
    PARTS.append(MP.Part("glint." + side, V, F, R, bone="head"))

# ---- grave slab + runes (v2: no glow discs -- the sheet draws runes on the slab, not pools)
V, F, R = MP.faceted_slab(SLAB, SLAB_N, (0.0, 0.0, 0.0), SLAB_JIT, 3.0, ("slab", "slab_side", "slab_side"))
PARTS.append(MP.Part("slab", V, F, R, bone="slab"))
GLYPHS = [[((0, -1), (0, 1)), ((0, 0.2), (0.6, 0.9)), ((0, 0.2), (-0.6, 0.9))],
          [((-0.5, -1), (-0.5, 1)), ((-0.5, 0.6), (0.5, 0.0)), ((0.5, 0.0), (-0.5, -0.6))],
          [((-0.7, -0.8), (0.7, 0.8)), ((-0.7, 0.8), (0.7, -0.8)), ((0, -1), (0, 1))]]
TOPZ = SLAB[0][0]
k_r = 0
for az, rad, gi, size in RUNES:
    for sg in (1.0, -1.0):
        th = math.radians(az)
        c_ = np.array([sg * rad * math.sin(th), -rad * math.cos(th), TOPZ + 0.003])
        out = unit([c_[0], c_[1], 0.0]); tan = np.cross([0, 0, 1.0], out)
        for (u0, v0), (u1, v1) in GLYPHS[gi]:
            p0 = c_ + (u0 * sg * tan + v0 * out) * size * 0.5
            p1 = c_ + (u1 * sg * tan + v1 * out) * size * 0.5
            ax_ = unit(p1 - p0); side_ = np.cross([0, 0, 1.0], ax_)
            V, F, R = MP.box((p0 + p1) / 2, [ax_, side_, [0, 0, 1.0]], (np.linalg.norm(p1 - p0) / 2 + RUNE_R, RUNE_R, 0.006),
                             "rune")
            PARTS.append(MP.Part("rune.%02d" % k_r, V, F, R, bone="slab")); k_r += 1

# ---- the book: page blocks (script quads on top), cover boards, spine
BX0, BY0 = BOOK_C[0], BOOK_C[1]


def page_top_z(u):
    return BOOK_Z[0] + (BOOK_Z[1] - BOOK_Z[0]) * (u ** 0.75) + 0.018 * np.sin(math.pi * u)


def script_region(i, j):
    if j % SCRIPT[1] != 1 or i < 2 or i > PAGE_NU - 3 or j < 2 or j > PAGE_NV - 3:
        return "book_page"
    h = (math.sin(i * 12.9898 + j * 78.233) * 43758.5453) % 1.0
    return "book_script" if h < SCRIPT[0] else "book_page"


us = np.linspace(0.0, 1.0, PAGE_NU + 1)
vs = np.linspace(0.0, 1.0, PAGE_NV + 1)
TOP = np.zeros((PAGE_NU + 1, PAGE_NV + 1, 3)); BOT = np.zeros_like(TOP)
CTOP = np.zeros_like(TOP); CBOT = np.zeros_like(TOP)
for i, u in enumerate(us):
    for j, v in enumerate(vs):
        x = 0.015 + u * (BOOK_W - 0.035)
        y = BY0 - BOOK_L / 2 + 0.025 + v * (BOOK_L - 0.05)
        zt = page_top_z(u)
        TOP[i, j] = (x, y, zt); BOT[i, j] = (x, y, BOOK_Z[0] - PAGE_T)     # v3: flat bottom -- the covers lie flat and the
        #   page block fans up from them (from the side it reads as a cream page wedge, not the cover's underside)
        xc = u * (BOOK_W + COVER_OVER)
        yc = BY0 - BOOK_L / 2 - COVER_OVER * 0.4 + v * (BOOK_L + COVER_OVER * 0.8)
        zc = BOOK_Z[0] - PAGE_T
        CTOP[i, j] = (xc, yc, zc - 0.002); CBOT[i, j] = (xc, yc, zc - 0.002 - COVER_T)
_tc, _ts = math.cos(math.radians(BOOK_TILT)), math.sin(math.radians(BOOK_TILT))
_tp = np.array([0.0, BY0, BOOK_Z[0]])


def tilt(V):
    """pitch the book toward the viewer about X through the gutter (symmetric): the far (+Y) edge rises"""
    Q = np.asarray(V, float) - _tp
    return np.stack([Q[:, 0], Q[:, 1] * _tc - Q[:, 2] * _ts, Q[:, 1] * _ts + Q[:, 2] * _tc], 1) + _tp


V, F, R = MP.grid_solid(TOP, BOT, script_region, "book_page", "book_edge")
V = tilt(V)
PARTS.append(MP.Part("pages.L", V, F, R, bone="book"))
mv, mf = MP.mirror_x(V, F); PARTS.append(MP.Part("pages.R", mv, mf, list(R), bone="book"))
V, F, R = MP.grid_solid(CTOP[:, ::4], CBOT[:, ::4], lambda i, j: "book_cover", "book_cover", "book_cover")
V = tilt(V)
PARTS.append(MP.Part("cover.L", V, F, R, bone="book"))
mv, mf = MP.mirror_x(V, F); PARTS.append(MP.Part("cover.R", mv, mf, list(R), bone="book"))
_sz = page_top_z(0.0) - PAGE_T - COVER_T * 0.5
V, F, R = MP.lathe([(0.0, BOOK_L / 2 + COVER_OVER * 0.4), (0.045, BOOK_L / 2 + COVER_OVER * 0.4),
                    (0.045, -BOOK_L / 2 - COVER_OVER * 0.4), (0.0, -BOOK_L / 2 - COVER_OVER * 0.4)],
                   ["book_cover"] * 3, 10, (0.0, BY0, _sz), (0.0, 1.0, 0.0), sv=0.7)
PARTS.append(MP.Part("spine", tilt(V), F, R, bone="book"))
# ---- hood rim: a gold piping tube round the face opening (v2: replaces the iso-cut band that decimated into a serrated
#   edge). The rim line = the opening arch (x = +-w(z)) on the hood's outer surface (first sign change marching +Y).
_zz = np.linspace(_ow[0, 0], _ow[-1, 0], 400)
_ww = np.maximum(np.interp(_zz, _ow[:, 0], _ow[:, 1]), 0.0)
_arc = np.concatenate([np.stack([-_ww, _zz], 1), np.stack([_ww, _zz], 1)[::-1][1:]])
_sl = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(_arc, axis=0), axis=1))])
_ts = np.linspace(0.0, _sl[-1], RIM_N)
_rx, _rz = np.interp(_ts, _sl, _arc[:, 0]), np.interp(_ts, _sl, _arc[:, 1])
_ys = np.arange(-0.60, OPEN_Y, 0.002)
RIM = []
for xx_, zz_ in zip(_rx, _rz):
    Pq = np.stack([np.full_like(_ys, xx_), _ys, np.full_like(_ys, zz_)], 1)
    dq = np.minimum(np.minimum(sd_hood_outer(Pq), sd_body(Pq)), sd_arm(Pq))
    k_ = int(np.argmax(dq < 0.0)) if (dq < 0.0).any() else len(_ys) - 1
    RIM.append((xx_, _ys[k_] + 0.012, zz_))
RIM = np.array(RIM)
for _ in range(2):                                   # light smoothing along the rim (ends fixed)
    RIM[1:-1] = 0.25 * RIM[:-2] + 0.5 * RIM[1:-1] + 0.25 * RIM[2:]
V, F, R = MP.tube(RIM, [RIM_R] * len(RIM), 6, "trim")
PARTS.append(MP.Part("hood_rim", V, F, R, bone="head"))
# ---- aura ring + wisps
V, F, R = MP.torus(AURA_R, AURA_T, 64, 6, (0.0, BY0, AURA_Z), (0.0, 0.0, 1.0), up_hint=(1.0, 0.0, 0.0),
                   su=1.0, sv=AURA_RY / AURA_R, region="aura")
ap_ = MP.Part("aura", V, F, R, bone="book"); ap_.glow = True
PARTS.append(ap_)
for k_w, (c_, L_, head_, tilt_, curl_) in enumerate(WISPS):
    ts = np.linspace(0.0, 1.0, 14)
    hd = math.radians(head_); tl = math.radians(tilt_)
    e1 = np.array([math.cos(hd) * math.cos(tl), math.sin(hd) * math.cos(tl), math.sin(tl)])
    e2 = unit(np.cross([0, 0, 1.0], e1))
    pts = [np.asarray(c_) + e1 * L_ * (t_ - 0.5) + (e2 * 0.6 + np.array([0, 0, 0.8])) * curl_ * L_ * 0.22 *
           math.sin(2.0 * math.pi * t_) for t_ in ts]
    # curl the head of the swoosh into a little hook
    for j in range(10, 14):
        a = (j - 9) * 0.55
        pts[j] = pts[9] + e1 * L_ * 0.07 * math.sin(a) * 1.6 + np.array([0, 0, 1.0]) * curl_ * L_ * 0.07 * (1 - math.cos(a)) * 1.6
    rad = [max(0.004, WISP_R * math.sin(math.pi * min(t_ * 1.15, 1.0)) ** 0.7) for t_ in ts]
    V, F, R = MP.tube(np.array(pts), rad, WISP_SEG, "wisp")
    mv, mf = MP.mirror_x(V, F)
    for nm_, v_, f_ in (("wisp.L.%d" % k_w, V, F), ("wisp.R.%d" % k_w, mv, mf)):
        wp_ = MP.Part(nm_, v_, f_, list(R), bone="wisps"); wp_.glow = True
        PARTS.append(wp_)

# =========================================================================== 6. assemble + centre
ISL = [("shell", CV, CF, list(shell_reg), None)] + [(p.name, p.V, p.F, p.R, p) for p in PARTS]
allV = np.vstack([i[1] for i in ISL])
lo0, hi0 = allV.min(0), allV.max(0)
SHIFT = np.array([(lo0[0] + hi0[0]) / 2, (lo0[1] + hi0[1]) / 2, lo0[2]])
report["centre_shift"] = SHIFT.round(6).tolist()
VALL, FALL, RNAME, MATI, RANGE = [], [], [], [], {}
nv_ = 0
for name, V, F, R, p in ISL:
    RANGE[name] = (nv_, nv_ + len(V))
    VALL.append(V - SHIFT)
    FALL += [[i + nv_ for i in f] for f in F]
    RNAME += list(R)
    MATI += [1 if (p is not None and getattr(p, "glow", False)) else 0] * len(F)
    nv_ += len(V)
VALL = np.vstack(VALL)
HV_s = HV - SHIFT
REG = ["robe", "robe_lining", "panel", "collar", "trim", "skin", "lip", "brow", "eye_glow", "iris", "pupil", "eye_glint",
       "skin_shadow", "boot", "boot_sole", "boot_strap", "bone", "slab", "slab_side", "rune", "book_cover", "book_page",
       "book_edge", "book_script", "aura", "wisp"]
assert set(RNAME) <= set(REG), sorted(set(RNAME) - set(REG))
rid = np.array([REG.index(r) for r in RNAME], dtype=np.int32)


def jitter(V, F):
    FCc = np.array([np.mean(V[f], 0) for f in F])
    j = (np.sin(FCc @ np.array([12.9898, 78.233, 37.719]) * 43.7585) * 43758.5453) % 1.0
    return 0.96 + 0.08 * j


# ---- materials
def make_mat(name, kind):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    vc = nt.nodes.new("ShaderNodeVertexColor"); vc.layer_name = "Col"; vc.location = (-600, 300); vc.name = "col"
    vg = nt.nodes.new("ShaderNodeVertexColor"); vg.layer_name = "Glow"; vg.location = (-600, -300); vg.name = "glow"
    nt.links.new(vg.outputs["Color"], bsdf.inputs["Emission Color"])
    nt.links.new(vc.outputs["Color"], bsdf.inputs["Base Color"])
    if kind != "body":
        amul = nt.nodes.new("ShaderNodeMath"); amul.operation = "MULTIPLY"; amul.location = (-300, -80); amul.name = "alpha_factor"
        nt.links.new(vc.outputs["Alpha"], amul.inputs[0])
        # light, not matter: the glow pieces cast no shadow in Blender renders (Is Shadow Ray -> alpha 0; glTF ignores it)
        lp = nt.nodes.new("ShaderNodeLightPath"); lp.location = (-600, -500); lp.name = "shadow_lp"
        inv = nt.nodes.new("ShaderNodeMath"); inv.operation = "SUBTRACT"; inv.inputs[0].default_value = 1.0
        inv.location = (-400, -500); inv.name = "shadow_inv"
        nt.links.new(lp.outputs["Is Shadow Ray"], inv.inputs[1])
        am2 = nt.nodes.new("ShaderNodeMath"); am2.operation = "MULTIPLY"; am2.location = (-150, -300); am2.name = "shadow_mul"
        nt.links.new(amul.outputs[0], am2.inputs[0]); nt.links.new(inv.outputs[0], am2.inputs[1])
        nt.links.new(am2.outputs[0], bsdf.inputs["Alpha"])
        mat.surface_render_method = "BLENDED"
        mat.use_backface_culling = True
        mat.use_transparent_shadow = True
    else:
        mat.use_backface_culling = True
    return mat


def apply_alpha(mat, pal):
    n_ = mat.node_tree.nodes.get("alpha_factor")
    if n_ is not None:
        n_.inputs[1].default_value = float(pal["material"].get("alpha", 1.0))


def paint_alpha(me, pal):
    names, rid_, _ = PAL.read_regions(me)
    a_reg = np.array([float(pal["regions"][n].get("alpha", 1.0)) for n in names], np.float32)
    lt = np.empty(len(me.polygons), dtype=np.int64); me.polygons.foreach_get("loop_total", lt)
    ca = me.color_attributes["Col"]
    cd = np.empty(len(me.loops) * 4, dtype=np.float32); ca.data.foreach_get("color", cd)
    cd = cd.reshape(-1, 4); cd[:, 3] = np.repeat(a_reg[rid_], lt)
    ca.data.foreach_set("color", cd.ravel())
    return {n: float(a) for n, a in zip(names, a_reg) if a < 1.0}


def repaint(obs, pal):
    out = {}
    for o in obs:
        out[o.name] = PAL.paint(o.data, pal)
        paint_alpha(o.data, pal)
        for s_ in o.material_slots:
            PAL.apply_material(s_.material, pal); apply_alpha(s_.material, pal)
    return out


def glow_gate(pal):
    """every glowing region stays NECRO GREEN and below the white clip: hue in [100, 160] deg, and lit base + emission x
    scale x strength keeps its brightest channel <= 1.0 with the dimmest channel <= 0.75 of it (saturated, not white)"""
    strength = float(pal["material"].get("emission_strength", 1.0))
    rows, ok = {}, True
    for n, v in pal["regions"].items():
        if "emission" not in v:
            continue
        h_ = colorsys.rgb_to_hsv(*[c / 255.0 for c in v["emission"]])[0] * 360.0
        tot = PAL.srgb_to_linear(v["rgb"]) + PAL.srgb_to_linear(v["emission"]) * v.get("emission_scale", 1.0) * strength
        mxc, mnc = float(tot.max()), float(tot.min())
        good = 100.0 <= h_ <= 160.0 and mxc <= 1.0 and mnc <= 0.75 * mxc
        ok &= good
        rows[n] = {"hue_deg": round(h_, 1), "peak_linear": round(mxc, 3), "min_over_max": round(mnc / max(mxc, 1e-9), 3),
                   "pass": good}
    return {"skin": pal["skin"], "emission_strength": strength, "regions": rows, "pass": bool(ok)}


MAT_BODY = make_mat(UNIT + "_body", "body")
MAT_GLOW = make_mat(UNIT + "_glow", "glow")
pal_default = PAL.load(UNIT, "default")
report["glow_gate"] = {"default": glow_gate(pal_default)}
assert report["glow_gate"]["default"]["pass"], report["glow_gate"]

low = new_obj(UNIT, VALL, FALL)
me = low.data
me.materials.append(MAT_BODY); me.materials.append(MAT_GLOW)
me.polygons.foreach_set("material_index", np.array(MATI, dtype=np.int32))
shade = jitter(VALL, FALL)
shade[np.array(MATI) == 1] = 1.0
PAL.store_regions(me, REG, rid, shade)
report["regions_faces"] = repaint([low], pal_default)
report["alpha"] = {"main": paint_alpha(me, pal_default), "material_alpha": pal_default["material"].get("alpha", 1.0)}
me.update()
fa = np.empty(len(me.polygons)); me.polygons.foreach_get("area", fa)
report["regions_area_share"] = {n: round(float(fa[rid == j].sum() / fa.sum()), 4) for j, n in enumerate(REG)}
me["conquest_islands"] = json.dumps({k: list(v) for k, v in RANGE.items()})

# facing landmark: the cranium centre -> the nose tip (midline, -Y)
anchor = np.asarray(CRANIUM[0]) - SHIFT
landmark = np.asarray(NOSE[2]) + np.array([0.0, -NOSE[3], 0.0]) - SHIFT
dvec = landmark - anchor
report["facing"] = {"rule": "cranium centre -> nose tip on the midline", "anchor": anchor.round(4).tolist(),
                    "landmark": landmark.round(4).tolist(),
                    "angle_from_minusY_deg": round(math.degrees(math.atan2(dvec[0], -dvec[1])), 3)}

# ---- flat + UV
me.shade_flat()
bpy.context.view_layer.objects.active = low
for o in scene.objects:
    o.select_set(o is low)
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.uv.smart_project(angle_limit=math.radians(66.0), island_margin=0.003, area_weight=0.0,
                         correct_aspect=True, scale_to_bounds=False)
bpy.ops.uv.select_all(action="SELECT")
bpy.ops.uv.pack_islands(rotate=True, margin=0.003)
bpy.ops.object.mode_set(mode="OBJECT")

tris_main = tri_count_F(FALL)
_part_tris = {}
for p in PARTS:
    key = p.name.split(".")[0] if p.name.split(".")[0] in ("dead", "rune", "pool", "wisp") else p.name
    _part_tris[key] = _part_tris.get(key, 0) + p.tris()
report["tris"] = {"total": tris_main, "shell": tri_count_F(CF), **_part_tris}
report["tier_rationale"] = ("HERO (the shipped mortis_forge.glb tier, old report [25000, 40000]): the sheet's detail -- a "
                            "human face with eyes, two fleshy hands, twelve skeletal forearms with finger bones, the book "
                            "with script, the aura and wisps -- needs hero density to read.")
open_e = {}
for name, V, F, R, p in ISL:
    open_e[name] = MP.open_edges(F)
report["open_edges"] = {"open_parts": {k: v for k, v in open_e.items() if v > 0}, "closed_parts": len([v for v in open_e.values() if v == 0]),
                        "rule": "every piece is a closed solid (0 open edges)"}
lo_a = VALL.min(0); hi_a = VALL.max(0)
H = float(hi_a[2] - lo_a[2]); fp = float(max(hi_a[0] - lo_a[0], hi_a[1] - lo_a[1]))
k_fit = min(CELL_MAX_H / H, CELL_MAX_FP / fp)
report["measure"] = {"bbox": [lo_a.round(4).tolist(), hi_a.round(4).tolist()], "height": round(H, 4),
                     "width_x": round(float(hi_a[0] - lo_a[0]), 4), "depth_y": round(float(hi_a[1] - lo_a[1]), 4),
                     "sheet_height_units": 6.85,
                     "export_cell_fit_report_only": {"scale": round(k_fit, 5), "height_m": round(H * k_fit, 4),
                                                     "footprint_m": round(fp * k_fit, 4)}}
report["arms_of_the_dead"] = ARM_INFO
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
low["conquest_source"] = "from scratch: design/reference/mortis-character-sheet.png (re-forge; no sculpt, no proxy)"
low["conquest_scale_policy"] = "natural proportions in sheet units (1 = 100 sheet px); game scales at import (cell fit report-only)"
low["conquest_emission_channel"] = "Glow colour attribute (2nd colour set, glTF COLOR_1) -> Emission Color; Col -> Base Color"
low["conquest_alpha_channel"] = ("none in the glb (v2: the translucent glow shell was removed; body + glow both opaque); "
                                 "the blend's glow material keeps a render-only no-shadow alpha cut")


def _box(names, pad=0.0, extra=()):
    pts = [VALL[RANGE[n][0]:RANGE[n][1]] for n in names] + [np.asarray(e, float)[None] - SHIFT for e in extra]
    P = np.vstack(pts)
    return [(P.min(0) - pad).tolist(), (P.max(0) + pad).tolist()]


low["conquest_focus"] = json.dumps({"face": _box(["head", "eye.L", "eye.R"], 0.12),
                                    "book": _box(["pages.L", "pages.R", "aura", "hand.L", "hand.R"], 0.05),
                                    "dead": _box(["boot.L", "dead.L.0", "dead.L.2", "dead.L.3", "dead.L.4"], 0.05,
                                                 extra=[(0.3, -1.1, 0.4)]),
                                    "views": {"face": [10.0, 4.0], "book": [28.0, 32.0], "dead": [40.0, 12.0]},
                                    "axis_xy": [float(-SHIFT[0]), float(-SHIFT[1])]})

if PREVIEW:
    for o in list(scene.objects):
        if o is not low:
            bpy.data.objects.remove(o, do_unlink=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=PREVIEW, copy=True, compress=True)
    print("PREVIEW", json.dumps({k: report.get(k) for k in ("sdf", "retopo", "tris", "measure", "facing", "open_edges",
                                                            "regions_area_share", "glow_gate", "sdf_parts")}))
    sys.stdout.flush(); os._exit(0)

# =========================================================================== 7. bake normal + AO (HIGH = SDF shell + every dense part)
try:
    import addon_utils
    addon_utils.enable("cycles", default_set=False, persistent=False)
except Exception:
    pass
DENSE = {n for n, _, _ in HIGHS}
PH_V, PH_F = [HV_s], [list(f) for f in HF]
o_ = len(HV_s)
for n_, V_, F_ in HIGHS:
    PH_V.append(V_ - SHIFT); PH_F += [[i + o_ for i in f] for f in F_]; o_ += len(V_)
for name, V, F, R, p in ISL[1:]:
    if name in DENSE or getattr(p, "glow", False):
        continue                                     # dense twin already in / the glow shell never occludes
    PH_V.append(V - SHIFT); PH_F += [[i + o_ for i in f] for f in F]; o_ += len(V)
HIGH = new_obj(UNIT + "_high", np.vstack(PH_V), PH_F)
# cage from EVERY part (batch lesson 2026-12-15: a shell-only cage misses the parts' own high->low gaps)
_part_p99 = {"shell": round(float(np.percentile(dev2, 99)), 5)}
_part_p99.update({n_: SDF_PARTS[n_]["high_to_low_p99"] for n_ in SDF_PARTS})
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
BAKE_NODES = {}
for mat_ in (MAT_BODY, MAT_GLOW):
    nt_ = mat_.node_tree
    tn = nt_.nodes.new("ShaderNodeTexImage"); tn.image = img_n; tn.location = (-900, -600)
    ta = nt_.nodes.new("ShaderNodeTexImage"); ta.image = img_ao; ta.location = (-900, 0)
    BAKE_NODES[mat_.name] = (tn, ta)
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
scene.world.light_settings.distance = AO_DIST          # v3: local occlusion only (the sleeve bell no longer blots the robe)
for typ, idx, samples in (("NORMAL", 0, 1), ("AO", 1, AO_SAMPLES)):
    for mat_ in (MAT_BODY, MAT_GLOW):
        mat_.node_tree.nodes.active = BAKE_NODES[mat_.name][idx]
    scene.cycles.samples = samples
    t = time.time()
    r_ = bpy.ops.object.bake(type=typ, use_selected_to_active=True, cage_extrusion=BAKE_CAGE, margin=16, use_clear=False)
    bstats[typ] = {"result": sorted(r_), "seconds": round(time.time() - t, 1)}
px = np.empty(RN * RN * 4, dtype=np.float32); img_n.pixels.foreach_get(px); px = px.reshape(-1, 4)
pa = np.empty(RA * RA * 4, dtype=np.float32); img_ao.pixels.foreach_get(pa); pa = pa.reshape(-1, 4)
devn = np.linalg.norm(px[:, :3] - np.array([0.5, 0.5, 1.0]), axis=1)
cov_n = px[:, 2] > 0.25
cov_a = np.abs(pa[:, 0] - pa[:, 1]) < 0.02
body_faces = np.array(MATI) == 0
alltex_n = texels_of(body_faces, RN)
alltex_a = texels_of(body_faces, RA)
bstats.update({
    "reference": "FLAT low (me.shade_flat() before bpy.ops.object.bake; BUILD_CONTRACT step 5)",
    "cage_extrusion": BAKE_CAGE, "cage_rule": "1.5 x the worst part's high->low p99 (floor 0.02, ceiling %.3f)" % BAKE_CAGE_MAX,
    "part_high_to_low_p99": _part_p99, "resolution": {"normal": RN, "ao": RA},
    "high_tris": len(PH_F), "high_rule": "SDF robe shell + the dense head / hands / boots / skeletal arms + every "
                                         "parametric part; the translucent glow shell excluded",
    "body_uv_texels_normal": int(alltex_n.sum()),
    "normal_baked_pct_of_body_texels": round(100 * float(cov_n[alltex_n].mean()), 2),
    "normal_detail_fraction_dev_gt_0.05": round(float((devn[cov_n & alltex_n] > 0.05).mean()), 4),
    "ao_baked_pct_of_body_texels": round(100 * float(cov_a[alltex_a].mean()), 2),
    "ao_mean": round(float(pa[cov_a & alltex_a, 0].mean()), 4),
    "ao_p05": round(float(np.percentile(pa[cov_a & alltex_a, 0], 5)), 4)})
px[~cov_n, :3] = (0.5, 0.5, 1.0); img_n.pixels.foreach_set(px.ravel())
# lighter occlusion on skin (v2: the face read muddy): skin texels keep SKIN_AO of the baked darkening (+2 px bleed)
_skin_f = np.isin(rid, [REG.index(n) for n in ("skin", "skin_shadow", "lip", "brow")]) & body_faces
_sk = texels_of(_skin_f, RA).reshape(RA, RA)
for _ in range(2):
    _sk = _sk | np.roll(_sk, 1, 0) | np.roll(_sk, -1, 0) | np.roll(_sk, 1, 1) | np.roll(_sk, -1, 1)
_sk = _sk.ravel() & cov_a
pa[_sk, :3] = 1.0 - (1.0 - pa[_sk, :3]) * SKIN_AO
bstats["skin_ao_strength"] = SKIN_AO
pa[~cov_a, :3] = 1.0; img_ao.pixels.foreach_set(pa.ravel())
bstats["pixel_sha"] = {"normal": sha(np.clip(np.rint(px[:, :3] * 255.0), 0, 255).astype(np.uint8)),
                       "ao": sha(np.clip(np.rint(pa[:, :1] * 255.0), 0, 255).astype(np.uint8))}
np.save(os.path.join(tempfile.gettempdir(), UNIT + ("_normal_twin.npy" if DIGEST_ONLY else "_normal_main.npy")), px[:, :3])
np.save(os.path.join(tempfile.gettempdir(), UNIT + ("_ao_twin.npy" if DIGEST_ONLY else "_ao_main.npy")), pa[:, :1])
bstats["seconds"] = round(time.time() - tb, 1)
report["bake"] = bstats
DIG["bake_normal"] = bstats["pixel_sha"]["normal"]; DIG["bake_ao"] = bstats["pixel_sha"]["ao"]
print("BAKE", json.dumps({k: bstats[k] for k in ("cage_extrusion", "normal_baked_pct_of_body_texels",
                                                  "ao_baked_pct_of_body_texels", "seconds")})); sys.stdout.flush()
if not DIGEST_ONLY:
    os.makedirs(TEX_DIR, exist_ok=True)
    for img, nm in ((img_n, UNIT + "_normal.png"), (img_ao, UNIT + "_ao.png")):
        img.filepath_raw = os.path.join(TEX_DIR, nm); img.file_format = "PNG"; img.save(); img.pack()
nt = MAT_BODY.node_tree
tn, ta = BAKE_NODES[MAT_BODY.name]
for n_ in BAKE_NODES[MAT_GLOW.name]:
    MAT_GLOW.node_tree.nodes.remove(n_)
bsdf = nt.nodes["Principled BSDF"]
mul = nt.nodes.new("ShaderNodeMix"); mul.data_type = "RGBA"; mul.blend_type = "MULTIPLY"; mul.location = (-300, 300)
mul.inputs["Factor"].default_value = 1.0
ia = [i for i in mul.inputs if i.identifier == "A_Color"][0]; ib = [i for i in mul.inputs if i.identifier == "B_Color"][0]
oc_ = [o for o in mul.outputs if o.identifier == "Result_Color"][0]
nt.links.new(nt.nodes["col"].outputs["Color"], ia); nt.links.new(ta.outputs["Color"], ib)
nt.links.new(oc_, bsdf.inputs["Base Color"])
nmap = nt.nodes.new("ShaderNodeNormalMap"); nmap.location = (-300, -600)
nt.links.new(tn.outputs["Color"], nmap.inputs["Color"]); nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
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
                     "provenance": "pixel-sampled from the sheet: the six palette swatches (intake.json) + class-filtered "
                                   "medians of the drawn surfaces (boxes in each region's note)"}
bpy.context.preferences.filepaths.save_version = 0
if not DIGEST_ONLY:
    set_tex_paths("//textures/")
    bpy.ops.wm.save_as_mainfile(filepath=OUT_IMPROVED, copy=True, compress=True, relative_remap=False)
    json.dump(report, open(OUT_IMPROVED[:-6] + ".json", "w"), indent=1, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o))
print("IMPROVED_SAVED", OUT_IMPROVED, round(time.time() - T0, 1)); sys.stdout.flush()

# =========================================================================== 8. rig
rep = {"unit": UNIT, "source": OUT_IMPROVED, "fps": K.FPS}
scene.render.fps = K.FPS; scene.render.fps_base = 1.0
S0 = SHIFT


def P_(p):
    return np.asarray(p, float) - S0


HAND_TIP = HAND_WRIST + unit(HAND_ALONG) * 0.40
BONES = [("slab", P_((0, 0, 0.0)), P_((0, 0, 0.70)), "root"),
         ("body", P_((0, 0.12, 1.90)), P_((0, 0.12, 3.40)), "root"),
         ("spine", P_((0, 0.14, 3.40)), P_((0, 0.16, 5.40)), "body"),
         ("head", P_((0, 0.20, 5.85)), P_((0, 0.20, 6.62)), "spine"),
         ("book", P_((0, BY0, 5.10)), P_((0, BY0, 5.50)), "root"),
         ("wisps", P_((0, BY0, 5.30)), P_((0, BY0, 5.70)), "book")]
for side, sg in (("L", 1.0), ("R", -1.0)):
    m_ = np.array([sg, 1.0, 1.0])
    BONES += [("arm.%s.upper" % side, P_(np.asarray(SHOULDER) * m_), P_(np.asarray(ELBOW) * m_), "spine"),
              ("arm.%s.fore" % side, P_(np.asarray(ELBOW) * m_), P_(np.asarray(CUFF) * m_), "arm.%s.upper" % side),
              ("arm.%s.hand" % side, P_(np.asarray(CUFF) * m_), P_(HAND_TIP * m_), "arm.%s.fore" % side)]
    for k_arm, a_ in enumerate(ARMS):
        b_ = np.array([sg * a_[1][0], a_[1][1], SLAB[0][0]])
        w_ = np.array([sg * a_[2][0], a_[2][1], a_[2][2]])
        BONES.append(("dead.%s.%d" % (side, k_arm), P_(b_), P_(w_), "slab"))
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
    e.use_connect = False
    e.use_deform = True
bpy.ops.object.mode_set(mode="OBJECT")
DEFORM = [b[0] for b in BONES]
J = {n: j for j, n in enumerate(DEFORM)}

# ---- weights (<= 4 influences)
Wt = np.zeros((len(VALL), len(DEFORM)))
a_, b_ = RANGE["shell"]
Ps = VALL[a_:b_] + S0
zz = Ps[:, 2]
wsp = smoothstep(3.20, 3.80, zz)
whd = smoothstep(5.78, 6.02, zz)
Wt[a_:b_, J["body"]] = 1.0 - wsp
Wt[a_:b_, J["spine"]] = wsp * (1.0 - whd)
Wt[a_:b_, J["head"]] = wsp * whd
own_v = np.array([GROUPS[o] for o in SHELL_OWNER_V])
assert len(own_v) == b_ - a_
for side, sg in (("L", 1.0), ("R", -1.0)):
    sl = (own_v != "body") & (own_v != "hood") & (sg * Ps[:, 0] > 0.30)
    # along the arm: shoulder -> elbow -> cuff; the bell hangs from both arm bones
    Q = np.abs(Ps)
    t_up = np.clip(((Q - np.asarray(SHOULDER)) @ unit(np.subtract(ELBOW, SHOULDER))) / np.linalg.norm(np.subtract(ELBOW, SHOULDER)), 0, 1)
    t_fo = np.clip(((Q - np.asarray(ELBOW)) @ FORE_DIR) / np.linalg.norm(np.subtract(CUFF, ELBOW)), 0, 1)
    d_up = np.linalg.norm(Q - (np.asarray(SHOULDER) + np.outer(t_up, np.subtract(ELBOW, SHOULDER))), axis=1)
    d_fo = np.linalg.norm(Q - (np.asarray(ELBOW) + np.outer(t_fo, np.subtract(CUFF, ELBOW))), axis=1)
    w_fore = np.where(own_v == "drape", 0.4, np.where(d_fo < d_up, 1.0, 0.0))
    w_sh = smoothstep(0.10, 0.30, t_up) * np.where(own_v == "drape", 1.0, 1.0)      # shoulder blend into the spine
    wa = np.zeros(len(Ps))
    wa[sl] = 1.0
    wa *= np.where(d_fo < d_up, 1.0, w_sh)
    idx = np.nonzero(sl)[0]
    for i in idx:
        r_ = Wt[a_ + i]
        tot = wa[i]
        r_ *= (1.0 - tot)
        r_[J["arm.%s.upper" % side]] += tot * (1.0 - w_fore[i])
        r_[J["arm.%s.fore" % side]] += tot * w_fore[i]
for p in PARTS:
    a2, b2 = RANGE[p.name]
    Wt[a2:b2, J[p.bone]] = 1.0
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
                  "rule": "robe shell: body below z 3.2-3.8, spine to the hood, head above z 5.78-6.02; sleeves (arm + "
                          "bell owners): arm upper / fore by the nearer arm segment (the bell 60/40), blended into the "
                          "spine at the shoulder; every closed part rigid on its bone (hands on arm.*.hand, boots on body, "
                          "book / aura / glow shell on book, wisps on wisps, each skeletal forearm on its dead.* bone)"}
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


CLIPS = {"idle": IDLE_N, "walk": WALK_N}


def pose_at(clip, f):
    N = CLIPS[clip]
    u = f / N
    walk = clip == "walk"
    P = {}
    br = IDLE_BREATH * math.sin(TAU * 2 * u)
    P["spine"] = (None, [("X", br + (WALK_LEAN if walk else 0.0))], None)
    P["head"] = (None, [("X", IDLE_HEAD * math.sin(TAU * 2 * u - 0.7) - (0.6 * WALK_LEAN if walk else 0.0))], None)
    P["body"] = ((0.0, 0.0, WALK_BOB * math.sin(TAU * 2 * u) if walk else 0.0), [], None)
    for side, sg, ph in (("L", 1.0, 0.0), ("R", -1.0, math.pi / 2)):
        s_ = math.sin(TAU * 2 * u + ph)
        P["arm.%s.upper" % side] = (None, [("Y", sg * IDLE_HAND[0] * s_)], None)
        P["arm.%s.fore" % side] = (None, [("X", IDLE_HAND[1] * math.sin(TAU * 2 * u + ph - 0.6))], None)
        P["arm.%s.hand" % side] = (None, [("Z", sg * IDLE_HAND[2] * math.sin(TAU * 2 * u + ph - 1.2))], None)
        for k_arm, a_ in enumerate(ARMS):
            bn = "dead.%s.%d" % (side, k_arm)
            if a_[0] == "support":                           # the palms under the soles barely move
                P[bn] = (None, [("X", 0.4 * math.sin(TAU * u + k_arm))], None)
                continue
            phk = 1.3 * k_arm + (0.0 if side == "L" else 2.1)
            if not walk:
                P[bn] = (None, [("X", IDLE_DEAD[0] * math.sin(TAU * u + phk)),
                                ("Y", sg * IDLE_DEAD[1] * math.sin(TAU * 2 * u + phk + 0.8))], None)
            else:
                pump = math.sin(TAU * 2 * u + (0.0 if side == "L" else math.pi) + 0.4 * k_arm)
                P[bn] = (None, [("X", WALK_DEAD[0] * pump), ("Y", sg * WALK_DEAD[1] * math.sin(TAU * 2 * u + phk))], None)
    bz = IDLE_BOOK[0] * math.sin(TAU * 2 * u + 0.5)
    P["book"] = ((0.0, 0.0, bz), [("Z", IDLE_BOOK[1] * math.sin(TAU * u)), ("X", -4.0 if walk else 0.0)], None)
    P["wisps"] = ((0.0, 0.0, IDLE_WISP[1] * math.sin(TAU * 3 * u)), [("Z", IDLE_WISP[0] * math.sin(TAU * u + 0.4))], None)
    return P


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


samples = []
clip_rep = {}
_hand_v = np.arange(*RANGE["hand.L"])
_page_v = np.concatenate([np.arange(*RANGE["pages.L"]), np.arange(*RANGE["pages.R"])])
for cn, N in CLIPS.items():
    K.assign_action(rig, NEW_ACTS[cn])
    first = last = None
    gap_min, minz = 1e9, 1e9
    for f in range(1, N + 2):
        scene.frame_set(f)
        C = eval_coords(low)
        samples.append(C[::7])
        if f == 1:
            first = C
        if f == N + 1:
            last = C
        minz = min(minz, float(C[:, 2].min()))
        if (f - 1) % 4 == 0:                           # hands never touch the book
            Hd = C[_hand_v]; Pg = C[_page_v][::3]
            dd = np.sqrt(((Hd[:, None, :] - Pg[None, :, :]) ** 2).sum(-1)).min()
            gap_min = min(gap_min, float(dd))
    clip_rep[cn] = {"frames": [1, N + 1], "period_frames": N, "seconds": round(N / K.FPS, 3), "cyclic": True,
                    "status": "PLACEHOLDER (movement intent not given)",
                    "seam_main_mm": round(float(np.linalg.norm(first - last, axis=1).max()) * 1000, 6),
                    "min_z": round(minz, 5), "hand_to_book_gap_min": round(gap_min, 4)}
    print("CLIP", cn, json.dumps(clip_rep[cn])); sys.stdout.flush()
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
rig["conquest_rig"] = ("mortis v1: root > slab > dead.{L,R}.{0..5} (one sway bone per skeletal forearm); root > body > "
                       "spine > head, spine > arm.{L,R}.{upper,fore,hand}; root > book > wisps")
low["conquest_clips"] = ["idle", "walk"]
low["conquest_clip_status"] = ("PLACEHOLDER: idle (4 s: breath, channelling hands, book bob, wisps orbit, the dead sway) and "
                               "walk (2 s: the dead pump L/R, lean, bob) until the artist gives Mortis' movement intent")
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

# =========================================================================== 9. glb + repaint proof
for o in scene.objects:
    o.select_set(o in (rig, low))
bpy.context.view_layer.objects.active = rig
K.assign_action(rig, NEW_ACTS["idle"])
t = time.time()
for mat_ in (MAT_GLOW,):            # v2: no translucent piece left -> the glow material exports OPAQUE (drop the render-only
    nt_ = mat_.node_tree            #   shadow cut and the alpha chain; the rigged blend keeps them: glow casts no shadow)
    for nn_ in ("shadow_lp", "shadow_inv", "shadow_mul", "alpha_factor"):
        nt_.nodes.remove(nt_.nodes[nn_])
    mat_.surface_render_method = "DITHERED"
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
            "animations": [a.get("name") for a in js.get("animations", [])], "skins": len(js.get("skins", [])),
            "joints": len(js["skins"][0]["joints"]) if js.get("skins") else 0,
            "extensionsUsed": js.get("extensionsUsed", [])}


rep["glb"] = {"path": OUT_GLB, "bytes": os.path.getsize(OUT_GLB), "seconds": round(time.time() - t, 1),
              "carries": glb_carries(OUT_GLB),
              "structure": "armature + skinned 'mortis' (body opaque + glow opaque primitive: aura ring, wisps); natural scale; "
                           "report-only cell fit %.5f" % k_fit}
geo0 = geometry_digest([low])
rep["skins"] = {"default": {"file": OUT_RIGGED, "palette": PAL.table(pal_default), "glow_gate": report["glow_gate"]["default"]}}
extra = list(EXTRA_SKINS)
for skin in extra:
    pal_s = PAL.load(UNIT, skin)
    counts_s = repaint([low], pal_s)
    out_s = OUT_RIGGED[:-6] + "__%s.blend" % skin
    bpy.ops.wm.save_as_mainfile(filepath=out_s, copy=True, compress=True, relative_remap=False)
    rep["skins"][skin] = {"file": out_s, "palette": PAL.table(pal_s), "glow_gate": glow_gate(pal_s), "region_faces": counts_s}
repaint([low], pal_default)
rep["skins"]["repaint_proof"] = {"rule": "a skin is a pure palette swap: same regions/faces/vertices; default restored",
                                 "extra_skins": extra, "default_digest_before": geo0,
                                 "default_digest_after_restore": geometry_digest([low])}
rep["improved_report"] = OUT_IMPROVED[:-6] + ".json"
rep["seconds"] = round(time.time() - T0, 1)
json.dump(rep, open(OUT_RIGGED[:-6] + ".json", "w"), indent=1, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o))
print("RIG_DONE", json.dumps({k: rep[k] for k in ("bone_count", "weights", "digest", "seconds")}))
print("GLB", json.dumps(rep["glb"]["carries"]))
sys.stdout.flush()
os._exit(0)
