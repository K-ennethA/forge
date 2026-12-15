# vampwarrior v8 step 4 (Blender, factory; numpy + mathutils BVH): the armour / clothing pieces, SEPARATE meshes built
# on the fitted skin (work/body.npz), their forms taken from s7's NON-cape surface (offset shell -> projected outward onto
# s7 where s7 stands further out), sides mirror-symmetric (the rest pose is symmetric).
#   blender -b --factory-startup --python vampwarrior_v8_armour.py
# -> work/armour.npz (per piece: V, F, W (skin-weight rows or a rigid bone), MAT per face) + work/armour.json
# Weights: 'transfer' = the skin's weights at the source skin vertex, smoothed on the piece; 'rigid:<bone>' = one bone;
# 'blend' = a fixed per-vertex mix (the loin panels).
import sys, os, json, math, time
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vampwarrior_v8_cfg as C
import vampwarrior_v8_regions as RG

t0 = time.time()
CF = C.CFG; TH = CF["thick"]
ZB = np.load(os.path.join(C.WORK, "body.npz"))
V, F, W, REG, TPL, MIR = ZB["V"], ZB["F"], ZB["W"], ZB["REG"], ZB["TPL"], ZB["MIR"]
BN = [str(b) for b in ZB["BN"]]; BI = {n: i for i, n in enumerate(BN)}
RP, TP = ZB["RPOSE"], ZB["TPOSE"]                # frame-rest -> s7-pose affine per skin vertex
BH, BT = ZB["BH"], ZB["BT"]
NB = len(BN)
Z7 = np.load(os.path.join(C.WORK, "s7_reg.npz"))
V7, F7, CAPE7 = Z7["V"], Z7["F"], Z7["CAPE"]
BVH7 = BVHTree.FromPolygons(V7.tolist(), F7[~CAPE7].tolist())
SKF = [list(dict.fromkeys(f.tolist())) for f in F]
BVHS = BVHTree.FromPolygons(V.tolist(), SKF)
rep = {"pieces": {}}


def vnormals(V_, F_):
    N_ = np.zeros_like(V_)
    for f in F_:
        f = list(dict.fromkeys(int(i) for i in f))
        for k in range(1, len(f) - 1):
            n = np.cross(V_[f[k]] - V_[f[0]], V_[f[k + 1]] - V_[f[0]])
            for i in (f[0], f[k], f[k + 1]):
                N_[i] += n
    return N_ / (np.linalg.norm(N_, axis=1, keepdims=True) + 1e-12)


NS = vnormals(V, F)
# skin vertex adjacency
NBR = [set() for _ in range(len(V))]
for f in SKF:
    for k in range(len(f)):
        a, b = f[k], f[(k + 1) % len(f)]
        NBR[a].add(b); NBR[b].add(a)

PIECES = []


def add_piece(name, Vp, Fp, mats, w, extra=None):
    d = {"name": name, "V": np.asarray(Vp, float), "F": [list(map(int, f)) for f in Fp], "MAT": list(mats), "w": w}
    if extra:
        d.update(extra)
    assert len(d["F"]) == len(d["MAT"]), name
    PIECES.append(d)
    return d


def smooth_field(X, nbr, it, lam=0.5, pin=None):
    X = X.copy()
    for _ in range(it):
        A = np.array([X[list(n)].mean(0) if n else X[i] for i, n in enumerate(nbr)])
        Y = X + lam * (A - X)
        if pin is not None:
            Y[pin] = X[pin]
        X = Y
    return X


def side_split(vmask):
    return {"L": vmask & (TPL[:, 0] > 0), "R": vmask & (TPL[:, 0] < 0)}


def shell(name, vmask, thick, proj_max, mat, w="transfer", smooth_it=6, inner_off=0.008, rim_mat=None,
          bnd_relax=6, proj_from=0.5, mat_inner=None, keep_mask=None, extra_out=None, base_off=None,
          base_smooth=0, edge_smooth=4):
    """closed solid shell over the skin faces whose verts are all in vmask: outer = skin + n * thick, pushed out to s7
    (non-cape) where s7 lies further out within proj_max; inner = skin + n * inner_off; a rim closes the boundary."""
    fsel = np.array([all(vmask[f]) for f in F])
    Fs = F[fsel]
    if len(Fs) == 0:
        return None
    vs = np.unique(Fs)
    loc = -np.ones(len(V), np.int64); loc[vs] = np.arange(len(vs))
    Fl = loc[Fs]
    n = len(vs)
    base = V[vs].copy(); nrm = NS[vs].copy()
    nbr = [set() for _ in range(n)]
    ecount = {}
    for f in Fl:
        f = list(dict.fromkeys(f.tolist()))
        for k in range(len(f)):
            a, b = f[k], f[(k + 1) % len(f)]
            nbr[a].add(b); nbr[b].add(a)
            e = (min(a, b), max(a, b)); ecount[e] = ecount.get(e, 0) + 1
    bedges = [e for e, c in ecount.items() if c == 1]
    bverts = np.unique(np.array(bedges).ravel()) if bedges else np.zeros(0, np.int64)
    # relax the boundary loop along itself (clean trim lines instead of the quad staircase), back onto the skin
    if len(bverts) and bnd_relax:
        bn = {int(v): [] for v in bverts}
        for a, b in bedges:
            bn[a].append(b); bn[b].append(a)
        for _ in range(bnd_relax):
            nb_ = base.copy()
            for v_, ns_ in bn.items():
                if len(ns_) == 2:
                    nb_[v_] = 0.5 * base[v_] + 0.25 * (base[ns_[0]] + base[ns_[1]])
            for v_ in bn:
                hit = BVHS.find_nearest(Vector(nb_[v_]))
                if hit[0] is not None:
                    nb_[v_] = np.array(hit[0])
            base = nb_
    if base_off is not None:                    # stacked piece: starts on top of another piece's outer surface
        base = base + nrm * base_off[vs][:, None]
    if base_smooth:                             # iron the skin's anatomy out of a rigid plate (nipples): INFLATE-only
        for _ in range(base_smooth):            # smoothing = a membrane over the bumps, never below the skin
            avg = np.array([base[list(nb_)].mean(0) if nb_ else base[i] for i, nb_ in enumerate(nbr)])
            dn = ((avg - base) * nrm).sum(1)
            base = base + nrm * np.maximum(dn, 0.0)[:, None] * 0.7
    # ---- SHRINK-WRAP onto s7's non-cape armour surface (v8 build 2): rays along the normals of an inflate-smoothed
    # offset shell (well-behaved even where the skin has toes / creases), forward up to proj_max, else backward up to
    # 0.8 x thick; the hit is taken as the piece's outer surface (s7's angular plate forms), min thickness 0.4 x thick
    pre = base + nrm * thick
    if callable(proj_max) or proj_max > 0:
        pre_s = pre.copy()
        for _ in range(10):
            avg = np.array([pre_s[list(nb_)].mean(0) if nb_ else pre_s[i] for i, nb_ in enumerate(nbr)])
            pre_s = 0.5 * pre_s + 0.5 * avg
        sn = vnormals(pre_s, [list(dict.fromkeys(f.tolist())) for f in Fl])
        sn = np.where((sn * nrm).sum(1)[:, None] > 0.2, sn, nrm)
        pm = proj_max(vs) if callable(proj_max) else np.full(n, float(proj_max))
        outer = pre.copy()
        hits = 0
        # v8 build 3: the rays are cast IN S7'S POSE (s7 stands arms-down; the bind pose is the A-pose): each shell
        # point goes through its source skin vertex's skinning affine (P = R V + t), the hit comes back through R^-1
        Rv, Tv = RP[vs], TP[vs]
        pre_p = np.einsum("vij,vj->vi", Rv, pre) + Tv
        sn_p = np.einsum("vij,vj->vi", Rv, sn); sn_p /= np.linalg.norm(sn_p, axis=1, keepdims=True) + 1e-12
        for i in range(n):
            o = pre_p[i] - sn_p[i] * 0.5 * thick
            h = BVH7.ray_cast(Vector(o), Vector(sn_p[i]), float(pm[i]) + 0.5 * thick)
            if h[0] is None:
                h = BVH7.ray_cast(Vector(pre_p[i]), Vector(-sn_p[i]), 0.8 * thick)
            if h[0] is not None:
                hp = np.array(h[0]) + sn_p[i] * 0.003
                outer[i] = np.linalg.solve(Rv[i], hp - Tv[i]); hits += 1
        # light smoothing of the displacement (keeps s7's plate edges), min thickness
        disp = outer - base
        disp = smooth_field(disp, nbr, smooth_it, 0.5)
        tn = (disp * nrm).sum(1)
        disp = disp + nrm * np.maximum(0.4 * thick - tn, 0.0)[:, None]
        outer = base + disp
        wrap_frac = hits / max(n, 1)
    else:
        outer = pre
        wrap_frac = 0.0
    # mirror-symmetrise (the pieces are built on a symmetric skin; s7 is not mirror-exact)
    mi = loc[MIR[vs]]
    has = mi >= 0
    outer[has] = 0.5 * (outer[has] + outer[mi[has]] * np.array([-1, 1, 1]))
    off = (outer - base) * 1.0
    off = (off * nrm).sum(1)
    if extra_out is not None:
        outer = extra_out(outer, base, nrm, vs, bverts)
    # clean trim edges: the boundary loop + its first ring relaxed (no teeth / ragged rims from the quad staircase)
    if edge_smooth and len(bverts):
        ring = set(int(b) for b in bverts)
        for b in list(ring):
            ring |= nbr[b]
        ring = np.array(sorted(ring))
        sm_ = smooth_field(outer, nbr, edge_smooth, 0.5)
        outer[ring] = sm_[ring]
    inner = base + nrm * inner_off
    # the inner wall never pokes through a reshaped outer (boot foot / cuffs): keep it >= 0.012 u inside the outer
    gap = ((outer - inner) * nrm).sum(1)
    bad = gap < 0.012
    inner[bad] = outer[bad] - nrm[bad] * 0.012
    Vp = np.vstack([outer, inner])
    Fp, M = [], []
    for f in Fl:
        f = list(dict.fromkeys(f.tolist()))
        Fp.append(f); M.append(mat)
        Fp.append([i + n for i in f[::-1]]); M.append(mat_inner or mat)
    for a, b in bedges:
        # orient the rim with the outer face that owns the edge a->b
        Fp.append([b, a, a + n, b + n]); M.append(rim_mat or mat)
    # fix rim orientation: the rim normal must point away from the piece centre line (outward of the boundary)
    Vc = Vp
    for k in range(len(Fp) - len(bedges), len(Fp)):
        f = Fp[k]
        p0, p1, p2 = Vc[f[0]], Vc[f[1]], Vc[f[2]]
        nn = np.cross(p1 - p0, p2 - p0)
        ctr = 0.5 * (Vc[f[0]] + Vc[f[1]])
        # outward = away from the shell's nearest interior vertex
        a = f[1]
        inn = [j for j in nbr[a] if j not in (f[0],)]
        if inn:
            d_ = ctr - outer[inn].mean(0)
            if np.dot(nn, d_) < 0:
                Fp[k] = f[::-1]
    src = np.r_[vs, vs]
    Wp = W[src]
    d = add_piece(name, Vp, Fp, M, w, {"src": src, "nbr_n": n})
    d["W"] = Wp
    d["thick_p50"] = float(np.median(off)); d["thick_max"] = float(off.max()); d["wrap_frac"] = float(wrap_frac)
    return d


# =========================================================================== pieces
# --- boots (thigh-high, flat wedge sole): shell over the boot region, forms projected onto s7's boots (knee plates,
# shin ridges, the pointed toe), then the sole flattened onto the floor
def boot_extra(outer, base, nrm, vs, bverts):
    # v8 build 4: the lower boot keeps a MINIMUM radius about the shin axis (knee -> ankle joints): the sheet's boots
    # carry volume down to a substantial ankle (s7 / the template shin taper to a needle); the radius ramps from
    # BOOT_R_KNEE below the knee to BOOT_R_ANKLE at the ankle
    sd = "l" if TPL[vs[0], 0] > 0 else "r"
    kj, aj = BH[BI["calf_" + sd]], BH[BI["foot_" + sd]]
    ax_ = aj - kj; L_ = np.linalg.norm(ax_); ax_ /= L_
    t_ = np.clip(((outer - kj) @ ax_) / L_, 0, 1.2)
    low = (t_ > 0.08) & (t_ <= 1.05)
    c_ = kj + np.outer(np.minimum(t_, 1.0) * L_, ax_)
    rv = outer - c_; rv -= np.outer(rv @ ax_, ax_)
    rr = np.linalg.norm(rv, axis=1) + 1e-9
    rmin = BOOT_R_KNEE + (BOOT_R_ANKLE - BOOT_R_KNEE) * np.clip((t_ - 0.08) / 0.92, 0, 1)
    fat = low & (rr < rmin)
    outer[fat] = c_[fat] + rv[fat] / rr[fat, None] * rmin[fat, None]
    # the foot: no toes -- smooth the foot part of the shell hard (a boot foot), then the s7 toe point / wedge
    footv = np.array([BN[j].startswith(("foot", "ball")) for j in W[vs].argmax(1)])
    nb_ = [set() for _ in range(len(vs))]
    lv = {int(v): i for i, v in enumerate(vs)}
    for v in vs:
        for u_ in NBR[v]:
            if u_ in lv:
                nb_[lv[int(v)]].add(lv[u_])
    pin = ~footv
    # INFLATE-smooth: each step a vertex may only move OUTWARD toward its neighbours' mean (fills the toe gaps into
    # one boot foot without shrinking it toward the ankle)
    fvi = np.nonzero(footv)[0]
    for _ in range(40):
        avg = np.array([outer[list(nb_[i])].mean(0) if nb_[i] else outer[i] for i in fvi])
        dn = ((avg - outer[fvi]) * nrm[fvi]).sum(1)
        outer[fvi] += nrm[fvi] * np.maximum(dn, 0.0)[:, None] * 0.8
        # a light tangential relax keeps the spacing even
        outer[fvi] = 0.85 * outer[fvi] + 0.15 * avg
    # the pointed toe (s7 / sheet): the front of the boot foot drawn to a tip ahead of the toes; slight inflation
    fv = np.nonzero(footv)[0]
    if len(fv):
        P_ = outer[fv]
        yb, yf = P_[:, 1].max(), P_[:, 1].min()
        fwd = (yb - P_[:, 1]) / max(yb - yf, 1e-6)
        xc = float(np.median(P_[fwd > 0.8, 0]))
        tip = np.array([xc, yf - 0.16, 0.06])
        k = RG.smoothstep(0.55, 1.0, fwd)
        P_ = P_ + (tip - P_) * (0.55 * k ** 1.5)[:, None]
        cen = P_.mean(0)
        P_ = P_ + (P_ - np.array([cen[0], cen[1], P_[:, 2].mean()])) * 0.06
        P_[:, 0] = cen[0] + (P_[:, 0] - cen[0]) * 1.3          # a wider instep / toe box (the sheet's boot foot)
        outer[fv] = P_
        # relax the pulled toe (no needles): inflate-only smoothing + light tangential relax on the foot
        for _ in range(12):
            avg = np.array([outer[list(nb_[i])].mean(0) if nb_[i] else outer[i] for i in fv])
            outer[fv] = 0.6 * outer[fv] + 0.4 * avg
    # the flat wedge sole: whatever ends below 0.03 u sits on the floor plane; a final light smooth of the foot
    outer[:, 2] = np.where(outer[:, 2] < 0.03, 0.0, outer[:, 2])
    sm = smooth_field(outer, nb_, 4, 0.5, pin=np.nonzero(pin)[0])
    keepz = outer[:, 2] == 0.0
    outer = np.where(footv[:, None], sm, outer)
    outer[keepz, 2] = 0.0
    return outer


BOOT_R_KNEE, BOOT_R_ANKLE = 0.19, 0.15          # u (sheet front: ~0.4 u wide below the knee, ~0.3 u at the ankle)
boot_m = REG == RG.CODE["boot"]
for s, m in side_split(boot_m).items():
    shell("boot." + s, m, TH["boot"], lambda vs_: np.where(TPL[vs_, 2] < -6.9, 0.35, 0.2), "boot", smooth_it=3,
          extra_out=boot_extra)

# the skin foot must stay INSIDE the boot (the boot foot was reshaped: no toes, a pointed toe): any skin foot vertex
# not at least 0.015 u inside the boot's outer surface is pulled in
VSKIN = V.copy()
footsk = np.array([BN[j].startswith(("foot", "ball", "calf")) for j in W.argmax(1)])
nfix = 0
for p_ in [q for q in PIECES if q["name"].startswith("boot.")]:
    n_ = p_["nbr_n"]
    Vo_ = p_["V"][:n_]
    Fo_ = [f for f in p_["F"] if max(f) < n_]
    bvb = BVHTree.FromPolygons(Vo_.tolist(), Fo_)
    sg = 1 if p_["name"].endswith("L") else -1
    for i in np.nonzero(footsk & (np.sign(TPL[:, 0]) == sg))[0]:
        loc, nb, fi, dist = bvb.find_nearest(Vector(VSKIN[i]))
        if loc is None:
            continue
        loc = np.array(loc); nb = np.array(nb)
        if np.dot(VSKIN[i] - loc, nb) > -0.024:
            VSKIN[i] = loc - nb * 0.024; nfix += 1
rep["skin_foot_pulled_in"] = int(nfix)

# the boot's outer offset per skin vertex (the knee plates stack on it)
BOOT_OFF = np.zeros(len(V))
for p_ in [q for q in PIECES if q["name"].startswith("boot.")]:
    n_ = p_["nbr_n"]; vs_ = p_["src"][:n_]
    BOOT_OFF[vs_] = ((p_["V"][:n_] - V[vs_]) * NS[vs_]).sum(1) + 0.008

# --- knee plates (rigid-ish diamonds over the knee, on top of the boot)
knee_z = -3.95
km = (REG == RG.CODE["boot"]) & (np.abs(TPL[:, 2] - knee_z) < 0.85) & (TPL[:, 1] < -0.15)
for s, m in side_split(km).items():
    cx = 1.25 * (1 if s == "L" else -1)
    diamond = (np.abs(TPL[:, 0] - cx) / 0.55 + np.abs(TPL[:, 2] - knee_z) / 1.25) < 1.0    # elongated, pointed
    shell("knee_plate." + s, m & diamond, TH["knee"], 0.12, "plate", smooth_it=2, inner_off=0.004, base_off=BOOT_OFF)

# --- gauntlets: forearm shell, a flared pointed cuff on the elbow side (outer edge)
def gauntlet_cuff(side):
    def f(outer, base, nrm, vs, bverts):
        s_, perp = RG.arm_s(TPL[vs])
        top = s_ < 0.66
        d = RG.WRI - RG.SHO; d = d / np.linalg.norm(d)
        up_arm = -np.array([d[0] * (1 if side == "L" else -1), 0.0, d[1]])      # toward the elbow
        # the cuff flares out (along the normal) and the outer (back-of-forearm) side points up the arm
        outside = np.clip(-(TPL[vs, 1] + 0.6) / 0.9, 0, 1) ** 1.5 * 0 + np.clip((perp + 0.4) / 0.8, 0, 1)
        k = np.clip((0.66 - s_) / 0.06, 0, 1) * top
        outer = outer + nrm * (0.035 * k)[:, None] + up_arm[None, :] * (0.22 * k * outside ** 2)[:, None]
        return outer
    return f


g_m = REG == RG.CODE["gauntlet"]
for s, m in side_split(g_m).items():
    shell("gauntlet." + s, m, TH["gauntlet"], 0.15, "plate", smooth_it=2, extra_out=gauntlet_cuff(s))

# --- bodice: chest plates (bust) + corset (ribcage / waist, a pointed front tip over the belt)
BODICE_M = (REG == RG.CODE["bodice_chest"]) | (REG == RG.CODE["bodice_corset"])
shell("bodice", BODICE_M, TH["bodice"] + 0.006, lambda vs_: np.where(TPL[vs_, 1] > -0.1, 0.0, 0.15), "plate",
      smooth_it=2, inner_off=0.014, base_smooth=25)          # no wrap at the back: s7's cape mantle is fused there


# --- pauldrons (angular shoulder caps)
p_m = REG == RG.CODE["pauldron"]
for s, m in side_split(p_m).items():
    shell("pauldron." + s, m, TH["pauldron"] + 0.02, 0.22, "plate", smooth_it=2, inner_off=0.025)   # floats off the shoulder

# --- the belt: a band round the hips over the corset bottom, offset outside both
zb_tpl = (1.55, 1.95)
bm = (TPL[:, 2] > zb_tpl[0]) & (TPL[:, 2] < zb_tpl[1]) & (REG != RG.CODE["glove"]) & \
     np.array([not (BN[j].startswith(("hand", "index", "middle", "ring", "pinky", "thumb", "lower", "upper")))
               for j in W.argmax(1)])
shell("belt", bm, TH["belt"] + 0.008, 0.0, "belt", smooth_it=3, inner_off=0.008)
belt = PIECES[-1]


# rings: two silver tori hanging at the belt's front sides (sheet: about +-0.3 u off the axis)
def torus(c, axis, R, r, nu=20, nv=8):
    axis = np.asarray(axis, float); axis /= np.linalg.norm(axis)
    a = np.cross(axis, [0, 0, 1.0]);
    if np.linalg.norm(a) < 1e-6:
        a = np.array([1.0, 0, 0])
    a /= np.linalg.norm(a); b = np.cross(axis, a)
    Vt = []
    for i in range(nu):
        th = 2 * math.pi * i / nu
        cc = c + R * (math.cos(th) * a + math.sin(th) * b)
        rad = math.cos(th) * a + math.sin(th) * b
        for j in range(nv):
            ph = 2 * math.pi * j / nv
            Vt.append(cc + r * (math.cos(ph) * rad + math.sin(ph) * axis))
    Ft = []
    for i in range(nu):
        for j in range(nv):
            i2, j2 = (i + 1) % nu, (j + 1) % nv
            Ft.append([i * nv + j, i2 * nv + j, i2 * nv + j2, i * nv + j2])
    return np.array(Vt), Ft


bv = belt["V"][: belt["nbr_n"]]
for s, sg in (("L", 1), ("R", -1)):
    xr = 0.37 * sg
    band = bv[np.abs(bv[:, 0] - xr) < 0.05]
    zc = float(np.median(band[:, 2])); yc = float(band[:, 1].min())
    Vt, Ft = torus(np.array([xr, yc - 0.035, zc - 0.07]), [0, 1, 0.15], 0.085, 0.02)
    add_piece("belt_ring." + s, Vt, Ft, ["ring"] * len(Ft), "rigid:pelvis")

# --- the loin panels (front tasset + the longer red under-panel), thin solid cloth hanging from the belt front
def front_profile_y(x, z):
    """the skin / boot front surface (min y) at (x, z) via a ray from the front."""
    hit = BVHS.ray_cast(Vector((x, -5.0, z)), Vector((0, 1, 0)), 10.0)
    return hit[0][1] if hit[0] is not None else None


crotch_z = float(V[(np.abs(TPL[:, 0]) < 0.15) & (TPL[:, 2] < 0.2) & (TPL[:, 2] > -1.0), 2].min())
belt_front_z = float(np.median(bv[(np.abs(bv[:, 0]) < 0.1) & (bv[:, 1] < bv[:, 1].min() + 0.05), 2]))
knee_zf = float(np.median(V[(np.abs(TPL[:, 2] - knee_z) < 0.1) & (TPL[:, 1] < -0.5), 2]))


def panel(name, z_top, z_bot, w_top, w_bot, y_off, mat, jag=0.0, nu=9, nv=14, tip=True, layer=0.0):
    Vp = []
    for j in range(nv):
        t = j / (nv - 1)
        z = z_top + (z_bot - z_top) * t
        w = w_top + (w_bot - w_top) * t
        for i in range(nu):
            u = (i / (nu - 1)) * 2 - 1
            x = u * w
            zz = z
            if tip and j == nv - 1:
                zz = z - (1 - abs(u)) * 0.0
            if jag and j == nv - 1:
                zz = z + jag * (0.5 + 0.5 * math.cos(u * math.pi * 3.0)) * (1 - 0.3 * abs(u))
            yf = None
            for xx in (x, 0.0):
                yf = front_profile_y(xx, zz) if yf is None else yf
            # drape: the frontmost body surface across the panel's width at this height (the thighs below the
            # crotch), never the gap between the legs
            ys = [front_profile_y(xx, zz) for xx in np.linspace(-max(w, 0.15) - 0.1, max(w, 0.15) + 0.1, 9)]
            ys = [y_ for y_ in ys if y_ is not None]
            yp = min(ys) if ys else -0.4
            Vp.append([x, yp - y_off - layer, zz])
    Vp = np.array(Vp)
    # smooth the drape depth down the panel (row means, then a running max toward the front: no kinks)
    yrow = Vp[:, 1].reshape(nv, nu).min(1)
    for _ in range(3):
        yrow[1:-1] = 0.25 * yrow[:-2] + 0.5 * yrow[1:-1] + 0.25 * yrow[2:]
    yrow = np.minimum.accumulate(yrow)
    Vp[:, 1] = np.repeat(yrow, nu) + (np.tile(np.abs(np.linspace(-1, 1, nu)), nv) ** 2) * 0.03
    # pointed tip: pull the bottom row toward the centre line
    if tip:
        for i in range(nu):
            u = (i / (nu - 1)) * 2 - 1
            for j in range(nv):
                t = j / (nv - 1)
                k = t ** 1.6
                Vp[j * nu + i, 0] *= (1 - k) + k * 0.05
    Fq = [[j * nu + i, j * nu + i + 1, (j + 1) * nu + i + 1, (j + 1) * nu + i] for j in range(nv - 1) for i in range(nu - 1)]
    # make a thin solid: back copy + rim
    thick = TH["loin"]
    n = len(Vp)
    Vb = Vp + np.array([0, thick, 0])
    Va = np.vstack([Vp, Vb])
    Fa = [f[::-1] for f in Fq] + [[i + n for i in f] for f in Fq]
    edges = []
    for i in range(nu - 1):
        edges += [(i, i + 1), ((nv - 1) * nu + i + 1, (nv - 1) * nu + i)]
    for j in range(nv - 1):
        edges += [((j + 1) * nu, j * nu), (j * nu + nu - 1, (j + 1) * nu + nu - 1)]
    for a, b in edges:
        Fa.append([a, b, b + n, a + n])
    # weights: top rows pelvis; down the panel 50/50 thighs with a little pelvis (a hanging tasset)
    Wl = np.zeros((len(Va), NB))
    for k in range(len(Va)):
        t = ((Va[k, 2] - z_top) / (z_bot - z_top))
        t = min(max(t, 0.0), 1.0)
        wp = 1.0 - 0.75 * t ** 0.8
        side = 0.5 + 0.5 * np.clip(Va[k, 0] / max(w_top, 1e-3), -1, 1)
        Wl[k, BI["pelvis"]] = wp
        Wl[k, BI["thigh_l"]] = (1 - wp) * (0.5 + 0.3 * (side - 0.5) * 2 * 0.5)
        Wl[k, BI["thigh_r"]] = (1 - wp) * (0.5 - 0.3 * (side - 0.5) * 2 * 0.5)
    Wl /= Wl.sum(1, keepdims=True)
    d = add_piece(name, Va, Fa, [mat] * len(Fa), "blend")
    d["W"] = Wl
    return d


loin_bot = crotch_z - 0.45 * (crotch_z - knee_zf)
panel("loin", belt_front_z + 0.02, loin_bot, 0.28, 0.14, TH["belt"] + 0.05, "loin", nu=9, nv=12)
panel("loin_under", belt_front_z - 0.10, knee_zf + 0.30, 0.22, 0.18, TH["belt"] + 0.012, "loin_under",
      jag=0.12, nu=11, nv=14, tip=False)

# --- the high flared collar: free-standing (not fused to the neck), open V at the front down to the gem; red lining
neck_ring = (np.abs(TPL[:, 2] - 5.62) < 0.08) & (np.abs(TPL[:, 0]) < 0.9)
nc = V[neck_ring].mean(0)
z_neck = float(nc[2])
gem_v = (np.abs(TPL[:, 0]) < 0.06) & (np.abs(TPL[:, 2] - 5.05) < 0.12) & (TPL[:, 1] < -0.5)
gem_p = V[gem_v].mean(0) if gem_v.any() else nc + np.array([0, -0.25, -0.35])
head_v = (TPL[:, 2] > 6.0) & (np.abs(TPL[:, 0]) < 0.06) & (TPL[:, 1] < -1.0)
chin_z = float(V[REG == RG.CODE["face"], 2].min())


def skin_radius(c, d, z, rmax=1.5):
    o = Vector((c[0] + d[0] * rmax, c[1] + d[1] * rmax, z))
    hit = BVHS.ray_cast(o, Vector((-d[0], -d[1], 0.0)), rmax)
    return rmax - hit[3] if hit[0] is not None else 0.3


NU, NV = 23, 5                                                 # coarse grid + linear rise = planar facets
Vc = []
for i in range(NU):
    t = i / (NU - 1)                                           # 0 = front edge her right .. 1 = front edge her left
    phi = (-1 + 2 * t) * (math.pi - 0.0)                       # -pi .. pi through the back
    ph = math.pi + phi                                          # 0 at the front ... measured from the front
    a = (math.pi - abs(phi)) if False else abs(phi)              # 0 at the back, pi at the front
    front = (a / math.pi) ** 2                                  # 0 back .. 1 front
    open0 = 0.30 + 0.02                                         # base: the front edges meet near the gem
    d = np.array([math.sin(ph), -math.cos(ph)])                 # horizontal direction (0 = front)
    zb = z_neck - 0.02 - (z_neck - 0.02 - gem_p[2]) * front ** 1.5
    rb = skin_radius(nc, d, max(zb, z_neck + 0.08)) + 0.04
    for j in range(NV):
        s = j / (NV - 1)
        a_edge = math.pi - 0.42
        tipk = math.exp(-((a - a_edge) / 0.35) ** 2)            # the swept points at the front edges
        H = (chin_z + 0.26 - zb) * (1 - 0.40 * front) + 0.16 * tipk if front < 0.98 else 0.0
        z = zb + H * s
        flare = (0.22 + 0.08 * math.sin(a) ** 2 + 0.14 * tipk - 0.04 * front) * s ** 1.15   # near-linear: flat panels
        r = rb + flare
        # the front edges splay apart toward the top (the V opening)
        Vc.append([nc[0] + d[0] * r, nc[1] + d[1] * r, z])
Vc = np.array(Vc)
# drop the front-most columns so the collar opens at the front (V: wider at the top)
keep_cols = []
for i in range(NU):
    t = i / (NU - 1); phi = (-1 + 2 * t) * math.pi
    if abs(phi) < math.pi - 0.42:
        keep_cols.append(i)
cols = keep_cols
Vg = Vc.reshape(NU, NV, 3)[cols]
nu_ = len(cols)
# V opening: the outermost columns lean outward at the top
for j in range(NV):
    s = j / (NV - 1)
    for side, ci in (("a", 0), ("b", nu_ - 1)):
        pass
Vo = Vg.reshape(-1, 3)
Fo = [[i * NV + j, i * NV + j + 1, (i + 1) * NV + j + 1, (i + 1) * NV + j] for i in range(nu_ - 1) for j in range(NV - 1)]
# outward orientation check (normal away from the neck axis)
f0 = Fo[len(Fo) // 2]; p = Vo[f0]
nn = np.cross(p[1] - p[0], p[2] - p[0]); rad = p.mean(0) - np.array([nc[0], nc[1], p.mean(0)[2]])
if np.dot(nn, rad) < 0:
    Fo = [f[::-1] for f in Fo]
# solidify inward (lining inside)
# clear the skin: every collar vertex at least 0.035 u off the skin (outward along the skin normal)
for k in range(len(Vo)):
    loc, nb, fi, dist = BVHS.find_nearest(Vector(Vo[k]))
    if loc is not None:
        loc = np.array(loc); nb = np.array(nb)
        h = float(np.dot(Vo[k] - loc, nb))
        if h < 0.035 + TH["collar"]:
            Vo[k] = Vo[k] + nb * (0.035 + TH["collar"] - h)
# smooth the pushed collar (no ripples along the base), then a final push-only clearance pass
Gc = Vo.reshape(len(cols), NV, 3)
for _ in range(2):
    Gs = Gc.copy()
    Gs[1:-1, :] = 0.5 * Gc[1:-1, :] + 0.25 * (Gc[:-2, :] + Gc[2:, :])
    Gs[:, 1:-1] = 0.5 * Gs[:, 1:-1] + 0.25 * (Gs[:, :-2] + Gs[:, 2:])
    Gc = Gs
Vo = Gc.reshape(-1, 3)
for k in range(len(Vo)):
    loc, nb, fi, dist = BVHS.find_nearest(Vector(Vo[k]))
    if loc is not None:
        loc = np.array(loc); nb = np.array(nb)
        h = float(np.dot(Vo[k] - loc, nb))
        if h < 0.03 + TH["collar"]:
            Vo[k] = Vo[k] + nb * (0.03 + TH["collar"] - h)
NVg = vnormals(Vo, Fo)
th = TH["collar"]
n = len(Vo)
Vi = Vo - NVg * th
Va = np.vstack([Vo, Vi])
Fa = list(Fo) + [[i + n for i in f[::-1]] for f in Fo]
Ma = ["collar_outer"] * len(Fo) + ["collar_lining"] * len(Fo)
ed = {}
for f in Fo:
    for k in range(4):
        a, b = f[k], f[(k + 1) % 4]
        ed[(a, b)] = ed.get((a, b), 0) + 1
for (a, b) in list(ed):
    if (b, a) not in ed:
        Fa.append([b, a, a + n, b + n]); Ma.append("collar_outer")
Wc = np.zeros((len(Va), NB))
for k in range(len(Va)):
    s = np.clip((Va[k, 2] - (z_neck - 0.1)) / 0.6, 0, 1)
    Wc[k, BI["spine_03"]] = 1.0 - 0.35 * s
    Wc[k, BI["neck_01"]] = 0.35 * s
d = add_piece("collar", Va, Fa, Ma, "blend")
d["W"] = Wc

# --- the sternum gem (a red diamond where the collar edges meet), rigid on spine_03
gc = gem_p + np.array([0, -0.035, 0.0])
gh, gw, gd = 0.085, 0.055, 0.035
Vg_ = np.array([gc + [0, 0, gh], gc + [gw, 0, 0], gc + [0, -gd, 0], gc + [-gw, 0, 0], gc + [0, gd * 0.3, 0], gc + [0, 0, -gh * 1.25]])
Fg_ = [[0, 2, 1], [0, 3, 2], [0, 4, 3], [0, 1, 4], [5, 1, 2], [5, 2, 3], [5, 3, 4], [5, 4, 1]]
add_piece("gem", Vg_, Fg_, ["gem"] * len(Fg_), "rigid:spine_03")

# =========================================================================== weights (transfer smoothing / rigid)
for p in PIECES:
    if p["w"] == "transfer":
        Wp = p["W"]
        n = len(p["V"])
        nbr = [set() for _ in range(n)]
        for f in p["F"]:
            for k in range(len(f)):
                a, b = f[k], f[(k + 1) % len(f)]
                nbr[a].add(b); nbr[b].add(a)
        sm = 2 if p["name"].startswith(("boot", "gauntlet")) else 6
        Wp = smooth_field(Wp, nbr, sm)
        if p["name"].startswith("knee_plate"):
            Wp = smooth_field(Wp, nbr, 10)       # near-rigid plates
        if p["name"].startswith("pauldron"):     # a rigid shoulder cap: one fixed upperarm / clavicle blend
            sd = "l" if p["name"].endswith("L") else "r"
            Wp = np.zeros_like(Wp); Wp[:, BI["upperarm_" + sd]] = 0.6; Wp[:, BI["clavicle_" + sd]] = 0.4
        Wp = Wp / np.maximum(Wp.sum(1, keepdims=True), 1e-9)
        p["W"] = Wp
    elif p["w"].startswith("rigid:"):
        Wp = np.zeros((len(p["V"]), NB)); Wp[:, BI[p["w"].split(":")[1]]] = 1.0
        p["W"] = Wp

out = {}
for p in PIECES:
    k = p["name"]
    out[k + "_V"] = p["V"]
    L_ = max(len(f) for f in p["F"])
    Fa_ = np.array([f + [f[-1]] * (L_ - len(f)) for f in p["F"]], np.int64)
    out[k + "_F"] = Fa_
    out[k + "_MAT"] = np.array(p["MAT"])
    out[k + "_W"] = p["W"].astype(np.float32)
    tris = sum(len(set(f)) - 2 for f in p["F"])
    rep["pieces"][k] = {"verts": int(len(p["V"])), "tris": int(tris), "weights": p["w"],
                        "thick_p50": round(p.get("thick_p50", 0.0), 4), "thick_max": round(p.get("thick_max", 0.0), 4),
                        "wrapped_onto_s7": round(p.get("wrap_frac", 0.0), 3)}
np.savez_compressed(os.path.join(C.WORK, "armour.npz"), SKIN_V=VSKIN, names=np.array([p["name"] for p in PIECES]), **out)
rep["landmarks"] = {"crotch_z": round(crotch_z, 3), "belt_front_z": round(belt_front_z, 3), "knee_z": round(knee_zf, 3),
                    "neck_base_z": round(z_neck, 3), "gem": [round(float(v), 3) for v in gem_p], "chin_z": round(chin_z, 3)}
rep["seconds"] = round(time.time() - t0, 1)
json.dump(rep, open(os.path.join(C.WORK, "armour.json"), "w"), indent=1)
print("ARMOUR", json.dumps({k: v["tris"] for k, v in rep["pieces"].items()}), rep["landmarks"], rep["seconds"], "s")
