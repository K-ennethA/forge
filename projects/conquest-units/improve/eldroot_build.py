"""Eldroot, the Hollow Crown (RE-FORGE, v1 draft: an ancient tree-golem BOSS, everything rigid barked wood) -- the MODEL,
from scratch off the artist-approved Astra sheet v4, one headless run (firefly pattern, BUILD_CONTRACT).

    blender --background --factory-startup --python improve/eldroot_build.py -- \
        [--preview <out.blend>]          (geometry + regions + palette + materials only: no bake, no rig -- fast look loop)
        [--digest-only <out.json>]       (the whole pipeline, saves NOTHING but the digest json: the twin determinism probe)
        [--set NAME=value ...]           (exploration override of a tunable constant; the committed build uses none)

Spec: design/review-log.md 2026-12-15 "NEW UNIT: Re-forge of Eldroot (Astra sheet v4, artist-approved)" (binding reading)
+ the sheet design/reference/eldroot-character-sheet.png (intake: design/reference/eldroot/intake.json). Artist
(verbatim): "Approve Eldroot"; after "it is ancient tree , arms should be more trunk like, and less skirt like", "less
human hands more elder tree, and jagged trunks out of its shoulder and a larger beard, more trunks on calves as well",
"no he is too viney he is a tree it should look like bark not vines"; earlier, still binding: "eldroot - should be able
to stand and walk with slow lumbering steps" (2026-09-24). RE-FORGE: same conquest_character_id 'eldroot' (roster
is_boss = true); it replaces game/characters/models/forest/eldroot_forge.glb only after artist approval (nothing is
written into the Conquest checkout). Tier kept: BOSS [20000, 30000] (forge improved/eldroot.json of the old unit; the
game glb is 28996 tris). In-game height is OPEN (E1; current game 4.56 m) and set at install by the import scale -> the
model stays in sheet units (scale policy 2026-09-25).

THE LOOK (artist rejected a vine read three times): everything is RIGID SOLID BARKED WOOD -- thick bark PLATES (vertical
slabs with cut / jagged ends, each a closed faceted solid), knots and grain grooves (normal detail), snapped trunks with
splintered pale heartwood crowns. No rope strands, no tentacles, no smooth blobby limbs: the smooth SDF body is only the
mass UNDER the plates (and the stump head + root feet, which carry carved grain).

UNITS: sheet units, 1 unit = 100 px of the sheet. FRONT view: x = (x_px - 251.5) / 100, z = (790 - y_px) / 100; SIDE
view (faces image-LEFT = the unit's front, -Y): y = (x_px - 1055.5) / 100, z = (791 - y_px) / 100. Every measured
constant cites its view + rows ('runs' = the intake view_masks.png silhouette runs at those rows). X +ve = the unit's
LEFT (L). DEPTHS: NO PROXY (sheet_proxy not run: meshgen down) -> every depth below comes from the sheet's side view
alone; the torso FRONT (hidden behind the beard and arm in the side view) is an estimate.

Pipeline (firefly order, BUILD_CONTRACT):
  1. BARK SHELL = one SDF (smooth unions): the TORSO loft (ellipse section per height, front-view half width, side-view
     front / back), the NECK, the squared STUMP HEAD with its carved face (heavy brow, nose ridge, cheekbones, a
     downturned moustache shelf) and the two hollow EYE SOCKETS (smooth subtraction), the two SHOULDER masses, two LEGS
     (thigh + shin round cones), the flat FOOT stumps, the upper-back YOKE the head is set into, and the solid BEARD
     mass hanging down the chest front (v1.1: closes the side-view head gap); vertical
     bark-GRAIN grooves as normal detail (high only). Marching tets = the HIGH (bake source); collapse decimation = the
     LOW shell; the socket colour edge is iso-cut along the recess wall (a smooth field, never on a hard edge).
  2. MOSS = a second SDF per moss zone (head crown, shoulder tops, outer elbows, knee collars): smooth-unioned lumpy
     blobs; polygonised + decimated (closed). The L zones are built once and mirrored.
  3. PARTS (eldroot_parts.py, all closed): the BARK PLATES (wrapped rows of thick slabs with jagged ends: torso,
     shoulders, thighs, head sides + back; arm plates of seeded length along the bent arm, spanning the elbow), the
     BARK-SLAB BEARD (two layers of long slabs on the beard mass, V to a point), the ROOT-CLAW TOES (6 faceted
     flat-bottomed prisms per foot, each with a bark plate on top),
     the arm cores + palms (faceted prisms), 4 curled rigid wooden TALONS per hand (3 + a thumb), the SHOULDER TRUNKS
     (3 per side, broken-off splintered crowns), the CALF trunk clusters (7 stumps whose jagged tops ARE the knee collar + one snapped
     side stub), LEAF SPRIGS. The rest pose is mirror-symmetric: the +X side is built and mirrored.
  4. palette (palettes.py regions -> Col / Glow), flat shaded, Smart UV, bake normal + AO from the HIGH (SDF shell + moss
     highs + every part) AGAINST THE FLAT LOW (BUILD_CONTRACT step 5), seed 0; cage from ALL parts; AO reach 0.30 / 64.
  5. RIG: root > spine > chest > head; chest > upper_arm > forearm > hand (talons static on the hand); root > thigh >
     shin > foot (legs on the root so the pelvis can bob / shift while the feet stay planted). Clips idle + walk =
     PLACEHOLDER written to the answered intent (slow heavy breathing; slow lumbering steps with a heavy weight shift).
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
import eldroot_parts as EP   # noqa: E402

# =========================================================================== TUNABLE CONSTANTS
# (artist-facing names in the comments; sheet units = sheet px / 100; front -Y, floor z = 0)
UNIT = "eldroot"
CHAR_ID = "eldroot"                   # roster id (Conquest game/characters/roster/eldroot.tres, is_boss) -- same id
TIER = "boss"                         # kept from the current unit (forge improved/eldroot.json tier boss [20000, 30000];
TRI_BUDGET = [20000, 30000]           #   Conquest eldroot_forge.glb = 28996 tris)
CELL_MAX_H, CELL_MAX_FP = 1.8, 1.9    # Conquest regular-cell ceilings -- REPORT ONLY (scale policy 2026-09-25)
GAME_HEIGHT_REF_M = 4.561             # current game height (roster note: forge eldroot_standing4 4.561 m); OPEN (E1)
SDF_STEP = 0.025                      # "surface finish": SDF sampling step of the bark shell (the bake high)
SDF_BAND = 0.30                       # > the largest smooth-union k (0.22) + 2 steps (BUILD_CONTRACT hazard)
BODY_TRIS = 9800                      # "body mesh detail": shell decimation target (before the socket cut)
CUT_SNAP = 0.18                       # iso-cut: crossings this close to a vertex snap to it (no slivers)
GRAIN = (0.013, 0.55)                 # "bark grain": groove depth (normal detail), sharpness
# ---- torso loft: (z, half width x, front y, back y) of the CORE under the plates (plates add PLATE_PROUD ~0.07)
#   front runs: z 3.0-4.0 torso +-0.81-0.82 (between the arm gaps), z 2.6-2.7 hips +-0.88-0.91; crotch apex z ~2.7
#   (gap +-0.10 at z 2.4-2.6). side runs (back edge): z 2.6 0.42, 3.0 0.59, 3.4 0.49, 3.8 0.46, 4.0 0.56, 4.3 0.67;
#   the FRONT is hidden by the beard + arm in the side view: estimated -- v1.1 pushes the upper chest forward
#   (-0.62 at z 4.55) so the beard hangs ON the chest (side: beard back edge y -0.55, no gap).
TORSO = [(2.62, 0.72, -0.33, 0.30), (2.80, 0.80, -0.36, 0.36), (3.05, 0.75, -0.40, 0.48), (3.40, 0.73, -0.46, 0.42),
         (3.80, 0.74, -0.52, 0.40), (4.20, 0.79, -0.58, 0.52), (4.55, 0.80, -0.62, 0.56), (4.85, 0.70, -0.64, 0.54),
         (5.10, 0.55, -0.62, 0.42)]
# "upper back / yoke": the mass between the shoulders the head is set into (side: shoulder y -0.45..0.71 z 4.4-5.26)
YOKE = ((0.0, 0.10, 4.86), (0.95, 0.55, 0.40))
YOKE_K = 0.20
# "beard mass": the solid wedge the beard slabs lie on: (z, half width, front y, back y). front crop: beard as wide as
#   the face at the chin (x +-0.6), pointed at z 3.40; side: beard y -1.24..-0.55 (2x crop x 70-200), z 5.2 -> 3.46
BEARD_CORE = [(3.50, 0.10, -1.06, -0.90), (3.90, 0.30, -1.10, -0.74), (4.30, 0.46, -1.08, -0.62),
              (4.70, 0.56, -1.04, -0.58), (5.12, 0.60, -1.00, -0.55)]
BEARD_K = 0.10
TORSO_K = (0.12, 0.10)                # rounding of the loft bottom (crotch) / top
NECK = ((0.0, -0.02, 4.70), 0.42, (0.0, -0.40, 5.05), 0.40)   # neck round cone torso top -> head bottom
NECK_K = 0.15
# ---- stump head (rounded box) + carved face; side: face plane y -0.98 (runs z 5.2-5.7 -1.01..-1.05 incl. relief),
#   back y +0.02, wood top z 5.70 (front: moss above to z 5.98), bottom z 4.95; front: half width 0.66 (runs z 5.6-5.8)
HEAD_C = (0.0, -0.48, 5.32)           # "head": centre
HEAD_H = (0.64, 0.50, 0.38)           # half extents (x, y, z)
HEAD_R = 0.07                         # box corner rounding
HEAD_K = 0.10                         # head -> neck blend
Y_FACE = HEAD_C[1] - HEAD_H[1]        # the face plane (y -0.98)
FEAT_K = 0.025                        # face-feature smooth union
BROW = (0.27, 5.53, 0.28, 0.08, 0.09, 13.0)   # "brow": |x| centre, z centre, half length, half height, proud, slope deg
                                      #   (front crop: brow over the eyes y 232-246 -> z 5.44-5.58, inner ends lower)
NOSE = (0.075, 5.10, 5.58, 0.075, 0.115)        # "nose ridge": half width, bottom z, top z, proud top, proud bottom
NOSE_TIP = (0.12, 5.15, 0.06, 0.10)   # nose tip block: half width, z centre, half height, proud
CHEEK = (0.31, 5.18, 0.17, 0.055, 0.045)        # "cheekbones": |x|, z, half length, half height, proud
MOUSTACHE = (0.22, 5.04, 0.22, 0.05, 0.07, 18.0)  # "moustache shelf": |x|, z, half length, half height, proud, droop deg
SOCKET = (0.27, 5.37, 0.15, 0.14, 0.12, 0.03)   # "hollow eyes": |x|, z, radii (x, y, z), centre depth behind the face
                                      #   (front crop: eyes x 215-245 / 270-300 (symmetrised about the head) y 240-265)
SOCKET_K = 0.03                       # socket smooth subtraction
SOCKET_RIM = 0.035                    # the dark socket region = the recess deeper than this behind the face plane
SOCKET_FP = (0.20, 0.17)              # socket footprint half axes (x, z) that gate the region
# ---- shoulders (shell ellipsoids; plates + moss + trunks on them). front: shoulder mass x 0.75-1.75, z 4.1-5.0;
#   side: y -0.48..0.70 (2x crop x 215-450), top z ~5.0 (moss to 5.26)
SHOULDER_C = (1.20, 0.11, 4.60)
SHOULDER_R = (0.46, 0.52, 0.38)
SHOULDER_K = 0.22
# ---- legs (shell): hip -> knee -> ankle (front runs: thigh z 2.0 [0.23, 0.93]; calf z 1.0 [0.20, 1.21]; side: leg
#   centred y ~0, thigh z 2.0 [-0.38, 0.33])
HIP = (0.50, 0.0, 2.62)
KNEE = (0.64, 0.0, 1.62)
ANKLE = (0.70, 0.0, 0.60)
THIGH_R = (0.30, 0.28)
SHIN_R = (0.27, 0.30)
LEG_K = 0.10
FOOT_BASE = ((0.70, 0.0, 0.30), (0.46, 0.46, 0.34))   # "foot stump": the flat-bottomed base the root toes grow from
# ---- ROOT-CLAW TOES (closed faceted prisms, bark-plated tops; v1.1: no smooth SDF roots): per +X foot (plan angle deg
#   from +X toward +Y, reach from the ankle axis, half width, half height). front: floor contacts x 0.12..1.66
#   (z 0.1-0.2), z 0.4 [0.27, 1.53]; side: z 0.11-0.21 y -1.11..0.89
TOES = [(-95.0, 1.12, 0.24, 0.20), (-50.0, 1.02, 0.23, 0.19), (2.0, 1.00, 0.22, 0.19), (60.0, 0.90, 0.21, 0.18),
        (122.0, 0.92, 0.22, 0.18), (-160.0, 0.64, 0.20, 0.17)]
TOE_PROF = [(0.10, 0.40, 1.00, 1.00), (0.45, 0.29, 0.92, 0.88), (0.78, 0.17, 0.74, 0.66), (1.00, 0.10, 0.48, 0.48)]
TOE_SIDES = 6                         # (share of reach, centre z, width scale, height scale); flat bottom facet
TOE_PLATE = (0.72, 50.0, 0.05, 0.04)  # toe-top bark plate: share of toe length, half arc deg, proud, bury
# ---- BARK PLATES (closed slabs): thickness above / below the body surface, foot flare
PLATE_PROUD, PLATE_BURY = 0.07, 0.06
PLATE_OVERLAP = 1.24                  # plates are this much wider than their column (they overlap their neighbours)
PLATE_TONES = (("bark", 0.55), ("bark_light", 0.27), ("bark_dark", 0.18))   # "plate colour mix" (per plate)
PLATE_VALUE = 0.06                    # per-plate value jitter (+-)
JAGS = ("point", "notch", "slant", "flat", "tooth")    # bottom-edge cuts (per plate, seeded)
# torso rows: (top z, length, plates per half ring, offset (0.5 = no plate on the midline), flare)
TORSO_ROWS = [(4.92, 0.88, 7, 0.5, 0.015), (4.18, 0.88, 7, 0.0, 0.015), (3.44, 0.94, 7, 0.5, 0.02)]   # long vertical slabs
# shoulder plates (pauldron rows round the outer half of each shoulder): frustum (z, rx, ry) top -> bottom, rows
SHOULDER_FRUSTUM = ((4.86, 0.36, 0.42), (4.00, 0.52, 0.58))   # top ring on the shoulder surface
SHOULDER_ROWS = [(4.86, 0.50, 7, (-115.0, 115.0), 0.035), (4.50, 0.52, 6, (-105.0, 105.0), 0.035)]
THIGH_ROWS = [(0.06, 0.56, 8, 0.0, 0.015), (0.52, 0.52, 8, 0.5, 0.02)]       # (v top, length, plates, offset, flare)
ARM_COLS = 8                          # "arm plates": columns round the arm; each column is cut into plates of
ARM_LEN = (0.50, 1.15)                #   seeded length in this range, run along the bent shoulder->elbow->wrist line
                                      #   (plates span the elbow: no stacked rings)
ANKLE_RING = ((1.12, 0.44), (0.70, 0.49), 0, 0.42)    # "ankle plate ring": (top z, r), (bottom z, r), plates (0 = off:
                                      #   it read as a belt; the calf stumps run down to the roots instead), length
# ---- arms (closed parts): shoulder -> elbow -> wrist -> knuckles. front runs: upper arm z 3.9 [-1.79, -0.95], forearm
#   z 2.9 [-2.10, -1.22], hand z 1.85-2.4 over x 1.07-2.12, outer elbow moss x 1.66-2.0 z 3.7-3.85; side: upper arm
#   y ~0.05, forearm front edge z 3.4 -0.71 / 3.0 -0.88 / 2.7 -0.92, fingertips y -1.2..-0.4 z 1.86-2.2
SHOULDER_J = (1.30, 0.10, 4.45)
ELBOW = (1.46, 0.02, 3.60)
WRIST = (1.62, -0.62, 2.56)
KNUCKLE = (1.63, -0.86, 2.22)
UARM_R = (0.31, 0.30)                 # upper arm core radius (shoulder, elbow)
FARM_R = (0.36, 0.31)                 # forearm core radius (elbow, wrist)
PALM = (0.31, 0.19)                   # palm half width (across X) / half thickness
TALONS = [  # "root-claw talons", CURLED: (knuckle, out, down, tip curled back, base radius) -- 3 fingers + a thumb
    #   (front: fingertips |x| 1.4-2.0 z 1.86-2.1; side: tips y -1.15..-0.4 -- they hook down and back)
    ((1.40, -0.82, 2.27), (1.37, -1.04, 2.16), (1.35, -1.14, 1.97), (1.36, -1.03, 1.83), 0.11),
    ((1.65, -0.86, 2.25), (1.66, -1.09, 2.13), (1.68, -1.18, 1.94), (1.69, -1.07, 1.80), 0.115),
    ((1.89, -0.82, 2.27), (1.95, -1.03, 2.16), (1.99, -1.12, 1.98), (1.99, -1.02, 1.85), 0.105),
    ((1.33, -0.66, 2.42), (1.22, -0.86, 2.30), (1.16, -0.97, 2.13), (1.18, -0.91, 1.99), 0.10)]
TALON_SIDES = 5
# ---- beard (closed hanging slabs, two layers): (x, y top, z top, length, half width, forward tilt, jag). front crop:
#   centre slab to z 3.40 (y 450), slabs either side to z 3.85-3.95, outer to 4.10-4.15; side: beard y -1.24..-0.55,
#   z 5.2 -> 3.46 (2x crop x 70-200)
BEARD_COLS = (5, 15.0)                # "beard slabs": columns either side of the midline, arc step (deg) on the mass
BEARD_LEN = (1.70, 0.18)              # front layer: centre slab length (tip z 3.38), shorter by this per column (V point)
BEARD_TOP = (5.10, 4.98)              # front / over layer top z
BEARD_LEN2 = (1.25, 0.19)             # over layer (half-column offset, lies on the front layer): length, drop per column
BEARD_T = (0.07, 0.05)                # slab proud / bury (over layer: + BEARD_T[0] + 0.05)
BEARD_FLARE = 0.06                    # the slab tips lift forward
# ---- shoulder trunks (+X, mirrored): (base, tip, r base, r tip, jag) -- front: tall inner tip x 1.03-1.27 z 6.2-6.25,
#   outer tip x 1.48-1.72 z 5.55-5.75; side: tall tip y 0.45-0.55 z 6.3-6.4 (leans back), back stub y 0.53-0.81 z 5.3-5.5
TRUNKS = [((0.90, 0.10, 4.78), (1.10, 0.50, 5.96), 0.27, 0.25, 0.30),
          ((1.36, 0.10, 4.78), (1.58, 0.30, 5.40), 0.22, 0.20, 0.24),
          ((1.06, 0.42, 4.84), (1.24, 0.74, 5.30), 0.19, 0.17, 0.20)]
TRUNK_SIDES = 11
TRUNK_CROWN = (3, 1.05)               # "splintered crowns": tall splinters per crown, crown flare (broken-off top)
# ---- head bark plates (+X, mirrored): arc angles (deg; -90 = the face front) round the stump, length, proud
HEAD_PLATES = ((-52.0, 22.0, 7), 0.70, 0.05)
# ---- calf trunk cluster (+X leg): stumps round the shin axis whose jagged tops are the knee collar (front: collar z
#   1.5-1.8, runs z 1.7 [0.20, 1.12]); one snapped side stub (front x 1.28-1.48 z 1.0-1.5, side y 0.45-0.70)
CALF_N = 7
CALF_RING = 0.27                      # stump centres this far off the shin axis
CALF_R = (0.20, 0.18)
CALF_BASE_Z = 0.36
CALF_TOPS = (1.64, 1.50, 1.72, 1.54, 1.68, 1.47, 1.60)      # "knee collar": stump tops (z), round the leg from +X
CALF_JAG = 0.11
CALF_STUB = (25.0, 0.36, 0.92, (0.26, 0.04, 0.50), 0.13, 0.11, 0.12)   # azimuth, offset, base z, lean, r0, r1, jag
# ---- moss (SDF blobs), leaf sprigs
MOSS_STEP, MOSS_BAND = 0.02, 0.10
MOSS_K = 0.045
MOSS_TRIS = {"head": 700, "shoulder": 520, "elbow": 280, "knee": 360}
SPRIGS = [((0.50, -0.42, 5.84), (0.30, 0.0, 1.0), 0.17, 0.085), ((1.62, 0.02, 4.98), (1.0, 0.0, 0.7), 0.15, 0.08),
          ((1.88, 0.04, 3.82), (1.0, 0.0, 0.5), 0.15, 0.08), ((0.80, -0.30, 3.22), (1.0, -0.4, 0.6), 0.13, 0.07),
          ((1.12, 0.06, 1.28), (1.0, 0.15, 0.45), 0.14, 0.075)]
# ---- bake
BAKE_RES = (2048, 1024)               # normal, AO texture sizes (boss tier)
AO_DIST, AO_SAMPLES = 0.30, 64        # "AO reach / smoothness" (batch lesson 2026-12-15)
# ---- rig + clips (PLACEHOLDER written to the answered intent: "stand and walk with slow lumbering steps"). 24 fps.
OWN_BLEND = 0.06                      # shell weights: ownership blends over +- this
SPINE_Z = (3.30, 3.80)                # spine -> chest weight blend
NECK_Z = (4.88, 5.05)                 # chest -> head (on the neck)
JOINT_BLEND = 0.12                    # limb joint blend half length (arc)
HIP_LEAD = 0.22                       # the first arc length of the thigh blends into the spine
SHOULDER_LEAD = 0.18                  # the first arc length of the upper arm blends into the chest
IDLE_N = 96                           # "idle loop": 4 s
IDLE_LIFT = 0.012                     # pelvis lift with each breath (units, 2 cyc)
IDLE_BREATH = 1.3                     # chest heave deg (2 cyc: slow heavy breathing)
IDLE_SWAY = 0.8                       # upper body sway deg (1 cyc)
IDLE_HEAD = 1.2                       # head nod deg
IDLE_ARM = (1.6, 1.2)                 # arm drift deg (upper, fore)
WALK_N = 72                           # "walk loop": 3 s, two slow lumbering steps
STEP_THIGH = 14.0                     # thigh sweep deg (+- about the hip)
STEP_KNEE = 34.0                      # the swing knee folds this much (lifts the foot)
WALK_SHIFT = 0.08                     # "weight shift": the pelvis slides over the stance foot (units)
WALK_ROLL = 3.0                       # the body rolls over the stance foot (deg)
WALK_BOB = 0.035                      # heavy bob: low at each footfall (units)
WALK_YAW = 3.0                        # pelvis twist toward the swing leg (deg)
WALK_LEAN = 3.0                       # the chest leans forward (deg)
WALK_ARM = 7.0                        # arm swing deg (opposite the legs)

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
PREVIEW = argv[argv.index("--preview") + 1] if "--preview" in argv else None
DIGEST_ONLY = argv[argv.index("--digest-only") + 1] if "--digest-only" in argv else None
OVERRIDES = {}
for i_, a_ in enumerate(argv):
    if a_ == "--set":
        k_, v_ = argv[i_ + 1].split("=", 1)
        assert k_ in globals() and k_.isupper(), "unknown constant " + k_
        globals()[k_] = OVERRIDES[k_] = ast.literal_eval(v_)
Y_FACE = HEAD_C[1] - HEAD_H[1]
OUT_IMPROVED = os.path.join(ROOT, "improved", UNIT + ".blend")
OUT_RIGGED = os.path.join(ROOT, "rigged", UNIT + ".blend")
OUT_GLB = os.path.join(ROOT, "rigged", UNIT + ".glb")
TEX_DIR = os.path.join(ROOT, "improved", "textures")
report = {"unit": UNIT, "conquest_character_id": CHAR_ID, "source": "none: re-forge from scratch off the sheet "
          "design/reference/eldroot-character-sheet.png (Astra eldroot-v4, artist-approved)", "tier": TIER,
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


def decimate(HV, HF, target, min_frac=0.01):
    """deterministic collapse decimation of a polygonised high -> (LV, LF, specks)"""
    tmp = new_obj("dec_src", HV, HF)
    dm = tmp.modifiers.new("dec", "DECIMATE"); dm.decimate_type = "COLLAPSE"; dm.use_collapse_triangulate = True
    dm.ratio = min(1.0, target / len(HF))
    LV, LF = evaluated_arrays(tmp)
    me_ = tmp.data
    bpy.data.objects.remove(tmp, do_unlink=True); bpy.data.meshes.remove(me_)
    return keep_islands(LV, LF, min_frac)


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


def mx(p, sg):
    p = np.array(p, float)
    p[0] *= sg
    return p


def poly_frame(Pts, lat_ref, blend=0.15):
    """arc-length frame along a polyline: at(v) -> (centre, tangent, u (lat_ref made perpendicular), w = T x u); the
    tangent blends across interior joints over +-blend (plates bend smoothly round the elbow)"""
    Pts = np.asarray(Pts, float)
    seg = np.diff(Pts, axis=0); Ls = np.linalg.norm(seg, axis=1); D = seg / Ls[:, None]
    cum = np.concatenate([[0.0], np.cumsum(Ls)])

    def at(v):
        k = int(min(max(np.searchsorted(cum, v, side="right") - 1, 0), len(D) - 1))
        c = Pts[k] + D[k] * (v - cum[k])
        T = D[k]
        for j in range(1, len(Pts) - 1):
            if cum[j] - blend < v < cum[j] + blend:
                tt = float(smoothstep(cum[j] - blend, cum[j] + blend, v))
                T = unit(D[j - 1] * (1 - tt) + D[j] * tt)
        u = unit(np.asarray(lat_ref, float) - T * float(np.dot(lat_ref, T)))
        return c, T, u, np.cross(T, u)
    return at, float(cum[-1]), cum


ARM_AT, ARM_L, _ARM_CUM = poly_frame([SHOULDER_J, ELBOW, WRIST], (1.0, 0.0, 0.0))
ARM_LE = float(_ARM_CUM[1])


def arm_rad(v):
    return float(np.interp(v, [0.0, ARM_LE - 0.12, ARM_LE + 0.12, ARM_L], [UARM_R[0], UARM_R[1], FARM_R[0], FARM_R[1]]))


for o in list(bpy.data.objects):                 # factory scene: cube, camera, light never reach the outputs
    bpy.data.objects.remove(o, do_unlink=True)
for m in list(bpy.data.meshes):
    bpy.data.meshes.remove(m)

# =========================================================================== 1. bark shell SDF
t_sdf = time.time()
TT = np.array(TORSO, float)


def torso_sec(z):
    """-> (y centre, half width x, half depth y) of the torso loft at height z (clamped to the loft)"""
    z = np.clip(np.asarray(z, float), TT[0, 0], TT[-1, 0])
    ax = np.interp(z, TT[:, 0], TT[:, 1]); yf = np.interp(z, TT[:, 0], TT[:, 2]); yb = np.interp(z, TT[:, 0], TT[:, 3])
    return 0.5 * (yf + yb), ax, 0.5 * (yb - yf)


def grain(P, cx, cy, n, z_fade=None):
    """0..1 vertical bark-groove field round a vertical axis (cx(z), cy(z)): n furrows per half turn that wander with
    height; mirror-symmetric (a function of |x - cx| with zero slope across the midline)"""
    th = np.arctan2(P[:, 1] - cy, np.abs(P[:, 0] - cx))
    w = 0.10 * np.sin(2.3 * P[:, 2] + 0.4) + 0.05 * np.sin(5.1 * P[:, 2] + 1.3)
    g = smoothstep(GRAIN[1], 1.0, np.cos(2.0 * n * (th + w * np.cos(th) ** 2)))
    if z_fade is not None:
        g = g * smoothstep(z_fade[0], z_fade[1], P[:, 2])
    return g


def sd_torso0(P):
    yc, ax, by = torso_sec(P[:, 2])
    d = (np.hypot(P[:, 0] / ax, (P[:, 1] - yc) / by) - 1.0) * np.minimum(ax, by)
    d = SD.smax(d, TT[0, 0] - P[:, 2], TORSO_K[0])
    return SD.smax(d, P[:, 2] - TT[-1, 0], TORSO_K[1])


def sd_torso(P):
    yc, _, _ = torso_sec(P[:, 2])
    return sd_torso0(P) + GRAIN[0] * grain(P, 0.0, yc, 9)


def sd_neck(P):
    a, ra, b, rb = NECK
    return SD.sd_round_cone(P, a, b, ra, rb)


def sd_rbox(P, c, h, r):
    q = np.abs(P - np.asarray(c, float)) - (np.asarray(h, float) - r)
    return np.linalg.norm(np.maximum(q, 0.0), axis=1) + np.minimum(q.max(1), 0.0) - r


def sd_rbox_rot_y(P, c, h, r, deg):
    """a rounded box rotated about the Y axis (in the x-z plane) by deg about its centre"""
    a = math.radians(deg)
    Q = P - np.asarray(c, float)
    x = Q[:, 0] * math.cos(a) + Q[:, 2] * math.sin(a)
    z = -Q[:, 0] * math.sin(a) + Q[:, 2] * math.cos(a)
    return sd_rbox(np.stack([x, Q[:, 1], z], 1), (0.0, 0.0, 0.0), h, r)


def sd_head0(P):
    return sd_rbox(P, HEAD_C, HEAD_H, HEAD_R)


def sd_face(P):
    """the carved face features (mirror-symmetric: built on |x|): brow, nose ridge + tip, cheekbones, moustache shelf"""
    Pa = P.copy(); Pa[:, 0] = np.abs(P[:, 0])
    bx, bz, bl, bh, bp, bs = BROW
    d = sd_rbox_rot_y(Pa, (bx, Y_FACE + 0.06 - bp, bz), (bl, 0.08, bh), 0.02, bs)    # outer end UP (scowl)
    nw, nz0, nz1, np0, np1 = NOSE
    zz = np.clip((P[:, 2] - nz0) / (nz1 - nz0), 0.0, 1.0)
    prouds = np1 + (np0 - np1) * zz
    nose = sd_rbox(P, (0.0, Y_FACE, 0.5 * (nz0 + nz1)), (nw, 0.12, 0.5 * (nz1 - nz0)), 0.02)
    nose = np.maximum(nose, -(P[:, 1] - (Y_FACE - prouds)))            # front face at y = Y_FACE - proud(z)
    d = np.minimum(d, nose)
    tw, tz, th_, tp = NOSE_TIP
    d = np.minimum(d, sd_rbox(P, (0.0, Y_FACE + 0.05 - tp, tz), (tw, 0.10, th_), 0.025))
    cx, cz, cl, ch, cp = CHEEK
    d = np.minimum(d, sd_rbox(Pa, (cx, Y_FACE + 0.06 - cp, cz), (cl, 0.08, ch), 0.025))
    mxx, mz, ml, mh, mp, md = MOUSTACHE
    d = np.minimum(d, sd_rbox_rot_y(Pa, (mxx, Y_FACE + 0.06 - mp, mz), (ml, 0.09, mh), 0.025, -md))   # outer end DOWN
    return d


def sd_socket(P):
    sx, sz, rx, ry, rz, dep = SOCKET
    Pa = P.copy(); Pa[:, 0] = np.abs(P[:, 0])
    return SD.sd_ellipsoid(Pa, (sx, Y_FACE + dep, sz), (rx, ry, rz))


def sd_head(P):
    hd = sd_head0(P) + GRAIN[0] * grain(P, 0.0, HEAD_C[1], 10)
    d = SD.smin(hd, sd_face(P), FEAT_K)
    return SD.smax(d, -sd_socket(P), SOCKET_K)


def sd_shoulder(P, sg):
    return SD.sd_ellipsoid(P, mx(SHOULDER_C, sg), SHOULDER_R)


def leg_pts(sg):
    return mx(HIP, sg), mx(KNEE, sg), mx(ANKLE, sg)


def sd_leg(P, sg):
    h, k, a = leg_pts(sg)
    d = np.minimum(SD.sd_round_cone(P, h, k, THIGH_R[0], THIGH_R[1]), SD.sd_round_cone(P, k, a, SHIN_R[0], SHIN_R[1]))
    cx = np.interp(P[:, 2], [a[2], k[2], h[2]], [a[0], k[0], h[0]])
    return d + GRAIN[0] * grain(P, cx, 0.0, 6)


def sd_foot(P, sg):
    return SD.sd_ellipsoid(P, mx(FOOT_BASE[0], sg), FOOT_BASE[1])


def sd_yoke(P):
    return SD.sd_ellipsoid(P, YOKE[0], YOKE[1]) + GRAIN[0] * grain(P, 0.0, YOKE[0][1], 9)


BC = np.array(BEARD_CORE, float)


def beard_sec(z):
    z = np.clip(np.asarray(z, float), BC[0, 0], BC[-1, 0])
    hw = np.interp(z, BC[:, 0], BC[:, 1]); yf = np.interp(z, BC[:, 0], BC[:, 2]); yb = np.interp(z, BC[:, 0], BC[:, 3])
    return 0.5 * (yf + yb), hw, 0.5 * (yb - yf)


def sd_beard(P):
    yc, ax, by = beard_sec(P[:, 2])
    d = (np.hypot(P[:, 0] / ax, (P[:, 1] - yc) / by) - 1.0) * np.minimum(ax, by)
    d = SD.smax(d, BC[0, 0] - P[:, 2], 0.06)
    return SD.smax(d, P[:, 2] - BC[-1, 0], 0.04)


PART_SDF = {"torso": lambda P: SD.smin(sd_torso(P), sd_neck(P), NECK_K), "head": sd_head,
            "shoulder.L": lambda P: sd_shoulder(P, 1.0), "shoulder.R": lambda P: sd_shoulder(P, -1.0),
            "leg.L": lambda P: sd_leg(P, 1.0), "leg.R": lambda P: sd_leg(P, -1.0),
            "foot.L": lambda P: sd_foot(P, 1.0), "foot.R": lambda P: sd_foot(P, -1.0), "yoke": sd_yoke,
            "beard": sd_beard}
GROUPS = list(PART_SDF)
GROUP_ZONE = {"torso": "torso", "head": "head", "shoulder.L": "chest", "shoulder.R": "chest", "leg.L": "leg.L",
              "leg.R": "leg.R", "foot.L": "foot.L", "foot.R": "foot.R", "yoke": "chest", "beard": "torso"}
g = SD.Grid(np.array([-1.80, -1.20, 0.0]), np.array([1.80, 1.00, HEAD_C[2] + HEAD_H[2] + 0.05]), SDF_STEP, SDF_BAND)
g.apply(sd_torso, np.array([-TT[:, 1].max(), TT[:, 2].min(), TT[0, 0]]), np.array([TT[:, 1].max(), TT[:, 3].max(), TT[-1, 0]]), 0.0)
g.apply(sd_neck, np.array([-0.45, -0.85, 4.25]), np.array([0.45, 0.45, 5.5]), NECK_K)
g.apply(sd_head, np.array(HEAD_C) - np.array(HEAD_H) - [0.0, 0.20, 0.0], np.array(HEAD_C) + np.array(HEAD_H), HEAD_K)
for sg in (1.0, -1.0):
    c_ = mx(SHOULDER_C, sg)
    g.apply(lambda P, s=sg: sd_shoulder(P, s), c_ - SHOULDER_R, c_ + SHOULDER_R, SHOULDER_K)
for sg in (1.0, -1.0):
    h_, k_, a_ = leg_pts(sg)
    pts_ = np.array([h_, k_, a_])
    g.apply(lambda P, s=sg: sd_leg(P, s), pts_.min(0) - 0.32, pts_.max(0) + 0.32, LEG_K)
for sg in (1.0, -1.0):
    c_ = mx(FOOT_BASE[0], sg)
    g.apply(lambda P, s=sg: sd_foot(P, s), c_ - FOOT_BASE[1], c_ + FOOT_BASE[1], LEG_K)
g.apply(sd_yoke, np.array(YOKE[0]) - YOKE[1], np.array(YOKE[0]) + YOKE[1], YOKE_K)
g.apply(sd_beard, np.array([-BC[:, 1].max(), BC[:, 2].min(), BC[0, 0]]), np.array([BC[:, 1].max(), BC[:, 3].max(), BC[-1, 0]]),
        BEARD_K)
g.floor(0.0)
HV, HF = SD.polygonise(g)
HF = [list(map(int, f)) for f in HF]
HV, HF, crumbs = keep_islands(HV, HF, 0.02)
report["sdf"] = {"step": SDF_STEP, "band": SDF_BAND, "grid": g.n.tolist(), "ops": g.ops, "high_tris": len(HF),
                 "high_verts": len(HV), "crumbs": crumbs, "seconds": round(time.time() - t_sdf, 1)}
print("SDF", json.dumps(report["sdf"]))
del g

# =========================================================================== 2. low shell: collapse decimation + socket cut
t = time.time()
LV, LF, specks = decimate(HV, HF, BODY_TRIS)
report["retopo"] = {"method": "SDF marching tetrahedra (step %.3f) -> collapse decimation (deterministic)" % SDF_STEP,
                    "decimated_tris": tri_count_F(LF), "specks": specks, **dev_stats(HV, HF, LV, LF),
                    "seconds": round(time.time() - t, 1)}
print("RETOPO", json.dumps(report["retopo"]))


def eye_fields(P):
    sx, sz = SOCKET[0], SOCKET[1]
    fp = 1.0 - ((np.abs(P[:, 0]) - sx) / SOCKET_FP[0]) ** 2 - ((P[:, 2] - sz) / SOCKET_FP[1]) ** 2
    return P[:, 1] - Y_FACE, fp


bm = bmesh.new()
for p in LV:
    bm.verts.new(p)
bm.verts.ensure_lookup_table()
for f in LF:
    bm.faces.new([bm.verts[i] for i in f])
bm.verts.index_update()
_ed, _efp = eye_fields(LV)
FIELDS = {"eye_d": _ed, "eye_fp": _efp}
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


t = time.time()
_gate = lambda a, b: a[LAY["eye_fp"]] > -0.4 and b[LAY["eye_fp"]] > -0.4
cut_log = [iso_cut("eye_d", SOCKET_RIM, _gate)]
bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3])
bm.verts.index_update(); bm.faces.index_update()
CV = np.array([v.co[:] for v in bm.verts])
CF = [[v.index for v in f.verts] for f in bm.faces]
FVAL = {k: np.array([np.mean([v[LAY[k]] for v in f.verts]) for f in bm.faces]) for k in LAY}
bm.free()
_FC = np.array([np.mean(CV[f], 0) for f in CF])
shell_reg = np.full(len(CF), "bark", dtype=object)
_sock = (FVAL["eye_d"] > SOCKET_RIM) & (FVAL["eye_fp"] > 0.0) & (_FC[:, 2] > 5.1) & (_FC[:, 2] < 5.62)
shell_reg[_sock] = "socket"
# bark grain as colour VARIATION (per-face value streaks), never a dark crease region
_gr = 0.6 * np.cos(2.0 * 7 * np.arctan2(_FC[:, 1], np.abs(_FC[:, 0]) + 0.3) + 0.8 * np.sin(2.1 * _FC[:, 2])) \
    + 0.4 * np.cos(9.0 * _FC[:, 2] + 2.0 * np.abs(_FC[:, 0]))
SHELL_SHADE = 1.0 + 0.05 * _gr
report["iso_cuts"] = {"cuts": cut_log, "socket_faces": int(_sock.sum()), "shell_tris_after_cuts": len(CF),
                      "seconds": round(time.time() - t, 1)}

# =========================================================================== 3. moss SDF (closed lumpy caps)
t = time.time()


def moss_blobs(zone):
    """deterministic blob lists (centre, radius); L-side zones are built for +X and mirrored later"""
    rng = np.random.default_rng({"head": 11, "shoulder": 23, "elbow": 37, "knee": 41}[zone])
    B = []
    if zone == "head":
        top = HEAD_C[2] + HEAD_H[2]
        xs = np.arange(0.0, HEAD_H[0] + 0.01, 0.13)
        ys = np.arange(Y_FACE + 0.06, HEAD_C[1] + HEAD_H[1] - 0.02, 0.13)
        for y in ys:
            for x in xs:
                jx, jy = (rng.random(2) - 0.5) * 0.05
                r = 0.09 + 0.05 * rng.random()
                lift = 0.035 + 0.05 * (1.0 - min(1.0, abs(x) / HEAD_H[0])) * rng.random()
                for sgx in ((1.0, -1.0) if x > 0.01 else (1.0,)):
                    B.append(((sgx * (x + (jx if x > 0.01 else 0.0)), y + jy, top + lift), r))
    elif zone == "shoulder":
        c = np.array(SHOULDER_C); r_ = np.array(SHOULDER_R)
        for y in np.arange(c[1] - 0.50, c[1] + 0.56, 0.13):
            for x in np.arange(c[0] - 0.46, c[0] + 0.50, 0.13):
                jx, jy = (rng.random(2) - 0.5) * 0.06
                px, py = x + jx, y + jy
                q = 1.0 - ((px - c[0]) / (r_[0] * 1.08)) ** 2 - ((py - c[1]) / (r_[1] * 1.05)) ** 2
                if q <= 0.05:
                    continue
                zt = c[2] + r_[2] * math.sqrt(q) + PLATE_PROUD * 0.6
                B.append(((px, py, zt + 0.02), 0.09 + 0.05 * rng.random()))
    elif zone == "elbow":                   # a filled cap on the outer elbow plates (front: x 1.66-2.0, z 3.7-3.85)
        for vv in (ARM_LE - 0.16, ARM_LE - 0.04, ARM_LE + 0.08):
            c, T, u, wv = ARM_AT(vv)
            rr = arm_rad(vv) + PLATE_PROUD + 0.02
            for k in range(6):
                a = math.radians(-75.0 + 150.0 * k / 5.0 + 8.0 * (rng.random() - 0.5))
                p = c + u * rr * math.cos(a) + wv * rr * math.sin(a) + np.array([0.0, 0.0, 0.05])
                B.append((p, 0.10 + 0.035 * rng.random()))
    elif zone == "knee":                    # filled caps on the calf-stump crowns (the mossy knee collar)
        k_ = np.array(KNEE); a_ = np.array(ANKLE)
        for k in range(14):
            a = math.radians(-170.0 + 18.0 * k)
            ai = [abs((a - 2 * math.pi * (i + 0.5) / CALF_N + math.pi) % (2 * math.pi) - math.pi) for i in range(CALF_N)]
            zt = CALF_TOPS[int(np.argmin(ai))]
            ax_ = a_ + (k_ - a_) * (zt - a_[2]) / (k_[2] - a_[2])
            for rr in (0.12, 0.27, 0.42):
                p = ax_ + np.array([rr * math.cos(a), rr * math.sin(a), 0.0])
                p[2] = zt + 0.01 + 0.03 * rng.random()
                B.append((p, 0.10 + 0.035 * rng.random()))
    return B


def sd_moss(P, blobs):
    d = np.full(len(P), 1e9)
    for c, r in blobs:
        d = SD.smin(d, np.linalg.norm(P - np.asarray(c, float), axis=1) - r, MOSS_K)
    return d


MOSS = {}
for zone in ("head", "shoulder", "elbow", "knee"):
    B = moss_blobs(zone)
    C_ = np.array([b[0] for b in B]); R_ = np.array([b[1] for b in B])
    lo_, hi_ = C_.min(0) - R_.max() - 0.05, C_.max(0) + R_.max() + 0.05
    gm = SD.Grid(lo_, hi_, MOSS_STEP, MOSS_BAND)
    gm.apply(lambda P, b=B: sd_moss(P, b), lo_, hi_, 0.0)
    mhv, mhf = SD.polygonise(gm)
    mhf = [list(map(int, f)) for f in mhf]
    mhv, mhf, _cr = keep_islands(mhv, mhf, 0.005)
    mlv, mlf, _sp = decimate(mhv, mhf, MOSS_TRIS[zone], min_frac=0.002)
    MOSS[zone] = {"high": (mhv, mhf), "low": (mlv, mlf), "blobs": len(B),
                  "stats": {"high_tris": len(mhf), "low_tris": tri_count_F(mlf), **dev_stats(mhv, mhf, mlv, mlf)}}
report["moss"] = {z: {"blobs": v["blobs"], **v["stats"]} for z, v in MOSS.items()}
report["moss"]["seconds"] = round(time.time() - t, 1)
print("MOSS", json.dumps({z: v["stats"]["low_tris"] for z, v in MOSS.items()}))


def moss_regions(V, F):
    n = np.array([np.cross(V[f[1]] - V[f[0]], V[f[2]] - V[f[0]]) for f in F])
    nz = n[:, 2] / np.maximum(np.linalg.norm(n, axis=1), 1e-12)
    return ["moss" if z_ > 0.30 else "moss_dark" for z_ in nz]


# =========================================================================== 4. parts (closed; the bake high uses the same)
TONES = [t_[0] for t_ in PLATE_TONES]
TONE_P = np.array([t_[1] for t_ in PLATE_TONES])
PLATE_VAL = {}                     # part name -> per-plate value multiplier (colour variation)


def plate_pick(rng):
    tone = TONES[int(np.searchsorted(np.cumsum(TONE_P) / TONE_P.sum(), rng.random()))]
    jag = JAGS[int(rng.integers(len(JAGS)))]
    val = 1.0 + PLATE_VALUE * (2.0 * rng.random() - 1.0)
    tj = tuple(float(x) for x in 0.025 * rng.random(5))
    return tone, jag, val, tj


def ell_point(cx, cy, rx, ry, th, w):
    """point on an ellipse (centre cx, cy; half axes rx, ry) at parameter th, pushed w along its outward normal"""
    c, s = math.cos(th), math.sin(th)
    n = np.array([c / rx, s / ry]); n = n / np.linalg.norm(n)
    return np.array([cx + rx * c + w * n[0], cy + ry * s + w * n[1]])


def vertical_pt(sec, z_top, th_c, dth):
    """surface callable for a plate on a vertical body section sec(z) -> (cx, cy, rx, ry)"""
    def pt(s, v, w):
        z = z_top - v
        cx, cy, rx, ry = sec(z)
        xy = ell_point(cx, cy, rx, ry, th_c + s * dth, w)
        return np.array([xy[0], xy[1], z])
    return pt


def segment_pt(A, B, rA, rB, lat_ref, th_c, dth):
    """surface callable for a plate on a tilted segment A (top) -> B (bottom), elliptical radii (rx, ry) A -> B; the
    section's x axis = lat_ref made perpendicular to the segment, y axis = lat x down (front = th -90 deg)"""
    A = np.asarray(A, float); B = np.asarray(B, float)
    L = float(np.linalg.norm(B - A)); ax = (B - A) / L
    lat = np.asarray(lat_ref, float) - ax * float(np.dot(lat_ref, ax)); lat = unit(lat)
    dep = np.cross(lat, ax)
    rA = np.broadcast_to(np.asarray(rA, float), (2,)); rB = np.broadcast_to(np.asarray(rB, float), (2,))

    def pt(s, v, w):
        tt = v / L
        c = A + ax * v
        rx, ry = rA + (rB - rA) * min(max(tt, -0.2), 1.2)
        xy = ell_point(0.0, 0.0, rx, ry, th_c + s * dth, w)
        return c + lat * xy[0] + dep * xy[1]
    return pt


def r_eff(rx, ry, th):
    return math.hypot(rx * math.sin(th), ry * math.cos(th))


PARTS = []


def add_part(name, V, F, R, zone, mirror=False, val=None):
    p = EP.Part(name + (".L" if mirror else ""), V, F, R, zone=zone)
    PARTS.append(p)
    if val is not None:
        PLATE_VAL[p.name] = val
    if mirror:
        Vm, Fm = EP.mirror_x(V, F)
        q = EP.Part(name + ".R", Vm, Fm, R, zone=None if zone is None else zone.replace(".L", ".R"))
        PARTS.append(q)
        if val is not None:
            PLATE_VAL[q.name] = val
    return p


def plate(name, pt, length, jag, tone, val, tj, flare, zone, mirror, proud=PLATE_PROUD, bury=PLATE_BURY, nrow=2):
    V, F, R = EP.slab(pt, length, proud, bury, jag, top_jit=tj, flare=flare, nrow=nrow, face=tone, edge="plate_edge")
    add_part(name, V, F, R, zone, mirror=mirror, val=val)


t = time.time()
# ---- torso plates (the +X half built and mirrored; midline plates built once with a symmetric cut)
rng = np.random.default_rng(101)
_tsec = lambda z: (0.0, float(torso_sec(z)[0]), float(torso_sec(z)[1]), float(torso_sec(z)[2]))
for ri, (zt, ln, nh, off, fl) in enumerate(TORSO_ROWS):
    step = math.pi / nh
    ks = range(nh) if off > 0 else range(nh + 1)
    for k in ks:
        th = -0.5 * math.pi + (k + off) * step
        _, cy, rx, ry = _tsec(zt - 0.5 * ln)
        dth = 0.5 * step * PLATE_OVERLAP
        tone, jag, val, tj = plate_pick(rng)
        mid = off == 0 and k in (0, nh)
        if mid:
            jag = ("point", "flat", "notch")[ri % 3]
            tj = (tj[0], tj[1], tj[2], tj[1], tj[0])
        plate("plate.torso.%d.%d" % (ri, k), vertical_pt(_tsec, zt, th, dth), ln, jag, tone, val, tj, fl, "torso",
              mirror=not mid, nrow=3)
# ---- shoulder plates (+X, mirrored): pauldron rows round the outer half of the shoulder
_sf0, _sf1 = SHOULDER_FRUSTUM


def _ssec(z):
    tt = (_sf0[0] - z) / (_sf0[0] - _sf1[0])
    return (SHOULDER_C[0], SHOULDER_C[1], _sf0[1] + (_sf1[1] - _sf0[1]) * tt, _sf0[2] + (_sf1[2] - _sf0[2]) * tt)


rng = np.random.default_rng(202)
for ri, (zt, ln, n, (a0, a1), fl) in enumerate(SHOULDER_ROWS):
    ths = np.radians(np.linspace(a0, a1, n))
    dth = 0.5 * (ths[1] - ths[0]) * PLATE_OVERLAP * 1.1
    for k, th in enumerate(ths):
        tone, jag, val, tj = plate_pick(rng)
        plate("plate.shoulder.%d.%d" % (ri, k), vertical_pt(_ssec, zt, float(th), dth), ln, jag, tone, val, tj, fl,
              "chest", mirror=True)


# ---- limb plates (+X, mirrored): rings of plates round tilted segments
def limb_rows(tag, A, B, rA, rB, rows, zone, seed, lat_ref=(1.0, 0.0, 0.0), proud=PLATE_PROUD):
    rng_ = np.random.default_rng(seed)
    for ri, (vt, ln, n, off, fl) in enumerate(rows):
        step = 2 * math.pi / n
        for k in range(n):
            th = -0.5 * math.pi + (k + off) * step
            dth = 0.5 * step * PLATE_OVERLAP
            tone, jag, val, tj = plate_pick(rng_)
            pt0 = segment_pt(A, B, rA, rB, lat_ref, th, dth)
            pt = (lambda p0, v0: (lambda s, v, w: p0(s, v + v0, w)))(pt0, vt)
            plate("plate.%s.%d.%d" % (tag, ri, k), pt, ln, jag, tone, val, tj, fl, zone, mirror=True, proud=proud)


limb_rows("thigh", HIP, KNEE, (THIGH_R[0],) * 2, (THIGH_R[1],) * 2, THIGH_ROWS, "leg.L", 303)
# arm plates (+X, mirrored): ARM_COLS columns along the bent shoulder -> elbow -> wrist line, each cut into plates of
#   seeded length, so seams never line up into rings and many plates run across the elbow
def arm_pt(th_c, dth, v0):
    def pt(s, v, w):
        c, T, u, wv = ARM_AT(v0 + v)
        r = arm_rad(v0 + v)
        xy = ell_point(0.0, 0.0, r, r, th_c + s * dth, w)
        return c + u * xy[0] + wv * xy[1]
    return pt


rng = np.random.default_rng(404)
for k in range(ARM_COLS):
    th = (k + 0.5) * 2 * math.pi / ARM_COLS
    dth = 0.5 * (2 * math.pi / ARM_COLS) * PLATE_OVERLAP
    v = 0.02 + 0.08 * rng.random()
    i = 0
    while v < ARM_L - 0.15:
        ln = float(rng.uniform(*ARM_LEN))
        if v + ln > ARM_L - 0.30:
            ln = ARM_L + 0.02 - v
        tone, jag, val, tj = plate_pick(rng)
        plate("plate.arm.%d.%d" % (k, i), arm_pt(th, dth, v), ln, jag, tone, val, tj, 0.015, "arm.L", mirror=True,
              proud=PLATE_PROUD + 0.01, nrow=max(3, int(ln / 0.24) + 1))
        v += ln - 0.08
        i += 1
# ---- ankle plate ring (+X leg, mirrored)
(_az0, _ar0), (_az1, _ar1), _an, _al = ANKLE_RING


def _asec(z):
    tt = (_az0 - z) / (_az0 - _az1)
    r = _ar0 + (_ar1 - _ar0) * tt
    return (ANKLE[0], ANKLE[1], r, r)


rng = np.random.default_rng(606)
for k in range(_an):
    th = 2 * math.pi * (k + 0.5) / _an
    tone, jag, val, tj = plate_pick(rng)
    plate("plate.ankle.%d" % k, vertical_pt(_asec, _az0, th, 0.5 * (2 * math.pi / _an) * PLATE_OVERLAP), _al, jag, tone,
          val, tj, 0.04, "shin.L", mirror=True)
# ---- bark-slab beard: two layers of long slabs on the BEARD mass (shell), V-shaped to a point (midline slabs built
#   once with a symmetric cut, the rest +X mirrored); zone torso = the same weights as the mass under them
_bsec = lambda z: (0.0, float(beard_sec(z)[0]), float(beard_sec(z)[1]), float(beard_sec(z)[2]))
rng = np.random.default_rng(707)
_bn, _bdeg = BEARD_COLS
_bdth = 0.5 * math.radians(_bdeg) * 1.30
for k in range(_bn + 1):
    th = math.radians(-90.0 + _bdeg * k)
    ln = BEARD_LEN[0] - BEARD_LEN[1] * k
    tone, jag, val, tj = plate_pick(rng)
    if k == 0:
        jag, tj = "point", (0.0,) * 5
    V, F, R = EP.slab(vertical_pt(_bsec, BEARD_TOP[0], th, _bdth), ln, BEARD_T[0], BEARD_T[1], jag, top_jit=tj,
                      flare=BEARD_FLARE, nrow=5, face=tone, edge="plate_edge")
    add_part("beard.0.%d" % k, V, F, R, "torso", mirror=k > 0, val=val)
for k in range(_bn - 1):
    th = math.radians(-90.0 + _bdeg * (k + 0.5))
    ln = BEARD_LEN2[0] - BEARD_LEN2[1] * k
    tone, jag, val, tj = plate_pick(rng)
    V, F, R = EP.slab(vertical_pt(_bsec, BEARD_TOP[1], th, _bdth * 0.9), ln, 2 * BEARD_T[0] + 0.05, -BEARD_T[0] + 0.01,
                      jag, top_jit=tj, flare=BEARD_FLARE, nrow=4, face=tone, edge="plate_edge")
    add_part("beard.1.%d" % k, V, F, R, "torso", mirror=True, val=val)
# ---- head bark plates (+X, mirrored) round the sides + back of the stump (the face front stays carved)
(_h0, _hstep, _hn), _hl, _hp = HEAD_PLATES
_hc = (HEAD_C[0], HEAD_C[1])


def head_pt(th_c, dth, n=8):
    a, b = HEAD_H[0], HEAD_H[1]
    ztop = HEAD_C[2] + HEAD_H[2]

    def pt(s, v, w):
        t_ = th_c + s * dth
        c, s_ = math.cos(t_), math.sin(t_)
        x = a * math.copysign(abs(c) ** (2.0 / n), c); y = b * math.copysign(abs(s_) ** (2.0 / n), s_)
        nx = math.copysign(abs(x / a) ** (n - 1), x) / a; ny = math.copysign(abs(y / b) ** (n - 1), y) / b
        nn = math.hypot(nx, ny)
        return np.array([_hc[0] + x + w * nx / nn, _hc[1] + y + w * ny / nn, ztop - v])
    return pt


rng = np.random.default_rng(717)
for k in range(_hn):
    tone, jag, val, tj = plate_pick(rng)
    V, F, R = EP.slab(head_pt(math.radians(_h0 + _hstep * k), 0.5 * math.radians(_hstep) * PLATE_OVERLAP), _hl, _hp,
                      0.05, jag, top_jit=tj, flare=0.01, nrow=3, face=tone, edge="plate_edge")
    add_part("plate.head.%d" % k, V, F, R, "head", mirror=True, val=val)
# ---- arm cores + palms (+X, mirrored)
V, F, R = EP.ell_prism([SHOULDER_J, 0.5 * (np.array(SHOULDER_J) + np.array(ELBOW)), ELBOW],
                       [UARM_R[0], 0.5 * sum(UARM_R), UARM_R[1]], [UARM_R[0], 0.5 * sum(UARM_R), UARM_R[1]], 8, "bark",
                       (1.0, 0.0, 0.0))
add_part("arm.upper", V, F, R, "arm.L", mirror=True)
V, F, R = EP.ell_prism([ELBOW, 0.5 * (np.array(ELBOW) + np.array(WRIST)), WRIST], [FARM_R[0], 0.5 * sum(FARM_R), FARM_R[1]],
                       [FARM_R[0], 0.5 * sum(FARM_R), FARM_R[1]], 8, "bark", (1.0, 0.0, 0.0))
add_part("arm.fore", V, F, R, "arm.L", mirror=True)
_pw0 = np.array(WRIST) + 0.12 * unit(np.subtract(WRIST, ELBOW))
V, F, R = EP.ell_prism([_pw0 - 0.05 * unit(np.subtract(KNUCKLE, WRIST)), KNUCKLE], [PALM[0] * 0.92, PALM[0]],
                       [PALM[1], PALM[1] * 0.9], 6, "bark", (1.0, 0.0, 0.0), cap=0.35)
add_part("palm", V, F, R, "hand.L", mirror=True)
# ---- talons: rigid faceted wooden claws (+X, mirrored)
for ti, (b_, c1_, c2_, tip_, r_) in enumerate(TALONS):
    b_, c1_, c2_, tip_ = (np.asarray(p, float) for p in (b_, c1_, c2_, tip_))
    st = [b_, c1_, c2_, 0.5 * (c2_ + tip_), tip_]
    V, F, R, _ = EP.curve_tube(st, [r_, r_ * 0.95, r_ * 0.80, r_ * 0.58, 0.0], ["talon"] * 6, sides=TALON_SIDES,
                               ref=(1.0, 0.0, 0.0), base_cap=0.5)
    add_part("talon.%d" % ti, V, F, R, "hand.L", mirror=True)
# ---- shoulder trunks (+X, mirrored): faceted, splintered pale crowns
for ti, (b_, tip_, r0, r1, jg) in enumerate(TRUNKS):
    V, F, R = EP.snapped_trunk(b_, tip_, r0, r1, TRUNK_SIDES, jg, 800 + ti, side_reg="bark", crown_reg="heartwood",
                               band=0.12, spikes=TRUNK_CROWN[0], bury=0.30, splinter=True, crown_flare=TRUNK_CROWN[1])
    add_part("trunk.%d" % ti, V, F, R, "chest", mirror=True)
# ---- root-claw toes (+X foot, mirrored): faceted flat-bottomed prisms + a bark plate on each toe's top
rng = np.random.default_rng(1101)
for ti, (ang, reach, rx0, ry0) in enumerate(TOES):
    d = np.array([math.cos(math.radians(ang)), math.sin(math.radians(ang)), 0.0])
    lat = np.array([-d[1], d[0], 0.0])                 # z x d: the toe's width axis (then w = T x u points up)
    o = np.array([FOOT_BASE[0][0], FOOT_BASE[0][1], 0.0])
    C = [o + d * reach * sh_ + np.array([0.0, 0.0, z_]) for sh_, z_, _, _ in TOE_PROF]
    rxs = [rx0 * a_ for _, _, a_, _ in TOE_PROF]; rys = [ry0 * b_ for _, _, _, b_ in TOE_PROF]
    V, F, R = EP.ell_prism(C, rxs, rys, TOE_SIDES, "bark", lat, phase=0.0, cap=0.30)
    add_part("toe.%d" % ti, V, F, R, "foot.L", mirror=True, val=1.0 + 0.05 * math.sin(2.3 * ti))
    at_, tl_, cum_ = poly_frame(C, lat, blend=0.08)
    shv = [reach * (TOE_PROF[j][0] - TOE_PROF[0][0]) for j in range(len(TOE_PROF))]

    def toe_pt(s, v, w, at_=at_, rxs=rxs, rys=rys, cum_=cum_, half=math.radians(TOE_PLATE[1])):
        c, T, u, wv = at_(v)
        rx_ = float(np.interp(v, cum_, rxs)); ry_ = float(np.interp(v, cum_, rys))
        xy = ell_point(0.0, 0.0, rx_, ry_, 0.5 * math.pi + s * half, w)
        return c + u * xy[0] + wv * xy[1]
    tone, jag, val, tj = plate_pick(rng)
    V, F, R = EP.slab(toe_pt, TOE_PLATE[0] * tl_, TOE_PLATE[2], TOE_PLATE[3], jag, top_jit=tj, flare=0.015, nrow=4,
                      face=tone, edge="plate_edge")
    add_part("plate.toe.%d" % ti, V, F, R, "foot.L", mirror=True, val=val)
# ---- calf trunk cluster (+X leg, mirrored): stumps round the shin axis; their jagged tops ARE the knee collar
_ka = np.array(KNEE); _aa = np.array(ANKLE)
for ci in range(CALF_N):
    a = 2 * math.pi * (ci + 0.5) / CALF_N
    dxy = np.array([math.cos(a), math.sin(a), 0.0])
    zb, zt = CALF_BASE_Z, CALF_TOPS[ci]
    axz = lambda z: _aa + (_ka - _aa) * (z - _aa[2]) / (_ka[2] - _aa[2])
    base = axz(zb) + dxy * CALF_RING
    tip = axz(zt) + dxy * (CALF_RING + 0.05)
    tip[2] = zt
    V, F, R = EP.snapped_trunk(base, tip, CALF_R[0], CALF_R[1], 8, CALF_JAG, 900 + ci, side_reg="bark",
                               crown_reg="bark_light", band=0.08, spikes=1, bury=0.05)
    add_part("calf.%d" % ci, V, F, R, "shin.L", mirror=True, val=1.0 + 0.05 * math.sin(3.7 * ci))
_sa, _so, _sz, _sl, _sr0, _sr1, _sj = CALF_STUB
_sd = np.array([math.cos(math.radians(_sa)), math.sin(math.radians(_sa)), 0.0])
_sb = np.array([ANKLE[0], ANKLE[1], _sz]) + _sd * _so
V, F, R = EP.snapped_trunk(_sb, _sb + _sd * _sl[0] + np.array([0.0, _sl[1], _sl[2]]), _sr0, _sr1, 6, _sj, 950,
                           side_reg="bark", crown_reg="heartwood", band=0.06, spikes=2, bury=0.12)
add_part("calf.stub", V, F, R, "shin.L", mirror=True)
# ---- leaf sprigs (+X, mirrored)
for si, (b_, d_, ln, ll) in enumerate(SPRIGS):
    V, F, R = EP.sprig(b_, d_, ln, ll, 1000 + si)
    zone = ("head", "chest", "fore.L", "spine", "shin.L")[si]
    add_part("sprig.%d" % si, V, F, R, zone, mirror=True)
# ---- moss islands (L zones mirrored)
MOSS_PARTS = []
for zone, zz in (("head", "head"), ("shoulder", "chest"), ("elbow", "fore.L"), ("knee", "shin.L")):
    mlv, mlf = MOSS[zone]["low"]
    add_part("moss.%s" % zone, mlv, mlf, moss_regions(mlv, mlf), zz, mirror=zone != "head")
report["parts_seconds"] = round(time.time() - t, 1)

# =========================================================================== 5. assemble + centre
ISL = [("shell", CV, CF, list(shell_reg), None)] + [(p.name, p.V, p.F, p.R, p) for p in PARTS]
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
REG = ["bark", "bark_light", "bark_dark", "plate_edge", "heartwood", "socket", "talon", "moss", "moss_dark", "leaf",
       "leaf_stem"]
assert set(RNAME) <= set(REG), sorted(set(RNAME) - set(REG))
rid = np.array([REG.index(r) for r in RNAME], dtype=np.int32)


def jitter(V, F):
    FCc = np.array([np.mean(V[f], 0) for f in F])
    j = (np.sin(FCc @ np.array([12.9898, 78.233, 37.719]) * 43.7585) * 43758.5453) % 1.0
    return 0.97 + 0.06 * j


SHADE = jitter(VALL, FALL)
SHADE[FRANGE["shell"][0]:FRANGE["shell"][1]] *= SHELL_SHADE
for nm_, vv_ in PLATE_VAL.items():
    SHADE[FRANGE[nm_][0]:FRANGE[nm_][1]] *= vv_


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

# facing landmark: the torso centre -> the nose tip on the midline (the carved face leads)
anchor = np.array([0.0, float(torso_sec(3.8)[0]), 3.8]) - SHIFT
landmark = np.array([0.0, Y_FACE - NOSE_TIP[3], NOSE_TIP[1]]) - SHIFT
dvec = landmark - anchor
report["facing"] = {"rule": "torso centre (z 3.8) -> the nose tip (z %.2f) on the midline: the carved face leads" % NOSE_TIP[1],
                    "anchor": anchor.round(4).tolist(), "landmark": landmark.round(4).tolist(),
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
_pt = {"shell": tri_count_F(CF)}
for p in PARTS:
    k_ = ".".join(p.name.split(".")[:2]) if p.name.startswith(("plate", "moss")) else p.name.split(".")[0]
    _pt[k_] = _pt.get(k_, 0) + p.tris()
report["tris"] = {"total": tris_main, "by_kind": _pt, "parts": len(PARTS),
                  "per_part": {"shell": tri_count_F(CF), **{p.name: p.tris() for p in PARTS}}}
report["tier_rationale"] = ("BOSS tier kept from the unit this re-forge replaces (forge improved/eldroot.json; the game "
                            "glb is 28996 tris); window [%d, %d]" % tuple(TRI_BUDGET))
open_e = {name: EP.open_edges(F) for name, V, F, R, p in ISL}
report["open_edges"] = {"total": int(sum(open_e.values())), "open_parts": {k: v for k, v in open_e.items() if v > 0},
                        "closed_parts": len([v for v in open_e.values() if v == 0]),
                        "rule": "every part is a closed solid (two-skin slabs with stitched rims, rings between poles, "
                                "polygonised moss); the shell is a closed SDF surface"}
lo_a = VALL.min(0); hi_a = VALL.max(0)
H = float(hi_a[2] - lo_a[2]); fp = float(max(hi_a[0] - lo_a[0], hi_a[1] - lo_a[1]))
k_fit = min(CELL_MAX_H / H, CELL_MAX_FP / fp)
_pv = {p.name: p.V for p in PARTS}
MIRRORED = [(p.name, p.name[:-2] + ".R") for p in PARTS if p.name.endswith(".L")]
_mirror_dev = max(float(np.abs(_pv[a] * np.array([-1.0, 1.0, 1.0]) - _pv[b]).max()) for a, b in MIRRORED)
report["measure"] = {"bbox": [lo_a.round(4).tolist(), hi_a.round(4).tolist()], "height": round(H, 4),
                     "width_x": round(float(hi_a[0] - lo_a[0]), 4), "depth_y": round(float(hi_a[1] - lo_a[1]), 4),
                     "sheet_px_equivalent": {"height_px": round(100 * H, 1), "width_px": round(100 * float(hi_a[0] - lo_a[0]), 1),
                                             "sheet_front": [635, 419], "sheet_side": [642, 219]},
                     "parts_mirror_x_dev_max": round(_mirror_dev, 9),
                     "ingame": {"height_m": None, "current_game_height_m": GAME_HEIGHT_REF_M,
                                "import_scale_at_current_height": round(GAME_HEIGHT_REF_M / H, 5),
                                "rule": "OPEN (E1): the Conquest import scales the unit to its in-game height"},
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
low["conquest_source"] = "re-forge from scratch: design/reference/eldroot-character-sheet.png (no sculpt)"
low["conquest_scale_policy"] = ("natural proportions in sheet units (1 = 100 sheet px); game scales at import to the "
                                "in-game height (OPEN E1; current game %.2f m) (cell fit report-only)" % GAME_HEIGHT_REF_M)
low["conquest_emission_channel"] = "Glow colour attribute (2nd colour set, glTF COLOR_1 + _GLOW): all black (no glow drawn)"


def _box(names, pad=0.05, extra=None):
    P = np.vstack([VALL[RANGE[n][0]:RANGE[n][1]] for n in names] + ([extra] if extra is not None else []))
    return [(P.min(0) - pad).tolist(), (P.max(0) + pad).tolist()]


_head_sel = CV[(CV[:, 2] > 4.9) & (CV[:, 1] < -0.2)] - SHIFT
_leg_sel = CV[(CV[:, 2] < 1.9) & (CV[:, 0] > 0.0)] - SHIFT
low["conquest_focus"] = json.dumps({
    "hollow_crown": _box(["moss.head", "beard.0.0"], extra=_head_sel),
    "trunk_arm": _box(["arm.fore.L", "palm.L"] + ["talon.%d.L" % k for k in range(len(TALONS))]),
    "shoulder_trunks": _box(["trunk.%d.L" % k for k in range(len(TRUNKS))] + ["moss.shoulder.L"]),
    "trunk_legs": _box(["calf.%d.L" % k for k in range(CALF_N)] + ["calf.stub.L"], extra=_leg_sel),
    "views": {"hollow_crown": [0.0, 5.0], "trunk_arm": [60.0, 12.0], "shoulder_trunks": [35.0, 15.0],
              "trunk_legs": [25.0, 8.0]},
    "axis_xy": [float(-SHIFT[0]), float(-SHIFT[1])]})

if PREVIEW:
    for o in list(scene.objects):
        if o is not low:
            bpy.data.objects.remove(o, do_unlink=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=PREVIEW, copy=True, compress=True)
    print("PREVIEW", json.dumps({k: report.get(k) for k in ("sdf", "retopo", "moss", "iso_cuts", "measure", "facing",
                                                            "open_edges", "regions_area_share")}))
    print("TRIS", json.dumps({"total": report["tris"]["total"], "by_kind": report["tris"]["by_kind"]}))
    sys.stdout.flush(); os._exit(0)

# =========================================================================== 6. bake normal + AO (high = SDF shell + moss highs + every part)
try:
    import addon_utils
    addon_utils.enable("cycles", default_set=False, persistent=False)
except Exception:
    pass
PH_V, PH_F = [HV_s], [list(f) for f in HF]
o_ = len(HV_s)
for zone in ("head", "shoulder", "elbow", "knee"):
    mhv, mhf = MOSS[zone]["high"]
    reps = [(mhv, mhf)] if zone == "head" else [(mhv, mhf), EP.mirror_x(mhv, mhf)]
    for V_, F_ in reps:
        PH_V.append(np.asarray(V_) - SHIFT); PH_F += [[i + o_ for i in f] for f in F_]; o_ += len(V_)
for p in PARTS:
    if p.name.startswith("moss."):
        continue
    PH_V.append(p.V - SHIFT); PH_F += [[i + o_ for i in f] for f in p.F]; o_ += len(p.V)
PH_V = np.vstack(PH_V)
# cage from ALL parts (batch lesson 2026-12-15): the high (shell + moss + every part) sampled against the whole low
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
    "cage_extrusion": BAKE_CAGE, "cage_rule": "3 x the sampled high->low p99 distance over the shell, the moss highs AND "
                                              "every part (floor 0.02)",
    "high_to_low_all_parts_p99": round(float(np.percentile(dev3, 99)), 5),
    "resolution": {"normal": RN, "ao": RA}, "ao": {"distance": AO_DIST, "samples": AO_SAMPLES},
    "high_tris": len(PH_F), "high_rule": "SDF shell (marching tets, grain grooves, carved face) + moss SDF highs + every "
                                         "closed part (the faceted plates / trunks / talons are their own high)",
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


_yc_sp = float(torso_sec(2.9)[0])
FOOT_TIP = (ANKLE[0], -0.55, 0.12)
BONES = [("spine", P_((0.0, _yc_sp, 2.55)), P_((0.0, _yc_sp, 3.55)), "root"),
         ("chest", P_((0.0, _yc_sp, 3.55)), P_((0.0, 0.0, 4.85)), "spine"),
         ("head", P_((0.0, -0.30, 4.95)), P_((0.0, -0.48, 5.85)), "chest")]
ARM_J = {s: [mx(p, sg) for p in (SHOULDER_J, ELBOW, WRIST, KNUCKLE)] for s, sg in (("L", 1.0), ("R", -1.0))}
LEG_J = {s: [mx(p, sg) for p in (HIP, KNEE, ANKLE, FOOT_TIP)] for s, sg in (("L", 1.0), ("R", -1.0))}
for s in ("L", "R"):
    J = ARM_J[s]
    for k, nm in enumerate(("upper_arm", "forearm", "hand")):
        BONES.append(("%s.%s" % (nm, s), P_(J[k]), P_(J[k + 1]), "chest" if k == 0 else
                      "%s.%s" % (("upper_arm", "forearm")[k - 1], s)))
for s in ("L", "R"):
    J = LEG_J[s]
    for k, nm in enumerate(("thigh", "shin", "foot")):
        BONES.append(("%s.%s" % (nm, s), P_(J[k]), P_(J[k + 1]), "root" if k == 0 else
                      "%s.%s" % (("thigh", "shin")[k - 1], s)))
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
    e.use_connect = nm.split(".")[0] in ("forearm", "hand", "shin", "foot")
    e.use_deform = True
bpy.ops.object.mode_set(mode="OBJECT")
DEFORM = [b[0] for b in BONES]
J_ = {n: j for j, n in enumerate(DEFORM)}


def chain_w(P, pts, names, lead=None, lead_len=0.0):
    """weights along a joint polyline: the arc parameter of the nearest point; +-JOINT_BLEND at interior joints; the
    first lead_len of arc blends from the parent bone `lead`"""
    pts = [np.asarray(p, float) for p in pts]
    sl = np.concatenate([[0.0], np.cumsum([np.linalg.norm(b - a) for a, b in zip(pts[:-1], pts[1:])])])
    best_d = np.full(len(P), 1e9); best_s = np.zeros(len(P))
    for k in range(len(pts) - 1):
        ab = pts[k + 1] - pts[k]
        tt = np.clip(((P - pts[k]) @ ab) / float(ab @ ab), 0, 1)
        dd = np.linalg.norm(P - (pts[k] + tt[:, None] * ab), axis=1)
        upd = dd < best_d
        best_d[upd] = dd[upd]; best_s[upd] = sl[k] + tt[upd] * np.linalg.norm(ab)
    W = np.zeros((len(P), len(DEFORM)))
    acc = np.ones(len(P))
    for k, nm in enumerate(names):
        if k < len(names) - 1:
            nxt = smoothstep(sl[k + 1] - JOINT_BLEND, sl[k + 1] + JOINT_BLEND, best_s)
            W[:, J_[nm]] += acc * (1.0 - nxt)
            acc = acc * nxt
        else:
            W[:, J_[nm]] += acc
    if lead is not None:
        e0 = smoothstep(0.0, lead_len, best_s)
        W *= e0[:, None]
        W[:, J_[lead]] += 1.0 - e0
    return W


def zone_weights(Pw, zone):
    """Pw: sheet-frame positions (before the centring shift)"""
    W = np.zeros((len(Pw), len(DEFORM)))
    if zone == "torso":
        wc = smoothstep(SPINE_Z[0], SPINE_Z[1], Pw[:, 2])
        wh = smoothstep(NECK_Z[0], NECK_Z[1], Pw[:, 2]) * smoothstep(-0.05, -0.25, Pw[:, 1])
        W[:, J_["spine"]] = 1.0 - wc
        W[:, J_["chest"]] = wc * (1.0 - wh)
        W[:, J_["head"]] = wc * wh
    elif zone in ("head", "chest", "spine"):
        W[:, J_[zone]] = 1.0
    elif zone.startswith("arm."):
        s = zone[-1]
        W = chain_w(Pw, ARM_J[s], ["upper_arm." + s, "forearm." + s, "hand." + s], lead="chest", lead_len=SHOULDER_LEAD)
    elif zone.startswith("leg."):
        s = zone[-1]
        W = chain_w(Pw, LEG_J[s], ["thigh." + s, "shin." + s, "foot." + s], lead="spine", lead_len=HIP_LEAD)
    elif zone.startswith("foot.") or zone.startswith("shin.") or zone.startswith("hand.") or zone.startswith("fore."):
        nm = {"foot": "foot", "shin": "shin", "hand": "hand", "fore": "forearm"}[zone.split(".")[0]] + "." + zone[-1]
        W[:, J_[nm]] = 1.0
    else:
        raise ValueError(zone)
    return W


Wt = np.zeros((len(VALL), len(DEFORM)))
a_, b_ = RANGE["shell"]
Pw = VALL[a_:b_] + S0
Dsh = np.stack([PART_SDF[gname](Pw) for gname in GROUPS], 1)
own = np.stack([smoothstep(-OWN_BLEND, OWN_BLEND, np.delete(Dsh, j, axis=1).min(1) - Dsh[:, j]) for j in range(len(GROUPS))], 1)
own_s = own.sum(1)
own[own_s <= 1e-9, GROUPS.index("torso")] = 1.0
own /= own.sum(1)[:, None]
for j, gname in enumerate(GROUPS):
    sel = own[:, j] > 0
    if sel.any():
        Wt[a_:b_][sel] += own[sel, j][:, None] * zone_weights(Pw[sel], GROUP_ZONE[gname])
for p in PARTS:
    a_, b_ = RANGE[p.name]
    Wt[a_:b_] = zone_weights(VALL[a_:b_] + S0, p.zone)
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
                  "rule": "shell: soft SDF ownership (+-%.2f) over torso / head / shoulders / legs / feet, each group "
                          "weighted by its zone (torso: spine -> chest over z %.2f-%.2f, head on the neck; legs: thigh -> "
                          "shin -> foot along the joint polyline +-%.2f, the hip top into the spine; feet + roots: foot); "
                          "parts by zone (plates follow the body they sit on, arm plates / cores along the arm chain, "
                          "beard + head moss + crown head, trunks + shoulder plates chest, calf cluster + ankle ring "
                          "shin, palm + talons hand)" % (OWN_BLEND, SPINE_Z[0], SPINE_Z[1], JOINT_BLEND)}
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
    """X rotation +a swings a hanging limb's far end BACK (+Y) and tips an upright bone FORWARD (-Y)."""
    N = CLIPS[clip]
    u = f / N
    P = {}
    if clip == "idle":
        br = 0.5 - 0.5 * math.cos(TAU * 2 * u)                       # 0..1, two slow breaths per loop
        P["spine"] = ((0.0, 0.0, IDLE_LIFT * br), [("Y", IDLE_SWAY * math.sin(TAU * u))], None)
        P["chest"] = (None, [("X", -IDLE_BREATH * br), ("Y", -0.5 * IDLE_SWAY * math.sin(TAU * u - 0.4))], None)
        P["head"] = (None, [("X", IDLE_HEAD * math.sin(TAU * 2 * u - 1.0) + 0.6 * IDLE_BREATH * br)], None)
        for s, sg in (("L", 1.0), ("R", -1.0)):
            P["upper_arm." + s] = (None, [("X", IDLE_ARM[0] * math.sin(TAU * u + (0.0 if s == "L" else 1.3))),
                                          ("Y", -sg * 0.6 * IDLE_ARM[0] * br)], None)
            P["forearm." + s] = (None, [("X", IDLE_ARM[1] * math.sin(TAU * u - 0.9 + (0.0 if s == "L" else 1.3)))], None)
    else:
        # two lumbering steps: leg L swings over u 0..0.5 (phase 0..pi), stands over 0.5..1; R is half a loop behind
        sh = -math.sin(TAU * u)                                     # +1 = weight over the L foot (u = 0.75)
        bob = -WALK_BOB * math.cos(TAU * 2 * u)                     # low at each footfall (u = 0, 0.5)
        P["spine"] = ((WALK_SHIFT * sh, 0.0, bob), [("Y", WALK_ROLL * sh), ("Z", -WALK_YAW * math.cos(TAU * u))], None)
        P["chest"] = (None, [("X", WALK_LEAN + 0.8 * math.sin(TAU * 2 * u - 0.6)), ("Y", -0.6 * WALK_ROLL * sh),
                             ("Z", 0.6 * WALK_YAW * math.cos(TAU * u))], None)
        P["head"] = (None, [("Y", -0.35 * WALK_ROLL * sh), ("X", -0.5 * WALK_LEAN + 1.0 * math.sin(TAU * 2 * u - 1.2))], None)
        for s, ph in (("L", 0.0), ("R", math.pi)):
            phi = (TAU * u + ph) % TAU
            th = STEP_THIGH * math.cos(phi)                         # +: foot back; swing (phi < pi): back -> front
            kn = STEP_KNEE * math.sin(phi) ** 2 if phi < math.pi else 0.0
            P["thigh." + s] = (None, [("X", th - 0.45 * kn)], None)
            P["shin." + s] = (None, [("X", kn)], None)
            P["foot." + s] = (None, [("X", -(th + 0.55 * kn))], None)
            P["upper_arm." + s] = (None, [("X", -WALK_ARM * math.cos(phi))], None)
            P["forearm." + s] = (None, [("X", -0.4 * WALK_ARM * math.cos(phi - 0.5))], None)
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
_foot_v = {s: np.nonzero(np.argmax(Wt, 1) == J_["foot." + s])[0] for s in ("L", "R")}
for cn, N in CLIPS.items():
    K.assign_action(rig, NEW_ACTS[cn])
    first = last = None
    minz, root_off, footz = [], [], []
    for f in range(1, N + 2):
        scene.frame_set(f)
        C = eval_coords(low)
        samples.append(C[::11])
        if f == 1:
            first = C
        if f == N + 1:
            last = C
        minz.append(float(C[:, 2].min()))
        footz.append([float(C[_foot_v[s], 2].min()) for s in ("L", "R")])
        root_off.append(float((rig.matrix_world @ rig.pose.bones["root"].head).length))
    footz = np.array(footz)
    clip_rep[cn] = {"frames": [1, N + 1], "period_frames": N, "seconds": round(N / K.FPS, 3), "cyclic": True,
                    "seam_mm": round(float(np.linalg.norm(first - last, axis=1).max()) * 1000, 6),
                    "root_offset_max": round(max(root_off), 8), "min_z": round(min(minz), 4),
                    "foot_lowest_z": {s: [round(float(footz[:, i].min()), 4), round(float(footz[:, i].max()), 4)]
                                      for i, s in enumerate(("L", "R"))},
                    "status": "PLACEHOLDER"}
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
rig["conquest_rig"] = ("eldroot v1: root > spine > chest > head; chest > upper_arm.{L,R} > forearm > hand (the four "
                       "talons ride the hand, static); root > thigh.{L,R} > shin > foot (legs on the root: the pelvis "
                       "shifts / bobs while the feet stay planted)")
low["conquest_clips"] = ["idle", "walk"]
low["conquest_clip_status"] = ("PLACEHOLDER written to the answered intent (artist 2026-09-24: 'should be able to stand "
                               "and walk with slow lumbering steps'): idle = slow heavy breathing (chest heave, pelvis "
                               "lift, sway, head nod, arm drift; 4 s); walk = in-place slow lumbering steps (3 s, two "
                               "steps): thigh sweep, swing knee lift, feet kept level, heavy pelvis shift + roll over the "
                               "stance foot, a low bob at each footfall, chest lean, opposite arm swing")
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
              "structure": "armature identity + skinned 'eldroot' (one opaque body material); natural sheet scale; "
                           "in-game height OPEN (E1; current %.2f m -> import scale %.5f); report-only cell fit %.5f"
                           % (GAME_HEIGHT_REF_M, GAME_HEIGHT_REF_M / H, k_fit)}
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
