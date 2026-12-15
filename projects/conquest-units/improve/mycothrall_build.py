"""Mycothrall (RE-FORGE, v1 draft: a fungal FACEHUGGER) -- the MODEL, from scratch off the artist-approved Astra sheet,
one headless run (firefly pattern, BUILD_CONTRACT).

    blender --background --factory-startup --python improve/mycothrall_build.py -- \
        [--preview <out.blend>]          (geometry + regions + palette + materials only: no bake, no rig -- fast look loop)
        [--digest-only <out.json>]       (the whole pipeline, saves NOTHING but the digest json: the twin determinism probe)
        [--set NAME=value ...]           (exploration override of a tunable constant; the committed build uses none)

Spec: design/review-log.md 2026-12-15 "NEW UNIT: Re-forge of Mortis + Mycothrall (Astra sheets, artist-approved)"
(Mycothrall binding reading) + the sheet design/reference/mycothrall-character-sheet.png (= reforge-2026-12-15/
mycothrall-v3; intake: design/reference/mycothrall/intake.json). Artist (verbatim): "for mycothrall its meant more to be a
bug/fungus/parasite facehugger creature". NEW BODY PLAN (artist-directed): the old flat-mantle model is NOT the
reference, only its colour identity.
RE-FORGE: same conquest_character_id 'mycothrall'; it replaces game/characters/models/forest/mycothrall_forge.glb only
after artist approval (nothing is written into the Conquest checkout). Tier kept: crowd [3000, 5000] (forge
improved/mycothrall.json of the old unit; the game glb is 4000 tris, clips idle + walk). In-game height kept: 0.4814 m
(roster has no model_scale -> 1.0 x the current glb height 0.4814) -> the import scale is reported, the model stays in
sheet units (scale policy 2026-09-25).

UNITS: sheet units, 1 unit = 100 px of the sheet. Front view: z = (595 - y_px) / 100, x = (x_px - 226) / 100; side view
(faces image-LEFT = the unit's front, -Y): z = (596 - y_px) / 100, y = (x_px - 1011) / 100. Every measured constant
cites its view + rows ('runs' = the intake view_masks.png silhouette runs at those rows). DEPTHS: NO PROXY (sheet_proxy
not run: GPU busy) -> every depth below comes from the sheet's side view alone.

Pipeline (firefly order, BUILD_CONTRACT):
  1. BODY SHELL = one SDF: the flat palm-shaped MANTLE (an ellipsoid whose rim droops toward the lateral tips and the
     ends) smooth-unioned with the FACE lobe (a round cone in x-stretched space: wide brow, narrow chin) at the front
     edge. Marching tets = the HIGH (bake source); collapse decimation = the LOW shell; the face front + mouth zone get
     midpoint-split densify rounds (new vertices snapped onto the high).
  2. REGIONS on the shell, every boundary iso-cut: magenta TOP / pale-pink UNDERSIDE + face (the rim line, a V notch
     down the forehead), the branching lime VEINS (glow; their centre lines are first split into the shell so a vein
     narrower than a shell edge still cuts), the dark MOUTH.
  3. PARTS (mycothrall_parts.py, all closed): 8 jointed LEGS (4 per side: femur / tibia / metatarsus with round
     knuckles + a pale hooked CLAW), the segmented whip TAIL (10 pinched segments, lime hooked spine-anchor tip), 3
     MUSHROOMS (cap + flared stalk), 2 almond EYES (red, dark iris, highlight dot), a ring of 6 ivory FANGS round the
     mouth. The rest pose is mirror-symmetric: the +X half of every off-midline part is built and mirrored.
  4. palette (palettes.py regions -> Col / Glow), flat shaded, Smart UV, bake normal + AO from the HIGH (SDF shell + the
     DENSE twin of every part) AGAINST THE FLAT LOW (BUILD_CONTRACT step 5), seed 0; the cage from ALL parts.
  5. RIG: root > body > face; body > leg.{L,R}.{A,B,C,D}.{0,1,2}; body > tail.0..5. Clips idle + walk = PLACEHOLDER
     (movement intent unanswered: OPEN-QUESTIONS mycothrall). glb export.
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
import mycothrall_parts as MP  # noqa: E402

# =========================================================================== TUNABLE CONSTANTS
# (artist-facing names in the comments; sheet units = sheet px / 100; front -Y, floor z = 0)
UNIT = "mycothrall"
CHAR_ID = "mycothrall"                # roster id (Conquest game/characters/roster/mycothrall.tres) -- re-forge, same id
TIER = "crowd"                        # kept from the current unit (forge improved/mycothrall.json tier crowd [3000, 5000];
TRI_BUDGET = [3000, 5000]             #   Conquest mycothrall_forge.glb = 4000 tris) -- the brief: keep the tier
CELL_MAX_H, CELL_MAX_FP = 1.8, 1.9    # Conquest regular-cell ceilings -- REPORT ONLY (scale policy 2026-09-25)
GAME_HEIGHT_M = 0.4814                # in-game height KEPT: roster model_scale (default 1.0) x mycothrall_forge.glb height
SDF_STEP = 0.02                       # "surface finish": SDF sampling step of the shell (the bake high)
SDF_BAND = 0.30                       # > the largest smooth-union k (0.22) + 2 steps (BUILD_CONTRACT hazard)
BODY_TRIS = 900                       # "body mesh detail": shell decimation target (before densify + colour cuts)
CUT_SNAP = 0.18                       # iso-cut: crossings this close to a vertex snap to it (no sliver triangles)
VEIN_SNAP = 0.04                      # ... the vein cut snaps less: its inside vertices sit on the thin centre line
# ---- body mantle (the flat palm-shaped body): an ellipsoid whose rim droops
MANTLE_C = (0.0, -0.25, 0.97)         # centre: top z 1.32 (side runs z 1.31: y -0.33..0.20), bottom z 0.62 (side runs z
                                      #   0.66: the pink underside y -0.41..0.34)
MANTLE_R = (0.98, 1.40, 0.35)         # "body size": half width (front view rim tips x +-1.08 at z 0.70, runs y 525 --
                                      #   v1 review: narrowed ~10% so the top reads as a dome), half length (front end
                                      #   y -1.65 so the face leads; rear end y +1.15..1.24 at z 0.85-0.91), half thickness
MANTLE_DROOP = (0.26, 0.12)           # "mantle droop": the rim falls this far at the lateral tips (front tips z 0.70 vs the
                                      #   centre 0.95) / at the front-back ends (side rear end z ~0.85)
MANTLE_THIN = 0.25                    # "rim thinness": the mantle thins toward its rim by this share (front view: a flat
                                      #   wing, z 0.62-0.85 at |x| 0.93, not a dome)
# ---- face lobe at the front edge: a round cone in x-stretched space (a V shield: wide brow, narrow chin)
FACE_TOP = ((-1.68, 0.66), 0.31)      # brow sphere (y, z), radius: side view face front y -1.91 at z 0.45-0.66 (runs)
FACE_BOT = ((-1.84, 0.38), 0.15)      # chin sphere: front view chin z 0.25; face half widths 0.57 / 0.41 / 0.31 at z
                                      #   0.60 / 0.50 / 0.40 (runs y 535 / 545 / 555)
FACE_XS = 1.85                        # "face width": lateral stretch of the face cone
FACE_K = 0.22                         # face -> mantle blend (the face grows out of the mantle front)
# ---- colour boundaries on the shell
RIM_DZ = 0.02                         # "underside band": the magenta top ends this far above the mantle's drooped mid-plane
                                      #   (side view: pink band below z ~0.8 along the flank; front: pink below the tips)
FACE_V = (0.80, 0.55)                 # "forehead V": the magenta notch comes down the forehead to z 0.77 at the centre and
                                      #   rises 0.5 per unit of |x| (face panel / front view x 226 y 518)
FACE_ZONE_Y = (-1.55, -1.30)          # the V boundary rules ahead of y -1.55, the rim line behind -1.30 (blended between)
# "veins": branching lime glow lines on the top (plan polylines (x, y, half width); +X half, mirrored; x = 0 = midline).
#   Front view: a trunk down the forehead to the V (x 226 y 495-520), a star of branches on the back round the
#   mushroom bases; body panel: forks radiating from the stalk bases; side view: lime forks down the flank (x 880-960).
VW = (0.040, 0.030, 0.022, 0.016, 0.009)   # "vein width" (half): hub / trunk / fork / twig / tip -- tapering
#   (sheet: 3-7 px lines, widest at the stalk bases). v1 review: an OPEN tree radiating from the mushroom hub (0, 0.15),
#   7 trunks (midline spine to the forehead V + 3 per side: fore / side / back), each forking 1-2 times; no closed cells.
VEINS = {"spine": [(0.0, 0.15, VW[0]), (0.0, -0.45, VW[1]), (0.0, -1.10, VW[2]), (0.0, -1.62, VW[3]), (0.0, -1.80, VW[4])],
         "spine_fork": [(0.0, -0.50, VW[2]), (0.20, -0.88, VW[3]), (0.27, -1.22, VW[4])],
         "fore": [(0.03, 0.08, VW[0]), (0.34, -0.36, VW[1]), (0.58, -0.80, VW[2]), (0.72, -1.18, VW[4])],
         "fore_fork": [(0.34, -0.36, VW[2]), (0.60, -0.36, VW[3]), (0.80, -0.52, VW[4])],
         "fore_twig": [(0.58, -0.80, VW[3]), (0.44, -1.08, VW[4])],
         "side": [(0.05, 0.15, VW[0]), (0.44, 0.12, VW[1]), (0.74, 0.02, VW[2]), (0.90, -0.16, VW[4])],
         "side_fork": [(0.44, 0.12, VW[2]), (0.66, 0.32, VW[3]), (0.86, 0.38, VW[4])],
         "back": [(0.03, 0.22, VW[0]), (0.28, 0.52, VW[1]), (0.46, 0.84, VW[3]), (0.54, 1.04, VW[4])],
         "back_fork": [(0.28, 0.52, VW[2]), (0.14, 0.82, VW[3]), (0.12, 1.02, VW[4])]}
MOUTH = (0.34, 0.09, 0.045)           # "mouth": dark opening on the face front-bottom (z centre, half width, half height):
                                      #   front view gap between the inner fangs z 0.30-0.40, |x| < 0.06-0.10
FACE_DENSIFY = 0                      # midpoint-split rounds over the face front (the V + eye area)
MOUTH_DENSIFY = 1                     # ... and over the mouth box (a 0.18 x 0.09 feature on a ~0.13 shell)
# ---- legs: 4 per side (+X built, mirrored). name -> (root plan (x, y), claw TIP plan (x, y), (knee z, mid joint z)).
#   Front view tips x 1.91 / 1.51 / 1.28 / 1.08 (runs y 580-595); side view tips y -1.56 / -0.90 / +0.82 / +1.26.
#   Knees (v1 review: a tall arched spider, every knee above the mantle top 1.32): front view 3x crop knuckle tops
#   z 1.78 / 1.42 / 1.15 (sheet px y 417 / 453 / 480 at x 126 / 128 / 131), side view front knee 1.43 (px 1086, 453) and
#   rear knee 1.41 (px 1111, 455). A follows the front view; B, C, D are lifted to 1.62 / 1.50 / 1.46 -- above the
#   front view's inner knees (drawn low there), in line with the side view's 1.41-1.43 -- per the review.
#   Mid joints: front view outer 1.27 (px y 468) = 0.71 x its knee; the others the same share.
LEGS = {"A": ((0.58, -0.62), (1.91, -1.56), (1.80, 1.28)),
        "B": ((0.66, -0.20), (1.51, -0.90), (1.62, 1.15)),
        "C": ((0.66, 0.22), (1.28, 0.82), (1.50, 1.06)),
        "D": ((0.56, 0.60), (1.08, 1.56), (1.46, 1.02))}
LEG_JOINTS = [0.40, 0.80, 1.00]       # "leg shape": knee / mid joint / ankle as shares of the root->tip plan reach: the
                                      #   knee sits out over the rim, then the leg drops near-vertically (ankle over the tip)
ANKLE_K = 0.34                        # ankle z = this x knee z (front view outer ankle z 0.60 / knee 1.78)
CLAW_CTRL = (1.09, 0.42)              # "claw hook": the claw bows out to this (plan share, z / ankle z) then hooks back
                                      #   in to the tip on the floor (legs panel: pale hooked tips)
ROOT_SINK = 0.08                      # each femur starts this far under the mantle surface (buried root)
LEG_THICKEN = 1.20                    # "leg thickness": x the sheet radii (thin legs read at game scale; brief: thicken)
LEG_R = {"femur": (0.065, 0.058), "tibia": (0.052, 0.046), "meta": (0.044, 0.038), "claw": 0.038}   # sheet radii: front
                                      #   view femur ~0.13-0.14 wide, tibia ~0.11, metatarsus 0.07-0.09 (runs z 0.41-0.56)
KNUCKLE_R = {"knee": 0.068, "mid": 0.058, "ankle": 0.050}   # "knuckles": joint balls (legs panel: knuckled joints)
LEG_SIDES = 6                         # low ring sides (the dense bake twin uses 16: the normal map rounds them)
CLAW_FADE = (0.18, 0.40)              # the plum -> ivory claw fade band (share of the claw length)
# ---- tail: centre line (y, z) in the midline plane off the side view (runs rows z 1.34-3.42: row centres), then the
#   lime HOOK (side view x 977-1005, rows z 2.86-3.42). Rest pose: the front view's S-swing is posing -> built straight
#   in the midline (symmetric), reported.
TAIL_PTS = [(0.60, 1.06), (0.85, 1.25), (0.965, 1.34), (1.08, 1.50), (1.175, 1.66), (1.24, 1.82), (1.28, 2.00),
            (1.29, 2.25), (1.265, 2.46), (1.23, 2.62), (1.18, 2.78), (1.10, 2.92), (0.99, 3.08), (0.85, 3.22),
            (0.65, 3.33), (0.40, 3.385), (0.15, 3.395)]
HOOK_PTS = [(0.15, 3.395), (-0.05, 3.36), (-0.18, 3.27), (-0.235, 3.13), (-0.22, 2.98), (-0.12, 2.86)]
TAIL_R = [(0.0, 0.135), (0.20, 0.11), (0.40, 0.095), (0.65, 0.085), (1.0, 0.075)]   # "tail thickness": (arc share, radius)
                                      #   side widths 0.27 at z 1.34, 0.19 at 1.6-1.8, 0.16-0.17 at 2.0-2.5, 0.14-0.15 top
TAIL_SEGS = 10                        # "tail segments" (sheet: ~10 between the body and the hook)
TAIL_PINCH = 0.80                     # segment joints pinch to this share of the radius
HOOK_R = 0.075                        # hook base radius (tapers to a point)
HOOK_FADE = 0.18                      # the first share of the hook is the magenta -> lime fade (tail panel: streaked base)
TAIL_SIDES = 8
# ---- mushrooms: name -> (plan (x, y), cap half width, (cap bottom z, cap top z), stalk radius); 'side' is a mirrored pair.
#   Front view centre cap x -0.14..0.21 z 1.53-1.69 (runs y 426-441), small caps x +-0.23 z ~1.33-1.45; side view centre
#   cap y -0.03..0.41 z 1.68-1.86, small caps y -0.2 / +0.4 (drawn fore-aft: built as a mirrored pair at y 0.10, the rest
#   pose symmetric -- reported). Heights = mean of the two views. Stalk 0.05-0.06 wide (front x 224-228): thickened.
SHROOMS = {"centre": ((0.0, 0.15), 0.20, (1.60, 1.77), 0.036),
           "side": ((0.23, 0.10), 0.14, (1.39, 1.52), 0.028)}
STALK_FLARE = 2.2                     # the stalk base flares to this x its radius where it roots into the veins
CAP_SEG = 8
# ---- face parts
EYE = (0.22, 0.595, 0.15, 0.068, 18.0)   # "eyes": x, z, half length, half height, slant deg (outer end up): front view eye
                                      #   x 191-217 y 530-541 (face panel: almond, angry slant); side view eye y -1.72
EYE_FWD = -0.25                       # the eye turns this share forward (-Y) off the face normal (< 0: out to the side, so the side view sees it -- v1 review)
EYE_PROUD = 0.030                     # the eye dome stands this far off the face
EYE_IRIS = 0.52                       # "iris": dark centre share of the eye radius
EYE_HL = (-0.20, 0.38, 0.020)         # "highlight": offset (share of the half length toward the midline, share of the half
                                      #   height up) and radius of the white glint dot
FANG_RING = ((0.0, -1.88, 0.34), (0.15, 0.10))   # "fang ring": centre (x, y, z) + plan radii (x, y) round the mouth
FANGS = [(30.0, 0.11), (85.0, 0.17), (145.0, 0.10)]   # (azimuth from the front, length): front view inner fangs x +-0.06 tips
                                      #   z 0.33, outer x +-0.13 tips z 0.24 (face panel: 2 long outer + 2 short inner)
FANG_R = 0.024
# ---- bake
BAKE_RES = (1024, 512)                # normal, AO texture sizes (crowd tier)
# ---- rig + clips (PLACEHOLDER: movement intent not given; OPEN-QUESTIONS mycothrall). 24 fps, integer cycles per loop.
TAIL_BONES = 6
OWN_BLEND = 0.04                      # shell weights: body / face ownership blended over +- this
IDLE_N = 96                           # "idle loop": 4 s
IDLE_BOB = 0.010                      # body lift (units, up only, 2 cyc): breathing
IDLE_LEG = 1.5                        # leg flex deg (up only, per-leg phase)
IDLE_TAIL = {"X": (1.0, 4.0, 1, 0.6), "Z": (1.0, 3.5, 1, 0.5)}   # tail curl / sway (root deg, tip deg, cyc, lag)
IDLE_FACE = 1.5                       # face nod deg (2 cyc)
WALK_N = 48                           # "walk loop": 2 s (placeholder in-place skitter: 2 gait cycles)
WALK_BOB = 0.012                      # body lift (units, up only, 4 cyc)
WALK_YAW = 1.5                        # body yaw sway deg (2 cyc)
WALK_SWING = 9.0                      # leg swing deg about the vertical (alternating tetrapods)
WALK_LIFT = 12.0                      # leg lift deg during the forward swing
WALK_TAIL = {"Z": (2.0, 6.0, 2, 0.6), "X": (1.0, 3.0, 4, 0.5)}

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
          "design/reference/mycothrall-character-sheet.png (Astra mycothrall-v3, artist-approved)", "tier": TIER,
          "tri_budget": TRI_BUDGET, "units": "sheet units: 1 unit = 100 px of the reference sheet; floor z = 0",
          "depth_source": "side view alone (no proxy: sheet_proxy.py not run, GPU busy)", "overrides": OVERRIDES}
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


for o in list(bpy.data.objects):                 # factory scene: cube, camera, light never reach the outputs
    bpy.data.objects.remove(o, do_unlink=True)
for m in list(bpy.data.meshes):
    bpy.data.meshes.remove(m)

# =========================================================================== 1. body shell SDF
t_sdf = time.time()
MC = np.array(MANTLE_C, float)
MR = np.array(MANTLE_R, float)


def droop(P):
    """the mantle's mid-plane drop at plan position P (lateral tips + ends hang lower)"""
    return (MANTLE_DROOP[0] * np.minimum((P[:, 0] / MR[0]) ** 2, 1.0)
            + MANTLE_DROOP[1] * np.minimum(((P[:, 1] - MC[1]) / MR[1]) ** 2, 1.0))


def sd_mantle(P):
    Q = P.copy()
    rho2 = np.minimum((P[:, 0] / MR[0]) ** 2 + ((P[:, 1] - MC[1]) / MR[1]) ** 2, 1.0)
    Q[:, 2] = MC[2] + (P[:, 2] + droop(P) - MC[2]) / (1.0 - MANTLE_THIN * rho2)
    return SD.sd_ellipsoid(Q, MC, MR) * (1.0 - 0.5 * MANTLE_THIN * rho2)


FT = np.array([0.0, FACE_TOP[0][0], FACE_TOP[0][1]]); FB = np.array([0.0, FACE_BOT[0][0], FACE_BOT[0][1]])


def sd_face(P):
    Q = P.copy(); Q[:, 0] = P[:, 0] / FACE_XS
    return SD.sd_round_cone(Q, FT, FB, FACE_TOP[1], FACE_BOT[1])


def sd_body(P):
    return SD.smin(sd_mantle(P), sd_face(P), FACE_K)


PART_SDF = {"mantle": sd_mantle, "face": sd_face}
GROUPS = list(PART_SDF)
_lo = np.array([-MR[0] - 0.05, min(MC[1] - MR[1], FT[1] - FACE_TOP[1], FB[1] - FACE_BOT[1]) - 0.05, 0.15])
_hi = np.array([MR[0] + 0.05, MC[1] + MR[1] + 0.05, MC[2] + MR[2] + 0.05])
g = SD.Grid(_lo, _hi, SDF_STEP, SDF_BAND)
g.apply(sd_mantle, MC - MR - np.array([0, 0, max(MANTLE_DROOP)]), MC + MR, 0.0)
_fl = np.minimum(FT - FACE_TOP[1], FB - FACE_BOT[1]) - np.array([FACE_TOP[1] * FACE_XS, 0, 0])
_fh = np.maximum(FT + FACE_TOP[1], FB + FACE_BOT[1]) + np.array([FACE_TOP[1] * FACE_XS, 0, 0])
g.apply(sd_face, _fl, _fh, FACE_K)
HV, HF = SD.polygonise(g)
HF = [list(map(int, f)) for f in HF]
HV, HF, crumbs = keep_islands(HV, HF, 0.02)
report["sdf"] = {"step": SDF_STEP, "band": SDF_BAND, "grid": g.n.tolist(), "ops": g.ops, "high_tris": len(HF),
                 "high_verts": len(HV), "crumbs": crumbs, "seconds": round(time.time() - t_sdf, 1)}
print("SDF", json.dumps(report["sdf"]))


def project_to_body(p, iters=6):
    """Newton projection of a point onto the shell's zero set (sd_body + its numeric gradient)."""
    p = np.asarray(p, float).copy()
    e = 1e-4
    for _ in range(iters):
        d = sd_body(p[None])[0]
        gr = np.array([(sd_body((p + dv)[None])[0] - sd_body((p - dv)[None])[0]) / (2 * e)
                       for dv in np.eye(3) * e])
        p = p - d * gr / max(float(gr @ gr), 1e-12)
    return p


def body_normal(p):
    e = 1e-4
    return unit([(sd_body((p + dv)[None])[0] - sd_body((p - dv)[None])[0]) for dv in np.eye(3) * e])


def top_z(x, y):
    """the shell's top surface z above plan (x, y) (bisection down from above)"""
    a, b = 1.6, 0.3
    for _ in range(40):
        m = 0.5 * (a + b)
        if sd_body(np.array([[x, y, m]]))[0] > 0:
            a = m
        else:
            b = m
    return 0.5 * (a + b)


# =========================================================================== 2. low shell: collapse decimation + densify
t = time.time()
tmp = new_obj("dec_src", HV, HF)
dm = tmp.modifiers.new("dec", "DECIMATE"); dm.decimate_type = "COLLAPSE"; dm.use_collapse_triangulate = True
dm.ratio = min(1.0, BODY_TRIS / len(HF))
LV, LF = evaluated_arrays(tmp)
bpy.data.objects.remove(tmp, do_unlink=True)
LV, LF, specks = keep_islands(LV, LF, 0.01)
bvh_hi = BVHTree.FromPolygons(HV.tolist(), HF)
_tris0 = tri_count_F(LF)


def _in_face(v):
    return v.co.y < FACE_ZONE_Y[0] + 0.10 and abs(v.co.x) < 0.62 and v.co.z < 1.0


def _in_mouth(v):
    return v.co.y < -1.55 and abs(v.co.x) < MOUTH[1] + 0.16 and abs(v.co.z - MOUTH[0]) < MOUTH[2] + 0.14


for inbox in [_in_face] * FACE_DENSIFY + [_in_mouth] * MOUTH_DENSIFY:
    bm = bm_from(LV, LF)
    sel = [e for e in bm.edges if inbox(e.verts[0]) or inbox(e.verts[1])]
    n0 = len(bm.verts)
    bmesh.ops.subdivide_edges(bm, edges=sel, cuts=1, use_grid_fill=True)
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3])
    bm.verts.index_update()
    for v in bm.verts:
        if v.index >= n0:
            v.co = bvh_hi.find_nearest(v.co)[0]
    LV, LF = bm_arrays(bm)
    bm.free()
_tris1 = tri_count_F(LF)

# vein centre lines: plan segments (x, y) with half widths; the +X branches mirrored, midline polylines once
VSEG = []
for vn in sorted(VEINS):
    pts = VEINS[vn]
    sides = [1.0] if all(abs(p[0]) < 1e-9 for p in pts) else [1.0, -1.0]
    for sg in sides:
        for p0, p1 in zip(pts[:-1], pts[1:]):
            VSEG.append((sg * p0[0], p0[1], sg * p1[0], p1[1], p0[2], p1[2]))
VSEG = np.array(VSEG)
VS0, VS1, VH0, VH1 = VSEG[:, 0:2], VSEG[:, 2:4], VSEG[:, 4], VSEG[:, 5]


def vein_field(P):
    """plan distance to the nearest vein centre segment minus its (interpolated) half width: < 0 inside a vein"""
    P2 = np.asarray(P, float)[:, :2]
    d = np.full(len(P2), 1e9)
    for s0, s1, h0, h1 in zip(VS0, VS1, VH0, VH1):
        ds = s1 - s0
        tt = np.clip(((P2 - s0) @ ds) / max(float(ds @ ds), 1e-12), 0.0, 1.0)
        q = s0 + tt[:, None] * ds
        d = np.minimum(d, np.linalg.norm(P2 - q, axis=1) - (h0 + (h1 - h0) * tt))
    return d


def top_field(P):
    """> 0 on the magenta top: above the drooped mantle mid-plane + RIM_DZ; on the face, above the forehead V"""
    P = np.asarray(P, float)
    z_rim = MC[2] - droop(P) + RIM_DZ
    z_v = np.minimum(FACE_V[0] + FACE_V[1] * np.abs(P[:, 0]), z_rim)
    w = smoothstep(FACE_ZONE_Y[1], FACE_ZONE_Y[0], P[:, 1])
    return P[:, 2] - ((1.0 - w) * z_rim + w * z_v)


def mouth_field(P):
    P = np.asarray(P, float)
    return np.hypot(P[:, 0] / MOUTH[1], (P[:, 2] - MOUTH[0]) / MOUTH[2]) - 1.0


# vein centre-line split: every top-side shell edge a vein centre line crosses (in plan) is split at the crossing, the
# new vertex snapped onto the high -- so the vein band iso-cut below finds an inside vertex even where a vein is
# narrower than the shell's edges
bm = bm_from(LV, LF)
_ed = [e for e in bm.edges if min(top_field(np.array([e.verts[0].co[:], e.verts[1].co[:]]))) > -0.05]
_A = np.array([e.verts[0].co[:2] for e in _ed]); _B = np.array([e.verts[1].co[:2] for e in _ed])
_r = _B - _A
_s = VS1 - VS0
_den = _r[:, None, 0] * _s[None, :, 1] - _r[:, None, 1] * _s[None, :, 0]
_qp = VS0[None, :, :] - _A[:, None, :]
_safe = np.where(np.abs(_den) > 1e-12, _den, 1.0)
_tt = (_qp[..., 0] * _s[None, :, 1] - _qp[..., 1] * _s[None, :, 0]) / _safe
_uu = (_qp[..., 0] * _r[:, None, 1] - _qp[..., 1] * _r[:, None, 0]) / _safe
_ok = (np.abs(_den) > 1e-12) & (_tt > 0.12) & (_tt < 0.88) & (_uu >= 0.0) & (_uu <= 1.0)
_cost = np.where(_ok, np.abs(_tt - 0.5), 9.0)
_best = np.argmin(_cost, 1)
n0 = len(bm.verts)
splits = []
for i, e in enumerate(_ed):
    j = _best[i]
    if _ok[i, j]:
        splits.append((e, e.verts[0], float(_tt[i, j])))
newv = []
for e, a, tt in splits:
    _, nv = bmesh.utils.edge_split(e, a, tt)
    newv.append(nv)
nvset = set(newv)
pairs = []
for f in bm.faces:
    cv = [v for v in f.verts if v in nvset]
    if len(cv) == 2 and bm.edges.get(cv) is None:
        pairs.append(cv)
for cv in pairs:
    bmesh.ops.connect_verts(bm, verts=cv)
bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3])
for v in newv:
    v.co = bvh_hi.find_nearest(v.co)[0]
LV, LF = bm_arrays(bm)
bm.free()
vein_split = {"crossed_edges": len(splits), "connects": len(pairs), "tris_after": tri_count_F(LF)}

dev = np.array([bvh_hi.find_nearest(Vector(p))[3] for p in LV])
bvh_lo = BVHTree.FromPolygons(LV.tolist(), LF)
_hs = np.arange(0, len(HV), max(1, len(HV) // 20000))
dev2 = np.array([bvh_lo.find_nearest(Vector(HV[i]))[3] for i in _hs])
report["retopo"] = {"method": "SDF marching tetrahedra (step %.3f) -> collapse decimation (deterministic) -> %d midpoint-"
                              "split rounds over the face front + %d over the mouth box, then the vein centre-line "
                              "split; new vertices snapped onto the high" % (SDF_STEP, FACE_DENSIFY, MOUTH_DENSIFY),
                    "decimated_tris": _tris0, "after_densify_tris": _tris1, "vein_split": vein_split, "specks": specks,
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


FIELDS = {"f_face": own_field(DGR, GROUPS.index("face")), "top": top_field(LV), "vein": vein_field(LV),
          "mouth": mouth_field(LV), "y": LV[:, 1].copy(), "z": LV[:, 2].copy()}
bm = bm_from(LV, LF)
LAY = {k: bm.verts.layers.float.new(k) for k in FIELDS}
for v in bm.verts:
    for k, arr in FIELDS.items():
        v[LAY[k]] = float(arr[v.index])


def iso_cut(key, tau, gate=None, snap=None):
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
            sn = CUT_SNAP if snap is None else snap
            if tt < sn:
                a[L] = tau
            elif tt > 1 - sn:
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


TOL = 0.02
on_top = lambda a, b: a[LAY["top"]] > -TOL and b[LAY["top"]] > -TOL
on_front = lambda a, b: a[LAY["y"]] < -1.50 and b[LAY["y"]] < -1.50
CUTS = [("top", 0.0, None, None), ("vein", 0.0, on_top, VEIN_SNAP), ("mouth", 0.0, on_front, None)]
t = time.time()
cut_log = [iso_cut(k_, tau_, gate_, sn_) for k_, tau_, gate_, sn_ in CUTS]
bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3])
bm.verts.index_update(); bm.faces.index_update()
CV = np.array([v.co[:] for v in bm.verts])
CF = [[v.index for v in f.verts] for f in bm.faces]
FVAL = {k: np.array([np.mean([v[LAY[k]] for v in f.verts]) for f in bm.faces]) for k in LAY}
bm.free()
shell_reg = np.where(FVAL["top"] > 0.0, "top", "under").astype(object)
shell_reg[(FVAL["top"] > 0.0) & (FVAL["vein"] < 0.0)] = "vein"
shell_reg[(FVAL["mouth"] < 0.0) & (FVAL["y"] < -1.55)] = "mouth"
report["iso_cuts"] = {"cuts": cut_log, "seconds": round(time.time() - t, 1), "shell_tris_after_cuts": len(CF)}

# =========================================================================== 4. parts (low + the dense bake twin)
LEG_INFO = {}


def leg_geometry(name):
    """+X leg: joints (root, knee, mid, ankle), claw centre line, plan direction"""
    (xr, yr), (xt, yt), zk = LEGS[name]
    d = np.array([xt - xr, yt - yr, 0.0])
    reach = float(np.linalg.norm(d)); d = d / reach
    zr = top_z(xr, yr) - ROOT_SINK
    root = np.array([xr, yr, zr])
    zk, zm = zk
    J = [root] + [np.array([xr, yr, 0.0]) + d * (t_ * reach) + np.array([0, 0, zz])
                  for t_, zz in zip(LEG_JOINTS, (zk, zm, ANKLE_K * zk))]
    ank = J[-1]
    za = ank[2]
    ctrl = np.array([xr, yr, 0.0]) + d * (CLAW_CTRL[0] * reach) + np.array([0, 0, CLAW_CTRL[1] * za])
    tip = np.array([xt, yt, 0.0])
    s = np.linspace(0.0, 1.0, 5)[:, None]
    claw = (1 - s) ** 2 * ank + 2 * (1 - s) * s * ctrl + s ** 2 * tip
    return J, claw, d, reach


def build_parts(dense):
    """every closed part, LOW (dense False) or its HIGH bake twin (dense True); same names, same order."""
    out = []

    def add(name, V, F, R, bone=None, chain=None, mirror=True):
        p = MP.Part(name + (".L" if mirror else ""), V, F, R, bone=bone)
        p.chain = chain
        out.append(p)
        if mirror:
            Vm, Fm = MP.mirror_x(V, F)
            q = MP.Part(name + ".R", Vm, Fm, R, bone=None if bone is None else bone.replace(".L.", ".R."))
            q.chain = chain
            out.append(q)

    th = LEG_THICKEN
    # ---- legs
    for ln in sorted(LEGS):
        J, claw, d, reach = leg_geometry(ln)
        up = np.cross(d, [0.0, 0.0, 1.0])              # ring phase reference: the leg plane normal
        rf, rt, rm = LEG_R["femur"], LEG_R["tibia"], LEG_R["meta"]
        V, F, R = MP.segment(J[0], J[1], rf[0] * th, rf[1] * th, 0.0, "leg", "leg", dense, up_hint=up, sides=LEG_SIDES)
        add("femur." + ln, V, F, R, bone="leg.L.%s.0" % ln)
        V, F, R = MP.segment(J[1], J[2], rt[0] * th, rt[1] * th, KNUCKLE_R["knee"] * th, "leg", "leg", dense,
                             up_hint=up, sides=LEG_SIDES)
        add("tibia." + ln, V, F, R, bone="leg.L.%s.1" % ln)
        V, F, R = MP.segment(J[2], J[3], rm[0] * th, rm[1] * th, KNUCKLE_R["mid"] * th, "leg", "leg", dense,
                             up_hint=up, sides=LEG_SIDES)
        add("meta." + ln, V, F, R, bone="leg.L.%s.2" % ln)
        # claw: the ankle knuckle -> plum -> fade -> ivory hooked tip
        ra = KNUCKLE_R["ankle"] * th
        rc = LEG_R["claw"] * th
        cl = SD.arclen(claw)
        u = cl / cl[-1]
        radii = np.where(u < 0.08, ra, rc * (1.0 - u) ** 0.75)
        radii[0] = ra; radii[-1] = 0.0
        regs = ["leg"] + ["leg" if u[k] <= CLAW_FADE[0] else ("claw_fade" if u[k] <= CLAW_FADE[1] else "claw")
                          for k in range(1, len(u))]
        V, F, R, _ = MP.curve_tube(claw, radii, regs, dense, sides=LEG_SIDES, ref=up, base_cap=0.9)
        add("claw." + ln, V, F, R, bone="leg.L.%s.2" % ln)
        if not dense:
            LEG_INFO[ln] = {"root": J[0].round(4).tolist(), "knee": J[1].round(4).tolist(), "mid": J[2].round(4).tolist(),
                            "ankle": J[3].round(4).tolist(), "tip": claw[-1].round(4).tolist(), "reach": round(reach, 4),
                            "dir": d.round(4).tolist()}
    # ---- tail (midline): segments with pinched joints, then the lime hook
    Ct = np.array([(0.0, y, z) for y, z in TAIL_PTS])
    Ch = np.array([(0.0, y, z) for y, z in HOOK_PTS])
    Ctd = SD.catmull(Ct, 10)
    st = SD.arclen(Ctd); Lt = float(st[-1])
    s_exit = float(st[np.argmax(sd_body(Ctd) > 0)])
    Chd = SD.catmull(Ch, 10)
    sh = SD.arclen(Chd); Lh = float(sh[-1])
    tr_u = np.array([p[0] for p in TAIL_R]); tr_r = np.array([p[1] for p in TAIL_R])

    def tail_r(s_):
        return np.interp(s_ / Lt, tr_u, tr_r)
    seg_len = (Lt - (s_exit - 0.04)) / TAIL_SEGS
    bnd = [s_exit - 0.04 + k * seg_len for k in range(TAIL_SEGS + 1)]
    if dense:
        s_samp = np.unique(np.concatenate([np.linspace(0.0, Lt, 160)[:-1], bnd[:-1]]))   # Lt = the hook's first station
        pin = np.ones_like(s_samp)
        for b_ in bnd[:-1]:
            pin = np.minimum(pin, 1.0 - (1.0 - TAIL_PINCH) * np.exp(-((s_samp - b_) / (0.16 * seg_len)) ** 2))
        rad_t = tail_r(s_samp) * pin
        sides_t = 20
    else:
        s_samp = [0.0]
        for k in range(TAIL_SEGS):
            s_samp += [bnd[k], bnd[k] + 0.45 * seg_len]
        s_samp = np.array(s_samp)
        rad_t = tail_r(s_samp) * np.array([1.0] + [TAIL_PINCH, 1.0] * TAIL_SEGS)
        sides_t = TAIL_SIDES
    Pt = np.stack([np.interp(s_samp, st, Ctd[:, k]) for k in range(3)], 1)
    u_h = (np.linspace(0.0, 1.0, 26) if dense else np.array([0.0, 0.18, 0.40, 0.62, 0.82, 1.0]))
    Ph = np.stack([np.interp(u_h * Lh, sh, Chd[:, k]) for k in range(3)], 1)
    rad_h = HOOK_R * (1.0 - u_h) ** 0.7
    rad_h[0] = HOOK_R * TAIL_PINCH; rad_h[-1] = 0.0
    C = np.vstack([Pt, Ph])
    radii = np.concatenate([rad_t, rad_h])
    regs = ["tail"] * (len(Pt) + 1) + [("hook_fade" if u_h[k] <= HOOK_FADE + 1e-9 else "hook") for k in range(1, len(Ph))]
    V, F, R, S, s_st = MP.tube(C, radii, sides_t, regs, ref=(1.0, 0.0, 0.0), phase=math.pi / sides_t, base_cap=0.8)
    add("tail", V, F, R, chain=("tail", S), mirror=False)
    tail_info = {"length": round(Lt + Lh, 4), "s_exit": round(s_exit, 4), "s_hook": round(float(s_st[len(Pt)]), 4),
                 "segment_length": round(seg_len, 4), "stations": len(C)}
    # ---- mushrooms
    for nm, ((sx, sy), cw, (cb, ct), sr) in SHROOMS.items():
        zs = top_z(sx, sy)
        H = ct - cb
        if dense:
            prof = [(0.0, ct)] + [(cw * math.sin(math.radians(a_)), cb + 0.15 * H + 0.85 * H * math.cos(math.radians(a_)))
                                  for a_ in np.linspace(12.0, 90.0, 8)] + [(0.92 * cw, cb), (0.6 * cw, cb + 0.04 * H),
                                                                           (sr * 1.4, cb + 0.10 * H), (0.0, cb + 0.14 * H)]
            regs = ["cap"] * 9 + ["cap_under"] * 3
            n = 28
        else:
            prof = [(0.0, ct), (0.50 * cw, ct - 0.12 * H), (0.86 * cw, cb + 0.50 * H), (cw, cb + 0.12 * H),
                    (0.92 * cw, cb), (sr * 1.4, cb + 0.10 * H), (0.0, cb + 0.14 * H)]
            regs = ["cap", "cap", "cap", "cap", "cap_under", "cap_under"]
            n = CAP_SEG
        V, F, R = MP.lathe(prof, regs, n, (sx, sy, 0.0), (0.0, 0.0, 1.0), up_hint=(0.0, 1.0, 0.0), phase=math.pi / n)
        mir = abs(sx) > 1e-9
        add("cap." + nm, V, F, R, bone="body", mirror=mir)
        sprof = [(0.0, zs - 0.07), (sr * STALK_FLARE, zs - 0.02), (sr * 1.35, zs + 0.05), (sr, zs + 0.14),
                 (sr * 0.95, cb + 0.04), (0.0, cb + 0.07)]
        if dense:
            sprof = [(0.0, zs - 0.07), (sr * STALK_FLARE, zs - 0.03), (sr * STALK_FLARE * 0.85, zs),
                     (sr * 1.55, zs + 0.03), (sr * 1.2, zs + 0.08), (sr, zs + 0.15), (sr * 0.95, cb + 0.04), (0.0, cb + 0.07)]
        V, F, R = MP.lathe(sprof, ["stalk"] * (len(sprof) - 1), 14 if dense else 6, (sx, sy, 0.0), (0.0, 0.0, 1.0),
                           up_hint=(0.0, 1.0, 0.0))
        add("stalk." + nm, V, F, R, bone="body", mirror=mir)
    # ---- eyes (+X, mirrored): almond lathe on the face, dark iris centre, white highlight dot
    ex, ez, ea, eb, slant = EYE
    c0 = project_to_body(np.array([ex, FACE_TOP[0][0] - 0.2, ez]))
    nrm = body_normal(c0)
    ax = unit(nrm * (1.0 - EYE_FWD) + np.array([0.0, -1.0, 0.0]) * EYE_FWD)
    long_ = np.array([math.cos(math.radians(slant)), 0.0, math.sin(math.radians(slant))])
    ce = c0 + ax * EYE_PROUD
    if dense:
        prof = [(0.0, -0.07), (1.0, -0.012)] + [(math.cos(math.radians(a_)), 0.026 * math.sin(math.radians(a_)))
                                                for a_ in np.linspace(12.0, 78.0, 7)] + [(0.0, 0.026)]
        rr = [p[0] for p in prof]
        regs = ["eye_iris" if max(rr[k], rr[k + 1]) <= EYE_IRIS + 0.02 else "eye" for k in range(len(prof) - 1)]
        n = 24
    else:
        prof = [(0.0, -0.07), (1.0, -0.012), (0.85, 0.012), (EYE_IRIS, 0.022), (0.0, 0.026)]
        regs = ["eye", "eye", "eye", "eye_iris"]
        n = 10
    V, F, R = MP.lathe(prof, regs, n, ce, ax, up_hint=long_, su=ea, sv=eb, phase=0.0)
    add("eye", V, F, R, bone="face")
    a_, u_, v_ = MP.frame_from_axis(ax, long_)
    hl_c = ce + ax * 0.024 + u_ * (EYE_HL[0] * ea) + v_ * (EYE_HL[1] * eb)
    hr = EYE_HL[2]
    prof = [(0.0, -0.012), (hr, 0.0), (0.7 * hr, 0.006), (0.0, 0.008)]
    V, F, R = MP.lathe(prof, ["eye_hl"] * 3, 12 if dense else 6, hl_c, ax, up_hint=long_)
    add("eye_hl", V, F, R, bone="face")
    # ---- fangs: a ring of 6 short ivory fangs round the mouth (+X half of each pair, mirrored)
    (fcx, fcy, fcz), (frx, fry) = FANG_RING
    for k, (az, fl) in enumerate(FANGS):
        p_ring = np.array([fcx + frx * math.sin(math.radians(az)), fcy - fry * math.cos(math.radians(az)), fcz])
        base = project_to_body(p_ring)
        inward = unit(np.array([fcx - base[0], fcy - base[1], 0.0]))
        down = np.array([0.0, 0.0, -1.0])
        b0 = base - down * 0.015
        mid = base + unit(down - 0.15 * inward) * (0.55 * fl)
        tip = base + down * fl + inward * (0.35 * fl)
        s = np.linspace(0.0, 1.0, 3 if not dense else 10)[:, None]
        Cf = (1 - s) ** 2 * b0 + 2 * (1 - s) * s * mid + s ** 2 * tip
        rf_ = FANG_R * (1.0 - s[:, 0]) ** 0.8
        rf_[-1] = 0.0
        V, F, R, _ = MP.curve_tube(Cf, rf_, ["fang"] * len(Cf), False, sides=10 if dense else 5, ref=inward, base_cap=0.8)
        add("fang.%d" % k, V, F, R, bone="face")
    return out, tail_info


PARTS, TAIL_INFO = build_parts(False)
PARTS_HI, _ = build_parts(True)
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
REG = ["top", "under", "vein", "mouth", "eye", "eye_iris", "eye_hl", "fang", "leg", "claw_fade", "claw", "tail",
       "hook_fade", "hook", "cap", "cap_under", "stalk"]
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

# facing landmark: the mantle centre -> the face front on the midline
anchor = MC - SHIFT
landmark = np.array([0.0, FACE_TOP[0][0] - FACE_TOP[1], FACE_TOP[0][1]]) - SHIFT
dvec = landmark - anchor
report["facing"] = {"rule": "mantle centre -> face front (brow) on the midline: the face leads",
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
report["tier_rationale"] = ("CROWD tier kept from the unit this re-forge replaces (forge improved/mycothrall.json; the game "
                            "glb is 4000 tris); window [%d, %d]" % tuple(TRI_BUDGET))
open_e = {name: MP.open_edges(F) for name, V, F, R, p in ISL}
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
                                             "sheet_front": [388, 344], "sheet_side_length_px": 356},
                     "parts_mirror_x_dev_max": round(_mirror_dev, 9),
                     "ingame_kept": {"height_m": GAME_HEIGHT_M, "import_scale": round(GAME_HEIGHT_M / H, 5),
                                     "rule": "the Conquest import scales the unit to its kept in-game height"},
                     "export_cell_fit_report_only": {"scale": round(k_fit, 5), "height_m": round(H * k_fit, 4),
                                                     "footprint_m": round(fp * k_fit, 4),
                                                     "bound_by": "height" if CELL_MAX_H / H <= CELL_MAX_FP / fp else "footprint"}}
report["legs"] = LEG_INFO
report["tail"] = TAIL_INFO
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
low["conquest_source"] = "re-forge from scratch: design/reference/mycothrall-character-sheet.png (no sculpt)"
low["conquest_scale_policy"] = ("natural proportions in sheet units (1 = 100 sheet px); game scales at import to the kept "
                                "in-game height %.3f m (cell fit report-only)" % GAME_HEIGHT_M)
low["conquest_ingame_height_m"] = GAME_HEIGHT_M
low["conquest_emission_channel"] = "Glow colour attribute (2nd colour set, glTF COLOR_1 + _GLOW) -> Emission Color (the lime veins)"


def _box(names, pad=0.05, extra=None):
    P = np.vstack([VALL[RANGE[n][0]:RANGE[n][1]] for n in names] + ([extra] if extra is not None else []))
    return [(P.min(0) - pad).tolist(), (P.max(0) + pad).tolist()]


_sh = VALL[RANGE["shell"][0]:RANGE["shell"][1]]
_face_sel = _sh[_sh[:, 1] + SHIFT[1] < -1.35]
_back_sel = _sh[(_sh[:, 2] + SHIFT[2] > 1.05) & (np.abs(_sh[:, 0]) < 0.75)]
low["conquest_focus"] = json.dumps({
    "face": _box([n for n in RANGE if n.startswith(("eye", "fang"))], extra=_face_sel),
    "leg": _box(["femur.B.L", "tibia.B.L", "meta.B.L", "claw.B.L"]),
    "back": _box([n for n in RANGE if n.startswith(("cap", "stalk"))], extra=_back_sel),
    "tail": _box(["tail"]),
    "views": {"face": [12.0, 10.0], "leg": [70.0, 10.0], "back": [25.0, 50.0], "tail": [80.0, 8.0]},
    "axis_xy": [float(-SHIFT[0]), float(-SHIFT[1])]})

if PREVIEW:
    for o in list(scene.objects):
        if o is not low:
            bpy.data.objects.remove(o, do_unlink=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=PREVIEW, copy=True, compress=True)
    print("PREVIEW", json.dumps({k: report.get(k) for k in ("sdf", "retopo", "tris", "measure", "facing", "open_edges",
                                                            "regions_area_share", "iso_cuts", "legs", "tail")}))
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
    "cage_extrusion": BAKE_CAGE, "cage_rule": "3 x the sampled high->low p99 distance over the shell AND every dense part "
                                              "twin (floor 0.02)",
    "high_to_low_all_parts_p99": round(float(np.percentile(dev3, 99)), 5),
    "resolution": {"normal": RN, "ao": RA},
    "high_tris": len(PH_F), "high_rule": "SDF shell (marching tets) + the DENSE twin of every closed part",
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


BONES = [("body", P_((0.0, MC[1], 0.62)), P_((0.0, MC[1], 1.22)), "root"),
         ("face", P_((0.0, -1.38, 0.58)), P_((0.0, -1.90, 0.58)), "body")]
LEG_CHAINS = {}
for ln in sorted(LEGS):
    J, claw, d, reach = leg_geometry(ln)
    for side, sg in (("L", 1.0), ("R", -1.0)):
        Jm = [j * np.array([sg, 1.0, 1.0]) for j in J]
        ch = "leg.%s.%s" % (side, ln)
        LEG_CHAINS[ch] = {"dir": d * np.array([sg, 1.0, 1.0]), "joints": Jm}
        for k in range(3):
            BONES.append(("%s.%d" % (ch, k), P_(Jm[k]), P_(Jm[k + 1]), "body" if k == 0 else "%s.%d" % (ch, k - 1)))
# tail chain: from where the tail leaves the body to the hook base (the hook rides the last bone)
_Ct = SD.catmull(np.array([(0.0, y, z) for y, z in TAIL_PTS]), 10)
_st = SD.arclen(_Ct)
_s0, _s1 = TAIL_INFO["s_exit"], TAIL_INFO["s_hook"]
TAIL_J = [P_([np.interp(x, _st, _Ct[:, k]) for k in range(3)]) for x in np.linspace(_s0, min(_s1, _st[-1]), TAIL_BONES + 1)]
for k in range(TAIL_BONES):
    BONES.append(("tail.%d" % k, TAIL_J[k], TAIL_J[k + 1], "body" if k == 0 else "tail.%d" % (k - 1)))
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
    e.use_connect = (nm.startswith(("leg", "tail")) and not nm.endswith(".0"))
    e.use_deform = True
bpy.ops.object.mode_set(mode="OBJECT")
DEFORM = [b[0] for b in BONES]
J_ = {n: j for j, n in enumerate(DEFORM)}

# ---- weights (<= 4 influences)
Wt = np.zeros((len(VALL), len(DEFORM)))
a_, b_ = RANGE["shell"]
Pw = VALL[a_:b_] + S0
Dsh = np.stack([PART_SDF[gname](Pw) for gname in GROUPS], 1)
w_face = smoothstep(-OWN_BLEND, OWN_BLEND, own_field(Dsh, GROUPS.index("face")))
Wt[a_:b_, J_["face"]] = w_face
Wt[a_:b_, J_["body"]] = 1.0 - w_face
_tail_L = TAIL_INFO["s_hook"] - TAIL_INFO["s_exit"]
for p in PARTS:
    a_, b_ = RANGE[p.name]
    if p.chain is not None:
        chain, s_arc = p.chain
        Wv = K.vine_weights(np.clip(s_arc - TAIL_INFO["s_exit"], 0, _tail_L), _tail_L, TAIL_BONES)
        Wv[s_arc < TAIL_INFO["s_exit"] - 0.02] = np.eye(TAIL_BONES + 1)[0]
        Wt[a_:b_, J_["body"]] += Wv[:, 0]
        for k in range(TAIL_BONES):
            Wt[a_:b_, J_["tail.%d" % k]] += Wv[:, k + 1]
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
                  "rule": "shell: body / face ownership fields blended over +-%.2f; eyes + fangs face; mushrooms body; "
                          "leg segments RIGID on their own bone (femur .0, tibia .1, metatarsus + claw .2: jointed, the "
                          "knuckle balls hide the joints); tail: rigkit.vine_weights along the tail arc from where it "
                          "leaves the body (the buried root stays on the body, the hook rides tail.%d)"
                          % (OWN_BLEND, TAIL_BONES - 1)}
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


def wave(u, k, n, spec, phase):
    a0, a1, cyc, lag = spec
    return K.vine_wave(u, k, n, a0, a1, lag, cyc, phase)


CLIPS = {"idle": IDLE_N, "walk": WALK_N}
LEG_ORDER = sorted(LEG_CHAINS)
WALK_GROUP = {"L.A": 0, "R.B": 0, "L.C": 0, "R.D": 0, "R.A": 1, "L.B": 1, "R.C": 1, "L.D": 1}
IDLE_PHASE = {ch: 0.83 * i for i, ch in enumerate(LEG_ORDER)}


def lift_axis(ch):
    return unit(np.cross(LEG_CHAINS[ch]["dir"], [0.0, 0.0, 1.0]))     # + angle raises the foot


def pose_at(clip, f):
    N = CLIPS[clip]
    u = f / N
    P = {}
    if clip == "idle":
        P["body"] = ((0.0, 0.0, IDLE_BOB * (0.5 - 0.5 * math.cos(TAU * 2 * u))), [], None)
        P["face"] = (None, [("X", IDLE_FACE * math.sin(TAU * 2 * u - 0.6))], None)
        for ch in LEG_ORDER:
            ax = lift_axis(ch)
            fl = IDLE_LEG * (0.5 - 0.5 * math.cos(TAU * u + IDLE_PHASE[ch]))
            P[ch + ".0"] = (None, [(ax, fl)], None)
            P[ch + ".1"] = (None, [(ax, -0.5 * fl)], None)
            P[ch + ".2"] = (None, [(ax, -0.3 * fl)], None)
        for k in range(TAIL_BONES):
            P["tail.%d" % k] = (None, [("X", wave(u, k, TAIL_BONES, IDLE_TAIL["X"], 0.0)),
                                       ("Z", wave(u, k, TAIL_BONES, IDLE_TAIL["Z"], 1.4))], None)
    else:
        P["body"] = ((0.0, 0.0, WALK_BOB * (0.5 - 0.5 * math.cos(TAU * 4 * u))),
                     [("Z", WALK_YAW * math.sin(TAU * 2 * u))], None)
        P["face"] = (None, [("X", 1.0 * math.sin(TAU * 4 * u - 0.8))], None)
        for ch in LEG_ORDER:
            side, ln = ch.split(".")[1], ch.split(".")[2]
            ph = TAU * 2 * u + math.pi * WALK_GROUP[side + "." + ln]
            sg = 1.0 if side == "L" else -1.0
            ax = lift_axis(ch)
            lift = WALK_LIFT * max(0.0, math.cos(ph)) ** 2
            P[ch + ".0"] = (None, [(ax, lift), ("Z", -sg * WALK_SWING * math.sin(ph))], None)
            P[ch + ".1"] = (None, [(ax, -0.45 * lift)], None)
            P[ch + ".2"] = (None, [(ax, -0.25 * lift)], None)
        for k in range(TAIL_BONES):
            P["tail.%d" % k] = (None, [("Z", wave(u, k, TAIL_BONES, WALK_TAIL["Z"], 0.0)),
                                       ("X", wave(u, k, TAIL_BONES, WALK_TAIL["X"], 0.7))], None)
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
_tips = [RANGE["claw.%s.%s" % (ln, s_)][1] - 1 for ln in sorted(LEGS) for s_ in ("L", "R")]   # tip pole = last vertex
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
        tipz.append(C[_tips, 2])
        root_off.append(float((rig.matrix_world @ rig.pose.bones["root"].head).length))
    tipz = np.array(tipz)
    clip_rep[cn] = {"frames": [1, N + 1], "period_frames": N, "seconds": round(N / K.FPS, 3), "cyclic": True,
                    "seam_mm": round(float(np.linalg.norm(first - last, axis=1).max()) * 1000, 6),
                    "root_offset_max": round(max(root_off), 8), "min_z": round(min(minz), 4),
                    "claw_tip_z": {"min": round(float(tipz.min()), 4), "max": round(float(tipz.max()), 4)},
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
rig["conquest_rig"] = ("mycothrall v1: root > body > face; body > leg.{L,R}.{A,B,C,D}.{0,1,2} (femur / tibia / "
                       "metatarsus+claw, A front .. D back); body > tail.0..%d (the hook rides tail.%d)"
                       % (TAIL_BONES - 1, TAIL_BONES - 1))
low["conquest_clips"] = ["idle", "walk"]
low["conquest_clip_status"] = ("PLACEHOLDER (movement intent unanswered, OPEN-QUESTIONS mycothrall): idle = breathing "
                               "lift + per-leg flex + tail curl / sway wave + face nod (4 s); walk = in-place skitter: "
                               "alternating tetrapods (L.A R.B L.C R.D / the rest) swing + lift, body bob + yaw, tail "
                               "sway (2 s, 2 gait cycles)")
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
              "structure": "armature identity + skinned 'mycothrall' (one opaque body material); natural sheet scale; "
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
