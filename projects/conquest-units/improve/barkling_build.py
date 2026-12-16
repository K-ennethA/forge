"""Barkling (RE-FORGE, v1 draft: a wooden tree-creature grunt on four root legs) -- the MODEL, from scratch off the
artist-approved Astra sheet, one headless run (firefly pattern, BUILD_CONTRACT).

    blender --background --factory-startup --python improve/barkling_build.py -- \
        [--preview <out.blend>]          (geometry + regions + palette + materials only: no bake, no rig -- fast look loop)
        [--digest-only <out.json>]       (the whole pipeline, saves NOTHING but the digest json: the twin determinism probe)
        [--set NAME=value ...]           (exploration override of a tunable constant; the committed build uses none)

Spec: design/review-log.md 2026-12-15 "NEW UNIT: Re-forge of Barkling (Astra sheet, artist-approved)" (binding reading)
+ the sheet design/reference/barkling-character-sheet.png (intake: design/reference/barkling/intake.json). Artist
(verbatim): "approved barkling"; earlier, still binding: "barkling should be colored as a tree so wooden, and it scuttles
with its small root like legs. the arms are swung for attacks" (2026-09-24); "barkling 8 feet" (2026-10-09).
RE-FORGE: same conquest_character_id 'tree_grunt'; it replaces game/characters/models/forest/barkling_forge.glb only
after artist approval (nothing is written into the Conquest checkout). Tier kept: crowd [3000, 5000] (forge
improved/barkling.json of the old unit; the game glb is 5000 tris, clips idle + walk). In-game height 2.44 m (8 ft) is
set at install by the import scale -> the model stays in sheet units (scale policy 2026-09-25).

UNITS: sheet units, 1 unit = 100 px of the sheet. Front view: z = (657 - y_px) / 100, x = (x_px - 256) / 100; side view
(faces image-LEFT = the unit's front, -Y): z = (656 - y_px) / 100, y = (x_px - 1065) / 100. Every measured constant cites
its view + rows ('runs' = the intake view_masks.png silhouette runs at those rows, 'cols' = its columns). DEPTHS: NO PROXY
(sheet_proxy not run: meshgen down) -> every depth below comes from the sheet's side view alone.

Pipeline (firefly order, BUILD_CONTRACT):
  1. BARK SHELL = one SDF: the trunk + squared stump head LOFT (a superellipse section per height: front-view half width,
     side-view front / back; round trunk n 2.2 -> square head n 4) with vertical bark-grain grooves as NORMAL detail
     (the high only), two SHOULDER lobes, the four curved ROOT LEGS (left / right / front / back: chains of round cones,
     tips curling down to the floor) + the central NUB, all smooth-unioned. Marching tets = the HIGH (bake source);
     collapse decimation = the LOW shell. One region ('bark'); the grain is colour VARIATION (per-face shade streaks),
     never a dark crease region.
  2. MASK = a second SDF, a closed carved part on the face front: a layer over the head loft (wrapping the sides to
     MASK_YCUT) + the raised cross (brow bar + nose bar) and the moustache arch, the two eye slits and the mouth slot as
     RECESSES (smooth subtraction). Polygonised fine (its high is the bake twin) -> collapse decimation; the eye / mouth
     colour cuts sit INSIDE the recess floors (iso-cut, never on a hard edge).
  3. PARTS (barkling_parts.py, all closed): two branch ARMS (tapered tube shoulder -> elbow -> fork) each with THREE twig
     claws whose tips swell into pointed leaf-green buds (branch -> fade -> leaf), the leaf BUD on the head top. The rest
     pose is mirror-symmetric: the +X arm is built and mirrored.
  4. palette (palettes.py regions -> Col / Glow), flat shaded, Smart UV, bake normal + AO from the HIGH (SDF shell + mask
     high + the DENSE twin of every part) AGAINST THE FLAT LOW (BUILD_CONTRACT step 5), seed 0; cage from ALL parts;
     AO reach 0.30 / 64 samples.
  5. RIG: root > spine > head; spine > arm.{L,R}.{0,1,2}; root > leg.{F,B,L,R}.{0,1}; the nub rides the spine (static).
     Clips idle + walk = PLACEHOLDER written to the answered intent (walk = a root-leg SCUTTLE, arms nearly still).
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
import barkling_parts as MP  # noqa: E402

# =========================================================================== TUNABLE CONSTANTS
# (artist-facing names in the comments; sheet units = sheet px / 100; front -Y, floor z = 0)
UNIT = "barkling"
CHAR_ID = "tree_grunt"                # roster id (Conquest game/characters/roster/tree_grunt.tres) -- re-forge, same id
TIER = "crowd"                        # kept from the current unit (forge improved/barkling.json tier crowd [3000, 5000];
TRI_BUDGET = [3000, 5000]             #   Conquest barkling_forge.glb = 5000 tris, clips idle + walk) -- the brief: keep it
CELL_MAX_H, CELL_MAX_FP = 1.8, 1.9    # Conquest regular-cell ceilings -- REPORT ONLY (scale policy 2026-09-25)
GAME_HEIGHT_M = 2.44                  # in-game height (artist: "barkling 8 feet"), set at install by the import scale
SDF_STEP = 0.02                       # "surface finish": SDF sampling step of the bark shell (the bake high)
SDF_BAND = 0.26                       # > the largest smooth-union k (0.15) + 2 steps (BUILD_CONTRACT hazard)
BODY_TRIS = 2300                      # "body mesh detail": shell decimation target
MASK_STEP = 0.008                     # mask SDF step (its features are 0.07 wide)
MASK_BAND = 0.06
MASK_TRIS = 1150                      # "mask detail": mask decimation target (before the eye / mouth colour cuts)
# ---- trunk + stump head LOFT: (z, half width x [front view runs], front y, back y [side view runs], section exponent)
#   front runs: z 0.71-1.35 +-0.46-0.52, z 1.75 0.52, 1.91 0.57, 2.07 0.64, 2.15 0.70 (above: hidden by shoulders/arms),
#   head (mask outer) +-0.50 z 3.03-3.59 -> loft 0.46 + the mask layer; collar z 2.87 +-0.65, 2.95 +-0.58.
#   side runs: z 0.76-1.32 y -0.33..-0.35 / 0.41-0.43; 1.56 -0.41 / 0.49; 1.80 0.57; 2.04-2.60 back 0.61-0.63;
#   head back 0.60 / 0.55 / 0.49 / 0.43 / 0.37 / 0.29 at z 2.92 / 3.08 / 3.24 / 3.40 / 3.48 / 3.56; head FRONT = the
#   side silhouette (the nose bar: -0.49 z 3.0, -0.43 z 3.16, -0.37 z 3.32, -0.25 z 3.48) + MASK_OUT + BAR_H (the
#   mask face leans back toward the top, as drawn).
LOFT = [(0.40, 0.57, -0.45, 0.53, 2.2), (0.60, 0.52, -0.40, 0.48, 2.2), (0.75, 0.48, -0.35, 0.43, 2.2),
        (1.00, 0.46, -0.35, 0.40, 2.2), (1.25, 0.46, -0.34, 0.42, 2.2), (1.50, 0.47, -0.37, 0.47, 2.2),
        (1.75, 0.51, -0.39, 0.55, 2.2), (2.00, 0.59, -0.40, 0.61, 2.2), (2.20, 0.71, -0.39, 0.62, 2.3),
        (2.45, 0.71, -0.35, 0.63, 2.4), (2.60, 0.66, -0.33, 0.62, 2.5), (2.70, 0.61, -0.35, 0.62, 2.6),
        (2.80, 0.60, -0.33, 0.61, 3.0), (2.90, 0.57, -0.33, 0.59, 3.6), (3.00, 0.50, -0.31, 0.57, 4.0),
        (3.10, 0.49, -0.29, 0.55, 4.0), (3.25, 0.49, -0.23, 0.49, 4.0), (3.40, 0.49, -0.16, 0.42, 4.0),
        (3.50, 0.49, -0.09, 0.36, 4.0), (3.60, 0.47, -0.01, 0.28, 4.0), (3.75, 0.46, 0.06, 0.22, 4.0)]
# (fix pass: the head is 0.03 wider than the mask outline so bark shows round the narrower front-only mask; its front
#   sits 0.04 further back so the stronger brow / nose bars keep the sheet's side-view tips)
LOFT_Z = (0.40, 3.72)                 # "trunk base / head top": loft bottom (between the legs: arch tops z 0.40-0.43, runs
                                      #   y 614-617) and the flat stump top (front runs: head top z 3.59-3.60)
LOFT_K = (0.08, 0.04)                 # rounding of the base / of the crown edges
CROWN = (3.62, 0.15, 0.6)             # "stump crown": rim height, bowl depth at the centre (the bud sits in it), rim zone
                                      #   (share of the head radius where the spikes rise)
CROWN_COLOUR = (3.52, 0.75, 3.66)     # "crown colour": rim faces above z [0] and outside [1] of the head radius are mask
                                      #   orange, above z [2] the highlight (the spike tips)
CROWN_SPIKES = [(-1.05, 0.09, 0.16), (-0.35, 0.07, 0.14), (0.25, 0.10, 0.17), (0.95, 0.06, 0.15), (1.45, 0.08, 0.14)]
                                      # jagged rim points: (angle round the head from the side, rad: -pi/2 = front,
                                      #   +pi/2 = back; height; half width) -- mirrored left / right
GRAIN = (0.018, 11, 0.50)             # "bark grain": groove depth (normal detail only), grooves per side, sharpness
GRAIN_TWIST = (0.26, 0.08)            # "grain twist": slow + fast sway of the furrows round the trunk (rad, 0 on the
                                      #   front / back midlines so the left / right halves meet without a seam)
GRAIN_FAN = (0.70, 1.15, 2.35, 2.85)  # "grain fan" (artist 2026-12-15: the sheet's bark lines run at an angle, not straight
                                      #   down): peak lean (rad of trunk angle per unit height), waist z (lines leave it
                                      #   outward going up to the shoulders and down into the roots), fade start / end z
GRAIN_IRREG = (1.1, 0.6)              # "grain irregularity": furrow spacing wobble (2nd / 4th harmonic phase, rad)
KNOTS = [(0.45, 1.30, -1, 0.06), (0.30, 2.00, 1, 0.065), (0.20, 1.05, 1, 0.055)]
                                      # "bark knots": (|x|, z, -1 front / +1 back, ring radius) -- mirrored pairs
KNOT_DEPTH = 0.012                    # knot ring relief / centre dimple (normal detail) 
BARK_STREAK = 0.05                    # "bark streaks": per-face value variation along the grain (colour variation)
# ---- shoulders: lobes from the upper trunk up-out to the shoulder tops (front runs z 2.63-2.79 +-1.08-1.12, lobe
#   tops z 2.93 at x 0.85-0.95 (cols), gap to the head at z 2.87 x 0.65-0.76); side: inside the trunk depth
SHOULDER = ((0.38, 0.10, 2.40), 0.23, (0.92, 0.10, 2.73), 0.20)
SHOULDER_K = 0.12
SHOULDER_CUT = (0.14, 0.03)           # "knob end": the flat sawn end plane this far out along the axis past the end
                                      #   centre, its rounding (an angular bark knob, not a ball)
SHOULDER_GRAIN = (0.014, 5, 0.03)     # knob grain: groove depth, grooves round the axis, lump amplitude
# ---- root legs: name -> (plan origin (x, y), plan direction (x, y), stations [(plan distance, z, radius)])
#   L (front view): top edge z 0.68 x 0.9-1.0, 0.64 x 1.11, 0.55 x 1.27; outer edge x 1.36-1.38 z 0.28-0.43; inner
#   (under-arch) edge x 0.98 z 0.37, 1.06 z 0.31, 1.14 z 0.25; tip x ~1.17 on the floor (runs y 590-656).
#   F / B (side view): outer y -0.97 / +0.99 z 0.25-0.37, top edge y -0.65 z 0.61, -0.81 z 0.55, -0.89 z 0.49; inner
#   -0.71..-0.75 / +0.77..0.79 z 0.13-0.37; tips y -0.79 / +0.83 (runs y 589-656). L/R centred y -0.03 (side view:
#   the end-on leg y -0.21..0.11 at z 0.30-0.43); F/B centred x 0 (front view: end-on x -0.18..0.17).
LEGS = {"L": ((0.0, -0.03), (1.0, 0.0), [(0.15, 0.52, 0.19), (0.60, 0.49, 0.16), (0.95, 0.51, 0.175), (1.19, 0.38, 0.165),
                                         (1.24, 0.17, 0.10), (1.14, -0.01, 0.035)]),
        "F": ((0.0, 0.04), (0.0, -1.0), [(0.15, 0.52, 0.19), (0.50, 0.48, 0.155), (0.74, 0.45, 0.155), (0.87, 0.29, 0.135),
                                          (0.86, 0.12, 0.085), (0.78, -0.01, 0.03)]),
        "B": ((0.0, 0.04), (0.0, 1.0), [(0.15, 0.52, 0.19), (0.50, 0.48, 0.155), (0.73, 0.45, 0.15), (0.85, 0.29, 0.13),
                                         (0.84, 0.12, 0.085), (0.75, -0.01, 0.03)])}
# (fix pass: heavier roots, the tips curl in and end 0.01 under the floor -- the floor clamp flattens them ON z 0)
LEG_FLAT = 1.25                       # "root width": horizontal / vertical section ratio (end-on legs are 0.32-0.36
                                      #   wide, side-on 0.25-0.28 tall)
LEG_K = 0.12                          # legs -> trunk base blend ("splayed roots")
LEG_BEND = 3                          # the station index where leg bone .0 ends and .1 (the curled tip) starts
NUB = ((0.0, 0.04, 0.62), 0.19, (0.0, -0.02, 0.0), 0.07)   # "central nub": a short root under the trunk (hidden in
                                      #   both orthos behind the end-on legs, built per the binding reading)
# ---- MASK (orange carved face): a layer over the head loft, z from MASK_ZB to the head top, wrapping back to MASK_YCUT
MASK_OUT, MASK_IN = 0.06, 0.05        # "mask thickness": stands this far proud of the bark / buried this far
MASK_TOP = [(0.0, 3.44), (0.07, 3.43), (0.165, 3.41), (0.25, 3.45), (0.285, 3.60), (0.32, 3.55), (0.37, 3.63), (0.44, 3.56)]
BROW_HOLLOW = (0.165, 3.53, 0.085, 0.10, 0.035)   # "brow hollows" (v1.5): dark bark pockets above the brow either side
                                      #   of the nose bar (sheet (120, 77, 54)): centre |x|, centre z, half width, half
                                      #   height, depth carved into the head front behind the mask
                                      # "mask top edge" (|x|, z): jagged; low between the nose bar and the corners so the
                                      #   bark hollows show above the brow (face crop: dark y 290-305 at x 230-250)
MASK_HX = 0.43                        # "mask half width": front-only plate, bark shows round it (head 0.49)
MASK_YCUT = -0.12                     # its back edge on the head sides
MASK_ZB = (2.68, 0.55)                # bottom edge z = a + b x^2 (front: the chin z 2.70-2.72 centre, 2.80 at the sides)
# ---- carved face (v1.4, artist: "why is the face much more simple"): sheet face crop x 191-321 y 262-392 measured
BAR_H = (0.125, 0.085)                # nose bridge relief off the plate (base, top)
BROW = (3.34, 0.41, 0.05, 0.064, 0.13, 0.042)   # "brow arms" (v1.5: longer, slimmer rounded logs): z centre, half width,
                                      #   half height at the centre / flared at the ends, relief, log rounding
NOSE = (0.062, 0.135, 2.965, 3.10, 3.62)   # "nose": bridge half width, nostril-wing half width (base x 245-270), bottom
                                      #   z (y 360), z where the wings start to flare, top z (up to the crown)
NOSE_WING_DROP = 0.75                 # relief lost per unit |x| outside the bridge (the wings sit lower than the ridge)
BEVEL = 0.028                         # "carving bevel": rounding of every carved relief edge (no flat boxes)
CROSS_K = 0.035                       # brow <-> nose (and nose <-> moustache) fillet: one continuous carved T
ARCH = (0.25, 2.79, 0.115, 0.05, 0.09, 0.95, 0.08)   # "moustache" (v1.5: a smooth arch, wide rounded feet inside
                                      #   the mask): half width, feet z, rise (top z 2.905 under the nose base), band half
                                      #   thickness at the top, relief, squareness (1 = half ellipse), half thickness at
                                      #   the feet (flared)
EYE = (0.228, 3.272, 0.172, 0.13, 3.272, 0.052, 0.018, 0.022)   # "eye sockets" (v1.5: carved hollows): centre |x|,
                                      #   centre z (= flat top), half width, half height, top clip z, recess depth at the
                                      #   top (under the brow) / at the bottom, rim bevel
MOUTH = (0.17, 2.72, 2.835, 0.035, 0.024, 0.02)   # "mouth" (v1.5: a shallow carved dip in brown wood, not a
                                      #   hole): half width, bottom z, top z, corner rounding, recess depth, rim bevel
CHEEK = ((0.255, 3.04), (0.12, 0.10), 0.016)   # "cheek planes": centre (|x|, z), half extents, rise (a flat carved pad)
CREASES = [((0.125, 2.995), (0.315, 2.83)), ((0.37, 3.24), (0.385, 2.96)), ((0.32, 3.12), (0.335, 2.92)),
           ((0.33, 3.55), (0.345, 3.40)), ((0.40, 3.50), (0.41, 3.30))]
                                      # "carved lines" (|x|, z) segments: the nostril -> cheek crease, wrinkles on the
                                      #   mask sides (mirrored)
CREASE = (0.022, 0.014)               # crease half width, depth (V-cut)
MASK_GRAIN = (0.007, 3.6, 0.14, 0.006)   # "mask planks" (v1.5): groove depth, planks per side, groove width (share
                                      #   of a plank), plank facet tilt -- broad irregular plank planes, sparse strokes
MASK_KU, MASK_KS = 0.015, 0.008       # feature smooth-union / smooth-subtraction radii
MASK_HI = (0.06, 0.85)                # "ridge top faces": standing more than [0] off the plate AND facing out (normal .
                                      #   head normal > [1]) -> the slightly lighter top face of the carved relief
FEATURE_RIM = 0.012                   # the dark eye / mouth regions = every mask face whose centre lies inside the recess
                                      #   (outline + 0.004) and this far below the mask surface: floor + walls, so the
                                      #   colour edge IS the recess rim (existing edges; no iso-cut on the smax edge)
# ---- arms (closed tapered branch tubes, +X built, mirrored): stations (x, y, z, radius)
#   front: upper arm x 0.74-0.98 z 1.99-2.15 (runs), elbow underside z 1.72-1.78 at x 0.85-0.95 (cols), forearm out to
#   the fork x ~1.5 (cols: the twig gap opens at x 1.50, z 1.73-1.77); side: elbow y ~-0.12 z ~1.8, the forearm forward
#   to the fork y ~-0.6 (cols y -0.45..-0.80 z 1.58-2.00).
ARM = [(0.80, 0.06, 2.50, 0.13), (0.86, 0.02, 2.22, 0.12), (0.875, -0.05, 1.99, 0.115), (0.90, -0.14, 1.84, 0.125),
       (1.04, -0.30, 1.79, 0.145), (1.22, -0.45, 1.77, 0.15), (1.36, -0.56, 1.75, 0.155)]
ARM_ELBOW, ARM_FORK = 3, 6            # station indices of the elbow / the fork
ARM_SIDES = 7
# "twig claws": THREE per arm (binding reading; the front + side views show two leaf tips, the third points forward
#   between them): base, Bezier control, tip. Front tips: upper x 2.15-2.26 z ~2.03, lower x 1.9-2.04 z 1.44-1.49
#   (cols); side tips: upper y -1.07 z 1.9, lower y -1.25 z 1.41-1.46 (cols).
TWIGS = {"upper": ((1.36, -0.55, 1.82), (1.78, -0.82, 1.94), (2.21, -1.06, 1.96), 1.0),
         "middle": ((1.36, -0.57, 1.74), (1.58, -0.90, 1.62), (1.74, -1.19, 1.52), 0.75),   # points forward: the sheet
                                      #   front draws two leaves per hand, the third shows only in the side view
         "lower": ((1.36, -0.57, 1.70), (1.62, -0.92, 1.52), (1.93, -1.24, 1.44), 1.05)}   # + radius scale
TWIG_PROF = [(0.0, 0.13), (0.18, 0.115), (0.34, 0.115), (0.46, 0.125), (0.60, 0.135), (0.75, 0.12), (0.88, 0.08),
             (0.96, 0.035), (1.0, 0.0)]              # "leaf buds": (share of the twig, radius): a thick twig swelling into a pointed bud
                                      #   (front cols: the upper twig r 0.11 at x 1.5, 0.14 at x 1.8 (z 1.83-2.11), 0.065
                                      #   at x 2.1; the lower r 0.15 at x 1.5, 0.12 at 1.7, 0.09 at 1.8)
LEAF_FADE = (0.36, 0.46)              # branch -> leaf colour fade band (share of the twig; front: green from x ~1.68)
TWIG_SIDES = 6
# ---- leaf bud on the head top (front: x -0.14..0.19 z 3.67, tip z 3.91; side: y -0.13..0.24 z 3.64, tip y ~0.08)
BUD_BASE = (0.0, 0.08, 3.40)
BUD_AXIS = (0.0, 0.05, 1.0)
BUD_PROF = [(0.0, 0.0), (0.10, 0.05), (0.155, 0.20), (0.15, 0.31), (0.11, 0.40), (0.055, 0.47), (0.0, 0.52)]
BUD_SIDES = 8
# ---- bake
BAKE_RES = (1024, 512)                # normal, AO texture sizes (crowd tier)
AO_DIST, AO_SAMPLES = 0.30, 64        # "AO reach / smoothness" (batch lesson 2026-12-15: reach 10 mottled crevices)
# ---- rig + clips (PLACEHOLDER written to the answered intent: scuttle on the root legs, arms still). 24 fps.
OWN_BLEND = 0.05                      # shell weights: ownership blends over +- this
NECK_Z = (2.72, 2.92)                 # trunk -> head weight blend (the mask's chin)
LEG_BLEND = 0.10                      # leg .0 -> .1 blend half length (arc) round the bend
ARM_BLEND = 0.10                      # arm joint blend half length (arc)
IDLE_N = 96                           # "idle loop": 4 s
IDLE_BOB = 0.012                      # trunk lift (units, up only, 2 cyc): breathing
IDLE_SWAY = 1.0                       # trunk sway deg (1 cyc)
IDLE_HEAD = 1.5                       # head nod deg (2 cyc)
IDLE_ARM = (2.5, 3.0)                 # arm drift deg (upper, fore) (1 cyc)
IDLE_LEG = 1.2                        # root flex deg (per-leg phase)
WALK_N = 36                           # "walk loop": 1.5 s, 2 scuttle cycles
WALK_PAIRS = {"F": 0, "B": 0, "L": 1, "R": 1}   # diagonally opposite roots step together (front+back / left+right)
WALK_LIFT = 16.0                      # root lift deg in its swing half
WALK_SWING = 12.0                     # left / right roots swing fore-aft deg
WALK_BOB = 0.025                      # trunk bob (units, 4 per loop: each pair's stance)
WALK_ROLL = 2.0                       # trunk roll deg toward the planted pair
WALK_ARM = 2.0                        # arms nearly still: a small lagging sway deg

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
          "design/reference/barkling-character-sheet.png (Astra barkling-v1, artist-approved)", "tier": TIER,
          "tri_budget": TRI_BUDGET, "units": "sheet units: 1 unit = 100 px of the reference sheet; floor z = 0",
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


def bm_arrays(bm):
    bm.verts.index_update(); bm.faces.index_update()
    return np.array([v.co[:] for v in bm.verts]), [[v.index for v in f.verts] for f in bm.faces]


def decimate(HV, HF, target):
    """deterministic collapse decimation of a polygonised high -> (LV, LF, specks)"""
    tmp = new_obj("dec_src", HV, HF)
    dm = tmp.modifiers.new("dec", "DECIMATE"); dm.decimate_type = "COLLAPSE"; dm.use_collapse_triangulate = True
    dm.ratio = min(1.0, target / len(HF))
    LV, LF = evaluated_arrays(tmp)
    me_ = tmp.data
    bpy.data.objects.remove(tmp, do_unlink=True); bpy.data.meshes.remove(me_)
    return keep_islands(LV, LF, 0.01)


def dev_stats(HV, HF, LV, LF):
    bvh_hi = BVHTree.FromPolygons(HV.tolist(), HF)
    dev = np.array([bvh_hi.find_nearest(Vector(p))[3] for p in LV])
    bvh_lo = BVHTree.FromPolygons(LV.tolist(), LF)
    hs = np.arange(0, len(HV), max(1, len(HV) // 20000))
    dev2 = np.array([bvh_lo.find_nearest(Vector(HV[i]))[3] for i in hs])
    return {"low_to_high": {"mean": round(float(dev.mean()), 5), "p99": round(float(np.percentile(dev, 99)), 5),
                            "max": round(float(dev.max()), 5)},
            "high_to_low_sampled": {"p99": round(float(np.percentile(dev2, 99)), 5), "max": round(float(dev2.max()), 5)},
            "bbox_high": [HV.min(0).round(4).tolist(), HV.max(0).round(4).tolist()],
            "bbox_low": [LV.min(0).round(4).tolist(), LV.max(0).round(4).tolist()]}


for o in list(bpy.data.objects):                 # factory scene: cube, camera, light never reach the outputs
    bpy.data.objects.remove(o, do_unlink=True)
for m in list(bpy.data.meshes):
    bpy.data.meshes.remove(m)

# =========================================================================== 1. bark shell SDF
t_sdf = time.time()
LT = np.array(LOFT, float)


def pchip(xk, yk, x):
    """monotone cubic (Fritsch-Carlson) through the loft stations: no slope breaks between stations, so the flat-shaded
    low has no horizontal light / dark rings where linear interpolation creased the surface (fix pass: the chest band)"""
    xk = np.asarray(xk, float); yk = np.asarray(yk, float); x = np.clip(np.asarray(x, float), xk[0], xk[-1])
    h = np.diff(xk); dl = np.diff(yk) / h
    m = np.zeros_like(yk)
    for i in range(1, len(xk) - 1):
        if dl[i - 1] * dl[i] > 0:
            w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]
            m[i] = (w1 + w2) / (w1 / dl[i - 1] + w2 / dl[i])
    m[0], m[-1] = dl[0], dl[-1]
    i = np.clip(np.searchsorted(xk, x) - 1, 0, len(h) - 1)
    t = (x - xk[i]) / h[i]
    h00 = (1 + 2 * t) * (1 - t) ** 2; h10 = t * (1 - t) ** 2; h01 = t * t * (3 - 2 * t); h11 = t * t * (t - 1)
    return h00 * yk[i] + h10 * h[i] * m[i] + h01 * yk[i + 1] + h11 * h[i] * m[i + 1]


def loft_params(z):
    z = np.asarray(z, float)
    ax = pchip(LT[:, 0], LT[:, 1], z); yf = pchip(LT[:, 0], LT[:, 2], z); yb = pchip(LT[:, 0], LT[:, 3], z)
    n = pchip(LT[:, 0], LT[:, 4], z)
    return ax, 0.5 * (yf + yb), 0.5 * (yb - yf), n


def sd_loft0(P):
    """the trunk + stump-head loft without grain (also the mask's reference surface)"""
    ax, yc, by, n = loft_params(P[:, 2])
    qx = np.abs(P[:, 0]) / ax; qy = np.abs(P[:, 1] - yc) / by
    q = (qx ** n + qy ** n) ** (1.0 / n)
    d = (q - 1.0) * np.minimum(ax, by)
    d = SD.smax(d, LOFT_Z[0] - P[:, 2], LOFT_K[0])
    return SD.smax(d, 0.85 * (P[:, 2] - crown_z(P, q)), LOFT_K[1])


def crown_z(P, q):
    """the jagged stump top: a bowl (the bud sits in it) rising to a rim of mirrored bark points"""
    _, yc, _, _ = loft_params(np.minimum(P[:, 2], LOFT_Z[1]))
    phi = np.arctan2(P[:, 1] - yc, np.abs(P[:, 0]))
    qq = np.minimum(q, 1.0)
    z = CROWN[0] - CROWN[1] * (1.0 - qq ** 2)
    sp = np.zeros(len(P))
    for a, hgt, w in CROWN_SPIKES:
        sp = np.maximum(sp, hgt * np.clip(1.0 - np.abs(phi - a) / w, 0.0, 1.0))
    return z + sp * smoothstep(CROWN[2], 1.0, qq)


_FAN_Z = np.linspace(-1.0, 5.0, 1201)
_FAN_S = GRAIN_FAN[0] * np.tanh((_FAN_Z - GRAIN_FAN[1]) / 0.15) * (1.0 - smoothstep(GRAIN_FAN[2], GRAIN_FAN[3], _FAN_Z))
_FAN_F = -np.concatenate([[0.0], np.cumsum(0.5 * (_FAN_S[1:] + _FAN_S[:-1]) * np.diff(_FAN_Z))])
_FAN_F -= np.interp(GRAIN_FAN[1], _FAN_Z, _FAN_F)


def grain_phase(P, N):
    """irregular, gently twisting furrow phase round the trunk; mirror-symmetric (a function of |x|) and seamless on the
    front / back midlines (every term's slope vanishes at th = +-pi/2)"""
    z = P[:, 2]
    _, yc, _, _ = loft_params(z)
    th = np.arctan2(P[:, 1] - yc, np.abs(P[:, 0]))
    tw = np.cos(th) * np.interp(z, _FAN_Z, _FAN_F) + np.cos(th) ** 2 * (GRAIN_TWIST[0] * np.sin(1.3 * z + 0.4) + GRAIN_TWIST[1] * np.sin(3.4 * z + 1.1))
    irr = (GRAIN_IRREG[0] * np.sin(2.0 * th) * (0.6 + 0.4 * np.sin(2.3 * z + 0.7))
           + GRAIN_IRREG[1] * np.sin(4.0 * th) * np.cos(1.7 * z + 0.3))
    return 2.0 * N * (th + tw) + irr, th


def knot_field(P):
    """bark knots: a raised ring round a dimple (-1 ring .. +1 dimple), mirrored pairs on the trunk surface"""
    out = np.zeros(len(P))
    for kx, kz, side, kr in KNOTS:
        ax, yc, by, n = loft_params(np.array([kz]))
        qy = (1.0 - min(kx / ax[0], 0.98) ** n[0]) ** (1.0 / n[0])
        c = np.array([kx, yc[0] + side * by[0] * qy, kz])
        r = np.linalg.norm(np.stack([np.abs(P[:, 0]), P[:, 1], P[:, 2]], 1) - c, axis=1)
        out += 0.9 * np.exp(-(r / (0.55 * kr)) ** 2) - np.exp(-((r - kr) / (0.4 * kr)) ** 2)
    return out


def grain(P):
    """0..1 bark-groove field: irregular furrows (varying spacing and width) that twist gently with height, faded out
    at the roots"""
    ph, th = grain_phase(P, GRAIN[1])
    sharp = GRAIN[2] + 0.22 * np.sin(2.9 * P[:, 2] + 2.5 * np.sin(th))
    return smoothstep(sharp, 1.0, np.cos(ph)) * smoothstep(0.55, 0.85, P[:, 2])


def brow_hollow(P):
    """the two bark pockets above the brow (behind the mask's top dip): >0 inside"""
    hx_, hz_, w_, h_, dep = BROW_HOLLOW
    r = np.hypot((np.abs(P[:, 0]) - hx_) / w_, (P[:, 2] - hz_) / h_)
    return dep * smoothstep(1.0, 0.45, r) * (P[:, 1] < 0.0)


def sd_loft(P):
    return sd_loft0(P) + GRAIN[0] * grain(P) + KNOT_DEPTH * knot_field(P) + brow_hollow(P)


def sd_shoulder(P, sg):
    """an angular bark knob: a round cone up-out from the upper trunk, its end SAWN flat (a cut branch), lumpy and
    grained along its axis; built on the +X side and mirrored (evaluated on x * sg)"""
    a, ra, b, rb = SHOULDER
    a = np.array(a); b = np.array(b)
    Q = P * np.array([sg, 1.0, 1.0])
    d = SD.sd_round_cone(Q, a, b, ra, rb)
    ax_ = unit(b - a)
    d = SD.smax(d, (Q - b) @ ax_ - SHOULDER_CUT[0], SHOULDER_CUT[1])
    e1 = unit(np.cross(ax_, [0.0, 1.0, 0.0])); e2 = np.cross(ax_, e1)
    R_ = Q - a
    psi = np.arctan2(R_ @ e2, R_ @ e1)
    u = np.clip((R_ @ ax_) / np.linalg.norm(b - a), 0.0, 1.2)
    gr = smoothstep(0.45, 1.0, np.cos(SHOULDER_GRAIN[1] * psi + 0.9 * np.sin(2.0 * psi) + 1.4 * u))
    lump = np.cos(3.0 * psi + 2.2 * u + 0.6) * smoothstep(0.2, 0.7, u)
    return d + SHOULDER_GRAIN[0] * gr - SHOULDER_GRAIN[2] * lump


def leg_def(name):
    """-> plan origin, plan dir, horizontal perpendicular, stations (n, 3) (plan distance, 0, z), radii"""
    key = "L" if name in ("L", "R") else name
    (ox, oy), (dx, dy), st = LEGS[key]
    if name == "R":
        dx = -dx
    o = np.array([ox, oy]); d = np.array([dx, dy], float); h = np.array([-d[1], d[0]])
    S = np.array([(s, 0.0, z) for s, z, r in st]); R = np.array([r for s, z, r in st])
    return o, d, h, S, R


def leg_world(name):
    o, d, h, S, R = leg_def(name)
    return np.array([[o[0] + d[0] * s, o[1] + d[1] * s, z] for s, _, z in S]), R


def sd_leg(P, name):
    o, d, h, S, R = leg_def(name)
    rel = P[:, :2] - o
    Q = np.stack([rel @ d, (rel @ h) / LEG_FLAT, P[:, 2]], 1)
    out = np.full(len(P), 1e9)
    for k in range(len(S) - 1):
        out = np.minimum(out, SD.sd_round_cone(Q, S[k], S[k + 1], R[k], R[k + 1]))
    return out


def sd_nub(P):
    a, ra, b, rb = NUB
    return SD.sd_round_cone(P, np.array(a), np.array(b), ra, rb)


PART_SDF = {"loft": sd_loft, "shoulder.L": lambda P: sd_shoulder(P, 1.0), "shoulder.R": lambda P: sd_shoulder(P, -1.0),
            "leg.F": lambda P: sd_leg(P, "F"), "leg.B": lambda P: sd_leg(P, "B"), "leg.L": lambda P: sd_leg(P, "L"),
            "leg.R": lambda P: sd_leg(P, "R"), "nub": sd_nub}
GROUPS = list(PART_SDF)
LEG_NAMES = ["F", "B", "L", "R"]


def sd_body(P):
    d = sd_loft(P)
    for sg in (1.0, -1.0):
        d = SD.smin(d, sd_shoulder(P, sg), SHOULDER_K)
    for ln in LEG_NAMES:
        d = SD.smin(d, sd_leg(P, ln), LEG_K)
    return SD.smin(d, sd_nub(P), LEG_K)


g = SD.Grid(np.array([-1.45, -1.05, -0.02]), np.array([1.45, 1.05, LOFT_Z[1] + 0.08]), SDF_STEP, SDF_BAND)
g.apply(sd_loft, np.array([-LT[:, 1].max(), LT[:, 2].min(), LOFT_Z[0]]), np.array([LT[:, 1].max(), LT[:, 3].max(), LOFT_Z[1]]), 0.0)
for sg in (1.0, -1.0):
    a_, ra_, b_, rb_ = SHOULDER
    pa_, pb_ = np.array(a_) * [sg, 1, 1], np.array(b_) * [sg, 1, 1]
    g.apply(PART_SDF["shoulder." + ("L" if sg > 0 else "R")], np.minimum(pa_, pb_) - ra_, np.maximum(pa_, pb_) + ra_, SHOULDER_K)
for ln in LEG_NAMES:
    W_, R_ = leg_world(ln)
    rx = R_.max() * LEG_FLAT
    g.apply(PART_SDF["leg." + ln], W_.min(0) - rx, W_.max(0) + rx, LEG_K)
g.apply(sd_nub, np.array(NUB[0]) - [NUB[1], NUB[1] + 0.06, 0.7], np.array(NUB[0]) + NUB[1], LEG_K)
g.floor(0.0)
HV, HF = SD.polygonise(g)
HF = [list(map(int, f)) for f in HF]
HV, HF, crumbs = keep_islands(HV, HF, 0.02)
report["sdf"] = {"step": SDF_STEP, "band": SDF_BAND, "grid": g.n.tolist(), "ops": g.ops, "high_tris": len(HF),
                 "high_verts": len(HV), "crumbs": crumbs, "seconds": round(time.time() - t_sdf, 1)}
print("SDF", json.dumps(report["sdf"]))

# =========================================================================== 2. low shell: collapse decimation
t = time.time()
LV, LF, specks = decimate(HV, HF, BODY_TRIS)
report["retopo"] = {"method": "SDF marching tetrahedra (step %.3f) -> collapse decimation (deterministic)" % SDF_STEP,
                    "decimated_tris": tri_count_F(LF), "specks": specks, **dev_stats(HV, HF, LV, LF),
                    "seconds": round(time.time() - t, 1)}
print("RETOPO", json.dumps(report["retopo"]))
CV, CF = LV, LF
_FC = np.array([np.mean(CV[f], 0) for f in CF])
_ph3, _ = grain_phase(_FC, 3)
_gr = 0.65 * np.cos(_ph3 + 0.8) + 0.35 * np.cos(0.5 * _ph3 + 2.0 * np.sin(1.1 * _FC[:, 2]))
_kn = np.clip(knot_field(_FC), 0.0, 1.0)
SHELL_SHADE = (1.0 + BARK_STREAK * _gr * smoothstep(0.55, 0.85, _FC[:, 2]) - 0.06 * grain(_FC)) * (1.0 - 0.18 * _kn)
shell_reg = np.full(len(CF), "bark", dtype=object)
# the jagged stump crown is carved face wood (sheet: the orange points above the brow): rim faces above CROWN_COLOUR[0]
#   take the mask orange, the spike tips the highlight; the bowl inside (the dark hollows) + the head sides stay bark
_axc, _ycc, _byc, _nc = loft_params(_FC[:, 2])
_qc = ((np.abs(_FC[:, 0]) / _axc) ** _nc + (np.abs(_FC[:, 1] - _ycc) / _byc) ** _nc) ** (1.0 / _nc)
_rim = (_FC[:, 2] > CROWN_COLOUR[0]) & (_qc > CROWN_COLOUR[1]) & (_FC[:, 1] < _ycc)   # front half (side view: bark behind)
_rim &= ~((np.abs(_FC[:, 0]) > 0.05) & (np.abs(_FC[:, 0]) < 0.27) & (_FC[:, 1] < _ycc - 0.2))   # the brow hollows stay bark
shell_reg[_rim] = "mask"
shell_reg[_rim & (_FC[:, 2] > CROWN_COLOUR[2])] = "mask_hi"
report["crown_regions"] = {"mask_faces": int((shell_reg == "mask").sum()), "mask_hi_faces": int((shell_reg == "mask_hi").sum())}
shell_reg = list(shell_reg)


# =========================================================================== 3. mask SDF (closed carved part)
def box2(x, z, cx, cz, hx, hz, r):
    qx = np.abs(x - cx) - (hx - r); qz = np.abs(z - cz) - (hz - r)
    return np.hypot(np.maximum(qx, 0), np.maximum(qz, 0)) + np.minimum(np.maximum(qx, qz), 0) - r


_ta = np.linspace(-0.5 * math.pi, 0.5 * math.pi, 33)
ARCH_PTS = np.stack([ARCH[0] * np.sign(np.sin(_ta)) * np.abs(np.sin(_ta)) ** ARCH[5],
                     ARCH[1] + ARCH[2] * np.abs(np.cos(_ta)) ** ARCH[5]], 1)


def seg_dist(x, z, pts):
    Q = np.stack([x, z], 1)
    d = np.full(len(x), 1e9)
    for a, b in zip(pts[:-1], pts[1:]):
        a = np.asarray(a, float); b = np.asarray(b, float); ab = b - a
        tt = np.clip(((Q - a) @ ab) / float(ab @ ab), 0, 1)
        d = np.minimum(d, np.linalg.norm(Q - (a + tt[:, None] * ab), axis=1))
    return d


def arch2(x, z):
    th = ARCH[3] + (ARCH[6] - ARCH[3]) * smoothstep(ARCH[1] + ARCH[2], ARCH[1], z)
    return seg_dist(x, z, ARCH_PTS) - th


def rbox(qx, qz, r):
    qx = qx + r; qz = qz + r
    return np.hypot(np.maximum(qx, 0), np.maximum(qz, 0)) + np.minimum(np.maximum(qx, qz), 0) - r


def rext(a2, dh, r):
    """a 2D outline (a2) extruded up to a relief height (dh <= 0 under the top), every top edge rounded by r"""
    return rbox(a2, dh, r)


def brow2(x, z):
    hz = BROW[2] + (BROW[3] - BROW[2]) * smoothstep(0.12, BROW[1], np.abs(x))
    return rbox(np.abs(x) - BROW[1], np.abs(z - BROW[0]) - hz, 0.9 * BROW[3])


def nose_hx(z):
    return NOSE[0] + (NOSE[1] - NOSE[0]) * smoothstep(NOSE[3], NOSE[2] + 0.015, z)


def nose2(x, z):
    zc = 0.5 * (NOSE[2] + NOSE[4]); hz = 0.5 * (NOSE[4] - NOSE[2])
    return rbox(np.abs(x) - nose_hx(z), np.abs(z - zc) - hz, 0.025)


def eye2(x, z):
    ex, ez, ehx, ehz, etop = EYE[:5]
    e = (np.hypot((np.abs(x) - ex) / ehx, (z - ez) / ehz) - 1.0) * min(ehx, ehz)
    return np.maximum(e, z - etop)


def mouth2(x, z):
    hx, zb, zt, r = MOUTH[:4]
    return box2(x, z, 0.0, 0.5 * (zb + zt), hx, 0.5 * (zt - zb), r)


def mask_top(x):
    return np.interp(np.abs(x), [a for a, _ in MASK_TOP], [b for _, b in MASK_TOP])


def nose_h(z):
    return BAR_H[0] + (BAR_H[1] - BAR_H[0]) * np.clip((z - NOSE[2]) / (3.60 - NOSE[2]), 0, 1)


def plate_relief(x, z):
    """the plate's own carving (>0 raises): cheek pads, V-cut creases / wrinkles, fine vertical wood grain"""
    ax_ = np.abs(x)
    (cx, cz), (hx, hz), rise = CHEEK
    pad = rise * smoothstep(1.0, 0.55, np.hypot((ax_ - cx) / hx, (z - cz) / hz))
    cr = np.full(len(x), 1e9)
    for a, b in CREASES:
        cr = np.minimum(cr, seg_dist(ax_, z, [a, b]))
    vcut = CREASE[1] * np.clip(1.0 - cr / CREASE[0], 0.0, 1.0)
    u = MASK_GRAIN[1] * ax_ / MASK_HX + 0.35 * np.sin(4.3 * z + 1.1 + 5.0 * ax_) + 0.15 * np.sin(9.0 * z + 0.4)
    fr = u - np.floor(u)
    gr = MASK_GRAIN[0] * smoothstep(MASK_GRAIN[2], 0.0, np.minimum(fr, 1.0 - fr))
    facet = MASK_GRAIN[3] * (fr - 0.5) * np.cos(2.7 * np.floor(u) + 0.6)
    return pad - vcut - gr + facet


def sd_mask(P):
    x, y, z = P[:, 0], P[:, 1], P[:, 2]
    d0 = sd_loft0(P)
    inner = -(d0 + MASK_IN)
    m = np.maximum(d0 - MASK_OUT - plate_relief(x, z), inner)
    m = np.maximum(m, y - MASK_YCUT)
    m = np.maximum(m, (MASK_ZB[0] + MASK_ZB[1] * x * x) - z)
    m = np.maximum(m, z - mask_top(x))
    m = np.maximum(m, np.abs(x) - MASK_HX)
    # the carved T (brow arms + nose with flared wings) and the drooping moustache, bevelled, filleted into one piece
    brow = rext(brow2(x, z), d0 - (MASK_OUT + BROW[4]), BROW[5])
    nh = nose_h(z) - NOSE_WING_DROP * np.maximum(np.abs(x) - NOSE[0], 0.0)
    nose = rext(nose2(x, z), d0 - (MASK_OUT + nh), BEVEL)
    arch = rext(arch2(x, z), d0 - (MASK_OUT + ARCH[4]), BEVEL)
    arch = np.maximum(arch, (MASK_ZB[0] + MASK_ZB[1] * x * x + 0.01) - z)   # the feet stay inside the mask outline
    feat = SD.smin(SD.smin(brow, nose, CROSS_K), arch, CROSS_K)
    feat = np.maximum(np.maximum(feat, inner), np.maximum(y - MASK_YCUT, z - NOSE[4]))
    m = SD.smin(m, feat, MASK_KU)
    # recesses: the half-moon eye sockets and the mouth opening (floors stay ABOVE the bark: depth < MASK_OUT)
    edep = EYE[6] + (EYE[5] - EYE[6]) * smoothstep(EYE[1] - EYE[3], EYE[1], z)   # deep under the brow, shallow below
    ve = np.maximum(eye2(x, z), (MASK_OUT - edep) - d0)
    vm = np.maximum(mouth2(x, z), (MASK_OUT - MOUTH[4]) - d0)
    m = SD.smax(m, -ve, EYE[7])
    return SD.smax(m, -vm, MOUTH[5])


t = time.time()
_mlo = np.array([-0.62, LT[:, 2].min() - 0.15, MASK_ZB[0] - 0.05])
_mhi = np.array([0.62, MASK_YCUT + 0.02, 3.72])
gm = SD.Grid(_mlo, _mhi, MASK_STEP, MASK_BAND)
gm.apply(sd_mask, _mlo, _mhi, 0.0)
MHV, MHF = SD.polygonise(gm)
MHF = [list(map(int, f)) for f in MHF]
MHV, MHF, mcrumbs = keep_islands(MHV, MHF, 0.02)
MLV, MLF, mspecks = decimate(MHV, MHF, MASK_TRIS)
report["mask_sdf"] = {"step": MASK_STEP, "band": MASK_BAND, "grid": gm.n.tolist(), "high_tris": len(MHF),
                      "crumbs": mcrumbs, "decimated_tris": tri_count_F(MLF), "specks": mspecks,
                      **dev_stats(MHV, MHF, MLV, MLF), "seconds": round(time.time() - t, 1)}
print("MASK", json.dumps(report["mask_sdf"]))


t = time.time()
MCV, MCF = MLV, MLF
_MFC = np.array([np.mean(MCV[f], 0) for f in MCF])
_below = (sd_loft0(_MFC) < MASK_OUT - FEATURE_RIM) & (_MFC[:, 1] < -0.20)
mask_reg = np.full(len(MCF), "mask", dtype=object)
mask_reg[_below & (eye2(_MFC[:, 0], _MFC[:, 2]) < 0.004)] = "eye"
mask_reg[_below & (mouth2(_MFC[:, 0], _MFC[:, 2]) < 0.004)] = "mouth"
_mn = np.cross(MCV[np.array([f[1] for f in MCF])] - MCV[np.array([f[0] for f in MCF])],
               MCV[np.array([f[2] for f in MCF])] - MCV[np.array([f[0] for f in MCF])])
_mn /= np.maximum(np.linalg.norm(_mn, axis=1, keepdims=True), 1e-12)
_eps = 1e-3
_gd = np.stack([(sd_loft0(_MFC + _eps * e_) - sd_loft0(_MFC - _eps * e_)) for e_ in np.eye(3)], 1)
_gd /= np.maximum(np.linalg.norm(_gd, axis=1, keepdims=True), 1e-12)
_top = (sd_loft0(_MFC) > MASK_OUT + MASK_HI[0]) & (np.sum(_mn * _gd, 1) > MASK_HI[1])
mask_reg[(mask_reg == "mask") & _top] = "mask_hi"   # the carved relief's top faces (slightly lighter)
report["mask_regions"] = {"rule": "face classification (no iso-cut): recess floor + walls -> eye / mouth; the colour edge "
                                  "is the recess rim", "eye_faces": int((mask_reg == "eye").sum()),
                          "mouth_faces": int((mask_reg == "mouth").sum()),
                          "ridge_highlight_faces": int((mask_reg == "mask_hi").sum()), "seconds": round(time.time() - t, 1)}


# =========================================================================== 4. parts (low + the dense bake twin)
def arm_curve():
    return np.array([a[:3] for a in ARM]), np.array([a[3] for a in ARM])


def build_parts(dense):
    """every closed part, LOW (dense False) or its HIGH bake twin (dense True); same names, same order."""
    out = []

    def add(name, V, F, R, bone=None, chain=None, mirror=True):
        p = MP.Part(name + (".L" if mirror else ""), V, F, R, bone=bone)
        p.chain = chain
        out.append(p)
        if mirror:
            Vm, Fm = MP.mirror_x(V, F)
            q = MP.Part(name + ".R", Vm, Fm, R, bone=None if bone is None else bone.replace(".L", ".R"))
            q.chain = None if chain is None else (chain[0].replace(".L", ".R"), chain[1])
            out.append(q)

    # ---- arm: tapered branch tube shoulder -> elbow -> fork (vertex arc length kept for the chain weights)
    C, Rr = arm_curve()
    V, F, R, S = MP.curve_tube(C, Rr, ["branch"] * len(C), dense, sides=ARM_SIDES, dense_sides=18, ref=(0.0, 0.0, 1.0),
                               base_cap=0.7)
    add("arm", V, F, R, chain=("arm.L", S))
    # ---- three twig claws per arm: branch neck -> fade -> pointed leaf bud
    def reg_at(u):
        return "branch" if u <= LEAF_FADE[0] else ("leaf_fade" if u <= LEAF_FADE[1] else "leaf")
    for tn in sorted(TWIGS):
        b_, c_, t_, sc_ = TWIGS[tn]
        V, F, R, _ = MP.twig(b_, c_, t_, [(u_, r_ * sc_) for u_, r_ in TWIG_PROF], reg_at, dense, sides=TWIG_SIDES)
        add("twig." + tn, V, F, R, bone="arm.L.2")
    # ---- leaf bud on the head top
    prof = BUD_PROF
    if dense:
        h_ = np.linspace(0.0, BUD_PROF[-1][1], 15)
        r_ = np.interp(h_, [p[1] for p in BUD_PROF], [p[0] for p in BUD_PROF])
        prof = list(zip(r_, h_))
    V, F, R = MP.lathe(prof, ["leaf"] * (len(prof) - 1), 20 if dense else BUD_SIDES, BUD_BASE, BUD_AXIS,
                       up_hint=(1.0, 0.0, 0.0), phase=math.pi / (20 if dense else BUD_SIDES))
    add("bud", V, F, R, bone="head", mirror=False)
    return out


PARTS = build_parts(False)
PARTS_HI = build_parts(True)
assert [p.name for p in PARTS] == [p.name for p in PARTS_HI]
MIRRORED = [(p.name, p.name[:-2] + ".R") for p in PARTS if p.name.endswith(".L")]

# =========================================================================== 5. assemble + centre
ISL = ([("shell", CV, CF, shell_reg, None), ("mask", MCV, MCF, list(mask_reg), None)]
       + [(p.name, p.V, p.F, p.R, p) for p in PARTS])
allV = np.vstack([i[1] for i in ISL])
lo0, hi0 = allV.min(0), allV.max(0)
SHIFT = np.array([(lo0[0] + hi0[0]) / 2, (lo0[1] + hi0[1]) / 2, lo0[2]])
report["centre_shift"] = SHIFT.round(6).tolist()
VALL, FALL, RNAME, RANGE, FRANGE = [], [], [], {}, {}
nv_ = 0
for name, V, F, R, p in ISL:
    RANGE[name] = (nv_, nv_ + len(V))
    FRANGE[name] = (len(FALL), len(FALL) + len(F))
    VALL.append(V - SHIFT)
    FALL += [[i + nv_ for i in f] for f in F]
    RNAME += list(R)
    nv_ += len(V)
VALL = np.vstack(VALL)
HV_s = HV - SHIFT
REG = ["bark", "branch", "leaf_fade", "leaf", "mask", "mask_hi", "eye", "mouth"]
assert set(RNAME) <= set(REG), sorted(set(RNAME) - set(REG))
rid = np.array([REG.index(r) for r in RNAME], dtype=np.int32)


def jitter(V, F):
    FCc = np.array([np.mean(V[f], 0) for f in F])
    j = (np.sin(FCc @ np.array([12.9898, 78.233, 37.719]) * 43.7585) * 43758.5453) % 1.0
    return 0.96 + 0.08 * j


SHADE = jitter(VALL, FALL)
SHADE[FRANGE["shell"][0]:FRANGE["shell"][1]] *= SHELL_SHADE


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
PAL.store_regions(me, REG, rid, SHADE)
report["regions_faces"] = repaint([low], pal_default)
me.update()
fa = np.empty(len(me.polygons)); me.polygons.foreach_get("area", fa)
report["regions_area_share"] = {n: round(float(fa[rid == j].sum() / fa.sum()), 4) for j, n in enumerate(REG)}
me["conquest_islands"] = json.dumps({k: list(v) for k, v in RANGE.items()})

# facing landmark: the trunk centre -> the mask's nose bar on the midline (the face leads)
anchor = np.array([0.0, loft_params(1.8)[1], 1.8]) - SHIFT
landmark = np.array([0.0, float(np.interp(3.05, LT[:, 0], LT[:, 2])) - MASK_OUT - BAR_H[0], 3.05]) - SHIFT
dvec = landmark - anchor
report["facing"] = {"rule": "trunk centre (z 1.8) -> the mask's nose bar (z 3.05) on the midline: the face leads",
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
_pt = {"shell": tri_count_F(CF), "mask": tri_count_F(MCF)}
for p in PARTS:
    k_ = p.name.split(".")[0]
    _pt[k_] = _pt.get(k_, 0) + p.tris()
report["tris"] = {"total": tris_main, "by_kind": _pt,
                  "per_part": {"shell": tri_count_F(CF), "mask": tri_count_F(MCF), **{p.name: p.tris() for p in PARTS}}}
report["tier_rationale"] = ("CROWD tier kept from the unit this re-forge replaces (forge improved/barkling.json; the game "
                            "glb is 5000 tris); window [%d, %d]" % tuple(TRI_BUDGET))
open_e = {name: MP.open_edges(F) for name, V, F, R, p in ISL}
report["open_edges"] = {"total": int(sum(open_e.values())), "open_parts": {k: v for k, v in open_e.items() if v > 0},
                        "closed_parts": len([v for v in open_e.values() if v == 0]),
                        "rule": "every part is a closed solid (rings between poles); the shell and the mask are closed "
                                "SDF surfaces"}
lo_a = VALL.min(0); hi_a = VALL.max(0)
H = float(hi_a[2] - lo_a[2]); fp = float(max(hi_a[0] - lo_a[0], hi_a[1] - lo_a[1]))
k_fit = min(CELL_MAX_H / H, CELL_MAX_FP / fp)
_pv = {p.name: p.V for p in PARTS}
_mirror_dev = max(float(np.abs(_pv[a] * np.array([-1.0, 1.0, 1.0]) - _pv[b]).max()) for a, b in MIRRORED)
report["measure"] = {"bbox": [lo_a.round(4).tolist(), hi_a.round(4).tolist()], "height": round(H, 4),
                     "width_x": round(float(hi_a[0] - lo_a[0]), 4), "depth_y": round(float(hi_a[1] - lo_a[1]), 4),
                     "sheet_px_equivalent": {"height_px": round(100 * H, 1), "width_px": round(100 * float(hi_a[0] - lo_a[0]), 1),
                                             "sheet_front": [392, 446], "sheet_side": [389, 236]},
                     "parts_mirror_x_dev_max": round(_mirror_dev, 9),
                     "ingame": {"height_m": GAME_HEIGHT_M, "import_scale": round(GAME_HEIGHT_M / H, 5),
                                "rule": "the Conquest import scales the unit to its in-game height (artist: 8 ft)"},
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
low["conquest_source"] = "re-forge from scratch: design/reference/barkling-character-sheet.png (no sculpt)"
low["conquest_scale_policy"] = ("natural proportions in sheet units (1 = 100 sheet px); game scales at import to the "
                                "in-game height %.2f m (cell fit report-only)" % GAME_HEIGHT_M)
low["conquest_ingame_height_m"] = GAME_HEIGHT_M
low["conquest_emission_channel"] = "Glow colour attribute (2nd colour set, glTF COLOR_1 + _GLOW): all black (no glow drawn)"


def _box(names, pad=0.05, extra=None):
    P = np.vstack([VALL[RANGE[n][0]:RANGE[n][1]] for n in names] + ([extra] if extra is not None else []))
    return [(P.min(0) - pad).tolist(), (P.max(0) + pad).tolist()]


_sh = VALL[RANGE["shell"][0]:RANGE["shell"][1]]
_W = _sh + SHIFT
_body_sel = _sh[(_W[:, 2] > 1.9) & (_W[:, 2] < 3.0) & (_W[:, 1] < 0.0)]
_root_sel = _sh[_W[:, 2] < 0.8]
low["conquest_focus"] = json.dumps({
    "mask_face": _box(["mask", "bud"]),
    "branch_arm": _box(["arm.L", "twig.upper.L", "twig.middle.L", "twig.lower.L"]),
    "bark_body": _box(["mask"], extra=_body_sel),
    "root_legs": [(_root_sel.min(0) - 0.05).tolist(), (_root_sel.max(0) + 0.05).tolist()],
    "views": {"mask_face": [0.0, 5.0], "branch_arm": [55.0, 10.0], "bark_body": [10.0, 8.0], "root_legs": [35.0, 12.0]},
    "axis_xy": [float(-SHIFT[0]), float(-SHIFT[1])]})

if PREVIEW:
    for o in list(scene.objects):
        if o is not low:
            bpy.data.objects.remove(o, do_unlink=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=PREVIEW, copy=True, compress=True)
    print("PREVIEW", json.dumps({k: report.get(k) for k in ("sdf", "retopo", "mask_sdf", "tris", "measure", "facing",
                                                            "open_edges", "regions_area_share", "mask_regions")}))
    sys.stdout.flush(); os._exit(0)

# =========================================================================== 6. bake normal + AO (high = SDF shell + mask high + dense parts)
try:
    import addon_utils
    addon_utils.enable("cycles", default_set=False, persistent=False)
except Exception:
    pass
PH_V, PH_F = [HV_s, MHV - SHIFT], [list(f) for f in HF] + [[i + len(HV_s) for i in f] for f in MHF]
o_ = len(HV_s) + len(MHV)
for p in PARTS_HI:
    PH_V.append(p.V - SHIFT); PH_F += [[i + o_ for i in f] for f in p.F]; o_ += len(p.V)
PH_V = np.vstack(PH_V)
# cage from ALL parts (batch lesson 2026-12-15): the high (shell + mask + every dense twin) sampled against the whole low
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
scene.world.light_settings.distance = AO_DIST    # local occlusion only (batch lesson: reach 10 mottled crevices)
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
    "cage_extrusion": BAKE_CAGE, "cage_rule": "3 x the sampled high->low p99 distance over the shell, the mask AND every "
                                              "dense part twin (floor 0.02)",
    "high_to_low_all_parts_p99": round(float(np.percentile(dev3, 99)), 5),
    "resolution": {"normal": RN, "ao": RA}, "ao": {"distance": AO_DIST, "samples": AO_SAMPLES},
    "high_tris": len(PH_F), "high_rule": "SDF shell (marching tets, grain grooves) + mask SDF high + the DENSE twin of "
                                         "every closed part",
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


_yc18 = float(loft_params(1.8)[1])
BONES = [("spine", P_((0.0, _yc18, 0.55)), P_((0.0, _yc18, 2.55)), "root"),
         ("head", P_((0.0, 0.08, 2.75)), P_((0.0, 0.02, 3.55)), "spine")]
_AC, _ = arm_curve()
_s_arm = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(_AC, axis=0), axis=1))])
_hand_tip = np.mean([np.array(TWIGS[k][1]) for k in TWIGS], 0)
ARM_J = [_AC[0], _AC[ARM_ELBOW], _AC[ARM_FORK], _hand_tip]
for side, sg in (("L", 1.0), ("R", -1.0)):
    J = [j * np.array([sg, 1.0, 1.0]) for j in ARM_J]
    for k in range(3):
        BONES.append(("arm.%s.%d" % (side, k), P_(J[k]), P_(J[k + 1]), "spine" if k == 0 else "arm.%s.%d" % (side, k - 1)))
LEG_INFO = {}
for ln in LEG_NAMES:
    Wl, Rl = leg_world(ln)
    LEG_INFO[ln] = {"stations": Wl.round(4).tolist(), "radii": Rl.round(4).tolist()}
    BONES.append(("leg.%s.0" % ln, P_(Wl[1]), P_(Wl[LEG_BEND]), "root"))
    BONES.append(("leg.%s.1" % ln, P_(Wl[LEG_BEND]), P_(Wl[-1]), "leg.%s.0" % ln))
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
    e.use_connect = (nm.startswith(("leg", "arm")) and not nm.endswith(".0"))
    e.use_deform = True
bpy.ops.object.mode_set(mode="OBJECT")
DEFORM = [b[0] for b in BONES]
J_ = {n: j for j, n in enumerate(DEFORM)}

# ---- weights (<= 4 influences)
Wt = np.zeros((len(VALL), len(DEFORM)))
a_, b_ = RANGE["shell"]
Pw = VALL[a_:b_] + S0
Dsh = np.stack([PART_SDF[gname](Pw) for gname in GROUPS], 1)


def own_field(D, j):
    return np.delete(D, j, axis=1).min(1) - D[:, j]       # > 0 where group j owns the surface


w_leg_tot = np.zeros(len(Pw))
for ln in LEG_NAMES:
    wl = smoothstep(-OWN_BLEND, OWN_BLEND, own_field(Dsh, GROUPS.index("leg." + ln)))
    Wl, _ = leg_world(ln)
    sl = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(Wl, axis=0), axis=1))])
    # arc parameter of the nearest point on the leg's centre polyline
    best_d = np.full(len(Pw), 1e9); best_s = np.zeros(len(Pw))
    for k in range(len(Wl) - 1):
        ab = Wl[k + 1] - Wl[k]
        tt = np.clip(((Pw - Wl[k]) @ ab) / float(ab @ ab), 0, 1)
        dd = np.linalg.norm(Pw - (Wl[k] + tt[:, None] * ab), axis=1)
        upd = dd < best_d
        best_d[upd] = dd[upd]; best_s[upd] = sl[k] + tt[upd] * np.linalg.norm(ab)
    w1 = smoothstep(sl[LEG_BEND] - LEG_BLEND, sl[LEG_BEND] + LEG_BLEND, best_s)
    Wt[a_:b_, J_["leg.%s.0" % ln]] = wl * (1.0 - w1)
    Wt[a_:b_, J_["leg.%s.1" % ln]] = wl * w1
    w_leg_tot += wl
rest_ = np.clip(1.0 - w_leg_tot, 0.0, 1.0)
w_loft = smoothstep(-OWN_BLEND, OWN_BLEND, own_field(Dsh, GROUPS.index("loft")))
w_head = smoothstep(NECK_Z[0], NECK_Z[1], Pw[:, 2]) * w_loft
Wt[a_:b_, J_["head"]] = rest_ * w_head
Wt[a_:b_, J_["spine"]] = rest_ * (1.0 - w_head)
a_, b_ = RANGE["mask"]
Wt[a_:b_, J_["head"]] = 1.0
for p in PARTS:
    a_, b_ = RANGE[p.name]
    if p.chain is not None:
        chain, s_arc = p.chain
        side = chain.split(".")[1]
        e0 = smoothstep(0.10, 0.10 + 2 * ARM_BLEND, s_arc)                           # spine -> upper arm (buried root)
        e1 = smoothstep(_s_arm[ARM_ELBOW] - ARM_BLEND, _s_arm[ARM_ELBOW] + ARM_BLEND, s_arc)
        e2 = smoothstep(_s_arm[ARM_FORK] - ARM_BLEND, _s_arm[ARM_FORK] + 0.5 * ARM_BLEND, s_arc)
        Wt[a_:b_, J_["spine"]] += 1.0 - e0
        Wt[a_:b_, J_["arm.%s.0" % side]] += e0 * (1.0 - e1)
        Wt[a_:b_, J_["arm.%s.1" % side]] += e0 * e1 * (1.0 - e2)
        Wt[a_:b_, J_["arm.%s.2" % side]] += e0 * e1 * e2
    else:
        Wt[a_:b_, J_[p.bone]] = 1.0
Wt = np.where(Wt > 1e-4, Wt, 0.0)
if (Wt > 0).sum(1).max() > 4:
    idx_ = np.argsort(-Wt, 1, kind="stable")[:, 4:]
    np.put_along_axis(Wt, idx_, 0.0, 1)
_zero = Wt.sum(1) <= 0
Wt[_zero, J_["spine"]] = 1.0
Wt /= np.maximum(Wt.sum(1), 1e-30)[:, None]
low.vertex_groups.clear()
for j, n in enumerate(DEFORM):
    vg = low.vertex_groups.new(name=n)
    for i in np.nonzero(Wt[:, j] > 0)[0]:
        vg.add([int(i)], float(Wt[i, j]), "REPLACE")
infl = (Wt > 0).sum(1)
DIG["weights"] = sha(Wt)
rep["weights"] = {"max_influences": int(infl.max()), "unweighted_fallback_to_spine": int(_zero.sum()),
                  "sum_dev_max": float(np.abs(Wt.sum(1) - 1.0).max()),
                  "per_bone_dominant": {n: int((np.argmax(Wt, 1) == j).sum()) for j, n in enumerate(DEFORM)},
                  "rule": "shell: SDF ownership (legs vs the rest, +-%.2f), each leg split .0/.1 along its centre arc "
                          "round station %d (+-%.2f), the rest trunk -> head over z %.2f-%.2f on the loft (shoulders + nub "
                          "ride the spine); mask + bud head; arms: spine -> upper -> fore -> hand along the tube arc "
                          "(+-%.2f at the elbow / fork); the twigs ride the hand" % (OWN_BLEND, LEG_BEND, LEG_BLEND,
                                                                                   NECK_Z[0], NECK_Z[1], ARM_BLEND)}
low.parent = rig
low.matrix_parent_inverse = Matrix.Identity(4)
am = low.modifiers.new("Armature", "ARMATURE"); am.object = rig

# ---- clips (PLACEHOLDER): closed-form periodic curves keyed every frame, every deform bone, integer cycles per loop
for pb in rig.pose.bones:
    pb.rotation_mode = "QUATERNION"
REST = {b.name: np.array(b.matrix_local)[:3, :3] for b in arm_data.bones}
AXV = {"X": (1.0, 0.0, 0.0), "Y": (0.0, 1.0, 0.0), "Z": (0.0, 0.0, 1.0)}
TAU = 2.0 * math.pi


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


CLIPS = {"idle": IDLE_N, "walk": WALK_N}
LEG_DIR = {ln: np.array([*leg_def(ln)[1], 0.0]) for ln in LEG_NAMES}
IDLE_PHASE = {ln: 1.3 * i for i, ln in enumerate(LEG_NAMES)}


def lift_axis(ln):
    return unit(np.cross(LEG_DIR[ln], [0.0, 0.0, 1.0]))     # + angle raises the root tip


def pose_at(clip, f):
    N = CLIPS[clip]
    u = f / N
    P = {}
    if clip == "idle":
        P["spine"] = ((0.0, 0.0, IDLE_BOB * (0.5 - 0.5 * math.cos(TAU * 2 * u))), [("Y", IDLE_SWAY * math.sin(TAU * u))], None)
        P["head"] = (None, [("X", IDLE_HEAD * math.sin(TAU * 2 * u - 0.6))], None)
        for side, sg in (("L", 1.0), ("R", -1.0)):
            P["arm.%s.0" % side] = (None, [("Y", -sg * IDLE_ARM[0] * math.sin(TAU * u - 0.5))], None)
            P["arm.%s.1" % side] = (None, [("Z", sg * IDLE_ARM[1] * math.sin(TAU * u - 1.1))], None)
        for ln in LEG_NAMES:
            fl = IDLE_LEG * (0.5 - 0.5 * math.cos(TAU * u + IDLE_PHASE[ln]))
            P["leg.%s.0" % ln] = (None, [(lift_axis(ln), fl)], None)
            P["leg.%s.1" % ln] = (None, [(lift_axis(ln), -fl)], None)
    else:
        # 2 scuttle cycles: pair 0 (front + back roots) swings while pair 1 (left + right) is planted, then the reverse;
        # the trunk bobs down at each pair's plant (4 per loop) and rolls toward the planted pair; arms nearly still
        P["spine"] = ((0.0, 0.0, WALK_BOB * (0.5 + 0.5 * math.cos(TAU * 4 * u))),
                      [("Y", WALK_ROLL * math.sin(TAU * 2 * u))], None)
        P["head"] = (None, [("X", 1.0 * math.sin(TAU * 4 * u - 0.8))], None)
        for side, sg in (("L", 1.0), ("R", -1.0)):
            P["arm.%s.0" % side] = (None, [("Y", -sg * WALK_ARM * math.sin(TAU * 2 * u - 0.9))], None)
            P["arm.%s.1" % side] = (None, [("X", 0.5 * WALK_ARM * math.sin(TAU * 4 * u - 1.2))], None)
        for ln in LEG_NAMES:
            ph = TAU * 2 * u + math.pi * WALK_PAIRS[ln]
            lift = WALK_LIFT * max(0.0, math.cos(ph)) ** 2
            ax = lift_axis(ln)
            rots = [(ax, lift)]
            if ln in ("L", "R"):
                sg = 1.0 if ln == "L" else -1.0
                rots.append(("Z", -sg * WALK_SWING * math.sin(ph)))         # + sin: the tip forward (-Y) in the swing
            P["leg.%s.0" % ln] = (None, rots, None)
            P["leg.%s.1" % ln] = (None, [(ax, -0.6 * lift)], None)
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
_sh0, _sh1 = RANGE["shell"]
_tipv = {ln: _sh0 + int(np.argmin(np.linalg.norm(VALL[_sh0:_sh1] - P_(leg_world(ln)[0][-1]), axis=1))) for ln in LEG_NAMES}
for cn, N in CLIPS.items():
    K.assign_action(rig, NEW_ACTS[cn])
    first = last = None
    minz, root_off, tipz = [], [], []
    for f in range(1, N + 2):
        scene.frame_set(f)
        C = eval_coords(low)
        samples.append(C[::7])
        if f == 1:
            first = C
        if f == N + 1:
            last = C
        minz.append(float(C[:, 2].min()))
        tipz.append([C[_tipv[ln], 2] for ln in LEG_NAMES])
        root_off.append(float((rig.matrix_world @ rig.pose.bones["root"].head).length))
    tipz = np.array(tipz)
    clip_rep[cn] = {"frames": [1, N + 1], "period_frames": N, "seconds": round(N / K.FPS, 3), "cyclic": True,
                    "seam_mm": round(float(np.linalg.norm(first - last, axis=1).max()) * 1000, 6),
                    "root_offset_max": round(max(root_off), 8), "min_z": round(min(minz), 4),
                    "root_tip_z": {ln: [round(float(tipz[:, i].min()), 4), round(float(tipz[:, i].max()), 4)]
                                   for i, ln in enumerate(LEG_NAMES)},
                    "status": "PLACEHOLDER"}
    print("CLIP", cn, json.dumps(clip_rep[cn]))
DIG["clip_samples"] = sha(np.concatenate(samples))
rep["clips"] = clip_rep
rig.animation_data.action = None
for pb in rig.pose.bones:
    pb.location = (0, 0, 0); pb.rotation_quaternion = (1, 0, 0, 0); pb.scale = (1, 1, 1)
scene.frame_set(1)
scene.frame_start, scene.frame_end = 1, IDLE_N + 1
rep["legs"] = LEG_INFO
rep["bones"] = [{"name": b.name, "parent": b.parent.name if b.parent else None, "deform": b.use_deform,
                 "head": [round(v, 4) for v in b.head_local], "tail": [round(v, 4) for v in b.tail_local]} for b in arm_data.bones]
rep["bone_count"] = len(arm_data.bones)
rep["deform_bone_count"] = len(DEFORM)
rig["conquest_rig"] = ("barkling v1: root > spine > head; spine > arm.{L,R}.{0,1,2} (upper / fore / hand: the three twig "
                       "claws ride the hand); root > leg.{F,B,L,R}.{0,1} (root / curled tip); the nub rides the spine")
low["conquest_clips"] = ["idle", "walk"]
low["conquest_clip_status"] = ("PLACEHOLDER written to the answered intent (artist: scuttles on its root legs; arms swing "
                               "for attacks, later): idle = breathing lift + sway, head nod, arm drift, root flex (4 s); "
                               "walk = in-place root-leg SCUTTLE: diagonally opposite roots step together (front+back / "
                               "left+right), trunk bob + roll, arms nearly still (1.5 s, 2 cycles)")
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
              "structure": "armature identity + skinned 'barkling' (one opaque body material); natural sheet scale; "
                           "in-game height %.2f m -> import scale %.5f; report-only cell fit %.5f"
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
