# vampwarrior v9 ARMOUR PROOF build (Blender, factory): opens the LOCKED v8 blend, removes the proof pieces (bodice, gem,
# gauntlets, boots, knee plates) and builds them again as AUTHORED HARD-SURFACE plates (vampwarrior_v9_armour_lib):
#   blender -b <v8_forms.blend> --factory-startup --python vampwarrior_v9_armour.py
# -> v9_armour_proof/vampwarrior_v9_armour.{blend,glb} + vampwarrior_v9_armour.json (tris, weights, rest crossings).
# Every other object (skin, head, eyes, rig, collar, pauldrons, belt + rings, loin panels) is untouched.
# Built on her RIGHT side (gauntlet, boot, one bust plate) then mirrored (the rest pose is mirror-symmetric).
import bpy, sys, os, json, math, time
import numpy as np
from mathutils import Vector, Matrix, kdtree
from mathutils.bvhtree import BVHTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vampwarrior_v9_armour_cfg as C
import vampwarrior_v9_armour_lib as L

t0 = time.time()
D = C.DESIGN
sc = bpy.context.scene
ARM = bpy.data.objects["vampwarrior_rig"]
for pb in ARM.pose.bones:
    pb.matrix_basis = Matrix.Identity(4)
bpy.context.view_layer.update()
removed = []
for nm in C.REMOVE:
    o = bpy.data.objects.get(nm)
    if o:
        bpy.data.objects.remove(o, do_unlink=True); removed.append(nm)
print("REMOVED", removed)


def mesh_arrays(o):
    me = o.data
    V = np.array([o.matrix_world @ v.co for v in me.vertices])
    F = [list(p.vertices) for p in me.polygons]
    return V, F


SKIN = bpy.data.objects["skin"]
SV, SF = mesh_arrays(SKIN)
SKIN_BVH = BVHTree.FromPolygons(SV.tolist(), L.tri_list(SF))
ZB = np.load(C.V8_BODY)
BV, BW, REG, TPL = ZB["V"], ZB["W"], ZB["REG"], ZB["TPL"]
BN = [str(b) for b in ZB["BN"]]; BI = {n: i for i, n in enumerate(BN)}
BH = {n: np.array(ZB["BH"][i]) for i, n in enumerate(BN)}
KD = kdtree.KDTree(len(BV))
for i, p in enumerate(BV):
    KD.insert(Vector(p), i)
KD.balance()
CODE = {n: i for i, n in enumerate(["face", "skin", "suit", "glove", "boot", "gauntlet", "bodice_chest", "bodice_corset",
                                    "pauldron"])}
OBJS = []          # dicts: name, V, F, M, sharp, uvv, period, W {bone: (n,)}, smooth
REPORT = {"pieces": {}, "removed": removed}


def nearest_idx(P):
    return np.array([KD.find(Vector(p))[1] for p in P])


def rigid_weights(P, allowed):
    w = BW[nearest_idx(P)].mean(0)
    keep = np.zeros(len(BN)); idx = [BI[b] for b in allowed]
    keep[idx] = w[idx]
    if keep.sum() < 1e-6:
        keep[idx[0]] = 1.0
    keep /= keep.sum()
    return {BN[j]: float(keep[j]) for j in range(len(BN)) if keep[j] > 1e-3}


def smooth_transfer(V, F, allowed, it=12):
    """near-rigid: the skin's weights at the nearest skin vertex (allowed bones only), smoothed hard over the piece --
    the plate follows the skin's twist field (no rigid-vs-skin shear) while staying nearly undeformed."""
    Wn = BW[nearest_idx(V)][:, [BI[b] for b in allowed]]
    nb_ = [set() for _ in range(len(V))]
    for f in F:
        for k in range(len(f)):
            a, b = f[k], f[(k + 1) % len(f)]
            nb_[a].add(b); nb_[b].add(a)
    for _ in range(it):
        Wn = 0.5 * Wn + 0.5 * np.array([Wn[list(n_)].mean(0) if n_ else Wn[i] for i, n_ in enumerate(nb_)])
    Wn /= Wn.sum(1, keepdims=True) + 1e-12
    return {b: Wn[:, k] for k, b in enumerate(allowed) if Wn[:, k].max() > 1e-3}


def const_W(n, wd):
    return {b: np.full(n, w) for b, w in wd.items()}


def add_obj(name, plate_or_parts, W, smooth=True, extra_rep=None):
    """plate_or_parts: a lib.Plate or a list of them (one object, several solids)."""
    parts = plate_or_parts if isinstance(plate_or_parts, list) else [plate_or_parts]
    V, F, M, S, U, off = [], [], [], [], [], 0
    per = []
    for p in parts:
        V.append(p.V); F += [[i + off for i in f] for f in p.F]; M += p.M
        S += [(a + off, b + off) for a, b in p.sharp]; U.append(p.uvv); per.append((off, len(p.V), p.period))
        off += len(p.V)
    d = {"name": name, "V": np.vstack(V), "F": F, "M": M, "sharp": S, "uvv": np.vstack(U), "per": per, "W": W,
         "smooth": smooth}
    OBJS.append(d)
    REPORT["pieces"][name] = dict({"tris": int(sum(len(f) - 2 for f in F)), "verts": int(len(d["V"])),
                                   "weights": {b: (round(float(np.mean(w)), 3)) for b, w in W.items()}},
                                  **(extra_rep or {}))
    return d


def bvh_of(p):
    return BVHTree.FromPolygons(p.V.tolist(), L.tri_list(p.F))


def strip_cage(poly, width, h=0.0, pointed=(True, True)):
    """a trim strip along a uv polyline: centre row on the line (so it rides a ridge crease), pointed ends."""
    P = np.asarray(poly, float)
    CV, Hs, left, mid, right = [], [], [], [], []
    for i in range(len(P)):
        a = P[max(i - 1, 0)]; b = P[min(i + 1, len(P) - 1)]
        t = b - a; t /= np.linalg.norm(t) + 1e-12
        nrm = np.array([-t[1], t[0]])
        end = (i == 0 and pointed[0]) or (i == len(P) - 1 and pointed[1])
        if end:
            k = len(CV); CV.append(P[i]); Hs.append(h); left.append(k); mid.append(k); right.append(k)
        else:
            for arr_, off in ((left, 0.5), (mid, 0.0), (right, -0.5)):
                arr_.append(len(CV)); CV.append(P[i] + nrm * width * off); Hs.append(h if off == 0 else 0.0)
    Q = []
    for i in range(len(P) - 1):
        Q.append([left[i], mid[i], mid[i + 1], left[i + 1]])
        Q.append([mid[i], right[i], right[i + 1], mid[i + 1]])
    out = []
    for q in Q:
        u = list(dict.fromkeys(q))
        if len(u) == 4:
            out.append(q)
        elif len(u) == 3:
            out.append(u + [u[-1]])
    ridges = [(mid[i], mid[i + 1]) for i in range(len(P) - 1) if mid[i] != mid[i + 1]]
    return np.array(CV), out, Hs, ridges


def resample_poly(P, step):
    P = np.asarray(P, float); out = [P[0]]
    for i in range(len(P) - 1):
        n = max(int(math.ceil(np.linalg.norm(P[i + 1] - P[i]) / step)), 1)
        for k in range(1, n + 1):
            out.append(P[i] + (P[i + 1] - P[i]) * k / n)
    return np.array(out)


def trim_strip(name, reg, poly_uv, width, sources, th_win, v_win, h=0.003, thick=0.007, step=0.10):
    CVs, Q, Hs, rid = strip_cage(resample_poly(poly_uv, step), width, h)
    m2s = L.cage_mesh(CVs, Q, k=2, H=Hs, ridge_edges=rid)
    r_ = L.Raster(reg, th_win[0], th_win[1], v_win[0], v_win[1], SKIN_BVH, 0.02, plates=sources, gap=0.002, rmax=0.8)
    r_.inflate(3)
    return L.Plate(name, m2s, reg, r_, thick, bevel=0.003, mat="trim")


def deg(x):
    return np.radians(x)


# =========================================================================================== TORSO
TD = D["torso"]
zs = np.arange(TD["z_range"][0], TD["z_range"][1] + 1e-6, 0.05)
yc = []
for z in zs:
    f = SKIN_BVH.ray_cast(Vector((0, -3, z)), Vector((0, 1, 0)), 6)
    b = SKIN_BVH.ray_cast(Vector((0, 3, z)), Vector((0, -1, 0)), 6)
    yf = f[0].y if f[0] else -0.4; yb = b[0].y if b[0] else 0.2
    yc.append(0.5 * (yf + yb))
yc = np.array(yc)
for _ in range(6):
    yc[1:-1] = 0.5 * yc[1:-1] + 0.25 * (yc[:-2] + yc[2:])
TOR = L.HRegion("torso", [(0.0, y, z) for y, z in zip(yc, zs)], TD["Rn"], z0=0.0, dth_deg=2.0)
RnT = TD["Rn"]

# belt top per theta (the locked belt: the lower band tucks up to its top edge)
belt = bpy.data.objects["belt"]
BV_, _ = mesh_arrays(belt)
bu, bv, br = TOR.uv_of(BV_)
bth = np.degrees(bu / RnT)
bins = np.arange(-180, 181, 4)
btop = np.array([BV_[(bth >= a - 6) & (bth < a + 6), 2].max() if ((bth >= a - 6) & (bth < a + 6)).any() else np.nan
                 for a in bins])
btop = np.where(np.isnan(btop), np.nanmean(btop), btop)
btop_fn = lambda th: np.interp(th, bins, btop)
REPORT["belt_top"] = [round(float(btop.min()), 3), round(float(btop.max()), 3)]

up = TD["band_upper"]; lo_up = lambda th: L.pl_interp(up["lo"], th); hi_up = lambda th: L.pl_interp(up["hi"], th)
BL = TD["band_lower"]


def wrap_svals(step=3.0, must=()):
    s = set(np.round(np.arange(-180, 180, step), 6)) | set(must)
    return np.array(sorted(x for x in s if -180 <= x < 180))


# ---- lower band
th_s = wrap_svals(5.0, [0.0])
lift_t = lambda th: 0.15 + 0.85 * max(0.0, math.cos(th)) ** 2       # lift weight: the front bridges, the back hugs
ring_top = {}
for rn_ in ("belt_ring.L", "belt_ring.R"):
    RV_, _ = mesh_arrays(bpy.data.objects[rn_])
    ru_, _, _ = TOR.uv_of(RV_)
    rth = np.degrees(ru_ / RnT)
    ring_top[rn_] = (float(rth.min()) - 6, float(rth.max()) + 6, float(RV_[:, 2].max()))
REPORT["ring_tops"] = ring_top


def lo_low_deg(th):
    z = btop_fn(th) + BL["belt_gap"]
    for a_, b_, zt_ in ring_top.values():
        z = np.where((th >= a_) & (th <= b_), np.maximum(z, zt_ + BL["belt_gap"]), z)
    return z


lo_f = lambda u: lo_low_deg(np.degrees(u / RnT))
hi_f = lambda u: lo_up(np.degrees(u / RnT)) + BL["overlap"]
m2, G = L.sweep_grid(np.radians(th_s) * RnT, lo_f, hi_f, np.linspace(0, 1, 7), s_is_u=True,
                     wrap_period=2 * math.pi * RnT)
thv = np.degrees(m2.UV[:, 0] / RnT)
m2.H = BL["keel_h"] * np.maximum(0, 1 - np.abs(thv) / BL["keel_w"])
i0 = int(np.argmin(np.abs(th_s)))
m2.sharp = [(G[i0][k], G[i0][k + 1]) for k in range(len(G[i0]) - 1)]
ras = L.Raster(TOR, 0, 0, float(btop.min()) - 0.02, float(lo_up(np.array([180.0]))[0]) + BL["overlap"] + 0.04, SKIN_BVH,
               BL["clear"], full=True)
ras.hull_row(); ras.hull_v(); ras.smooth(3)
P_low = L.Plate("bodice_band_lower", m2, TOR, ras, BL["thick"], mat="plate")
add_obj("bodice_band_lower", P_low, smooth_transfer(P_low.V, P_low.F, ["spine_01", "spine_02", "spine_03", "pelvis"]),
        extra_rep={"method": "sweep (wrap) between the belt top and the upper band; convex rows + straight columns; keel"})

# ---- upper band (over the lower band)
m2, G = L.sweep_grid(np.radians(th_s) * RnT, lambda u: lo_up(np.degrees(u / RnT)), lambda u: hi_up(np.degrees(u / RnT)),
                     np.linspace(0, 1, 9), s_is_u=True, wrap_period=2 * math.pi * RnT)
ras = L.Raster(TOR, 0, 0, 5.34, 6.03, SKIN_BVH, up["clear"], plates=[bvh_of(P_low)], gap=up["gap"], full=True)
ras.hull_row(); ras.hull_v(lift_t); ras.inflate(2); ras.smooth(3)
P_up = L.Plate("bodice_band_upper", m2, TOR, ras, up["thick"], mat="plate")
add_obj("bodice_band_upper", P_up, smooth_transfer(P_up.V, P_up.F, ["spine_01", "spine_02", "spine_03", "pelvis"]),
        extra_rep={"method": "sweep (wrap): chevron bottom edge (V at the front), pointed tongue up between the cups; "
                             "laid over the lower band"})

# ---- bust plate (her right), mirrored
bu_ = TD["bust"]
must = [bu_["th"][0], bu_["th"][1]] + [p[0] for p in bu_["hi"]] + [p[0] for p in bu_["lo"]]
s_deg = np.array(sorted(set(np.round(np.r_[np.arange(bu_["th"][1], bu_["th"][0], 3.0), must], 6))))
lo_b = lambda u: L.pl_interp(bu_["lo"], np.degrees(u / RnT)); hi_b = lambda u: L.pl_interp(bu_["hi"], np.degrees(u / RnT))
m2, G = L.sweep_grid(np.radians(s_deg) * RnT, lo_b, hi_b, np.linspace(0, 1, 13), s_is_u=True)
thv = np.degrees(m2.UV[:, 0] / RnT); zv = m2.UV[:, 1]
fade = np.clip((hi_b(m2.UV[:, 0]) - zv) / 0.22, 0, 1)
m2.H = bu_["keel_h"] * np.maximum(0, 1 - np.abs(thv - bu_["tip_th"]) / bu_["keel_w"]) * fade
it = int(np.argmin(np.abs(s_deg - bu_["tip_th"])))
m2.sharp = [(G[it][k], G[it][k + 1]) for k in range(len(G[it]) - 1)]
ras = L.Raster(TOR, deg(bu_["th"][1] - 6), deg(bu_["th"][0] + 5), 5.55, 6.55, SKIN_BVH, bu_["clear"],
               plates=[bvh_of(P_up)], gap=bu_["gap"])
ras.hull_v(); ras.smooth(2)
tip_poly = np.array(bu_["trim_tip"])
tipc = np.array([bu_["tip_th"], min(p[1] for p in bu_["lo"])])


def bust_top_mat(c):
    q = np.array([[np.degrees(c[0] / RnT), c[1]]])
    return "trim" if L.inside(q, tip_poly)[0] else "plate"


def bust_bev_mat(a, b):
    m = 0.5 * (a + b); q = np.array([np.degrees(m[0] / RnT), m[1]])
    return "trim" if (abs(q[0] - tipc[0]) < 6.0 and q[1] < tipc[1] + 0.09) else "plate"


P_bust = L.Plate("bodice_bust.R", m2, TOR, ras, bu_["thick"], mat="plate")
# the silver tip: a thin inlay plate on the bust tip (crisp outline, not face-painted)
tp_ = bu_["trim_tip"]
CVt = np.array([[deg(p[0]) * RnT, p[1]] for p in (tp_[0], tp_[1], tp_[2])]) + np.array([[0, 0], [0, 0.014], [0, 0]])
m2t = L.cage_mesh(CVt, [[1, 2, 0, 0]], k=3, H=[0, 0, 0])
rt_ = L.Raster(TOR, deg(bu_["tip_th"] - 10), deg(bu_["tip_th"] + 10), 5.62, 5.90, SKIN_BVH, 0.02,
               plates=[bvh_of(P_bust)], gap=0.002)
rt_.inflate(3)
P_btip = L.Plate("bust_tip", m2t, TOR, rt_, 0.007, bevel=0.003, mat="trim")
bust_wR = smooth_transfer(P_bust.V, P_bust.F, ["spine_03", "spine_02", "clavicle_r"], it=6)
nt_ = len(P_btip.V)
tip_w = rigid_weights(P_btip.V, ["spine_03", "spine_02"])
bust_wR = {b: np.r_[w, np.full(nt_, tip_w.get(b, 0.0))] for b, w in bust_wR.items()}
bust_wL = {(b[:-2] + "_l" if b.endswith("_r") else b): w for b, w in bust_wR.items()}

# ---- gem setting: silver leaves (under), then the winged diamond setting, then the gem
st = TD["setting"]
srcs_neck = [bvh_of(P_bust)]
# mirror the bust now (the setting sits over both plates)
def mirror_plate(p):
    q = type("M", (), {})()
    q.V = p.V * np.array([-1, 1, 1]); q.F = [f[::-1] for f in p.F]; q.M = list(p.M); q.sharp = list(p.sharp)
    q.uvv = p.uvv * np.array([-1, 1]); q.period = p.period
    return q


P_bustL = mirror_plate(P_bust)
P_btipL = mirror_plate(P_btip)
srcs_neck.append(bvh_of(P_bustL))
add_obj("bodice_bust.R", [P_bust, P_btip], bust_wR,
        extra_rep={"method": "sweep (theta) between traced chains; straight underside facet (concave envelope), "
                             "pointed silver tip, keel apex->tip; over the upper band"})
add_obj("bodice_bust.L", [P_bustL, P_btipL], bust_wL,
        extra_rep={"method": "mirror of .R"})

leaves = []
for sg in (1, -1):
    lf = st["leaf"]
    A, S1, T, S2 = [(sg * q[0], q[1]) for q in lf]
    CV = np.array([[deg(p[0]) * RnT, p[1]] for p in (A, S1, T, S2)])
    m2 = L.cage_mesh(CV, [[0, 1, 2, 2], [0, 2, 3, 3]], k=3, H=[0.004, 0.0, 0.006, 0.0], ridge_edges=[(0, 2)])
    ras = L.Raster(TOR, deg(sg * 12 - 14), deg(sg * 12 + 14), 6.25, 6.62, SKIN_BVH, st["clear"], plates=srcs_neck,
                   gap=st["gap"])
    ras.inflate(4); ras.smooth(1)
    leaves.append(L.Plate("leaf", m2, TOR, ras, 0.012, bevel=0.005, mat="trim"))
CVd = [[deg(p[0]) * RnT, p[1]] for p in st["core"]] + [[0.0, st["centre"][1]]]
m2 = L.cage_mesh(np.array(CVd), [[4, 0, 1, 1], [4, 1, 2, 2], [4, 2, 3, 3], [4, 3, 0, 0]], k=4,
                 H=[0, 0, 0, 0, st["apex_h"]])
ras = L.Raster(TOR, deg(-16), deg(16), 6.10, 6.62, SKIN_BVH, st["clear"], plates=srcs_neck + [bvh_of(l_) for l_ in leaves],
               gap=st["gap"])
ras.inflate(5); ras.smooth(1)
P_set = L.Plate("gem_setting", m2, TOR, ras, st["thick"], bevel=0.008, mat="plate", bevel_mat_fn=lambda a, b: "trim",
                planar=True)
set_w = {"spine_03": 1.0}
add_obj("gem_setting", [P_set] + leaves, const_W(len(P_set.V) + sum(len(l_.V) for l_ in leaves), set_w),
        extra_rep={"method": "cage: faceted 4-crease diamond, silver chamfer; two silver leaf plates under its upper "
                             "corners along the neckline"})
# the gem: a faceted cut stone on the setting apex (rigid spine_03, flat shaded)
g = TD["gem"]
ci = int(np.argmax(m2.H))
top_c = P_set.V[ci]
nrm = top_c - P_set.V[P_set.n_top + ci]; nrm = nrm / np.linalg.norm(nrm)      # the plate's own offset direction
ev = np.array([0, 0, 1.0]) - nrm * nrm[2]; ev /= np.linalg.norm(ev)
eu = np.cross(nrm, ev)
gc = top_c + nrm * 0.003
gird = [(g["w"], 0), (0.62 * g["w"], 0.55 * g["h_up"]), (0, g["h_up"]), (-0.62 * g["w"], 0.55 * g["h_up"]),
        (-g["w"], 0), (-0.62 * g["w"], -0.55 * g["h_dn"]), (0, -g["h_dn"]), (0.62 * g["w"], -0.55 * g["h_dn"])]
GV = [gc + eu * a + ev * b for a, b in gird]
GV += [gc + nrm * g["crown"] + eu * 0.0, gc - nrm * 0.002]
GV += [gc + nrm * (0.55 * g["crown"]) + eu * (0.45 * a) + ev * (0.45 * b) for a, b in gird]   # crown facet ring
GV = np.array(GV)
GF = []
for i in range(8):
    j = (i + 1) % 8
    GF.append([i, j, 10 + j, 10 + i])          # crown bezel facets
    GF.append([10 + i, 10 + j, 8])             # crown star facets -> the table point
    GF.append([j, i, 9])                       # pavilion
gem_p = type("G", (), {})()
gem_p.V = GV; gem_p.F = GF; gem_p.M = ["gem"] * len(GF); gem_p.sharp = []
gem_p.uvv = np.stack([GV @ eu, GV @ ev], 1); gem_p.period = None
if L.signed_volume(GV, GF) < 0:
    gem_p.F = [f[::-1] for f in GF]
# seat the stone: lift it along the setting normal until no vertex is inside the setting / plates below (+0.002)
seat_bvh = [bvh_of(P_set)] + srcs_neck
lift = 0.0
for p_ in GV:
    for sb in seat_bvh:
        h_ = sb.ray_cast(Vector(p_ + nrm * 0.1), Vector(-nrm), 0.3)      # the outermost surface under the vertex
        if h_[0] is not None:
            lift = max(lift, float((np.array(h_[0]) - p_) @ nrm) + 0.002)
gem_p.V = GV + nrm * lift
REPORT["gem_lift"] = round(float(lift), 4)
add_obj("gem", gem_p, const_W(len(gem_p.V), {"spine_03": 1.0}), smooth=False,
        extra_rep={"method": "faceted cut stone (8 bezel + 8 star + 8 pavilion facets) on the setting apex"})

# =========================================================================================== FOREARM (her right)
FD = D["forearm"]; GD = FD["guard"]
la0, la1, ua0 = BH["lowerarm_r"], BH["hand_r"], BH["upperarm_r"]
lv = la1 - la0; Lf = float(np.linalg.norm(lv)); lh = lv / Lf
ud = (la0 - ua0) / np.linalg.norm(la0 - ua0)
ol = ud - lh; ol -= lh * (ol @ lh); ol /= np.linalg.norm(ol)
FA = L.Region("forearm_r", [la0 - lh * FD["ext_elbow"], la1 + lh * FD["ext_wrist"]], ol, FD["Rn"], dv=0.01, dth_deg=3.0)
RnF = FD["Rn"]; v_e = FD["ext_elbow"]; v_w = v_e + Lf
# back-of-hand direction (thin axis of the hand, pointing away from the palm = lateral / up in the A-pose)
hand_m = np.array([BN[j].startswith(("hand_r", "index", "middle", "ring", "pinky", "thumb")) and BN[j].endswith("_r")
                   for j in BW.argmax(1)])
Hp = BV[hand_m]; hc = Hp.mean(0)
_, _, Vt = np.linalg.svd(Hp - hc)
nb = Vt[2] if Vt[2][0] < 0 else -Vt[2]
_, _, F0w, F1w = FA.frame(np.array(v_w))
th_hand = math.degrees(math.atan2(float(nb @ F1w), float(nb @ F0w)))
REPORT["forearm"] = {"length": round(Lf, 3), "olecranon_dir": [round(float(x), 3) for x in ol],
                     "hand_back_theta": round(th_hand, 1)}
el = GD["elbow"]
th_s = wrap_svals(7.5, [0.0, GD["side_th"], -GD["side_th"]])


def g_lo(u):
    return v_e + L.pl_interp(el, np.degrees(u / RnF))


def g_hi(u):
    th = np.degrees(u / RnF)
    dth = (th - th_hand + 180) % 360 - 180
    return v_w - GD["wrist_gap"] + GD["wrist_back"] * np.maximum(0, 1 - np.abs(dth) / 34.0)


m2, G = L.sweep_grid(np.radians(th_s) * RnF, g_lo, g_hi, np.linspace(0, 1, 13), s_is_u=True,
                     wrap_period=2 * math.pi * RnF)
thv = np.degrees(m2.UV[:, 0] / RnF)
H = GD["keel_h"] * np.maximum(0, 1 - np.abs(thv) / GD["keel_w"])
for sg in (1, -1):
    H += GD["side_h"] * np.maximum(0, 1 - np.abs(thv - sg * GD["side_th"]) / GD["side_w"])
m2.H = H
m2.sharp = []
for tt in (0.0, GD["side_th"], -GD["side_th"]):
    ii = int(np.argmin(np.abs(th_s - tt)))
    m2.sharp += [(G[ii][k], G[ii][k + 1]) for k in range(len(G[ii]) - 1)]
ras = L.Raster(FA, 0, 0, v_e - 0.15, v_w - 0.05, SKIN_BVH, GD["clear"], full=True, rmax=0.6, skin_rmax=0.22)
REPORT["forearm"]["raster_misses_filled"] = ras.skin_miss          # rays past 0.16 (thumb / elbow) ignored
ras.hull_row(); ras.inflate(6); ras.smooth(4)          # follows the forearm's taper (no straight hull: it tubes)
ras.apply(lambda TH, VV: GD["flare"] * L.smoothstep(v_e + GD["flare_from"], v_e - 0.12, VV))
ras.apply(lambda TH, VV: GD["wrist_flare"] * L.smoothstep(v_w - 0.35, v_w - 0.12, VV))
ras.apply(lambda TH, VV: GD["tip_lift"] * np.maximum(0, 1 - np.abs(np.degrees(TH)) / 40.0) *
          L.smoothstep(v_e + 0.10, v_e - 0.13, VV))


def guard_top_mat(c):
    th = np.degrees(c[0] / RnF)
    if abs(th) < 7.6 or (c[1] < v_e - 0.03 and abs(th) < 22):
        return "trim"
    return "plate"


P_guard = L.Plate("gauntlet_guard", m2, FA, ras, GD["thick"], mat="plate", top_mat_fn=guard_top_mat,
                  bevel_mat_fn=lambda a, b: "trim" if (min(a[1], b[1]) < v_e - 0.02) else "plate")
# hand plate: own straight region wrist -> middle knuckle, theta 0 = back of the hand
HD = FD["hand"]
kn = BH["middle_01_r"]
hdir = (kn - la1) / np.linalg.norm(kn - la1)
HA = L.Region("hand_r", [la1 - hdir * 0.05, kn + hdir * 0.10], nb, 0.06, dv=0.006, dth_deg=3.0)
cv = [(-62, 0.09), (0, 0.085), (62, 0.09), (52, 0.26), (0, 0.40), (-52, 0.26), (0, 0.25)]      # build 4: larger
CV = np.array([[deg(a) * 0.06, b] for a, b in cv])
m2h = L.cage_mesh(CV, [[0, 1, 6, 5], [1, 2, 3, 6], [5, 6, 4, 4], [6, 3, 4, 4]], k=3,
                  H=[0, 0.005, 0, 0, 0.004, 0, 0.010], ridge_edges=[(1, 6), (6, 4)])
ras = L.Raster(HA, deg(-75), deg(75), 0.05, 0.45, SKIN_BVH, HD["clear"], rmax=0.3)
ras.smooth(3)
P_hand = L.Plate("glove_plate", m2h, HA, ras, HD["thick"], bevel=0.007, mat="plate")
gR = add_obj("gauntlet.R", P_guard, const_W(len(P_guard.V), {"lowerarm_r": 1.0}),
             extra_rep={"method": "guard: sweep (wrap) round the forearm, pointed flared cuff at the elbow on the back, "
                                  "keel + side creases, silver keel line + tip (rigid lowerarm)"})
add_obj("glove_plate.R", P_hand, const_W(len(P_hand.V), {"hand_r": 1.0}),
        extra_rep={"method": "cage: pointed plate on the back of the glove, centre ridge (rigid hand)"})

# =========================================================================================== LEG (her right)
LD = D["leg"]; SD = LD["shaft"]
an, kn_, hp = BH["foot_r"], BH["calf_r"], BH["thigh_r"]
sh_dir = (an - kn_) / np.linalg.norm(an - kn_)
a0 = an + sh_dir * ((an[2] + 0.08) / max(-sh_dir[2], 1e-3))
LEG = L.HRegion("leg_r", [a0, an, kn_, hp, hp + np.array([0, 0, 0.3])], LD["Rn"], z0=0.0, dth_deg=3.0)
RnL = LD["Rn"]
ras = L.Raster(LEG, 0, 0, 0.30, 4.15, SKIN_BVH, SD["clear"], full=True, rmax=0.8)
ras.hull_row(); ras.smooth(3)
rm = np.array(SD["rmin"])


def rmin_fn(TH, VV):
    a = np.interp(VV, rm[:, 0], rm[:, 1]); b = np.interp(VV, rm[:, 0], rm[:, 2]); c = np.interp(VV, rm[:, 0], rm[:, 3])
    r = a + b * (-np.cos(TH)) + c * np.cos(2 * TH)
    return np.where(VV <= rm[-1, 0], r, 0.0)


ras.apply(rmin_fn, mode="max")
ras.apply(lambda TH, VV: SD["knee_room"] * np.clip(np.cos(TH), 0, 1) * np.exp(-((VV - 2.49) / 0.22) ** 2))
ras.smooth(2)
RAS_SHAFT = ras
# the top chain, never below the recessed skin (boot region) + 0.04
bm = (REG == CODE["boot"]) & (BV[:, 0] < 0)
lb_u, _, _ = LEG.uv_of(BV[bm])
bth_ = np.degrees(lb_u / RnL)
rb = np.array([BV[bm][(np.abs(((bth_ - a + 180) % 360) - 180) < 8), 2].max()
               if (np.abs(((bth_ - a + 180) % 360) - 180) < 8).any() else 0 for a in bins])
top_design = lambda th: L.pl_interp(SD["top"], th)
top_fn = lambda th: np.maximum(top_design(th), np.interp(th, bins, rb) + 0.04)
nth = SD["n_theta"]
TH_B = -180 + np.arange(nth) * (360.0 / nth)
z_top = top_fn(TH_B)
REPORT["boot_top_raised_by_skin_rule_deg"] = [float(t) for t, a, b in zip(TH_B, z_top, top_design(TH_B)) if a > b + 1e-6]
zA = SD["z_ankle"]; z_split = 3.40
shaft_rows = list(np.arange(zA, z_split - 1e-6, 0.10)) + [z_split]
n_top_rows = 7
sole = np.array(SD["sole"])
# sole outline (forward f, lateral x) symmetric -> polygon round the ankle axis; r_sole(theta) by ray
sole_poly = np.vstack([sole[:, [0, 1]], sole[::-1][1:-1] * np.array([1, -1])])


def ray_poly(th):
    d = np.array([math.cos(th), math.sin(th)])
    best = 0.0
    P = sole_poly
    for k in range(len(P)):
        a, b = P[k], P[(k + 1) % len(P)]
        e = b - a
        den = d[0] * (-e[1]) + d[1] * e[0]
        if abs(den) < 1e-12:
            continue
        s_ = (a[0] * (-e[1]) + a[1] * e[0]) / den
        w_ = (d[0] * a[1] - d[1] * a[0]) / den
        if s_ > 0 and -1e-9 <= w_ <= 1 + 1e-9:
            best = max(best, s_)
    return best


r_sole = np.array([ray_poly(math.radians(t)) for t in TH_B])
thick = SD["thick"]
r_in_A = RAS_SHAFT.sample(np.radians(TH_B) * RnL, np.full(nth, zA))
r_out_A = r_in_A + thick
rows = []          # (z array per theta, r_out array per theta)
for z in [0.0] + SD["foot_z"][::-1]:
    t_ = None
    zs_ = SD["zs_back"] + (SD["zs_front"] - SD["zs_back"]) * ((1 + np.cos(np.radians(TH_B))) / 2)
    t = np.clip((zs_ - z) / (zs_ - 0.06), 0, 1)
    Gf = (1 - SD["dome"]) * t * t * (3 - 2 * t) + SD["dome"] * (1 - (1 - t) ** 2)   # domed toe box
    r = r_out_A + (r_sole - r_out_A) * Gf
    if z >= 0.30:                       # never inside the skin heel / ankle ring
        r = np.maximum(r, RAS_SHAFT.sample(np.radians(TH_B) * RnL, np.full(nth, z)) + thick)
    if z == 0.0:
        r = r_sole - 0.014
    rows.append((np.full(nth, z), r))
for z in shaft_rows:
    r = RAS_SHAFT.sample(np.radians(TH_B) * RnL, np.full(nth, z)) + thick
    rows.append((np.full(nth, z), r))
for k in range(1, n_top_rows + 1):
    f = k / n_top_rows
    zz = z_split + (z_top - z_split) * f
    r = RAS_SHAFT.sample(np.radians(TH_B) * RnL, zz) + thick
    rows.append((zz, r))
nrow = len(rows)
OUTER = []
for zz, r in rows:
    P, Dd = LEG.dirs(np.radians(TH_B) * RnL, zz)
    OUTER.append(P + Dd * r[:, None])
OUTER = np.array(OUTER)                     # (nrow, nth, 3)
OUTER[0, :, 2] = 0.0; OUTER[1, :, 2] = np.maximum(OUTER[1, :, 2], 0.025)
# inner wall: from the top down to z 3.0 (radius = the raster = skin + clearance); its lowest ring tucks onto the
# shaft wall (an open hairline loop inside the boot -- a closing cap would cut through the leg)
in_rows = [k for k, (zz, r) in enumerate(rows) if np.min(zz) >= 2.999]
INNER = []
for n_, k in enumerate(in_rows):
    zz, r_o = rows[k]
    P, Dd = LEG.dirs(np.radians(TH_B) * RnL, zz)
    r_i = RAS_SHAFT.sample(np.radians(TH_B) * RnL, zz)
    if n_ == 0:
        r_i = r_o - 0.004
    INNER.append(P + Dd * r_i[:, None])
INNER = np.array(INNER)
Vb = [OUTER.reshape(-1, 3)]
oid = lambda i, j: i * nth + (j % nth)
base_in = nrow * nth
Vb.append(INNER.reshape(-1, 3))
iid = lambda i, j: base_in + i * nth + (j % nth)
# rim loops
zt = OUTER[-1, :, 2]
Pt, Dt = LEG.dirs(np.radians(TH_B) * RnL, zt)
r_ot = rows[-1][1]; r_it = r_ot - thick
rimB = Pt + Dt * (r_ot - 0.010)[:, None] + np.array([0, 0, 0.010])
rimC = Pt + Dt * (r_it + 0.002)[:, None] + np.array([0, 0, 0.012])
base_rim = base_in + len(in_rows) * nth
Vb += [rimB, rimC]
rB = lambda j: base_rim + (j % nth); rC = lambda j: base_rim + nth + (j % nth)
cap_c = base_rim + 2 * nth
Vb = np.vstack(Vb)
Fb, Mb, Sb = [], [], []
for i in range(nrow - 1):
    for j in range(nth):
        Fb.append([oid(i, j), oid(i, j + 1), oid(i + 1, j + 1), oid(i + 1, j)])
        Mb.append("sole" if i == 0 else "boot")
for i in range(len(in_rows) - 1):
    for j in range(nth):
        Fb.append([iid(i, j), iid(i + 1, j), iid(i + 1, j + 1), iid(i, j + 1)]); Mb.append("boot")
it_ = len(in_rows) - 1
for j in range(nth):
    Fb.append([oid(nrow - 1, j), oid(nrow - 1, j + 1), rB(j + 1), rB(j)]); Mb.append("boot")
    Fb.append([rB(j), rB(j + 1), rC(j + 1), rC(j)]); Mb.append("boot")
    Fb.append([rC(j), rC(j + 1), iid(it_, j + 1), iid(it_, j)]); Mb.append("boot")
    Sb += [(oid(nrow - 1, j), oid(nrow - 1, j + 1)), (rB(j), rB(j + 1)), (rC(j), rC(j + 1)),
           (oid(1, j), oid(1, j + 1)), (oid(2, j), oid(2, j + 1)), (oid(0, j), oid(0, j + 1))]
# sole cap: quad strip heel -> toe (theta index 0 = heel, nth/2 = toe)
h = nth // 2
for k in range(h):
    q = [oid(0, k), oid(0, k + 1), oid(0, nth - (k + 1)), oid(0, nth - k)]
    q = list(dict.fromkeys(q))
    Fb.append(q[::-1]); Mb.append("sole")
# orientation: outward
if L.signed_volume(Vb, Fb) < 0:
    Fb = [f[::-1] for f in Fb]
# per-face check: sole cap normal down
uvb = np.zeros((len(Vb), 2))
uvb[:base_in] = np.stack([np.tile(np.radians(TH_B) * RnL, nrow), OUTER[:, :, 2].ravel()], 1)
uvb[base_in:base_rim] = np.stack([np.tile(np.radians(TH_B) * RnL, len(in_rows)), INNER[:, :, 2].ravel()], 1) + [0, 5.0]
uvb[base_rim:cap_c] = np.stack([np.tile(np.radians(TH_B) * RnL, 2), np.r_[zt, zt] + 0.02], 1)
boot_p = type("B", (), {})()
boot_p.V, boot_p.F, boot_p.M, boot_p.sharp, boot_p.uvv, boot_p.period = Vb, Fb, Mb, Sb, uvb, 2 * math.pi * RnL
# shaft weights: transfer (nearest skin vertex, leg bones), smoothed on the shaft
allowed = ["thigh_r", "calf_r", "foot_r", "ball_r", "pelvis"]
Wn = BW[nearest_idx(Vb)][:, [BI[b] for b in allowed]]
# the front of the shaft carries the rigid thigh / knee / shin plates: there the weights follow the plates (thigh above
# z 2.58, calf below 2.40, linear between) so the shaft and the plates move together; the back keeps the skin's blend
ub_, _, _ = LEG.uv_of(Vb)
frontw = L.smoothstep(80.0, 50.0, np.abs(np.degrees(ub_ / RnL)))
zz_ = Vb[:, 2]
leg_zone = (zz_ > 0.70) & (zz_ < 3.30)
tk = np.clip((zz_ - 2.30) / 0.36, 0, 1)
clamp = np.zeros_like(Wn); clamp[:, allowed.index("thigh_r")] = tk; clamp[:, allowed.index("calf_r")] = 1 - tk
mix = (frontw * leg_zone)[:, None]
Wn = Wn * (1 - mix) + clamp * mix
nbr = [set() for _ in range(len(Vb))]
for f in Fb:
    for k in range(len(f)):
        a, b = f[k], f[(k + 1) % len(f)]
        nbr[a].add(b); nbr[b].add(a)
for _ in range(2):
    Wn = 0.5 * Wn + 0.5 * np.array([Wn[list(n_)].mean(0) if n_ else Wn[i] for i, n_ in enumerate(nbr)])
Wn /= Wn.sum(1, keepdims=True) + 1e-12
W_boot = {b: Wn[:, k] for k, b in enumerate(allowed) if Wn[:, k].max() > 1e-3}
add_obj("boot.R", boot_p, W_boot,
        extra_rep={"method": "designed shaft: horizontal slices, convex rows of the skin + a designed calf / ankle "
                             "minimum radius, one strong front point at the top, chamfered rim; foot = slices "
                             "blending the ankle ring into a traced teardrop sole (pointed toe, raised instep, flat "
                             "wedge sole)", "rows": nrow, "n_theta": nth})
SHAFT_BVH = BVHTree.FromPolygons(Vb.tolist(), L.tri_list(Fb))

# ---- leg plates (stacked on the shaft)
leg_parts = {}
tp = LD["thigh_plate"]
s_deg = np.array(sorted(set(np.round(np.r_[np.arange(-44, 44.01, 4.0), 0.0], 6))))
m2, G = L.sweep_grid(np.radians(s_deg) * RnL, lambda u: L.pl_interp(tp["lo"], np.degrees(u / RnL)),
                     lambda u: L.pl_interp(tp["hi"], np.degrees(u / RnL)), np.linspace(0, 1, 7), s_is_u=True)
thv = np.degrees(m2.UV[:, 0] / RnL)
m2.H = tp["keel_h"] * np.maximum(0, 1 - np.abs(thv) / tp["keel_w"])
ii = int(np.argmin(np.abs(s_deg)))
m2.sharp = [(G[ii][k], G[ii][k + 1]) for k in range(len(G[ii]) - 1)]
ras = L.Raster(LEG, deg(-55), deg(55), 2.55, 3.30, SKIN_BVH, 0.02, plates=[SHAFT_BVH], gap=tp["gap"], rmax=0.8)
ras.hull_v(); ras.inflate(3); ras.smooth(1)
P_th = L.Plate("thigh_plate", m2, LEG, ras, tp["thick"], mat="plate")
leg_parts["thigh_plate.R"] = (P_th, ["thigh_r"])

sp = LD["shin_plate"]
rows_ = np.array(sp["rows"])                         # [z, half width deg] (descending z)
zr = rows_[::-1]
hw = lambda z: np.interp(z, zr[:, 0], zr[:, 1])
s_z = np.array(sorted(set(np.round(np.r_[np.arange(zr[0, 0], zr[-1, 0], 0.08), zr[:, 0]], 6))))
m2, G = L.sweep_grid(s_z, lambda s: -deg(hw(s)) * RnL, lambda s: deg(hw(s)) * RnL, np.linspace(0, 1, 7), s_is_u=False)
hwv = deg(hw(m2.UV[:, 1])) * RnL
m2.H = sp["keel_h"] * np.maximum(0, 1 - np.abs(m2.UV[:, 0]) / (hwv + 1e-9))
m2.sharp = [(G[i][3], G[i + 1][3]) for i in range(len(G) - 1) if G[i][3] != G[i + 1][3]]
ras = L.Raster(LEG, deg(-40), deg(40), 0.62, 2.55, SKIN_BVH, 0.02, plates=[SHAFT_BVH], gap=sp["gap"], rmax=0.8)
ras.hull_v(); ras.inflate(3); ras.smooth(1)
P_sh = L.Plate("shin_plate", m2, LEG, ras, sp["thick"], mat="plate")
# the silver shin line: a trim strip riding the keel from under the knee plate to the tip
S_sh = trim_strip("shin_trim", LEG, [[0.0, 2.33], [0.0, 0.80]], 0.022, [bvh_of(P_sh)], (deg(-12), deg(12)), (0.70, 2.50))
leg_parts["shin_plate.R"] = ([P_sh, S_sh], ["calf_r"])

kp = LD["knee_plate"]; pts = kp["pts"]
order = ["B", "R", "TR", "TC", "TL", "L", "C"]
CV = np.array([[deg(pts[k][0]) * RnL, pts[k][1]] for k in order]); Hk = [pts[k][2] for k in order]
ix = {k: i for i, k in enumerate(order)}
tri = lambda a, b, c: [ix[a], ix[b], ix[c], ix[c]]
CQ = [tri("C", "B", "R"), tri("C", "R", "TR"), tri("C", "TR", "TC"), tri("C", "TC", "TL"), tri("C", "TL", "L"),
      tri("C", "L", "B")]
ridges = [(ix["C"], ix["TR"]), (ix["C"], ix["TL"]), (ix["C"], ix["B"])]
m2 = L.cage_mesh(CV, CQ, k=5, H=Hk, ridge_edges=ridges)
Ypoly = [np.array([CV[ix["TL"]], CV[ix["C"]], CV[ix["TR"]]]), np.array([CV[ix["C"]], CV[ix["B"]]])]


def knee_mat(c):
    d = min(L.poly_dist(c[None, :], Ypoly[0])[0], L.poly_dist(c[None, :], Ypoly[1])[0])
    return "trim" if d < kp["trim_w"] else "plate"


ras = L.Raster(LEG, deg(-75), deg(75), 2.05, 2.85, SKIN_BVH, 0.02,
               plates=[SHAFT_BVH, bvh_of(P_th), bvh_of(P_sh), bvh_of(S_sh)], gap=kp["gap"], rmax=0.8)
ras.hull_v(); ras.inflate(4); ras.smooth(1)
P_kn = L.Plate("knee_plate", m2, LEG, ras, kp["thick"], mat="plate")
# the silver Y: trim strips riding the arm / stem creases
kb = bvh_of(P_kn)
Y1 = trim_strip("knee_y1", LEG, [CV[ix["TL"]], CV[ix["C"]], CV[ix["B"]]], 0.024, [kb], (deg(-70), deg(70)), (2.10, 2.80),
                step=0.06)
Y2 = trim_strip("knee_y2", LEG, [CV[ix["TR"]], CV[ix["C"]]], 0.024, [kb], (deg(-70), deg(70)), (2.10, 2.80), step=0.06)
leg_parts["knee_plate.R"] = ([P_kn, Y1, Y2], ["calf_r"])      # one bone: a two-bone blend shears

ap = LD["ankle_plate"]
tpts, bpts = ap["top"], ap["bot"]
CV = np.array([[deg(p[0]) * RnL, p[1]] for p in (bpts[0], bpts[1], bpts[2], tpts[2], tpts[1], tpts[0])])
m2 = L.cage_mesh(CV, [[0, 1, 4, 5], [1, 2, 3, 4]], k=4, H=[0, ap["mid_h"], 0, 0, ap["apex_h"], 0],
                 ridge_edges=[(1, 4)])
ras = L.Raster(LEG, deg(-75), deg(75), 0.45, 1.10, SKIN_BVH, 0.02, plates=[SHAFT_BVH, bvh_of(P_sh), bvh_of(S_sh)],
               gap=ap["gap"], rmax=0.8)
ras.hull_v(); ras.inflate(3); ras.smooth(1)
P_an = L.Plate("ankle_plate", m2, LEG, ras, ap["thick"], mat="plate", bevel_mat_fn=lambda a, b: "trim")
leg_parts["ankle_plate.R"] = (P_an, ["calf_r", "foot_r"])

tv = SD["trim_v"]
CV = np.array([[deg(p[0]) * RnL, p[1]] for p in tv])
m2 = L.cage_mesh(CV, [[2, 1, 0, 0]], k=3, H=[0.0, 0.0, 0.0])
ras = L.Raster(LEG, deg(-20), deg(20), 3.65, 4.05, SKIN_BVH, 0.02, plates=[SHAFT_BVH], gap=0.004, rmax=0.8)
ras.inflate(3)
P_tv = L.Plate("cuff_tip", m2, LEG, ras, 0.010, bevel=0.004, mat="trim")
leg_parts["boot_cuff_trim.R"] = (P_tv, ["thigh_r"])

for nm, (p, allowed_) in leg_parts.items():
    pl_ = p if isinstance(p, list) else [p]
    add_obj(nm, p, const_W(sum(len(q.V) for q in pl_), rigid_weights(pl_[0].V[: pl_[0].n_top], allowed_)),
            extra_rep={"method": {"thigh_plate.R": "sweep (theta): V bottom edge to the knee, keel; on the shaft",
                                  "shin_plate.R": "sweep (v): long pointed plate down the shin, crisp keel, silver "
                                                  "keel line; under the knee + ankle plates",
                                  "knee_plate.R": "cage: faceted chevron, raised apex, Y ridges (silver), over the "
                                                  "thigh + shin plates",
                                  "ankle_plate.R": "cage: chevron (point up) over the instep / shin-plate tip, "
                                                   "silver chamfer",
                                  "boot_cuff_trim.R": "cage: silver inverted triangle under the boot's front point"}[nm]})

# =========================================================================================== mirror the right side
def mirror_obj(d, new):
    W = {}
    for b, w in d["W"].items():
        b2 = b[:-2] + "_l" if b.endswith("_r") else b
        W[b2] = w
    o = {"name": new, "V": d["V"] * np.array([-1, 1, 1]), "F": [f[::-1] for f in d["F"]], "M": list(d["M"]),
         "sharp": list(d["sharp"]), "uvv": d["uvv"] * np.array([-1, 1]), "per": d["per"], "W": W, "smooth": d["smooth"]}
    OBJS.append(o)
    REPORT["pieces"][new] = {"tris": REPORT["pieces"][d["name"]]["tris"], "verts": int(len(o["V"])),
                             "method": "mirror of " + d["name"]}


for d in list(OBJS):
    if d["name"].endswith(".R") and not d["name"].startswith("bodice_bust"):
        mirror_obj(d, d["name"][:-2] + ".L")

# =========================================================================================== Blender objects
PAL = json.load(open(C.PALETTE))["regions"]


def srgb2lin(c):
    c = np.asarray(c, float) / 255.0
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def mat(name):
    m = bpy.data.materials.get("v8_" + name)
    if m:
        return m
    m = bpy.data.materials.new("v8_" + name)
    m.use_nodes = True
    bs = m.node_tree.nodes.get("Principled BSDF")
    col = srgb2lin(PAL[name]["rgb"])
    bs.inputs["Base Color"].default_value = (*col, 1.0)
    bs.inputs["Roughness"].default_value = 0.35
    if name == "trim":
        bs.inputs["Metallic"].default_value = 0.9
    m.diffuse_color = (*col, 1.0)
    return m


made = {}
for d in OBJS:
    me = bpy.data.meshes.new(d["name"])
    me.from_pydata(d["V"].tolist(), [], d["F"])
    me.update()
    names = sorted(set(d["M"]))
    for nm in names:
        me.materials.append(mat(nm))
    idx = {nm: k for k, nm in enumerate(names)}
    me.polygons.foreach_set("material_index", np.array([idx[m_] for m_ in d["M"]], np.int32))
    me.polygons.foreach_set("use_smooth", np.full(len(d["F"]), bool(d["smooth"])))
    # sharp edges (outline / chamfer / ridges)
    ek = {tuple(sorted(e.vertices)): e.index for e in me.edges}
    sh = np.zeros(len(me.edges), bool)
    for a, b in d["sharp"]:
        k = ek.get((min(a, b), max(a, b)))
        if k is not None:
            sh[k] = True
    att = me.attributes.get("sharp_edge") or me.attributes.new("sharp_edge", "BOOLEAN", "EDGE")
    att.data.foreach_set("value", sh)
    # UVs: the plate's own (u, v) parameter (uniform texel density), unwrapped per face on periodic parts
    uvl = me.uv_layers.new(name="UVMap")
    uvv = d["uvv"]
    per_of = np.zeros(len(d["V"]))
    for off, n, per in d["per"]:
        per_of[off:off + n] = per or 0
    uv = np.zeros((len(me.loops), 2), np.float32)
    for p in me.polygons:
        li = list(p.loop_indices); vi = [me.loops[l].vertex_index for l in li]
        u0 = uvv[vi[0], 0]; P_ = per_of[vi[0]]
        for l, v in zip(li, vi):
            u, v_ = uvv[v]
            if P_:
                u = u0 + ((u - u0 + P_ / 2) % P_ - P_ / 2)
            uv[l] = (u * 0.5 + 0.5, v_ * 0.25)
    uvl.data.foreach_set("uv", uv.ravel())
    ob = bpy.data.objects.new(d["name"], me)
    sc.collection.objects.link(ob)
    ob.parent = ARM
    mo = ob.modifiers.new("Armature", "ARMATURE"); mo.object = ARM
    for b, w in d["W"].items():
        vg = ob.vertex_groups.new(name=b)
        nz = np.nonzero(w > 1e-4)[0]
        for v in nz:
            vg.add([int(v)], float(w[v]), "REPLACE")
    made[d["name"]] = ob

# =========================================================================================== rest-pose checks
def obj_bvh(o):
    V, F = mesh_arrays(o)
    return BVHTree.FromPolygons(V.tolist(), L.tri_list(F))


allb = {o.name: obj_bvh(o) for o in sc.objects if o.type == "MESH"}
rest = {}
for nm in made:
    r = {"skin": len(allb[nm].overlap(allb["skin"]))}
    for other, bt in allb.items():
        if other in (nm, "skin") or other.startswith("eye"):
            continue
        c = len(allb[nm].overlap(bt))
        if c:
            r[other] = c
    rest[nm] = r
REPORT["rest_crossings"] = rest
# open edges per new piece (boundary edges = holes; the plates are closed solids, the boot is closed)
for nm, o in made.items():
    cnt = {}
    for p in o.data.polygons:
        vs = list(p.vertices)
        for k in range(len(vs)):
            e = (min(vs[k], vs[(k + 1) % len(vs)]), max(vs[k], vs[(k + 1) % len(vs)]))
            cnt[e] = cnt.get(e, 0) + 1
    REPORT["pieces"][nm]["open_edges"] = int(sum(1 for c in cnt.values() if c == 1))
    REPORT["pieces"][nm]["nonmanifold_edges"] = int(sum(1 for c in cnt.values() if c > 2))
    nq = sum(1 for p in o.data.polygons if len(p.vertices) == 4)
    REPORT["pieces"][nm]["quad_frac"] = round(nq / max(len(o.data.polygons), 1), 3)

inputs = {"v8_blend": C.file_sha(C.V8_BLEND), "v8_body": C.file_sha(C.V8_BODY), "palette": C.file_sha(C.PALETTE)}
scripts = {os.path.basename(p): C.file_sha(p) for p in
           [os.path.join(C.HERE, "vampwarrior_v9_armour%s.py" % s) for s in ("", "_cfg", "_lib")]}
REPORT.update({"stage": "v9_armour_proof", "digest": C.digest(inputs), "inputs_sha": inputs, "scripts_sha": scripts,
               "design": D, "tris_new_total": int(sum(v["tris"] for v in REPORT["pieces"].values())),
               "seconds": round(time.time() - t0, 1)})
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(C.OUT, "vampwarrior_v9_armour.blend"))
bpy.ops.export_scene.gltf(filepath=os.path.join(C.OUT, "vampwarrior_v9_armour.glb"), export_format="GLB",
                          export_skins=True, export_animations=False, export_apply=False)
json.dump(REPORT, open(os.path.join(C.OUT, "vampwarrior_v9_armour.json"), "w"), indent=1)
print("V9ARMOUR", json.dumps({k: v["tris"] for k, v in REPORT["pieces"].items()}))
print("V9REST", json.dumps(rest))
print("V9OPEN", json.dumps({k: (v.get("open_edges"), v.get("nonmanifold_edges"), v.get("quad_frac"))
                            for k, v in REPORT["pieces"].items()}))
print("V9 done", REPORT["seconds"], "s")
