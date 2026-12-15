"""Blightcap (walking toadstool) -- the MODEL, re-forged from the artist-approved sheet (firefly pattern), one headless run.

    blender --background --factory-startup --python improve/blightcap_build.py -- \
        [--preview <out.blend>]          (geometry + regions + palette + materials only: no bake, no rig -- fast look loop)
        [--digest-only <out.json>]       (the whole pipeline, saves NOTHING but the digest json: the twin determinism probe)
        [--set NAME=value ...]           (exploration override of a tunable constant; the committed build uses none)

Spec: design/review-log.md 2026-12-15 "NEW UNIT: Re-forge batch of the oldest models" (BLIGHTCAP bullet) + the sheet
design/reference/blightcap-character-sheet.png (intake: design/reference/blightcap/intake.json). RE-FORGE of the
existing unit: same conquest_character_id, the current game model's tier (crowd, 5000-tri ceiling) and clip names
(idle + walk); nothing is written into the Conquest checkout.

UNITS: 'sheet units' -- 1 unit = 100 px of the sheet. z = (floor_y - y_px) / 100 (front floor 751, side floor 754);
front view x = (x_px - 222.5) / 100 (image right = +X = the unit's left); side view (faces image-left = -Y):
y = (x_px - 986.5) / 100, i.e. Y = 0 is the sheet's side axis (the centre of the feet's floor contact).
Depths the sheet cannot give cite the Pixal3D proxy (intake.json proxy, gate PASS, sha 54ef3333).

Pipeline (firefly order):
  1. SHELL = one SDF: stout pear body (front-view half width x side-view front / back per height), two short arm nubs,
     two short legs with rounded feet (flat soles on the floor) -> marching tets (HIGH) -> collapse decimation (LOW;
     the face zone weighted so the eyes / grin keep their outline).
  2. REGIONS on the shell: part ownership (body / arm / leg) + the face (angry eyes, fanged grin) as iso-cut regions.
  3. PARTS (closed): the domed scarlet CAP (front brim raised over the face, cream spots iso-cut into it), the violet
     GILL skirt (radial folds, thin plum creases), 8 glowing spore PORES round the cap.
  4. palette -> Col / Glow, flat shaded, Smart UV, bake normal + AO from the HIGH against the FLAT low.
  5. RIG root > body > cap, arm.{L,R}; root > leg.{L,R}. Clips idle + walk = PLACEHOLDER (movement not yet given).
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
import blightcap_parts as BP  # noqa: E402

# =========================================================================== TUNABLE CONSTANTS
# (artist-facing names in the comments; sheet units = sheet px / 100; front -Y, floor z = 0; Y = 0 = the feet axis)
UNIT = "blightcap"
CHAR_ID = "blightcap"                 # roster id (Conquest game/characters/roster/blightcap.tres) -- re-forge, same id
TIER = "crowd"                        # kept from the current game model (forge improved/blightcap.json tier crowd;
TRI_BUDGET = [3000, 5000]             #   Conquest blightcap_forge.glb = 5000 tris) -- the brief: keep tier + height
CELL_MAX_H, CELL_MAX_FP = 1.8, 1.9    # Conquest regular-cell ceilings -- REPORT ONLY (scale policy 2026-09-25)
GAME_HEIGHT_M = 0.6052                # in-game height KEPT: roster model_scale 0.38573 x current glb height 1.569 (the
                                      #   "2 ft Blightcap", CONQUEST.md) -> the import scale this model needs is reported
SDF_STEP = 0.02                       # "surface finish": SDF sampling step of the shell (the bake high)
SDF_BAND = 0.26                       # > the largest smooth-union k (0.18) + 2 steps (BUILD_CONTRACT hazard)
BODY_TRIS = 1000                      # "body mesh detail": shell decimation target (before the colour cuts)
FACE_SUBDIV = 1                       # "face detail": midpoint-split rounds of the low inside FACE_BOX (snapped to the high)
FACE_BOX = (0.62, 1.52, 2.18)         # face zone: |x| <, z from, z to (front only: y < FACE_GATE_Y)
FEATURE_SUBDIV = 1                    # "feature detail": extra split rounds inside the eye + grin boxes (iris, fangs)
CUT_SNAP = 0.18                       # iso-cut: crossings this close to a vertex snap to it (no sliver triangles)
# ---- body: (z, half width X [front view], front Y, back Y [side view]) -- "body shape" (stout pear)
BODY_PROFILE = [(0.30, 0.00, -0.30, 0.42),   # bottom pole (front view crotch y 715 -> z 0.36)
                (0.36, 0.50, -0.46, 0.56),
                (0.45, 0.80, -0.62, 0.70),   # front y 706 hw 0.83 ; side y 706: -0.62 / +0.69
                (0.57, 0.89, -0.71, 0.80),   # front y 694 hw 0.90 ; side y 694-700: -0.72 / +0.80
                (0.69, 0.94, -0.77, 0.92),   # front y 682 ; side y 682-688
                (0.84, 0.965, -0.81, 0.99),  # front y 664-670 hw 0.97 ; side y 670 -0.81 / +0.99
                (1.02, 0.975, -0.82, 1.04),  # side y 652: the belly's front-most -0.82 (proxy section z 1.17: depth
                (1.20, 0.985, -0.81, 1.06),  #   1.876, sha 54ef3333 -- the side view's 1.88)
                (1.38, 0.99, -0.75, 1.06),   # side y 616-622
                (1.56, 0.995, -0.65, 1.06),  # side y 598: the pear narrows at the front toward the face
                (1.74, 1.00, -0.56, 1.08),   # front y 574 hw 1.00 ; side y 580 -0.55
                (1.92, 1.00, -0.57, 1.09),   # side y 562 (the face plane -0.58)
                (2.10, 0.97, -0.57, 1.05),
                (2.25, 0.88, -0.55, 0.95),   # front y 526: the visible body top narrows under the gills
                (2.38, 0.62, -0.47, 0.78),
                (2.46, 0.00, -0.25, 0.50)]   # top pole (hidden inside the gill skirt)
# ---- arm nubs: root centre -> tip centre (front view y 600-660), radii (front: root ~0.66 tall at the body, tip r 0.13)
ARM_ROOT, ARM_TIP = (0.90, 0.12, 1.40), (1.46, 0.12, 1.08)   # Y 0.12 = the side view's nub centre (x 970-1025 px)
ARM_R = (0.31, 0.135)
ARM_K = 0.16                          # "shoulder blend" (smooth union)
# ---- legs: foot sphere centre -> hip, radii; X radius / Y radius (front view x 0.45-0.84 at the sole; side view foot
#      -0.33..+0.38 at y 748 -> Y radius 0.34, proxy section z 0.235: depth 0.681, sha 54ef3333)
LEG_FOOT, LEG_HIP = (0.62, 0.04, 0.20), (0.50, 0.06, 0.62)
LEG_R = (0.24, 0.27)                  # "leg thickness" at the foot / hip (X)
LEG_DEPTH = 1.40                      # "foot length": Y radius / X radius (0.34 / 0.24)
LEG_K = 0.10                          # leg -> body blend
# ---- face (front view, the 2x crop): angry eyes + fanged grin, iso-cut regions on the shell's front
EYE_X, EYE_Z = 0.37, 2.00             # eye centres (front y 546-556: x 0.22..0.57 each side)
EYE_A, EYE_B = 0.19, 0.12            # eye half width / half height
EYE_BROW, EYE_SLANT = 0.80, 0.35      # "angry brow": the lid line sits EYE_BROW x EYE_B over the centre and rises
                                      #   EYE_SLANT per unit outward (inner corners low = the scowl)
MOUTH_C = (0.0, 1.72)                 # grin centre (front y 572-590: x -0.27..+0.25)
MOUTH_A, MOUTH_B = 0.28, 0.12         # grin half width / half height
MOUTH_TOP = 0.50                      # the top lip is flat at MOUTH_TOP x MOUTH_B above the centre
FANGS = [(-0.16, 0.038, 0.075), (0.16, 0.038, 0.075)]  # "fangs": (x, base half width, length) down from the top lip
                                      #   (front 5x crop: cream fangs at x -0.155 / +0.165, tips z 1.71)
IRIS = (0.0, -0.050, 0.080)           # "iris": lighter-brown disc (dx from the eye centre, dz, radius), inside the eye
GLINT = (-0.035, 0.035, 0.030)        # "eye highlight": white puck (dx toward the midline, dz, radius), mirrored L/R
GLINT_H, GLINT_SEG = 0.008, 8         # highlight puck height over the shell / segments
FANG_H = 0.008                        # fang wedge height over the shell
FACE_GATE_Y = -0.10                   # face fields only on the front (y < this)
# ---- cap (front view = the side meridian; side view = the raised front brim)
CAP_Y = 0.0                           # cap axis Y (side view: dome top x 983 px, back rim +2.04 = the side radius)
CAP_PROFILE = [(0.0, 3.93), (0.50, 3.88), (0.90, 3.75), (1.25, 3.53), (1.55, 3.24), (1.78, 2.95), (1.94, 2.68),
               (2.02, 2.46), (1.99, 2.24), (1.90, 2.08), (1.78, 2.01), (1.64, 2.06), (1.20, 2.30), (0.0, 2.78)]
                                      # "cap shape" (r, z): front view hw per row (top y 358, widest 2.02-2.06 at y 490-
                                      #   508, rim underside y 544-551 at r 1.77), then the hidden underside
CAP_DOME_K = 8                        # index of the last OUTER dome point (the widest), for spot / pore lookups
CAP_SEG = 48                          # "cap smoothness" (segments round the cap)
CAP_DEPTH = 1.0                       # cap Y radius / X radius (side view back reach 2.04 = front-view half width 2.02)
CAP_FRONT_R, CAP_FRONT_H = 0.76, 0.51 # "front brim lift": at the front the cap's reach / drop from the dome top shrink to
                                      #   these fractions (side view: front reach -1.54 at z 3.18, front rim edge z 2.95,
                                      #   vs 2.02 / 2.46 at the sides)
CAP_FRONT_P = 1.5                     # how the lift grows down the dome: (arc fraction from the top)^p, rim = 1
CAP_FRONT_W = 1.0                     # width of the raised sector: weight cos(theta)^w on the front half
# ---- gills (violet skirt under the rim): profile (r, z) top pole -> rim-tucked edge -> visible underside -> buried
GILL_PROFILE = [(0.0, 2.64), (1.72, 2.06), (1.42, 1.88), (0.95, 1.81), (0.0, 1.76)]   # front view: purple band from
                                      #   the rim (r 1.73 z 2.01) down to the body (r 1.17 z 1.83)
GILL_FOLDS = 18                       # "gill lobes" round the skirt (front view: ~9 broad lobes across the front half)
GILL_FOLD_OFFS = [0.0, 0.16, 0.32, 0.5, 0.68, 0.84]   # angles per lobe (lobe centre 0, crease 0.5)
GILL_FOLD_A = 0.09                    # "lobe depth": each lobe hangs this much lower at its centre than at its creases
                                      #   (semicircular cross-section: a rounded tongue, a soft notch at the crease)
GILL_DIP = 0.12                       # "crease shading": colour value dip toward each crease (1 - DIP x (2d)^2; no
                                      #   plum crease lines -- the sheet's lobes are shaded, not outlined)
GILL_FRONT_Z = 2.42                   # "face clearance": at the front the skirt meets the face here (side view: z 2.46,
                                      #   front view: z 2.38) and runs straight up to the raised rim; sides / back 1.83
GILL_BURY = 0.10                      # the inner ring sits this far inside the body surface
# ---- cap spots: (theta deg from the front toward +X, z on the dome, radius, seed) -- placed from the three views
SPOTS = [(22, 3.72, 0.38, 1), (-20, 3.24, 0.40, 2), (36, 2.94, 0.27, 3), (-64, 3.62, 0.21, 4), (76, 3.62, 0.19, 5),
         (-92, 2.88, 0.19, 6), (88, 2.78, 0.17, 7), (180, 3.33, 0.48, 8), (141, 3.80, 0.24, 9), (-138, 3.72, 0.25, 10),
         (114, 2.86, 0.19, 11), (-114, 2.86, 0.19, 12)]
SPOT_WOBBLE = 0.16                    # "spot irregularity" (radius wobble, 3 harmonics)
SPOT_RAISE = 0.008                    # spots stand this proud on the bake HIGH (the low stays one surface)
# ---- spore pores: (theta deg, z on the dome) per side (front view x +-1.3 / +-1.75 at y 423 / 460; back view and side
#      view y 406-460 at Y +0.8 / +1.36), mirrored L/R
PORES = [(55.0, 3.30), (67.0, 2.92), (124.0, 3.32), (139.0, 3.00)]
PORE_R = (0.175, 0.185, 0.215, 0.235)   # glow disc / lip inner / lip outer / base radius (sheet pore ~0.42 u across)
PORE_H = (0.012, 0.045, 0.06)         # glow disc height / lip height over the cap / base depth under it
PORE_SEG = 20                         # "pore roundness" (segments; the sheet's pores are round)
# ---- bake
BAKE_RES = (1024, 512)
HIGH_CAP_SEG, HIGH_FOLD_SUB, HIGH_PORE_SEG = 128, 3, 32
HIGH_GILL_ROWS = 6                    # gill bake high: Catmull-Rom rows between the low's rings (round lobes, no tiles)
BAKE_CAGE_MAX = 0.045                 # cage ceiling (the cage = 1.5 x the worst part's high->low p99, floor 0.02)
# ---- rig
LEG_W_Z = (0.34, 0.60)                # leg / body weight blend band (z)
CAP_SHELL_W = (2.05, 2.40, 0.6)       # the hidden shell top rides the cap this much (z band)
# ---- clips: PLACEHOLDER (movement intent not given yet). 24 fps; integer cycles per loop (frame N+1 == frame 1)
IDLE_N = 48                           # "idle loop": 2 s
IDLE_BOB = 0.018                      # body breath bob (units, 1 cyc)
IDLE_CAP = (1.6, 0.025)               # cap sway deg (1 cyc, lagging) / bounce units (2 cyc)
IDLE_ARM = 4.0                        # arm nub flap deg (1 cyc)
WALK_N = 24                           # "walk loop": 1 s waddle
WALK_ROLL = 5.0                       # body waddle roll deg (1 cyc)
WALK_BOB = 0.04                       # body bob units (2 cyc)
WALK_PITCH = 3.0                      # forward lean deg
WALK_LEG = 16.0                       # leg swing deg (1 cyc, L/R opposite)
WALK_LIFT = 0.07                      # foot lift on the forward swing (units)
WALK_ARM = 12.0                       # arm swing deg (opposite the legs)
WALK_CAP = (3.0, 0.03)                # cap lag roll deg / bounce units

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
          "design/reference/blightcap-character-sheet.png (re-forge of the existing unit)", "tier": TIER,
          "tri_budget": TRI_BUDGET, "units": "sheet units: 1 unit = 100 px of the sheet; floor z = 0; Y 0 = feet axis",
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

# =========================================================================== 1. shell SDF (body + arms + legs)
t_sdf = time.time()
_bp = SD.catmull(np.array(BODY_PROFILE, float), 10)
order_ = np.argsort(_bp[:, 0], kind="stable"); _bp = _bp[order_]
BZ = _bp[:, 0]
BRX = np.clip(_bp[:, 1], 0.0, None)
BYC = 0.5 * (_bp[:, 2] + _bp[:, 3])
BRY = np.clip(0.5 * (_bp[:, 3] - _bp[:, 2]), 0.0, None)


def body_at(z):
    z = np.asarray(z, float)
    return (np.interp(z, BZ, BRX, left=0.0, right=0.0), np.interp(z, BZ, BYC),
            np.interp(z, BZ, BRY, left=0.0, right=0.0))


def sd_body(P):
    rx, yc, ry = body_at(P[:, 2])
    k = rx / np.maximum(ry, 1e-6)
    d = np.hypot(P[:, 0], (P[:, 1] - yc) * k) - rx
    return np.maximum(d, np.maximum(BZ[0] - P[:, 2], P[:, 2] - BZ[-1]))


def sd_arms(P):
    ds = []
    for sg in (1.0, -1.0):
        a = (sg * ARM_ROOT[0], ARM_ROOT[1], ARM_ROOT[2]); b = (sg * ARM_TIP[0], ARM_TIP[1], ARM_TIP[2])
        ds.append(SD.sd_round_cone(P, a, b, ARM_R[0], ARM_R[1]))
    return np.minimum(*ds)


def sd_legs(P):
    ds = []
    for sg in (1.0, -1.0):
        Q = P.copy()
        yc = 0.5 * (LEG_FOOT[1] + LEG_HIP[1])
        Q[:, 1] = yc + (P[:, 1] - yc) / LEG_DEPTH
        a = (sg * LEG_FOOT[0], LEG_FOOT[1], LEG_FOOT[2]); b = (sg * LEG_HIP[0], LEG_HIP[1], LEG_HIP[2])
        ds.append(SD.sd_round_cone(Q, a, b, LEG_R[0], LEG_R[1]))
    return np.minimum(*ds)


PART_SDF = {"body": sd_body, "arm": sd_arms, "leg": sd_legs}
GROUPS = list(PART_SDF)
g = SD.Grid((-1.70, -0.95, 0.0), (1.70, 1.20, 2.50), SDF_STEP, SDF_BAND)
g.apply(sd_body, (-1.02, -0.90, 0.28), (1.02, 1.12, 2.48), 0.0)
g.apply(sd_legs, (-0.90, -0.40, -0.06), (0.90, 0.45, 0.92), LEG_K)
g.apply(sd_arms, (-1.65, -0.25, 0.85), (1.65, 0.45, 1.75), ARM_K)
g.floor(0.0)                                      # flat soles on the floor (sheet: the feet stand on the floor line)
HV, HF = SD.polygonise(g)
HF = [list(map(int, f)) for f in HF]
HV, HF, crumbs = keep_islands(HV, HF, 0.02)
report["sdf"] = {"step": SDF_STEP, "grid": g.n.tolist(), "ops": g.ops, "high_tris": len(HF), "high_verts": len(HV),
                 "crumbs": crumbs, "seconds": round(time.time() - t_sdf, 1)}
print("SDF", json.dumps(report["sdf"]))


# ---- face fields (front projection, gated to the front): > 0 inside
def tri_field(x, z, p0, p1, p2):
    """> 0 inside triangle p0 p1 p2 (min signed edge distance)."""
    P_ = np.stack([x, z], 1)
    pts = [np.asarray(p, float) for p in (p0, p1, p2)]
    area = (pts[1][0] - pts[0][0]) * (pts[2][1] - pts[0][1]) - (pts[1][1] - pts[0][1]) * (pts[2][0] - pts[0][0])
    sgn = 1.0 if area > 0 else -1.0
    out = np.full(len(x), 1e9)
    for i in range(3):
        a, b = pts[i], pts[(i + 1) % 3]
        e = b - a
        nrm = np.array([-e[1], e[0]]) / np.linalg.norm(e) * sgn
        out = np.minimum(out, (P_ - a) @ nrm)
    return out


def eye_field(P):
    x, y, z = P[:, 0], P[:, 1], P[:, 2]
    out = np.full(len(P), -1.0)
    for sg in (1.0, -1.0):
        ex = sg * EYE_X
        e1 = (1.0 - ((x - ex) / EYE_A) ** 2 - ((z - EYE_Z) / EYE_B) ** 2) * EYE_B * 0.5
        lid = EYE_Z + EYE_B * EYE_BROW + EYE_SLANT * (sg * x - EYE_X)
        out = np.maximum(out, np.minimum(e1, lid - z))
    return np.where(y < FACE_GATE_Y, out, -1.0)


def iris_field(P):
    """> 0 on the lighter-brown iris: a disc low in each eye, clipped to the eye."""
    x, z = P[:, 0], P[:, 2]
    out = np.full(len(P), -1.0)
    for sg in (1.0, -1.0):
        cx, cz = sg * (EYE_X + IRIS[0]), EYE_Z + IRIS[1]
        out = np.maximum(out, IRIS[2] - np.hypot(x - cx, z - cz))
    return np.minimum(out, eye_field(P))


def _grin(P):
    x, z = P[:, 0], P[:, 2]
    m1 = (1.0 - ((x - MOUTH_C[0]) / MOUTH_A) ** 2 - ((z - MOUTH_C[1]) / MOUTH_B) ** 2) * MOUTH_B * 0.5
    top = MOUTH_C[1] + MOUTH_TOP * MOUTH_B
    fang = np.full(len(P), -1e9)
    for fx, fw, fl in FANGS:
        fang = np.maximum(fang, tri_field(x, z, (fx - fw, top + 0.05), (fx + fw, top + 0.05), (fx, top - fl)))
    return np.minimum(m1, top - z), fang


def mouth_field(P):
    g, _fang = _grin(P)                            # the fangs are small closed wedge parts over the grin (section 4)
    return np.where(P[:, 1] < FACE_GATE_Y, g, -1.0)


# =========================================================================== 2. low shell: collapse decimation
t = time.time()
tmp = new_obj("dec_src", HV, HF)
dm = tmp.modifiers.new("dec", "DECIMATE"); dm.decimate_type = "COLLAPSE"; dm.use_collapse_triangulate = True
dm.ratio = min(1.0, BODY_TRIS / len(HF))
LV, LF = evaluated_arrays(tmp)
bpy.data.objects.remove(tmp, do_unlink=True)
LV, LF, specks = keep_islands(LV, LF, 0.01)
bvh_hi = BVHTree.FromPolygons(HV.tolist(), HF)
# face zone densify: FACE_SUBDIV rounds of edge midpoint splits inside the face box, new vertices snapped onto the HIGH
# (the eyes / grin are ~0.35 u features on a ~0.13 u decimated shell: without this the iso-cut outlines read as blobs)
_tris0 = tri_count_F(LF)


def _in_face(v):
    return abs(v.co.x) < FACE_BOX[0] and FACE_BOX[1] < v.co.z < FACE_BOX[2] and v.co.y < FACE_GATE_Y


def _in_feature(v):
    if v.co.y >= FACE_GATE_Y:
        return False
    x, z = abs(v.co.x), v.co.z
    eye = abs(x - EYE_X) < EYE_A + 0.04 and abs(z - EYE_Z) < EYE_B + 0.04
    grin = x < MOUTH_A + 0.03 and MOUTH_C[1] - MOUTH_B - 0.03 < z < MOUTH_C[1] + MOUTH_TOP * MOUTH_B + 0.04
    return eye or grin


for inbox in [_in_face] * FACE_SUBDIV + [_in_feature] * FEATURE_SUBDIV:
    bm = bmesh.new()
    for p in LV:
        bm.verts.new(p)
    bm.verts.ensure_lookup_table()
    for f in LF:
        bm.faces.new([bm.verts[i] for i in f])
    sel = [e for e in bm.edges if inbox(e.verts[0]) or inbox(e.verts[1])]   # incl. long edges leaving the box
    n0 = len(bm.verts)
    bmesh.ops.subdivide_edges(bm, edges=sel, cuts=1, use_grid_fill=True)
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3])
    bm.verts.index_update()
    for v in bm.verts:
        if v.index >= n0:
            v.co = bvh_hi.find_nearest(v.co)[0]
    bm.verts.index_update(); bm.faces.index_update()
    LV = np.array([v.co[:] for v in bm.verts]); LF = [[v.index for v in f.verts] for f in bm.faces]
    bm.free()
dev = np.array([bvh_hi.find_nearest(Vector(p))[3] for p in LV])
bvh_lo = BVHTree.FromPolygons(LV.tolist(), LF)
_hs = np.arange(0, len(HV), max(1, len(HV) // 20000))
dev2 = np.array([bvh_lo.find_nearest(Vector(HV[i]))[3] for i in _hs])
report["retopo"] = {"method": "SDF marching tetrahedra (step %.3f) -> collapse decimation (deterministic) -> %d midpoint-"
                              "split rounds in the face zone + %d in the eye / grin boxes, new vertices snapped onto "
                              "the high" % (SDF_STEP, FACE_SUBDIV, FEATURE_SUBDIV),
                    "decimated_tris": _tris0, "after_face_densify_tris": tri_count_F(LF), "specks": specks,
                    "low_to_high": {"mean": round(float(dev.mean()), 5), "p99": round(float(np.percentile(dev, 99)), 5),
                                    "max": round(float(dev.max()), 5)},
                    "high_to_low_sampled": {"p99": round(float(np.percentile(dev2, 99)), 5), "max": round(float(dev2.max()), 5)},
                    "low_bbox": [LV.min(0).round(4).tolist(), LV.max(0).round(4).tolist()],
                    "high_bbox": [HV.min(0).round(4).tolist(), HV.max(0).round(4).tolist()],
                    "seconds": round(time.time() - t, 1)}
BAKE_CAGE = max(0.02, round(3.0 * float(np.percentile(dev2, 99)), 4))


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


FIELDS = {"f_" + gname: own_field(DGR, j) for j, gname in enumerate(GROUPS)}
FIELDS["eye"] = eye_field(LV)
FIELDS["mouth"] = mouth_field(LV)
FIELDS["iris"] = iris_field(LV)
bm, LAY = make_bm(LV, LF, FIELDS)
TOL = 0.01
in_body = lambda a, b: a[LAY["f_body"]] > -TOL and b[LAY["f_body"]] > -TOL
t = time.time()
cut_log = [iso_cut(bm, LAY, "f_arm", 0.0), iso_cut(bm, LAY, "f_leg", 0.0),
           iso_cut(bm, LAY, "eye", 0.0, in_body), iso_cut(bm, LAY, "iris", 0.0, in_body),
           iso_cut(bm, LAY, "mouth", 0.0, in_body)]
CV, CF, FVAL = bm_out(bm, LAY)
owner = np.argmax(np.stack([FVAL["f_" + gname] for gname in GROUPS], 1), 1)
shell_reg = np.array([{"body": "body", "arm": "arm", "leg": "leg"}[GROUPS[o]] for o in owner], dtype=object)
is_body = owner == GROUPS.index("body")
shell_reg[is_body & (FVAL["eye"] > 0)] = "eye"
shell_reg[is_body & (FVAL["iris"] > 0)] = "iris"
shell_reg[is_body & (FVAL["mouth"] > 0)] = "mouth"
report["iso_cuts"] = {"shell": cut_log, "seconds": round(time.time() - t, 1), "shell_tris_after_cuts": len(CF),
                      "face_faces": {n_: int((shell_reg == n_).sum()) for n_ in ("eye", "iris", "mouth")}}

# =========================================================================== 4. parts: cap, gills, pores
CAP_TOP = CAP_PROFILE[0][1]
CAP_R = max(r for r, _ in CAP_PROFILE)
CAP_C = np.array([0.0, CAP_Y, 0.0])
CAP_AX = np.array([0.0, 0.0, 1.0])
CAP_UP = (0.0, -1.0, 0.0)                         # theta 0 = the front (-Y); +90 deg = +X (the unit's left)


def front_w(theta):
    return max(0.0, math.cos(theta)) ** CAP_FRONT_W


_dome = np.array(CAP_PROFILE[:CAP_DOME_K + 1])     # top pole -> widest point (z decreasing)
_dome_arc = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(_dome, axis=0), axis=1))])
_dome_arc /= _dome_arc[-1]
# per cap profile point: how far the front lift reaches it -- (arc fraction from the dome top)^p on the dome, 1 for the
# whole rim (it lifts rigidly with the widest ring), 0 at the poles
CAP_S = [0.0 if r <= 1e-9 else (float(_dome_arc[k]) ** CAP_FRONT_P if k <= CAP_DOME_K else 1.0)
         for k, (r, h) in enumerate(CAP_PROFILE)]


def cap_xform(theta, r, h, s):
    """the raised front brim: toward the front, the cap's reach (r) and drop from the dome top (h) shrink."""
    w = front_w(theta) * s
    lr = 1.0 - (1.0 - CAP_FRONT_R) * w
    lh = 1.0 - (1.0 - CAP_FRONT_H) * w
    return r * lr, CAP_TOP + (h - CAP_TOP) * lh


def cap_point(theta, r, h, s):
    rr, hh = cap_xform(theta, r, h, s)
    return CAP_C + CAP_AX * hh + rr * (math.cos(theta) * CAP_DEPTH * np.array(CAP_UP) +
                                       math.sin(theta) * np.cross(CAP_AX, CAP_UP))


def dome_r_at(z):
    return float(np.interp(-z, -_dome[:, 1], _dome[:, 0]))


def dome_s_at(z):
    return float(np.interp(-z, -_dome[:, 1], _dome_arc)) ** CAP_FRONT_P


def cap_surface(theta_deg, z):
    """the displaced cap surface point at (theta, undisplaced dome height z) + its outward normal."""
    th = math.radians(theta_deg)
    r = dome_r_at(z)
    p = cap_point(th, r, z, dome_s_at(z))
    e = 1e-3
    pa = cap_point(th + e, r, z, dome_s_at(z)) - cap_point(th - e, r, z, dome_s_at(z))
    pb = (cap_point(th, dome_r_at(z - e), z - e, dome_s_at(z - e)) -
          cap_point(th, dome_r_at(z + e), z + e, dome_s_at(z + e)))   # down the dome
    n = unit(np.cross(pb, pa))
    if np.dot(n, p - (CAP_C + CAP_AX * 2.6)) < 0:
        n = -n
    return p, n


SPOT_C = [(cap_surface(th, z), rad, sd_) for th, z, rad, sd_ in SPOTS]


def spot_field(P):
    """> 0 inside a cream spot: chord distance to the spot centre vs its wobbly radius."""
    out = np.full(len(P), -1.0)
    for (c, n), rad, sd_ in SPOT_C:
        _, u, v = BP.frame_from_axis(n, (0.0, 0.0, 1.0))
        D = P - c
        ang = np.arctan2(D @ v, D @ u)
        wob = 1.0 + SPOT_WOBBLE * (0.55 * np.sin(2 * ang + sd_ * 1.7) + 0.30 * np.sin(3 * ang + sd_ * 2.9) +
                                   0.15 * np.sin(5 * ang + sd_ * 0.6))
        out = np.maximum(out, rad * wob - np.linalg.norm(D, axis=1))
    return out


def cap_disp(k, th, r, h):
    return cap_xform(th, r, h, CAP_S[k])


CAP_REG = ["cap"] * (len(CAP_PROFILE) - 1)
CAP_TH = [2 * math.pi * i / CAP_SEG for i in range(CAP_SEG)]
Vc, Fc, Rc, _ = BP.lathe2(CAP_PROFILE, CAP_REG, CAP_TH, CAP_C, CAP_AX, CAP_UP, disp=cap_disp, su=CAP_DEPTH)
bm, LAYc = make_bm(Vc, Fc, {"spot": spot_field(Vc)})
cap_cut = iso_cut(bm, LAYc, "spot", 0.0)
CAPV, CAPF, CAPFV = bm_out(bm, LAYc)
cap_reg = ["spot" if s_ > 0 else "cap" for s_ in CAPFV["spot"]]
report["iso_cuts"]["cap"] = cap_cut


# ---- gills
def body_radius(theta, z, cy):
    """distance from the cap axis (0, cy) along theta to the body's cross-section ellipse at height z."""
    rx, yc, ry = (float(a) for a in body_at(np.array([z])))
    if rx <= 1e-6:
        return 0.0
    dx, dy = math.sin(theta), -math.cos(theta)
    # ((t dx) / rx)^2 + ((cy + t dy - yc) / ry)^2 = 1
    A = (dx / rx) ** 2 + (dy / ry) ** 2
    B = 2 * dy * (cy - yc) / ry ** 2
    C = ((cy - yc) / ry) ** 2 - 1.0
    disc = B * B - 4 * A * C
    return max(0.0, (-B + math.sqrt(max(disc, 0.0))) / (2 * A))


GILL_K_INNER = len(GILL_PROFILE) - 2               # the buried inner ring


def gill_lobe_d(th):
    """distance from the nearest lobe centre in lobe units: 0 at the centre, 0.5 at the crease."""
    ph = (GILL_FOLDS * th / (2.0 * math.pi)) % 1.0
    return min(ph, 1.0 - ph)


def gill_lobe(th):
    """rounded tongue: semicircular cross-section, 1 at the lobe centre, 0 at the crease."""
    return math.sqrt(max(0.0, 1.0 - (2.0 * gill_lobe_d(th)) ** 2))


CAP_RIM_BOTTOM = CAP_PROFILE[CAP_DOME_K + 3]         # (1.78, 2.01): the rim's lowest ring


def gill_disp(k, th, r, h):
    if r <= 1e-9:
        return r, (h + 0.5 * (GILL_FRONT_Z - h) if k == len(GILL_PROFILE) - 1 else h)
    rr, hh = cap_xform(th, r, h, 1.0 if k == 1 else min(1.0, r / GILL_PROFILE[1][0]) ** CAP_FRONT_P)
    w = front_w(th)
    if k >= 2 and w > 0.0:                         # toward the front the skirt runs straight from the raised rim to
        rb_r, rb_h = cap_xform(th, CAP_RIM_BOTTOM[0], CAP_RIM_BOTTOM[1], 1.0)   # the face (side view)
        rj = body_radius(th, GILL_FRONT_Z, CAP_Y)
        tt = min(1.0, max(0.0, (rr - rj) / max(rb_r - rj, 1e-6)))
        hh = hh * (1.0 - w) + (GILL_FRONT_Z + tt * (rb_h - 0.04 - GILL_FRONT_Z)) * w
    if 1 < k < len(GILL_PROFILE) - 1:              # visible lobes bulge down (radial folds)
        hh -= GILL_FOLD_A * gill_lobe(th) * float(smoothstep(GILL_PROFILE[GILL_K_INNER][0], GILL_PROFILE[2][0] + 0.1, r))
    if k == GILL_K_INNER:                          # the inner ring stays buried in the (oval, off-centre) body
        rr = min(rr, max(0.05, body_radius(th, hh, CAP_Y) - GILL_BURY))
    return rr, hh


GILL_TH = BP.fold_thetas(GILL_FOLDS, GILL_FOLD_OFFS)
Vg, Fg, Rg, _ = BP.lathe2(GILL_PROFILE, ["gill"] * (len(GILL_PROFILE) - 1), GILL_TH, CAP_C, CAP_AX, CAP_UP,
                          disp=gill_disp, su=CAP_DEPTH)
PARTS = [BP.Part("cap", CAPV, CAPF, cap_reg, bone="cap"), BP.Part("gills", Vg, Fg, Rg, bone="cap")]
PORE_INFO = {}
for side, sg in (("L", 1.0), ("R", -1.0)):
    for i, (th, z) in enumerate(PORES):
        c, n = cap_surface(sg * th, z)
        V, F, R = BP.pore(c, n, PORE_R[0], PORE_R[1], PORE_R[2], PORE_R[3], PORE_H[1], PORE_H[0], PORE_H[2], PORE_SEG)
        PARTS.append(BP.Part("pore.%s.%d" % (side, i), V, F, R, bone="cap"))
        PORE_INFO["pore.%s.%d" % (side, i)] = {"centre": c.round(4).tolist(), "normal": n.round(4).tolist()}
def front_hit(x, z):
    hit = bvh_hi.ray_cast(Vector((x, -5.0, z)), Vector((0.0, 1.0, 0.0)))
    assert hit[0] is not None, ("face ray missed the shell", x, z)
    return np.array(hit[0][:]), np.array(hit[1][:])


_top = MOUTH_C[1] + MOUTH_TOP * MOUTH_B
for fi, (fx, fw, fl) in enumerate(FANGS):           # cream fangs: wedges hanging from the top lip over the dark grin
    hits = [front_hit(fx - fw, _top + 0.012), front_hit(fx + fw, _top + 0.012), front_hit(fx, _top - fl)]
    V, F, R = BP.wedge([h_[0] for h_ in hits], [h_[1] for h_ in hits], FANG_H, 0.02, "fang")
    PARTS.append(BP.Part("fang.%s" % ("R" if fx < 0 else "L"), V, F, R, bone="body"))
GLINT_INFO = {}
for side, sg in (("L", 1.0), ("R", -1.0)):
    gx, gz = sg * (EYE_X + GLINT[0]), EYE_Z + GLINT[1]
    gc, gn = front_hit(gx, gz)
    V, F, R = BP.disc(gc, gn, GLINT[2], GLINT_H, 0.02, GLINT_SEG, "eye_glint")
    PARTS.append(BP.Part("glint.%s" % side, V, F, R, bone="body"))
    GLINT_INFO["glint.%s" % side] = {"centre": gc.round(4).tolist(), "normal": gn.round(4).tolist()}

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
REG = ["body", "arm", "leg", "eye", "iris", "eye_glint", "mouth", "fang", "cap", "spot", "gill", "pore_rim",
       "pore_glow"]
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


def glow_gate(pal):
    """glow only on the spore pores (brief): every emitting region is a pore region; the disc outshines the ring."""
    em = {n: float(v.get("emission_scale", 1.0)) for n, v in pal["regions"].items() if "emission" in v}
    return {"emitting_regions": em, "pass": set(em) <= {"pore_glow", "pore_rim"} and "pore_glow" in em}


MAT_BODY = make_mat(UNIT + "_body")
pal_default = PAL.load(UNIT, "default")
report["glow_gate"] = glow_gate(pal_default)
assert report["glow_gate"]["pass"], report["glow_gate"]

low = new_obj(UNIT, VALL, FALL)
me = low.data
me.materials.append(MAT_BODY)
shade = jitter(VALL, FALL)
_gl = np.nonzero(rid == REG.index("gill"))[0]
_gc = np.array([np.mean(VALL[FALL[i]], 0) for i in _gl]) + SHIFT        # back to build space (cap axis at x 0, y CAP_Y)
_gth = np.arctan2(_gc[:, 0], -(_gc[:, 1] - CAP_Y) / CAP_DEPTH)
shade[_gl] *= np.array([1.0 - GILL_DIP * (2.0 * gill_lobe_d(t_)) ** 2 for t_ in _gth])
PAL.store_regions(me, REG, rid, shade)
report["regions_faces"] = repaint([low], pal_default)
me.update()
fa = np.empty(len(me.polygons)); me.polygons.foreach_get("area", fa)
report["regions_area_share"] = {n: round(float(fa[rid == j].sum() / fa.sum()), 4) for j, n in enumerate(REG)}
me["conquest_islands"] = json.dumps({k: list(v) for k, v in RANGE.items()})

# facing landmark: the body centre at mouth height -> the grin centre on the front surface (midline)
_rx, _yc, _ry = (float(a) for a in body_at(np.array([MOUTH_C[1]])))
anchor = np.array([0.0, _yc, MOUTH_C[1]]) - SHIFT
landmark = np.array([MOUTH_C[0], _yc - _ry, MOUTH_C[1]]) - SHIFT
dvec = landmark - anchor
report["facing"] = {"rule": "body centre at grin height -> the grin centre on the body front (midline)",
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
pore_tris = sum(p.tris() for p in PARTS if p.name.startswith("pore"))
report["tris"] = {"total": tris_main, "shell": tri_count_F(CF), "cap": PARTS[0].tris(), "gills": PARTS[1].tris(),
                  "pores_all": pore_tris, "pore_each": PARTS[2].tris(),
                  "glints_all": sum(p.tris() for p in PARTS if p.name.startswith("glint")),
                  "fangs_all": sum(p.tris() for p in PARTS if p.name.startswith("fang"))}
report["tier_rationale"] = ("CROWD tier kept from the current game model (blightcap_forge.glb: 5000 tris, forge "
                            "improved/blightcap.json tier crowd); window [%d, %d]" % tuple(TRI_BUDGET))
open_e = {name: BP.open_edges(F) for name, V, F, R, p in ISL}
report["open_edges"] = {"closed_parts": {k: v for k, v in open_e.items() if v == 0},
                        "open_parts": {k: v for k, v in open_e.items() if v > 0},
                        "rule": "every piece is a closed solid (SDF shell, lathed cap / gills / pores with poles)"}
lo_a = VALL.min(0); hi_a = VALL.max(0)
H = float(hi_a[2] - lo_a[2]); fp = float(max(hi_a[0] - lo_a[0], hi_a[1] - lo_a[1]))
k_fit = min(CELL_MAX_H / H, CELL_MAX_FP / fp)
report["measure"] = {"bbox": [lo_a.round(4).tolist(), hi_a.round(4).tolist()], "height": round(H, 4),
                     "width_x": round(float(hi_a[0] - lo_a[0]), 4), "depth_y": round(float(hi_a[1] - lo_a[1]), 4),
                     "sheet_px_equivalent": {"height_px": round(100 * H, 1), "width_px": round(100 * float(hi_a[0] - lo_a[0]), 1)},
                     "sheet_heights": {"front": 3.94, "side": 3.97},
                     "in_game_height_kept_m": GAME_HEIGHT_M,
                     "import_model_scale_for_kept_height": round(GAME_HEIGHT_M / H, 5),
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
low["conquest_source"] = "from scratch: design/reference/blightcap-character-sheet.png (re-forge; no sculpt)"
low["conquest_scale_policy"] = ("natural proportions in sheet units (1 = 100 sheet px); game scales at import: model_scale "
                                "%.5f keeps the current in-game height %.3f m (cell fit report-only)" % (GAME_HEIGHT_M / H, GAME_HEIGHT_M))
low["conquest_emission_channel"] = "Glow colour attribute (2nd colour set, glTF COLOR_1) -> Emission Color; Col -> Base Color"
# focus boxes for the close-ups (world, after the centre shift) + the sheet axis for the ortho cameras
_face_lo = np.array([-0.75, -1.1, 1.45]) - SHIFT; _face_hi = np.array([0.75, -0.3, 2.35]) - SHIFT
_pore_pts = np.array([v["centre"] for k, v in PORE_INFO.items() if ".L." in k]) - SHIFT
_gill_lo = np.array([-2.1, -2.1, 1.7]) - SHIFT; _gill_hi = np.array([2.1, 0.2, 2.7]) - SHIFT
_foot_lo = np.array([-1.0, -0.6, 0.0]) - SHIFT; _foot_hi = np.array([1.0, 0.6, 0.9]) - SHIFT
low["conquest_focus"] = json.dumps({"face": [_face_lo.tolist(), _face_hi.tolist()],
                                    "pores": [(_pore_pts.min(0) - 0.35).tolist(), (_pore_pts.max(0) + 0.35).tolist()],
                                    "gills": [_gill_lo.tolist(), _gill_hi.tolist()],
                                    "feet": [_foot_lo.tolist(), _foot_hi.tolist()],
                                    "views": {"face": [0.0, 4.0], "pores": [90.0, 40.0], "gills": [15.0, -12.0],
                                              "feet": [25.0, 8.0]},
                                    "axis_xy": [float(-SHIFT[0]), float(-SHIFT[1])]})

if PREVIEW:
    for o in list(scene.objects):
        if o is not low:
            bpy.data.objects.remove(o, do_unlink=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=PREVIEW, copy=True, compress=True)
    print("PREVIEW", json.dumps({k: report.get(k) for k in ("sdf", "retopo", "iso_cuts", "tris", "measure", "facing",
                                                            "open_edges", "regions_area_share", "glow_gate")}))
    sys.stdout.flush(); os._exit(0)

# =========================================================================== 6. bake normal + AO (HIGH = SDF shell + dense parts)
try:
    import addon_utils
    addon_utils.enable("cycles", default_set=False, persistent=False)
except Exception:
    pass
# dense twins of the parts (same surfaces, finer sampling; the spots stand SPOT_RAISE proud)
_cp = np.array(CAP_PROFILE)
_dense_cap = [tuple(p) for p in SD.catmull(_cp[:CAP_DOME_K + 1], 4)[:-1]] + [tuple(p) for p in _cp[CAP_DOME_K:]]
_dense_cap = [(max(r, 0.0), h) for r, h in _dense_cap]
_dense_cap[0] = (0.0, _dense_cap[0][1])
_n_dome = len(_dense_cap) - (len(CAP_PROFILE) - CAP_DOME_K)          # dense dome points before the widest ring
# the same front-lift weights as the low: dome by its height on the dome curve, the rim 1, the poles 0
_dense_s = [0.0 if r <= 1e-9 else (dome_s_at(h) if k <= _n_dome else 1.0) for k, (r, h) in enumerate(_dense_cap)]
Vch, Fch, _, _ = BP.lathe2(_dense_cap, ["cap"] * (len(_dense_cap) - 1), [2 * math.pi * i / HIGH_CAP_SEG for i in range(HIGH_CAP_SEG)],
                           CAP_C, CAP_AX, CAP_UP, disp=lambda k, th, r, h: cap_xform(th, r, h, _dense_s[k]), su=CAP_DEPTH)
_sf = spot_field(Vch)
_rad = Vch - (CAP_C + CAP_AX * 2.4)
_rad /= np.linalg.norm(_rad, axis=1)[:, None]
Vch = Vch + _rad * (SPOT_RAISE * smoothstep(-0.02, 0.02, _sf))[:, None]
_offs_h = sorted(set([o for o in GILL_FOLD_OFFS] + [i / (len(GILL_FOLD_OFFS) * HIGH_FOLD_SUB) for i in
                                                    range(len(GILL_FOLD_OFFS) * HIGH_FOLD_SUB)]))
# gill high: the visible underside only (rim ring k1 -> ring k2 -> buried ring k3), theta-dense with the exact rounded
# lobes and Catmull-Rom smooth between the rings -- it passes THROUGH the low's ring vertices, so the flat low's lobe
# tiles bake to a smooth surface (open strip: the hidden top / buried bottom bake flat)
_thd = BP.fold_thetas(GILL_FOLDS, _offs_h)
_Vgd, _, _, _PRg = BP.lathe2(GILL_PROFILE, ["gill"] * (len(GILL_PROFILE) - 1), _thd, CAP_C, CAP_AX, CAP_UP,
                             disp=gill_disp, su=CAP_DEPTH)
_ring = {}
for vi, (k_, t_) in enumerate(_PRg):
    if k_ in (1, 2, 3):
        _ring.setdefault(round(t_, 9), {})[k_] = _Vgd[vi]
_cols = [SD.catmull(np.array([_ring[t_][1], _ring[t_][2], _ring[t_][3]]), HIGH_GILL_ROWS) for t_ in sorted(_ring)]
_nr, _nc = len(_cols[0]), len(_cols)
Vgh = np.vstack(_cols)
Fgh = [[c * _nr + r, c * _nr + r + 1, ((c + 1) % _nc) * _nr + r + 1, ((c + 1) % _nc) * _nr + r]
       for c in range(_nc) for r in range(_nr - 1)]
_back = [i for i, t_ in enumerate(sorted(_ring)) if abs(t_ - math.pi) < math.pi / _nc + 1e-9][0]   # underside faces down
_f = Fgh[_back * (_nr - 1) + (_nr - 1) // 2]
if np.cross(Vgh[_f[1]] - Vgh[_f[0]], Vgh[_f[2]] - Vgh[_f[0]])[2] > 0:
    Fgh = [f[::-1] for f in Fgh]
HIGH_PARTS = [("cap", Vch, Fch), ("gills", Vgh, Fgh)]
for k_, info in sorted(PORE_INFO.items()):
    V_, F_, _ = BP.pore(np.array(info["centre"]), np.array(info["normal"]), PORE_R[0], PORE_R[1], PORE_R[2], PORE_R[3],
                        PORE_H[1], PORE_H[0], PORE_H[2], HIGH_PORE_SEG)
    HIGH_PARTS.append((k_, V_, F_))
for p_ in PARTS:
    if p_.name.startswith(("glint", "fang")):
        HIGH_PARTS.append((p_.name, p_.V, p_.F))            # the highlight pucks / fangs bake against themselves
PH_V, PH_F = [HV_s], [list(f) for f in HF]
o_ = len(HV_s)
for _n, V_, F_ in HIGH_PARTS:
    PH_V.append(V_ - SHIFT); PH_F += [[i + o_ for i in f] for f in F_]; o_ += len(V_)
HIGH = new_obj(UNIT + "_high", np.vstack(PH_V), PH_F)
# cage from EVERY part (the shell-only cage missed the dense cap's sag + spot emboss -> black texels = dents)
_bvh_low = BVHTree.FromPolygons(VALL.tolist(), FALL)
_part_p99 = {"shell": round(float(np.percentile(dev2, 99)), 5)}
for _n, V_, F_ in HIGH_PARTS[:3]:
    _vs = (np.asarray(V_) - SHIFT)[::max(1, len(V_) // 6000)]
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
tn = nt_.nodes.new("ShaderNodeTexImage"); tn.image = img_n; tn.location = (-900, -600)
ta = nt_.nodes.new("ShaderNodeTexImage"); ta.image = img_ao; ta.location = (-900, 0)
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
all_faces = np.ones(nf, bool)
alltex_n = texels_of(all_faces, RN)
alltex_a = texels_of(all_faces, RA)
# texels whose rays found no high (hidden contact zones) -> the FLAT normal / open AO, never black (= a dent)
_miss_n = alltex_n & ~cov_n
_miss_a = alltex_a & ~cov_a
px_f = px.copy(); px_f[_miss_n] = (0.5, 0.5, 1.0, 1.0); img_n.pixels.foreach_set(px_f.ravel())
pa_f = pa.copy(); pa_f[_miss_a] = (1.0, 1.0, 1.0, 1.0); img_ao.pixels.foreach_set(pa_f.ravel())
bstats.update({
    "reference": "FLAT low (me.shade_flat() before bpy.ops.object.bake; BUILD_CONTRACT step 5)",
    "cage_extrusion": BAKE_CAGE, "cage_rule": "1.5 x the worst part's high->low p99 (floor 0.02, ceiling %.3f)"
                                              % BAKE_CAGE_MAX, "part_high_to_low_p99": _part_p99,
    "missed_texels_filled_flat": {"normal": int(_miss_n.sum()), "ao": int(_miss_a.sum())},
    "resolution": {"normal": RN, "ao": RA},
    "high_tris": len(PH_F), "high_rule": "SDF shell (marching tets) + dense cap (spots raised %.3f) + dense lobed gills "
                                         "(underside strip, %d Catmull-Rom rows per ring gap) + dense pores + the glint pucks / fangs"
                                         % (SPOT_RAISE, HIGH_GILL_ROWS),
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
                     "provenance": "pixel-sampled from the sheet: the five palette swatches (intake.json swatches) + "
                                   "direct samples of the drawn eyes / grin / pores (see palettes/blightcap/default.json)"}
report["pores"] = PORE_INFO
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


_byc = float(body_at(np.array([1.2]))[1])
BONES = [("body", P_((0, _byc, 0.55)), P_((0, _byc, 2.05)), "root"),
         ("cap", P_((0, CAP_Y, 2.20)), P_((0, CAP_Y, 3.85)), "body"),
         ("arm.L", P_(ARM_ROOT), P_(ARM_TIP), "body"),
         ("arm.R", P_((-ARM_ROOT[0], ARM_ROOT[1], ARM_ROOT[2])), P_((-ARM_TIP[0], ARM_TIP[1], ARM_TIP[2])), "body"),
         ("leg.L", P_(LEG_HIP), P_((LEG_FOOT[0], LEG_FOOT[1], 0.02)), "root"),
         ("leg.R", P_((-LEG_HIP[0], LEG_HIP[1], LEG_HIP[2])), P_((-LEG_FOOT[0], LEG_FOOT[1], 0.02)), "root")]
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
Pw = VALL[a_:b_] + S0
f_arm = PART_SDF["body"](Pw) - PART_SDF["arm"](Pw)          # > 0 nearer the arm
w_arm = smoothstep(-0.10, 0.06, f_arm) * smoothstep(0.75, 0.92, np.abs(Pw[:, 0]))
w_leg = smoothstep(LEG_W_Z[1], LEG_W_Z[0], Pw[:, 2])
w_cap = CAP_SHELL_W[2] * smoothstep(CAP_SHELL_W[0], CAP_SHELL_W[1], Pw[:, 2]) * (1.0 - w_arm)
sideL = smoothstep(-0.12, 0.12, Pw[:, 0])
Wt[a_:b_, J["arm.L"]] = w_arm * sideL
Wt[a_:b_, J["arm.R"]] = w_arm * (1.0 - sideL)
Wt[a_:b_, J["leg.L"]] = w_leg * (1.0 - w_arm) * sideL
Wt[a_:b_, J["leg.R"]] = w_leg * (1.0 - w_arm) * (1.0 - sideL)
Wt[a_:b_, J["cap"]] = w_cap
Wt[a_:b_, J["body"]] = np.clip(1.0 - Wt[a_:b_].sum(1), 0.0, None)
for p in PARTS:
    a_, b_ = RANGE[p.name]
    Wt[a_:b_, J[p.bone]] = 1.0
Wt = np.where(Wt > 1e-4, Wt, 0.0)
if (Wt > 0).sum(1).max() > 4:
    idx_ = np.argsort(-Wt, 1)[:, 4:]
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
                  "rule": "shell: legs below the LEG_W_Z blend (L/R split smoothly at x 0), arm nubs by SDF proximity, "
                          "the hidden shell top shares the cap, body elsewhere; cap / gills / pores rigid on 'cap'"}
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


# the stance dip: a leg swung about its hip would push the sole corners under the floor -> lift by the measured dip
_leg_v = {s_: VALL[RANGE["shell"][0]:RANGE["shell"][1]][(Wt[RANGE["shell"][0]:RANGE["shell"][1], J["leg." + s_]] > 0.5)]
          for s_ in ("L", "R")}
_hip = {s_: np.array(arm_data.bones["leg." + s_].head_local) for s_ in ("L", "R")}


def leg_dip(side, deg):
    a = math.radians(deg)
    Rx = np.array([[1, 0, 0], [0, math.cos(a), -math.sin(a)], [0, math.sin(a), math.cos(a)]])
    Q = (_leg_v[side] - _hip[side]) @ Rx.T + _hip[side]
    return max(0.0, float(_leg_v[side][:, 2].min() - Q[:, 2].min()))


def pose_at(clip, f):
    N = IDLE_N if clip == "idle" else WALK_N
    u = f / N
    P = {}
    if clip == "idle":
        P["body"] = ((0.0, 0.0, IDLE_BOB * (0.5 - 0.5 * math.cos(TAU * u))), [], None)
        P["cap"] = ((0.0, 0.0, IDLE_CAP[1] * math.sin(TAU * 2 * u - 0.9)),
                    [("X", IDLE_CAP[0] * math.sin(TAU * u - 0.8)), ("Y", 0.6 * IDLE_CAP[0] * math.sin(TAU * u + 0.7))], None)
        for s_, sg in (("L", 1.0), ("R", -1.0)):
            P["arm." + s_] = (None, [("Y", -sg * IDLE_ARM * math.sin(TAU * u - 0.5))], None)
            P["leg." + s_] = (None, [], None)
    else:
        P["body"] = ((0.0, 0.0, WALK_BOB * (0.5 - 0.5 * math.cos(TAU * 2 * u))),
                     [("X", WALK_PITCH), ("Y", WALK_ROLL * math.sin(TAU * u))], None)
        P["cap"] = ((0.0, 0.0, WALK_CAP[1] * math.sin(TAU * 2 * u - 1.2)),
                    [("Y", -WALK_CAP[0] * math.sin(TAU * u - 0.6)), ("X", 1.0 * math.sin(TAU * 2 * u - 1.0))], None)
        for s_, sg in (("L", 1.0), ("R", -1.0)):
            ang = -sg * WALK_LEG * math.sin(TAU * u)               # L forward (negative X rotation) on the first half
            swing = max(0.0, sg * math.cos(TAU * u))               # the leg moving forward is the one lifted
            lift = leg_dip(s_, ang) + WALK_LIFT * swing
            P["leg." + s_] = ((0.0, 0.0, lift), [("X", ang)], None)
            P["arm." + s_] = (None, [("X", sg * WALK_ARM * math.sin(TAU * u))], None)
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
samples = []
clip_rep = {}
for cn, N in CLIPS.items():
    K.assign_action(rig, NEW_ACTS[cn])
    first = last = None
    minz, rootoff = [], []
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
        rootoff.append(float((rig.matrix_world @ rig.pose.bones["root"].head).length))
    clip_rep[cn] = {"frames": [1, N + 1], "period_frames": N, "seconds": round(N / K.FPS, 3), "cyclic": True,
                    "status": "PLACEHOLDER (movement intent not given by the artist)",
                    "seam_mm": round(float(np.linalg.norm(first - last, axis=1).max()) * 1000, 6),
                    "root_offset_max": round(max(rootoff), 8),
                    "clearance_min_z": round(min(minz), 4), "lowest_point_range": [round(min(minz), 4), round(max(minz), 4)]}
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
rig["conquest_rig"] = "blightcap v1: root > body > cap, arm.{L,R}; root > leg.{L,R}"
low["conquest_clips"] = ["idle", "walk"]
low["conquest_clip_status"] = ("PLACEHOLDER clips (artist movement intent not given yet): idle = 2 s breath bob + cap sway "
                               "/ bounce + arm-nub flap; walk = 1 s in-place waddle (body roll, alternating legs with a "
                               "lifted forward swing, opposite arm swing, lagging cap)")
low["conquest_locomotion"] = "walker (two short legs); clips in place, Conquest glides"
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

# =========================================================================== 8. glb (+ skins: the brief names none)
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
              "structure": "armature identity + skinned 'blightcap' (one opaque material); natural scale; report-only "
                           "cell fit %.5f; import model_scale %.5f keeps the current in-game height" % (k_fit, GAME_HEIGHT_M / H)}
rep["skins"] = {"default": {"file": OUT_RIGGED, "palette": PAL.table(pal_default), "glow_gate": report["glow_gate"]},
                "extra": "none (the brief names no extra skin)"}
rep["improved_report"] = OUT_IMPROVED[:-6] + ".json"
rep["seconds"] = round(time.time() - T0, 1)
json.dump(rep, open(OUT_RIGGED[:-6] + ".json", "w"), indent=1, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o))
print("RIG_DONE", json.dumps({k: rep[k] for k in ("bone_count", "weights", "digest", "seconds")}))
print("GLB", json.dumps(rep["glb"]["carries"]))
sys.stdout.flush()
os._exit(0)
