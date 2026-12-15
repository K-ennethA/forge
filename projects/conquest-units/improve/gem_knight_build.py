"""Gem Knight (re-forge, from-scratch from the artist's sheet) -- the MODEL, one headless run (firefly pattern).

    blender --background --factory-startup --python improve/gem_knight_build.py -- \
        [--preview <out.blend>]          (geometry + regions + palette + materials only: no bake, no rig -- fast look loop)
        [--digest-only <out.json>]       (the whole pipeline, saves NOTHING but the digest json: the twin determinism probe)
        [--set NAME=value ...]           (exploration override of a tunable constant; the committed build uses none)

Spec: design/review-log.md 2026-12-15 "NEW UNIT: Re-forge batch of the oldest models" (GEM KNIGHT bullet) + the sheet
design/reference/gem_knight-character-sheet.png (Astra gem_knight-v4, artist-approved). Artist (verbatim): "gem knight is
just a solider in this whereas in the original style he is a set of gems connected through mangetism and elecricity".
Binding reading: NOT a body in armour - SEPARATE faceted emerald gems floating apart: pointed gem head (two cyan light
slits), wide V-shaped chest/shoulder gem, two long arm shards hanging from the shoulders, a small glowing cyan diamond core
below the chest, two pointed leg shards; cyan-white jagged electric arcs link every gap.

RE-FORGE of conquest_character_id 'gem_knight' (roster display name "Geode"; current game model
Conquest/game/characters/models/earth/geode_forge.glb, read-only): keeps its tier (HERO, tri window [4000, 20000] as
improve/geode_build.py declared) and its in-game height (natural proportions, the game fits the cell at import: both the
old model (24.04 x 17.85 u) and this one are HEIGHT-bound -> 1.8 m). Nothing is written into the Conquest checkout.

UNITS: sheet units -- 1 unit = 100 px of the sheet's FRONT view; z = (716 - y_px) / 100, x = (x_px - 273.5) / 100
(intake.json views.front). Depth y comes from the SIDE view (faces image-left; y = (x_px - 1029.5) / 100 x SIDE_K,
z_side scaled by SIDE_K = 5.49 / 5.59 onto the front height: the side is drawn 1.8 % taller) and from the frozen Pixal3D
proxy (intake.json proxy, sha 13582b9b, gate PASS 'reliable', mean IoU 0.896): its sections are cited where used
(proxy y = sheet-side y - 0.135: the proxy is bbox-centred, the sheet side axis is the leg contact).

Pipeline:
  1. GEMS = closed faceted parts (gem_knight_parts.py): head (8-gon ring gem, a ridge to the front), chest (pillow gem on
     the sheet's front outline, shoulder tips swept back), arm shards, leg shards, core diamond (4-gon bipyramid). No
     organic SDF body: the sheet draws none (deviation from BUILD_CONTRACT step 2, reported).
  2. LOW = every gem with its sharp edges CHAMFERED (bmesh bevel, EDGE_SEG segments, edges sharper than EDGE_MIN_ANGLE; tips kept sharp): the chamfers are the 'edge' region (the
     sheet's light facet ridges) and carry the tier's tri window. HIGH (bake source) = the same gems with ROUNDED edges
     (3 segments, HIGH_ROUND_W) + arcs.
  3. REGIONS: crown / girdle / pavilion by the facet's facing (a symmetric up-front light: no left/right bias), edge,
     eye (the two slits: slanted parallelogram pockets recessed into the head's front facets), core + core_edge, arc.
  4. ARCS: per gap one jagged closed tube (square section) buried in both gems: head-chest, chest-arm L/R, chest-core,
     core-leg L/R; skinned along their length from one gem's bone to the other's.
  5. palette -> Col / Glow, flat shaded, Smart UV, bake normal + AO against the FLAT low (BUILD_CONTRACT step 5).
  6. RIG: root (non-deform) > chest, head, arm.L, arm.R, core, leg.L, leg.R (one bone per gem, all under root; rigid 1.0
     weights). Clips idle + walk are PLACEHOLDERS (movement intent not yet given by the artist).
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
import gem_knight_parts as GP  # noqa: E402

# =========================================================================== TUNABLE CONSTANTS
# (artist-facing names in the comments; sheet units = sheet px / 100; front -Y, floor z = 0 at the leg tips)
UNIT = "gem_knight"
CHAR_ID = "gem_knight"                # roster id (Conquest roster/gem_knight.tres, display name "Geode") - a RE-FORGE
TIER = "hero"                         # kept from the current unit (geode_build.py: hero)
TRI_BUDGET = [4000, 20000]            # kept from the current unit's declared window (geode_build.py TRI_BUDGET)
CELL_MAX_H, CELL_MAX_FP = 1.8, 1.9    # Conquest hero ceilings -- REPORT ONLY (scale policy 2026-09-25)
SIDE_K = 5.49 / 5.59                  # side view drawn 1.8 % taller than the front (intake height_check): side px -> front
# ---- head: a ring gem on a vertical spine (front view half-WIDTH, side view half-DEPTH per ring)
HEAD_N = 8                            # "head facets": ring sides (one vertex = the front ridge between the eye slits)
HEAD_POLES = (4.28, 5.48)             # "head bottom / crown tip" z (front y 744 -> 4.28 blunt bottom; crown tip y 168 -> 5.48)
HEAD_RINGS = [(4.31, 0.09, 0.09),     # (z, half-width, half-depth): front y 285 +-0.09; side z_s 4.38 (x SIDE_K) +-0.10
              (4.42, 0.27, 0.20),     # front y 274 +-0.27; side z_s 4.50 +-0.21
              (4.60, 0.34, 0.27),     # front y 256 +-0.34 (widest); side z_s 4.68 +-0.28
              (4.83, 0.29, 0.285),    # front y 233 +-0.29; side z_s 4.92 +-0.29 (deepest)
              (5.07, 0.19, 0.245),    # front y 209 +-0.19; side z_s 5.16 +-0.23 (x 1/SIDE_K)
              (5.30, 0.09, 0.155)]     # front y 186 +-0.09; side z_s 5.40 +-0.135: the crown is a front-back WEDGE (blunt
                                      #   in the side view, pointed in the front view)
HEAD_Y = 0.0                          # head centre depth (side view runs -0.29 .. +0.28 at z_s 4.92)
# ---- eye slits: two SLANTED PARALLELOGRAM pockets recessed into the two front facets above the head's widest ring
#      (facet = ring 2 z 4.60 -> ring 3 z 4.83; u = 0 at the front ridge -> 1 at the j 1 corner x 0.24, v = 0 -> 1 up it).
#      Sheet front view cyan mask (px cols 253-265 / 284-297, rows 230-257), creature's left slit:
#        inner edge (x 0.085, px col 282): z 4.66 .. 4.86      outer edge (x 0.205, px col 294): z 4.59 .. 4.76
#      i.e. both the top and the bottom edge DROP toward the outside (inner corners higher; the HEAD panel crop at
#      px 1240-1380 x 100-200 draws the same). The sheet's slit spills ~0.03 past both facet edges; here it is kept
#      SLIT_MARGIN inside the facet (the HIGH rounding needs >= HIGH_ROUND_W of facet round the rim), keeping its
#      slant (top drops 0.062, bottom 0.044 over its width; sheet 0.10 / 0.07) and its x span.
SLIT_RIM_UV = [(0.37, 0.30),          # inner-bottom (corner A side, the front ridge): x 0.089, z 4.67
               (0.90, 0.11),          # outer-bottom (corner B side):                  x 0.216, z 4.63
               (0.90, 0.62),          # outer-top    (corner C side):                  x 0.20,  z 4.74
               (0.37, 0.89)]          # inner-top    (corner D side):                  x 0.08,  z 4.80
SLIT_DEPTH = 0.025                    # pocket floor depth below the facet (glowing floor + walls; rim kept sharp)
SLIT_MARGIN = 0.023                   # min facet left round the rim (asserted; > HIGH_ROUND_W)
# ---- chest: pillow gem. Outline = the sheet FRONT view's chest silhouette, right half (creature's left, x >= 0), from
#      the V-notch round the shoulder tip to the bottom point (front rows y 286-478, see the lane report's table)
CHEST_OUTLINE = [(0.00, 3.86),        # V-notch bottom (y 330: the centre fills from here down)
                 (0.23, 3.89), (0.36, 4.06),                 # notch edge (y 328 / 310)
                 (0.50, 4.19),        # notch top corner (y 297)
                 (0.85, 4.21),        # shoulder top edge (y 295-296: runs to x 0.82)
                 (1.23, 4.13),        # SHOULDER TIP (y 302: outer-most x 1.23)
                 (1.07, 3.88),        # shoulder underside (y 316 x 1.13 / y 328 x 1.07)
                 (0.95, 3.66),        # under the shoulder, where the chest-arm arc leaves (y 338-352: 1.00 -> 0.95)
                 (0.98, 3.47),        # lower shoulder corner (y 370: +-0.98)
                 (0.60, 3.28),        # the step into the V taper (y 380 x 0.80 / y 388 x 0.60)
                 (0.49, 3.16),        # V taper top (y 400); the taper is straight to the point (y 424 x 0.34 on the line)
                 (0.06, 2.42),        # (y 474)
                 (0.00, 2.37)]        # bottom point (y 479)
CHEST_CENTRE = (0.0, 3.35)            # the FRONT rings step in toward this (x, z): the front bulge (side z_s 3.30-3.54)
CHEST_CENTRE_BACK = (0.0, 3.62)       # the BACK rings step toward this: the back bulge (side rear-most x_s 0.73 at z_s 3.72;
                                      #   the swept shoulders lift the girdle's share of it)
CHEST_Y_TIP, CHEST_Y_TOP = -0.15, 0.0 # "chest lean": girdle depth at the bottom point / at the top (side: the bottom
                                      #   point sits at x_s -0.15 (y 475))
CHEST_SWEEP = 0.28                    # "shoulder sweep": the shoulder tips' girdle swept back this far (side: the hook top
                                      #   spans x_s 0.07..0.39 at z_s 4.14)
CHEST_SWEEP_X = (0.30, 1.10)          # the sweep ramps in between these |x|
CHEST_FRONT = [(0.74, 0.80, -0.19), (0.22, 0.56, -0.34)]  # "chest front facets": (ring scale x, scale z toward the
CHEST_FRONT_APEX = -0.40              #   centre, depth off the girdle) + the apex: lands at -0.47 (side front-most x_s
                                      #   -0.46 at z_s 3.30-3.54, receding to -0.35 at z_s 3.0 and -0.21 at z_s 3.96). The
                                      #   tall narrow inner ring is the KEEL: the sheet's central ridge down the V
CHEST_BACK = [(0.74, 0.80, 0.42), (0.30, 0.50, 0.66)]     # "chest back facets": the back bulge reaches ~0.73 (side x_s
CHEST_BACK_APEX = 0.74                #   0.73 at z_s 3.72; proxy z 3.595 y -0.565..0.565 -> sheet -0.43..0.70, sha 13582b9b)
CHEST_POINT_THIN = (0.55, 2.37, 3.30) # "lower chest thickness" (front): ring depths x this at the bottom point, ramping to
                                      #   x 1 by z 3.30 (side: the front edge recedes to x_s -0.21 at z_s 2.64)
CHEST_BACK_THIN = (0.45, 2.37, 3.70)  # the same for the back (side: x_s 0.48 at z_s 3.24, 0.43 at 3.12 under the hook)
# ---- arm shards (creature's LEFT, x > 0; the right is its mirror): spine poles + interior (x, z, half-width)
ARM_TOP = (1.25, 3.60)                # arm top point (front y 356: the shard's narrow top under the shoulder)
ARM_TIP = (1.96, 1.66)                # arm tip (front y 550: x 1.92-2.00)
ARM_RINGS = [(1.35, 3.40, 0.14),      # front y 376 [1.21, 1.49]
             (1.505, 3.04, 0.185),    # y 412 [1.32, 1.69]
             (1.615, 2.74, 0.185),    # y 442 [1.43, 1.80]
             (1.69, 2.38, 0.19),      # y 478 [1.50, 1.88] (widest)
             (1.72, 2.14, 0.18),      # y 502 [1.54, 1.90]
             (1.80, 1.96, 0.115)]     # y 520 [1.69, 1.92]
ARM_DEPTH = 1.2                       # "arm thickness": half-depth / half-width: the shard is a front-back BLADE (side view
                                      #   y 420-450: the arm spans x_s -0.08..+0.40 = 0.47 deep vs 0.37 wide in front;
                                      #   proxy z 2.288: depth 0.425 vs width 0.39, sha 13582b9b)
ARM_Y = 0.14                          # arm centre depth (side y 450: x_s -0.08..0.375 -> 0.15 x SIDE_K; proxy z 2.288
                                      #   y_centre -0.028 -> sheet +0.107)
ARM_N = 8                             # "arm facets"
ARM_TWIST = -90.0                     # ring phase: a ridge to the front
# ---- leg shards (creature's LEFT): the top spike points up-inward (the core-leg arc lands on it), widest at z 0.95
LEG_TOP = (0.56, 1.44)                # front y 572: the spike top
LEG_TIP = (0.80, 0.00)                # front y 716 (the floor contact, x 0.77-0.82)
LEG_RINGS = [(0.60, 1.35, 0.05, 0.10),    # (x centre, z, half-width, half-depth): front y 581 [0.56, 0.66]; side z_s 1.38
                                          #   +-0.10 (the spike is a front-back wedge, blunt in the side view)
             (0.64, 1.24, 0.12, 0.14),    # front y 592 [0.55, 0.79]; side z_s 1.32 +-0.135
             (0.69, 1.10, 0.22, 0.19),    # y 606 [0.48, 0.91]; side +-0.19
             (0.635, 0.95, 0.30, 0.23),   # y 621 [0.34, 0.92] (the inner spur + outer shoulder); side +-0.23 (proxy z 0.981
                                          #   depth 0.50 over both legs' overlap, sha 13582b9b)
             (0.665, 0.76, 0.245, 0.21),  # y 640 [0.42, 0.91]
             (0.705, 0.62, 0.195, 0.19),  # y 654 [0.51, 0.90]
             (0.735, 0.45, 0.13, 0.145),  # y 671 [0.60, 0.88]
             (0.765, 0.25, 0.075, 0.11)]  # y 691 [0.69, 0.85]
LEG_Y = 0.0                           # leg centre depth (side: the legs' contact is the side axis)
LEG_N = 8                             # "leg facets"
# ---- core diamond (front y 492-545: top z 2.24, equator z 1.96 +-0.17, bottom z 1.71; side: +-0.13, centre x_s -0.135)
CORE_Z = (1.71, 1.96, 2.24)           # bottom pole, girdle (the widest row, y 520), top pole: a clean bipyramid
CORE_R = (0.17, 0.13)                 # "core size": half-width / half-depth
CORE_Y = -0.13                        # core depth (side cyan x_s -0.26 .. -0.01)
# ---- chamfers (the light facet ridges) and the bake high
EDGE_W = 0.012                        # "facet ridge width": chamfer on every sharp gem edge (1.2 sheet px)
EDGE_SEG = 2                          # "ridge rounding": chamfer segments on the low (2 = a rounded, light-catching ridge;
                                      #   also what carries the hero window: 1 segment lands ~3.2k tris, under 4000)
EDGE_MIN_ANGLE = 20.0                 # "ridge threshold": only edges sharper than this (deg) get a chamfer ridge
HIGH_ROUND_W, HIGH_SEG = 0.02, 3      # the bake high's rounded edge: width, segments
PLANAR_TOL = 0.0015                   # quads further than this from planar are split before the chamfer
# ---- electric arcs: (name, from bone, to bone, start (x, y, z), end (x, y, z), segments, zigzag amplitude, seed)
ARC_R = 0.028                         # "arc thickness": tube radius (sheet strokes ~4 px; the old geode's arcs read too thin)
ARC_SIDES = 6                         # "arc roundness": tube sides
ARC_DEPTH_AMP = 0.3                   # the zigzag's share pushed front-back (gives the arcs some depth)
# endpoints are filled in after the gems exist (see ARC_SPEC below) -- these are the per-arc look knobs:
ARC_LOOK = {"head_chest": (6, 0.45, 1.0), "chest_core": (3, 0.4, 2.0), "chest_arm": (5, 0.45, 3.0),
            "core_leg": (8, 0.45, 4.0)}   # "arc jaggedness": (segments, zigzag amplitude in segment lengths, seed)
# ---- regions (tone by facet facing; a symmetric light from above-front so left and right read the same)
TONE_LIGHT = (0.0, -0.45, 0.89)
CROWN_DOT, PAVILION_DOT = 0.55, -0.05 # n . light above -> crown (bright), below -> pavilion (dark), between -> girdle
# ---- bake
BAKE_RES = (1024, 512)                # normal, AO texture sizes (the scaffolded bake_diff limits assume these)
# ---- clips (PLACEHOLDER until the artist gives the movement intent): 24 fps, integer cycles per loop
IDLE_N = 96                           # "idle loop": 4 s
IDLE_FLOAT = 0.045                    # "float bob": the floating gems' z amplitude (units) at 2 cyc
IDLE_LAG = {"chest": 0.0, "head": 0.7, "arm": 0.45, "core": 1.1}   # phase lag (rad) behind the chest: a magnetic ripple
IDLE_HEAD_EXTRA = 0.025               # the head floats a little more than the chest
IDLE_ARM_SWAY = 3.0                   # deg the arm shards sway out/in (2 cyc)
IDLE_CORE_SPIN = 1                    # core turns per loop about its own axis
IDLE_CORE_PULSE = 0.06                # core scale +- (4 cyc)
IDLE_LEG_LIFT = 0.012                 # the leg shards hover this much off the floor at the top of their bob
WALK_N = 48                           # "walk loop": 2 s
WALK_LEG_SWING = 18.0                 # leg shard swing deg about X (1 cyc, legs in antiphase)
WALK_LEG_LIFT = 0.10                  # extra lift of the swinging leg (units)
WALK_ARM_SWING = 12.0                 # arm shard counter-swing deg
WALK_BOB = 0.05                       # body bob (2 cyc)
WALK_ROLL = 2.0                       # chest roll deg (1 cyc)
WALK_LEAN = 4.0                       # chest forward lean deg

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
          "design/reference/gem_knight-character-sheet.png (re-forge of the existing unit; old model geode_forge.glb)",
          "tier": TIER, "tri_budget": TRI_BUDGET,
          "units": "sheet units: 1 unit = 100 px of the sheet's front view; floor z = 0 at the leg tips",
          "proxy": "design/reference/gem_knight/proxy (sha 13582b9b, gate PASS reliable): sections cited in the constants",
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


for o in list(bpy.data.objects):                 # factory scene: cube, camera, light never reach the outputs
    bpy.data.objects.remove(o, do_unlink=True)
for m in list(bpy.data.meshes):
    bpy.data.meshes.remove(m)

# =========================================================================== 1. gems (closed faceted parts)
GEMS = {}            # name -> (V, F, bone, kind)   kind: 'gem' | 'core'


def add_lr(name, V, F, kind):
    GEMS[name + ".L"] = (V, F, name + ".L", kind)
    V2, F2 = GP.mirror_x(V, F)
    GEMS[name + ".R"] = (V2, F2, name + ".R", kind)


# head
_hs = [(0.0, HEAD_Y, HEAD_POLES[0])] + [(0.0, HEAD_Y, z) for z, _, _ in HEAD_RINGS] + [(0.0, HEAD_Y, HEAD_POLES[1])]
HV0, HF0, _, HEAD_RING_IDX = GP.ring_gem(_hs, [r[1] for r in HEAD_RINGS], [r[2] for r in HEAD_RINGS], HEAD_N, -90.0)
GEMS["head"] = (HV0, HF0, "head", "gem")
# chest
_half = CHEST_OUTLINE
OUTLINE = [tuple(p) for p in _half] + [(-x, z) for x, z in reversed(_half[1:-1])]   # closed: notch -> one half -> tip -> other
SHOULDER_TIP = max(_half, key=lambda p: p[0])


def girdle_y(x, z):
    lean = CHEST_Y_TIP + (CHEST_Y_TOP - CHEST_Y_TIP) * float(np.clip((z - 2.37) / (4.21 - 2.37), 0.0, 1.0))  # linear
    return lean + CHEST_SWEEP * float(smoothstep(CHEST_SWEEP_X[0], CHEST_SWEEP_X[1], abs(x)))


CV0, CF0, _ = GP.pillow_gem(OUTLINE, CHEST_CENTRE, girdle_y, CHEST_FRONT, CHEST_BACK, centre_back=CHEST_CENTRE_BACK,
                            apex_dy=(CHEST_FRONT_APEX, CHEST_BACK_APEX),
                            depth_k=tuple((lambda x, z, T=T_: T[0] + (1.0 - T[0]) * float(smoothstep(T[1], T[2], z)))
                                          for T_ in (CHEST_POINT_THIN, CHEST_BACK_THIN)))
GEMS["chest"] = (CV0, CF0, "chest", "gem")
# arm L
_as = [(ARM_TOP[0], ARM_Y, ARM_TOP[1])] + [(x, ARM_Y, z) for x, z, _ in ARM_RINGS] + [(ARM_TIP[0], ARM_Y, ARM_TIP[1])]
_tilt = math.atan2(ARM_TOP[0] - ARM_TIP[0], ARM_TOP[1] - ARM_TIP[1])      # the shard leans out: horizontal widths ->
AV0, AF0, _, _ = GP.ring_gem(_as, [w * math.cos(_tilt) for _, _, w in ARM_RINGS],   # perpendicular ring half-widths
                             [w * ARM_DEPTH for _, _, w in ARM_RINGS], ARM_N, ARM_TWIST)
add_lr("arm", AV0, AF0, "gem")
# leg L
_ls = [(LEG_TOP[0], LEG_Y, LEG_TOP[1])] + [(x, LEG_Y, z) for x, z, _, _ in LEG_RINGS] + [(LEG_TIP[0], LEG_Y, LEG_TIP[1])]
LV0, LF0, _, _ = GP.ring_gem(_ls, [r[2] for r in LEG_RINGS], [r[3] for r in LEG_RINGS], LEG_N, -90.0)
add_lr("leg", LV0, LF0, "gem")
# core
_cs = [(0.0, CORE_Y, z) for z in CORE_Z]
KV0, KF0, _, _ = GP.ring_gem(_cs, [CORE_R[0]], [CORE_R[1]], 4, 0.0)
GEMS["core"] = (KV0, KF0, "core", "core")

# eye slits: pockets in the head facets between rings 2 (z 4.60) and 3 (z 4.83): front ridge vertex j 0 -> j 1 (x > 0 =
# L) and j 0 -> j HEAD_N-1 (x < 0 = R; the ring is mirror-symmetric, so the same (u, v) give the mirror image)
_r2, _r3 = HEAD_RING_IDX[2], HEAD_RING_IDX[3]
HEAD_TOP_IDX = len(HV0) - 1
HV1, HF1, _pl = GP.facet_pocket(HV0, HF0, _r2[0], _r2[1], _r3[1], _r3[0], SLIT_RIM_UV, SLIT_DEPTH)
HV1, HF1, _pr = GP.facet_pocket(HV1, HF1, _r2[0], _r2[HEAD_N - 1], _r3[HEAD_N - 1], _r3[0], SLIT_RIM_UV, SLIT_DEPTH)
SLIT_IDS = _pl + _pr
GEMS["head"] = (HV1, HF1, "head", "gem")


def _seg_dist(p, a, b):
    t_ = float(np.clip(np.dot(p - a, b - a) / np.dot(b - a, b - a), 0.0, 1.0))
    return float(np.linalg.norm(p - (a + t_ * (b - a))))


_fc = [HV0[_r2[0]], HV0[_r2[1]], HV0[_r3[1]], HV0[_r3[0]]]
SLIT_RIM_MARGIN = min(_seg_dist(HV1[i], _fc[k], _fc[(k + 1) % 4]) for i in _pl[:4] for k in range(4))
assert SLIT_RIM_MARGIN >= SLIT_MARGIN, SLIT_RIM_MARGIN
_sl, _sr = HV1[_pl], HV1[_pr]
SLIT_MIRROR_ERR = float(np.abs(_sl * [-1, 1, 1] - _sr).max())
assert SLIT_MIRROR_ERR < 1e-9, SLIT_MIRROR_ERR


# =========================================================================== 2. chamfer (low) / rounded (high)
def bevel(V, F, width, segments, keep=()):
    """-> V, F (triangles), chamfer flag per face. Non-planar quads are split first; only edges sharper than
    EDGE_MIN_ANGLE are bevelled (deterministic bmesh ops)."""
    bm = bmesh.new()
    vs = [bm.verts.new(p) for p in V]
    for f in F:
        bm.faces.new([vs[i] for i in f])
    bm.normal_update()
    npl = []
    for f in bm.faces:
        if len(f.verts) > 3:
            c = f.calc_center_median(); n_ = f.normal
            if max(abs((v.co - c).dot(n_)) for v in f.verts) > PLANAR_TOL:
                npl.append(f)
    if npl:
        bmesh.ops.triangulate(bm, faces=npl, quad_method="BEAUTY", ngon_method="BEAUTY")
    bm.normal_update()
    lay = bm.faces.layers.int.new("chamfer")
    bm.verts.index_update()
    keep = set(int(k) for k in keep)              # tips stay SHARP: a chamfer would truncate them (silhouette + floor)
    edges = [e for e in bm.edges if len(e.link_faces) == 2 and math.degrees(e.calc_face_angle(0.0)) > EDGE_MIN_ANGLE
             and e.verts[0].index not in keep and e.verts[1].index not in keep]
    verts = list({v for e in edges for v in e.verts})
    verts.sort(key=lambda v: v.index)
    res = bmesh.ops.bevel(bm, geom=edges + verts, offset=width, offset_type="OFFSET", segments=segments, profile=0.5,
                          affect="EDGES", clamp_overlap=True)
    for f in res["faces"]:
        f[lay] = 1
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3], quad_method="BEAUTY", ngon_method="BEAUTY")
    bm.verts.index_update(); bm.faces.index_update()
    V2 = np.array([v.co[:] for v in bm.verts])
    F2 = [[v.index for v in f.verts] for f in bm.faces]
    ch = np.array([f[lay] for f in bm.faces], bool)
    bm.free()
    # canonical order: bmesh bevel orders its new elements through pointer-keyed hashes (run-to-run face order differed
    # in the first twin probe, same triangles). Vertices sorted by rounded position, each face rotated to start at its
    # lowest vertex (winding kept), faces sorted by their vertex tuples -> identical arrays every run.
    Vr = np.round(V2, 6)
    ov = np.lexsort((Vr[:, 2], Vr[:, 1], Vr[:, 0]))
    remap = np.empty(len(ov), dtype=np.int64); remap[ov] = np.arange(len(ov))
    F3 = []
    for f in F2:
        g = [int(remap[i]) for i in f]
        k = g.index(min(g))
        F3.append(g[k:] + g[:k])
    of = sorted(range(len(F3)), key=lambda i: F3[i])
    return V2[ov], [F3[i] for i in of], ch[of]


t = time.time()
LOW, HIGHP = {}, {}
TIPS = {}
for name, (V, F, bone, kind) in GEMS.items():
    if name == "chest":                           # the girdle's bottom point + the two shoulder tips
        TIPS[name] = [OUTLINE.index((0.0, 2.37)), OUTLINE.index(SHOULDER_TIP), OUTLINE.index((-SHOULDER_TIP[0], SHOULDER_TIP[1]))]
    elif name == "head":                          # poles + the slit pockets (rim + floor stay sharp: crisp slits)
        TIPS[name] = [0, HEAD_TOP_IDX] + SLIT_IDS
    else:                                         # ring gems: the two poles
        TIPS[name] = [0, len(V) - 1]
    LOW[name] = bevel(V, F, EDGE_W, EDGE_SEG, TIPS[name])
    HIGHP[name] = bevel(V, F, HIGH_ROUND_W, HIGH_SEG, TIPS[name])
report["chamfer"] = {"edge_w": EDGE_W, "min_angle_deg": EDGE_MIN_ANGLE, "high_round_w": HIGH_ROUND_W, "high_segments": HIGH_SEG,
                     "seconds": round(time.time() - t, 2),
                     "low_tris": {k: tri_count_F(v[1]) for k, v in LOW.items()},
                     "high_tris": {k: tri_count_F(v[1]) for k, v in HIGHP.items()}}

# =========================================================================== 3. arcs (need the gems' landmark points)
CHEST_NOTCH_Y = girdle_y(0.0, 3.86)
ARC_SPEC = [  # (name, bone A, bone B, A point, B point, look key)
    ("arc.head_chest", "head", "chest", (0.0, HEAD_Y - 0.02, HEAD_POLES[0] + 0.04), (0.0, CHEST_NOTCH_Y - 0.03, 3.83), "head_chest"),
    ("arc.chest_core", "chest", "core", (0.0, CHEST_Y_TIP + 0.01, 2.43), (0.0, CORE_Y, CORE_Z[2] - 0.03), "chest_core"),
    ("arc.chest_arm.L", "chest", "arm.L", (0.99, girdle_y(0.99, 3.80), 3.80), (ARM_TOP[0] + 0.02, ARM_Y, ARM_TOP[1] - 0.05), "chest_arm"),
    ("arc.core_leg.L", "core", "leg.L", (0.05, CORE_Y, CORE_Z[0] + 0.09), (LEG_TOP[0] + 0.01, LEG_Y, LEG_TOP[1] - 0.04), "core_leg"),
]
ARCS = {}            # name -> (V, F, s, bone A, bone B)
for nm, ba, bb, pa, pb, look in ARC_SPEC:
    nseg, amp, seed = ARC_LOOK[look]
    pts = GP.arc_path(pa, pb, nseg, amp, seed, depth_amp=ARC_DEPTH_AMP)
    V, F, R_, S = GP.arc_tube(pts, ARC_R, ARC_SIDES)
    ARCS[nm] = (V, F, S, ba, bb)
    if nm.endswith(".L"):
        V2, F2 = GP.mirror_x(V, F)
        ARCS[nm[:-2] + ".R"] = (V2, F2, S, ba.replace(".L", ".R"), bb.replace(".L", ".R"))

# =========================================================================== 4. regions + assemble
LN = unit(TONE_LIGHT)


def face_normals(V, F):
    out = []
    for f in F:
        p = V[f]
        n_ = np.zeros(3)
        for i in range(1, len(f) - 1):
            n_ += np.cross(p[i] - p[0], p[i + 1] - p[0])
        out.append(unit(n_))
    return np.array(out)


ISL = []             # (name, V, F, regions, bone weights spec)
for name, (V, F, bone, kind) in GEMS.items():
    V2, F2, ch = LOW[name]
    nd = face_normals(V2, F2) @ LN
    if kind == "core":
        R = ["core_edge" if c else "core" for c in ch]
    else:
        R = ["edge" if c else ("crown" if d > CROWN_DOT else ("pavilion" if d < PAVILION_DOT else "girdle"))
             for c, d in zip(ch, nd)]
    if name == "head":                            # slit walls + floors: faces made only of pocket vertices
        SP_ = np.array(HV1[SLIT_IDS])                 # bmesh coords are float32: match within 1e-5
        isp_ = np.array([float(np.min(np.linalg.norm(SP_ - p, axis=1))) < 1e-5 for p in V2])
        R = ["eye" if all(isp_[i] for i in f) else r for f, r in zip(F2, R)]
        report["slits"] = {"shape": "slanted parallelogram pockets recessed SLIT_DEPTH into the two front head facets",
                           "rim_uv": SLIT_RIM_UV, "depth": SLIT_DEPTH, "rim_margin": round(SLIT_RIM_MARGIN, 4),
                           "mirror_err": SLIT_MIRROR_ERR, "eye_faces": R.count("eye"),
                           "rim_world_L": np.round(HV1[_pl[:4]], 3).tolist()}
        assert R.count("eye") >= 2 * 5 * 2, R.count("eye")   # 2 slits x (4 walls + floor) x >= 2 tris
    ISL.append((name, V2, F2, R, ("rigid", bone)))
for name, (V, F, S, ba, bb) in ARCS.items():
    ISL.append((name, V, F, ["arc"] * len(F), ("arc", ba, bb, S)))
allV = np.vstack([i[1] for i in ISL])
lo0, hi0 = allV.min(0), allV.max(0)
SHIFT = np.array([(lo0[0] + hi0[0]) / 2, (lo0[1] + hi0[1]) / 2, lo0[2]])
report["centre_shift"] = SHIFT.round(6).tolist()
VALL, FALL, RNAME, RANGE = [], [], [], {}
nv_ = 0
for name, V, F, R, wspec in ISL:
    RANGE[name] = (nv_, nv_ + len(V))
    VALL.append(V - SHIFT)
    FALL += [[i + nv_ for i in f] for f in F]
    RNAME += list(R)
    nv_ += len(V)
VALL = np.vstack(VALL)
REG = ["crown", "girdle", "pavilion", "edge", "eye", "core", "core_edge", "arc"]
assert set(RNAME) <= set(REG), sorted(set(RNAME) - set(REG))
rid = np.array([REG.index(r) for r in RNAME], dtype=np.int32)


def jitter(V, F):
    FCc = np.array([np.mean(V[f], 0) for f in F])
    FCc[:, 0] = np.abs(FCc[:, 0])                 # mirror-symmetric value jitter (left and right facets match)
    j = (np.sin(FCc @ np.array([12.9898, 78.233, 37.719]) * 43.7585) * 43758.5453) % 1.0
    return 0.94 + 0.12 * j


# ---- materials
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


def glow_tiers(pal):
    """glow gate: emission tiers rise eye < core < core_edge < arc (the arcs burn brightest: 'they are part of the
    design'), and every glow accent is CYAN: HSV hue in [165, 195] deg (sheet swatches (155,251,242) 174 deg,
    (205,253,253) 180 deg)."""
    import colorsys
    grade = ["eye", "core", "core_edge", "arc"]
    tier = {n: float(pal["regions"][n].get("emission_scale", 0.0)) for n in grade}
    hues = {}
    for n, v in pal["regions"].items():
        if "emission" in v:
            h_, s_, v_ = colorsys.rgb_to_hsv(*[c / 255.0 for c in v["emission"]])
            hues[n] = round(h_ * 360.0, 1)
    ok_grade = all(tier[a] < tier[b] for a, b in zip(grade, grade[1:]))
    ok_hue = all(165.0 <= h <= 195.0 for h in hues.values())
    lit = sorted(n for n, v in pal["regions"].items() if "emission" in v)
    return {"skin": pal["skin"], "emission_scale_tiers": tier, "grade": grade, "grade_pass": ok_grade,
            "accent_hue_deg": hues, "cyan_hue_window": [165, 195], "hue_pass": ok_hue, "emissive_regions": lit,
            "gems_unlit": not any(n in lit for n in ("crown", "girdle", "pavilion", "edge"))}


MAT_BODY = make_mat(UNIT + "_body")
pal_default = PAL.load(UNIT, "default")
report["glow_tiers"] = {"default": glow_tiers(pal_default)}
assert report["glow_tiers"]["default"]["grade_pass"] and report["glow_tiers"]["default"]["hue_pass"], report["glow_tiers"]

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

# facing landmark: the chest's back apex -> its front apex (the chest bulge points straight forward on the midline)
CH_C = np.array([CHEST_CENTRE[0], girdle_y(*CHEST_CENTRE), CHEST_CENTRE[1]])
anchor = CH_C + np.array([0.0, CHEST_BACK_APEX, 0.0]) - SHIFT
landmark = CH_C + np.array([0.0, CHEST_FRONT_APEX, 0.0]) - SHIFT
dvec = landmark - anchor
report["facing"] = {"rule": "chest gem back apex -> front apex on the midline (the V chest's bulge faces forward)",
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
report["tris"] = {"total": tris_main, **{name: tri_count_F(F) for name, V, F, R, w in ISL}}
report["tier_rationale"] = ("HERO kept from the current unit (geode_build.py: hero, window [%d, %d]). The identity is the "
                            "facets, not density: low facet counts per gem (head 8, arms / legs 6, core 4 sides) and the "
                            "chamfered ridges carry the count into the window." % tuple(TRI_BUDGET))
open_e = {name: GP.open_edges(F) for name, V, F, R, w in ISL}
report["open_edges"] = {"closed_parts": {k: v for k, v in open_e.items() if v == 0},
                        "open_parts": {k: v for k, v in open_e.items() if v > 0},
                        "rule": "every gem (slit pockets included) and arc is a closed solid (0 open edges expected)"}
lo_a, hi_a = VALL.min(0), VALL.max(0)
H = float(hi_a[2] - lo_a[2]); fp = float(max(hi_a[0] - lo_a[0], hi_a[1] - lo_a[1]))
k_fit = min(CELL_MAX_H / H, CELL_MAX_FP / fp)
report["measure"] = {"bbox": [lo_a.round(4).tolist(), hi_a.round(4).tolist()], "height": round(H, 4),
                     "width_x": round(float(hi_a[0] - lo_a[0]), 4), "depth_y": round(float(hi_a[1] - lo_a[1]), 4),
                     "sheet_px_equivalent": {"height_px": round(100 * H, 1), "width_px": round(100 * float(hi_a[0] - lo_a[0]), 1)},
                     "sheet_front": {"height_u": 5.49, "width_u": 3.94},
                     "export_cell_fit_report_only": {"scale": round(k_fit, 5), "height_m": round(H * k_fit, 4),
                                                     "footprint_m": round(fp * k_fit, 4),
                                                     "bound_by": "height" if CELL_MAX_H / H <= CELL_MAX_FP / fp else "footprint"},
                     "old_model_geode_forge_glb": {"height_u": 24.035, "width_u": 17.848, "cell_fit_bound_by": "height",
                                                   "height_m": 1.8}}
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
low["conquest_source"] = ("from scratch: design/reference/gem_knight-character-sheet.png (no sculpt); re-forge of "
                          "conquest_character_id gem_knight (old game model geode_forge.glb)")
low["conquest_scale_policy"] = "natural proportions in sheet units (1 = 100 sheet px); game scales at import (cell fit report-only)"
low["conquest_emission_channel"] = "Glow colour attribute (2nd colour set, glTF COLOR_1) -> Emission Color; Col -> Base Color"


def box_of(names, pad=0.08):
    P = np.vstack([VALL[RANGE[n][0]:RANGE[n][1]] for n in names])
    return [(P.min(0) - pad).tolist(), (P.max(0) + pad).tolist()]


low["conquest_focus"] = json.dumps({"head": box_of(["head"]),
                                    "chest": box_of(["chest", "arc.chest_arm.L", "arc.chest_arm.R"]),
                                    "core": box_of(["core", "arc.chest_core", "arc.core_leg.L", "arc.core_leg.R"]),
                                    "legs": box_of(["leg.L", "leg.R"]),
                                    "views": {"head": [0.0, 6.0], "chest": [0.0, 6.0], "core": [0.0, 4.0], "legs": [0.0, 4.0]},
                                    "axis_xy": [float(-SHIFT[0]), float(-SHIFT[1])]})

if PREVIEW:
    for o in list(scene.objects):
        if o is not low:
            bpy.data.objects.remove(o, do_unlink=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=PREVIEW, copy=True, compress=True)
    print("PREVIEW", json.dumps({k: report.get(k) for k in ("tris", "measure", "facing", "open_edges",
                                                            "regions_area_share", "glow_tiers")}))
    sys.stdout.flush(); os._exit(0)

# =========================================================================== 5. retopo deviation + bake (FLAT reference)
PH_V, PH_F, o_ = [], [], 0
for name, V, F, R, w in ISL:
    if name in HIGHP:
        Vh, Fh, _ = HIGHP[name]
    else:
        Vh, Fh = V, F                                 # arcs: the low IS the high
    PH_V.append(Vh - SHIFT); PH_F += [[i + o_ for i in f] for f in Fh]; o_ += len(Vh)
PH_V = np.vstack(PH_V)
t = time.time()
bvh_hi = BVHTree.FromPolygons(PH_V.tolist(), PH_F)
dev = np.array([bvh_hi.find_nearest(Vector(p))[3] for p in VALL])
bvh_lo = BVHTree.FromPolygons(VALL.tolist(), FALL)
dev2 = np.array([bvh_lo.find_nearest(Vector(p))[3] for p in PH_V])
report["retopo"] = {"method": "closed faceted parts; LOW = %d-segment chamfer (EDGE_W), HIGH = %d-segment rounded edge "
                              "(HIGH_ROUND_W) of the same gems (slit pockets in both, sharp); arcs shared" % (EDGE_SEG, HIGH_SEG),
                    "high_tris": tri_count_F(PH_F), "low_tris": tris_main,
                    "low_to_high": {"mean": round(float(dev.mean()), 5), "p99": round(float(np.percentile(dev, 99)), 5),
                                    "max": round(float(dev.max()), 5)},
                    "high_to_low": {"p99": round(float(np.percentile(dev2, 99)), 5), "max": round(float(dev2.max()), 5)},
                    "seconds": round(time.time() - t, 1)}
BAKE_CAGE = max(0.02, round(3.0 * float(np.percentile(dev2, 99)), 4))
try:
    import addon_utils
    addon_utils.enable("cycles", default_set=False, persistent=False)
except Exception:
    pass
HIGH = new_obj(UNIT + "_high", PH_V, PH_F)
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
me.shade_flat()                                   # BUILD_CONTRACT step 5: bake against the FLAT low (what the game draws)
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
    "reference": "FLAT low (shade_flat before the bake; BUILD_CONTRACT step 5)",
    "cage_extrusion": BAKE_CAGE, "cage_rule": "3 x the high->low p99 distance (floor 0.02)",
    "resolution": {"normal": RN, "ao": RA},
    "high_tris": len(PH_F), "high_rule": "rounded-edge gems (slit pockets sharp) + arcs",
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
nt = MAT_BODY.node_tree
bsdf = nt.nodes["Principled BSDF"]
mul = nt.nodes.new("ShaderNodeMix"); mul.data_type = "RGBA"; mul.blend_type = "MULTIPLY"; mul.location = (-300, 300)
mul.inputs["Factor"].default_value = 1.0
ia = [i for i in mul.inputs if i.identifier == "A_Color"][0]; ib = [i for i in mul.inputs if i.identifier == "B_Color"][0]
oc = [o for o in mul.outputs if o.identifier == "Result_Color"][0]
nt.links.new(nt.nodes["col"].outputs["Color"], ia); nt.links.new(ta.outputs["Color"], ib)
nt.links.new(oc, bsdf.inputs["Base Color"])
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
                     "provenance": "pixel-sampled from the sheet: the 6 palette swatches (intake.json swatches) + a 4-cluster "
                                   "k-means of the front view's gem pixels + the core / eye / arc pixels (lane report)"}
report["arcs"] = {nm: {"from": a[3], "to": a[4], "tris": tri_count_F(a[1]),
                       "length": round(float(np.linalg.norm(np.diff(a[0][:-2:ARC_SIDES], axis=0), axis=1).sum()), 4)}
                  for nm, a in ARCS.items()}
bpy.context.preferences.filepaths.save_version = 0
if not DIGEST_ONLY:
    set_tex_paths("//textures/")
    bpy.ops.wm.save_as_mainfile(filepath=OUT_IMPROVED, copy=True, compress=True, relative_remap=False)
    json.dump(report, open(OUT_IMPROVED[:-6] + ".json", "w"), indent=1, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o))
print("IMPROVED_SAVED", OUT_IMPROVED, round(time.time() - T0, 1))

# =========================================================================== 6. rig
rep = {"unit": UNIT, "source": OUT_IMPROVED, "fps": K.FPS}
scene.render.fps = K.FPS; scene.render.fps_base = 1.0
S0 = SHIFT


def P_(p):
    return np.asarray(p, float) - S0


BONES = [("chest", P_((0.0, CH_C[1], CHEST_CENTRE[1])), P_((0.0, CH_C[1], 4.05))),
         ("head", P_((0.0, HEAD_Y, HEAD_POLES[0])), P_((0.0, HEAD_Y, 4.95))),
         ("arm.L", P_((ARM_TOP[0], ARM_Y, ARM_TOP[1])), P_((ARM_TIP[0], ARM_Y, ARM_TIP[1]))),
         ("arm.R", P_((-ARM_TOP[0], ARM_Y, ARM_TOP[1])), P_((-ARM_TIP[0], ARM_Y, ARM_TIP[1]))),
         ("core", P_((0.0, CORE_Y, CORE_Z[0])), P_((0.0, CORE_Y, CORE_Z[2]))),
         ("leg.L", P_((LEG_TOP[0], LEG_Y, LEG_TOP[1])), P_((LEG_TIP[0], LEG_Y, LEG_TIP[1]))),
         ("leg.R", P_((-LEG_TOP[0], LEG_Y, LEG_TOP[1])), P_((-LEG_TIP[0], LEG_Y, LEG_TIP[1])))]
arm_data = bpy.data.armatures.new(UNIT + "_rig")
rig = bpy.data.objects.new(UNIT + "_rig", arm_data)
scene.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig
for o in scene.objects:
    o.select_set(o is rig)
bpy.ops.object.mode_set(mode="EDIT")
eb = arm_data.edit_bones.new("root"); eb.head = (0, 0, 0); eb.tail = (0, 0, 0.4); eb.use_deform = False; eb.roll = 0.0
for (nm, h, t_) in BONES:
    e = arm_data.edit_bones.new(nm)
    e.head = Vector(h); e.tail = Vector(t_); e.roll = 0.0
    e.parent = arm_data.edit_bones["root"]
    e.use_connect = False
    e.use_deform = True
bpy.ops.object.mode_set(mode="OBJECT")
DEFORM = [b[0] for b in BONES]
J = {n: j for j, n in enumerate(DEFORM)}

# ---- weights: gems rigid 1.0 on their gem's bone; arcs blend A -> B along their length (ends pinned)
Wt = np.zeros((len(VALL), len(DEFORM)))
for name, V, F, R, wspec in ISL:
    a_, b_ = RANGE[name]
    if wspec[0] == "rigid":
        Wt[a_:b_, J[wspec[1]]] = 1.0
    else:
        _, ba, bb, S = wspec
        wb = smoothstep(0.12, 0.88, S)
        Wt[a_:b_, J[ba]] = 1.0 - wb
        Wt[a_:b_, J[bb]] += wb
Wt = np.where(Wt > 1e-4, Wt, 0.0)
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
                  "rule": "every gem (the head's slit pockets are part of it) rigid 1.0 on its own bone; each arc blends its start gem's bone "
                          "-> its end gem's bone by smoothstep(0.12, 0.88) of its arc length (both ends pinned in their gems)"}
low.parent = rig
low.matrix_parent_inverse = Matrix.Identity(4)
am = low.modifiers.new("Armature", "ARMATURE"); am.object = rig

# ---- clips (PLACEHOLDER): idle (magnetic float) + walk (in-place shard stride), closed-form periodic curves keyed
#      every frame on every deform bone (location, quaternion, scale); integer cycles per loop -> frame N+1 == frame 1
for pb in rig.pose.bones:
    pb.rotation_mode = "QUATERNION"
REST = {b.name: np.array(b.matrix_local)[:3, :3] for b in arm_data.bones}
AXV = {"X": (1.0, 0.0, 0.0), "Y": (0.0, 1.0, 0.0), "Z": (0.0, 0.0, 1.0)}
TAU = 2.0 * math.pi


def local_loc(bone, dw):
    return Vector(REST[bone].T @ np.asarray(dw, float))


def local_quat(bone, rots):
    """World-axis rotations (applied in order, about the bone head) -> the bone's basis quaternion. Axis 'B' = the
    bone's own rest direction (spin about the gem's axis)."""
    Rw = Matrix.Identity(3)
    for axis, deg in rots:
        av = Vector(REST[bone][:, 1]) if axis == "B" else Vector(AXV[axis])
        Rw = Matrix.Rotation(math.radians(deg), 3, av) @ Rw
    R0 = Matrix(REST[bone].tolist())
    q = (R0.transposed() @ Rw @ R0).to_quaternion()
    q.normalize()
    if q.w < 0:
        q.negate()
    return q


CLIPS = {"idle": IDLE_N, "walk": WALK_N}


def pose_at(clip, f):
    """frame f (0-based in the period) -> {bone: (loc_world | None, [(axis, deg)], scale | None)}"""
    u = f / CLIPS[clip]
    P = {}
    if clip == "idle":
        def flt(lag):
            return IDLE_FLOAT * math.sin(TAU * 2 * u - lag)
        P["chest"] = ((0.0, 0.0, flt(IDLE_LAG["chest"])), [("X", 0.8 * math.sin(TAU * u))], None)
        P["head"] = ((0.0, 0.0, flt(IDLE_LAG["head"]) + IDLE_HEAD_EXTRA * math.sin(TAU * 2 * u - 1.4)),
                     [("Z", 2.0 * math.sin(TAU * u + 0.5))], None)
        for side, sg in (("L", 1.0), ("R", -1.0)):
            P["arm." + side] = ((0.0, 0.0, flt(IDLE_LAG["arm"])),
                                [("Y", -sg * IDLE_ARM_SWAY * math.sin(TAU * 2 * u - 0.9)), ("X", 1.5 * math.sin(TAU * u))], None)
            lift = IDLE_LEG_LIFT * 0.5 * (1.0 - math.cos(TAU * 2 * u - 0.3))
            P["leg." + side] = ((0.0, 0.0, lift), [], None)
        s_ = 1.0 + IDLE_CORE_PULSE * math.sin(TAU * 4 * u)
        P["core"] = ((0.0, 0.0, 1.2 * flt(IDLE_LAG["core"])), [("B", 360.0 * IDLE_CORE_SPIN * u)], (s_, s_, s_))
    else:
        ph = TAU * u
        bob = WALK_BOB * math.sin(2 * ph - 0.6)
        P["chest"] = ((0.0, 0.0, bob), [("X", -WALK_LEAN), ("Y", WALK_ROLL * math.sin(ph))], None)
        P["head"] = ((0.0, 0.0, WALK_BOB * math.sin(2 * ph - 1.2)), [("X", 0.5 * WALK_LEAN), ("Y", -0.5 * WALK_ROLL * math.sin(ph))], None)
        P["core"] = ((0.0, 0.0, 0.8 * WALK_BOB * math.sin(2 * ph - 1.0)), [("B", 360.0 * u)], None)
        for side, sg in (("L", 1.0), ("R", -1.0)):
            swing = sg * WALK_LEG_SWING * math.sin(ph)
            lift = WALK_LEG_LIFT * (0.5 + 0.5 * math.cos(ph - (0.0 if side == "L" else math.pi) - 0.5 * math.pi)) ** 2
            P["leg." + side] = ((0.0, 0.0, lift), [("X", swing)], None)
            P["arm." + side] = ((0.0, 0.0, bob), [("X", -sg * WALK_ARM_SWING * math.sin(ph))], None)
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
GEM_RANGES = {n: RANGE[n] for n in GEMS}
for cn, N in CLIPS.items():
    K.assign_action(rig, NEW_ACTS[cn])
    first = last = None
    minz, root_max, gaps = [], 0.0, []
    for f in range(1, N + 2):
        scene.frame_set(f)
        C = eval_coords(low)
        samples.append(C[::7])
        if f == 1:
            first = C
        if f == N + 1:
            last = C
        minz.append(float(C[:, 2].min()))
        root_max = max(root_max, float((rig.matrix_world @ rig.pose.bones["root"].head).length))
        # the gems must stay APART (floating with gaps): the closest approach between chest and head / core
        hz = C[GEM_RANGES["head"][0]:GEM_RANGES["head"][1], 2].min()
        cz = C[GEM_RANGES["chest"][0]:GEM_RANGES["chest"][1], 2].max()
        gaps.append(float(hz - cz))
    clip_rep[cn] = {"frames": [1, N + 1], "period_frames": N, "seconds": round(N / K.FPS, 3), "cyclic": True,
                    "status": "PLACEHOLDER (movement intent not yet given by the artist)",
                    "seam_main_mm": round(float(np.linalg.norm(first - last, axis=1).max()) * 1000, 6),
                    "root_offset_max": round(root_max, 8),
                    "clearance_min_z": round(min(minz), 4),
                    "head_over_chest_top_min_gap": round(min(gaps), 4)}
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
rig["conquest_rig"] = "gem_knight v1: root > chest, head, arm.L, arm.R, core, leg.L, leg.R (one bone per gem, all under root)"
low["conquest_clips"] = ["idle", "walk"]
low["conquest_clip_status"] = ("PLACEHOLDER: idle = magnetic float (4 s: the gems bob with a lagging ripple, arms sway, core "
                               "spins + pulses, legs hover a hair); walk = in-place shard stride (2 s: leg shards swing in "
                               "antiphase, arms counter-swing, body bobs) - the artist has not given the movement intent")
low["conquest_locomotion"] = "PLACEHOLDER walker: rest pose on the floor (leg tips z 0); the gems float apart"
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

# =========================================================================== 7. glb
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
              "structure": "armature identity + skinned 'gem_knight' (one opaque body material); natural scale; "
                           "report-only cell fit %.5f" % k_fit}
geo0 = geometry_digest([low])
repaint([low], pal_default)
rep["skins"] = {"default": {"file": OUT_RIGGED, "palette": PAL.table(pal_default), "glow_tiers": report["glow_tiers"]["default"]},
                "extra_skins": "none (the brief names none)",
                "repaint_proof": {"rule": "a skin is a pure palette swap: repainting the default changes nothing",
                                  "default_digest_before": geo0, "default_digest_after_repaint": geometry_digest([low])}}
rep["improved_report"] = OUT_IMPROVED[:-6] + ".json"
rep["seconds"] = round(time.time() - T0, 1)
json.dump(rep, open(OUT_RIGGED[:-6] + ".json", "w"), indent=1, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o))
print("RIG_DONE", json.dumps({k: rep[k] for k in ("bone_count", "weights", "digest", "seconds")}))
print("GLB", json.dumps(rep["glb"]["carries"]))
sys.stdout.flush()
os._exit(0)
