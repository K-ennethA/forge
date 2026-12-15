# vampwarrior v8 step 3 (service venv python: numpy + scipy): the skin body.
#   python vampwarrior_v8_body.py [--hyb <hyb_fit.npz>]
# 1. register s7 into the body frame (sheet units, z up, soles z 0, front -y, x 0 = s7's mirror plane measured on the
#    torso / legs, y 0 = the torso depth centre at the waist) -- NOT the bbox (the cape widens / shifts it);
# 2. pose the MPFB game_engine rig to s7's stance (a symmetric articulated fit: global scale + offset, arm abduction /
#    flexion / elbow, leg abduction / flexion / knee, minimised over the template -> s7 non-cape distance);
# 3. fit the posed skin to s7 (displacement field: data = s7 non-cape surface minus a per-region clearance, smooth =
#    bi-Laplacian, symmetrised every iteration; head / hands / feet carry no data);
# 4. inverse LBS back to MPFB's A-pose (the bind pose) + joints moved with the local fit displacement;
# 5. the head join (re-runnable on any hyb_fit with the hm08 identity): the body's hm08 head/neck subset is replaced by
#    the hybrid's own faces + vertices through the head similarity; the neck band blends body -> hybrid on the shared
#    vertex identity (no seam, no doubled surface).
# -> work/body.npz + work/body.json (+ work/s7_reg.npz)
import os, sys, json, time, argparse
import numpy as np
from scipy.spatial import cKDTree
from scipy import sparse
from scipy.sparse.linalg import spsolve
from scipy.optimize import minimize
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vampwarrior_v8_cfg as C
import vampwarrior_v8_regions as RG

ap = argparse.ArgumentParser()
ap.add_argument("--hyb", default=C.HYB_FIT_DEFAULT)
ap.add_argument("--quick", action="store_true")
args = ap.parse_args()
t0 = time.time()
CF = C.CFG
rep = {"hyb_fit": os.path.relpath(args.hyb, C.UNIT_DIR), "hyb_sha": C.file_sha(args.hyb)}


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def rot(a, th):
    a = np.asarray(a, float); a = a / np.linalg.norm(a)
    K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    return np.eye(3) + np.sin(th) * K + (1 - np.cos(th)) * K @ K


def pmirror(a):
    return np.array([a[0], -a[1], -a[2]])


def T4(R=None, t=None):
    M = np.eye(4)
    if R is not None: M[:3, :3] = R
    if t is not None: M[:3, 3] = t
    return M


def vnormals(V, F):
    tri = np.concatenate([F[:, [0, 1, 2]], F[:, [0, 2, 3]]])
    n = np.cross(V[tri[:, 1]] - V[tri[:, 0]], V[tri[:, 2]] - V[tri[:, 0]])
    N = np.zeros_like(V)
    for k in range(3):
        np.add.at(N, tri[:, k], n)
    return N / (np.linalg.norm(N, axis=1, keepdims=True) + 1e-12)


# =========================================================================== 1. s7 registration
Z7 = np.load(os.path.join(C.WORK, "s7_raw.npz"))
V7, F7, CAPE = Z7["V"], Z7["F"], Z7["CAPE"]
zmin, zmax = float(V7[:, 2].min()), float(V7[:, 2].max())
S7 = 8.0 / (zmax - zmin)                      # s7's height -> 8.0 u (the sheet figure: bald skull top ~ px 107 -> 8.0)
noncape_v = np.zeros(len(V7), bool); noncape_v[F7[~CAPE].ravel()] = True
mids = []
for z in np.linspace(-0.35, 0.30, 40):        # torso + legs slices, the central column only (arms / cape excluded)
    m = noncape_v & (np.abs(V7[:, 2] - z) < 0.004) & (np.abs(V7[:, 0]) < (0.06 if z > 0.05 else 0.11))
    if m.sum() > 20:
        mids.append(0.5 * (V7[m, 0].min() + V7[m, 0].max()))
x0 = float(np.median(mids))
zw = 0.16                                      # s7 waist height (glb units; narrowest corset, measured on the ortho grid)
m = noncape_v & (np.abs(V7[:, 2] - zw) < 0.006) & (np.abs(V7[:, 0] - x0) < 0.04)
y0 = float(0.5 * (V7[m, 1].min() + V7[m, 1].max()))
V7r = np.stack([(V7[:, 0] - x0) * S7, (V7[:, 1] - y0) * S7, (V7[:, 2] - zmin) * S7], 1)
rep["s7_registration"] = {"scale": round(S7, 5), "x0": round(x0, 5), "y0": round(y0, 5), "zmin": round(zmin, 5),
                          "x_mirror_spread_glb": round(float(np.std(mids)), 5),
                          "bbox_centre_x_glb": round(float(0.5 * (V7[:, 0].min() + V7[:, 0].max())), 5),
                          "bbox_centre_y_glb": round(float(0.5 * (V7[:, 1].min() + V7[:, 1].max())), 5),
                          "why": "uniform: s7 sole->skull top = 8.0 u (sheet bald height); x0 = median mid of torso/leg "
                                 "slices; y0 = waist depth centre; the bbox centre is off by the cape"}
fn7 = np.cross(V7r[F7[:, 1]] - V7r[F7[:, 0]], V7r[F7[:, 2]] - V7r[F7[:, 0]])
area7 = np.linalg.norm(fn7, axis=1) * 0.5
fn7 = fn7 / (2 * area7[:, None] + 1e-15)
np.savez_compressed(os.path.join(C.WORK, "s7_reg.npz"), V=V7r, F=F7, CAPE=CAPE, FCOL=Z7["FCOL"], FUV=Z7["FUV"])
# dense samples of the non-cape surface (the fit target)
rng = np.random.default_rng(7)
ok7 = ~CAPE
nsamp = 600000 if args.quick else 1500000
pf = area7 * ok7; pf = pf / pf.sum()
fi = rng.choice(len(F7), nsamp, p=pf)
r1, r2 = rng.random(nsamp), rng.random(nsamp)
sw = r1 + r2 > 1; r1[sw] = 1 - r1[sw]; r2[sw] = 1 - r2[sw]
SP = V7r[F7[fi, 0]] + r1[:, None] * (V7r[F7[fi, 1]] - V7r[F7[fi, 0]]) + r2[:, None] * (V7r[F7[fi, 2]] - V7r[F7[fi, 0]])
SN = fn7[fi]
KD7 = cKDTree(SP)
print("S7 registered", rep["s7_registration"], "samples", nsamp, round(time.time() - t0, 1), "s", flush=True)

# =========================================================================== 2. the MPFB template + articulated fit
ZM = np.load(os.path.join(C.WORK, "mpfb_rest.npz"))
VA, BODY, FQ, W = ZM["V"], ZM["BODY"], ZM["F"], ZM["W"].astype(float)
BN = [str(b) for b in ZM["BN"]]; BI = {n: i for i, n in enumerate(BN)}
BPAR, BHEAD, BTAIL, BMAT = ZM["BPAR"], ZM["BHEAD"], ZM["BTAIL"], ZM["BMAT"]
NB = len(BN)
ZB = np.load(C.MPFB_BASE)
TPL = np.stack([ZB["V"][:, 0], -ZB["V"][:, 2], ZB["V"][:, 1]], 1)       # template (hm08 base, f-frame dm): region logic
assert len(TPL) == len(VA)
bidx = np.nonzero(BODY)[0]
dom = W.argmax(1)
domn = np.array([BN[j] for j in dom], dtype=object)
REG = RG.regions(TPL, domn)                    # per-vertex region labels (template space)
is_hand = np.array([n.startswith(("hand", "index", "middle", "ring", "pinky", "thumb")) for n in domn])
is_foot = np.array([n.startswith(("foot", "ball")) for n in domn])
is_head = TPL[:, 2] > 6.05
nodata = is_hand | is_foot | is_head | ~BODY
# mirror map of the template (hm08 is mirror-symmetric)
kdm = cKDTree(TPL)
dm, MIR = kdm.query(TPL * np.array([-1, 1, 1]))
rep["mirror_map_max_err_dm"] = round(float(dm[BODY].max()), 6)


def chain_mats(params):
    """per-bone 4x4 skin matrices (rest armature space -> posed, before the global similarity)."""
    aa, af, ae, la, lf, lk, cl = params
    # bounded, smooth reparametrisation (Powell misbehaves on clipped flat regions)
    cl = 0.0
    aa = 0.35 + 0.55 * np.tanh(aa)                        # + lowers the arm toward the side: -0.2 .. 0.9 rad
    af = 0.15 * np.tanh(af); ae = 0.9 * np.tanh(ae)
    la = 0.3 * np.tanh(la); lf = 0.3 * np.tanh(lf); lk = 0.3 * np.tanh(lk)
    G = [np.eye(4) for _ in range(NB)]

    def about(b, R):
        h = BHEAD[BI[b]]
        G[BI[b]] = T4(t=h) @ T4(R) @ T4(t=-h)

    for s, sg in (("l", 1), ("r", -1)):
        mir = (lambda a: np.asarray(a, float)) if s == "l" else pmirror
        about("clavicle_" + s, rot(mir([0, 1, 0]), cl))
        about("upperarm_" + s, rot(mir([0, 1, 0]), aa) @ rot([1, 0, 0], af))
        ua = BTAIL[BI["upperarm_" + s]] - BHEAD[BI["upperarm_" + s]]
        la_ = BTAIL[BI["lowerarm_" + s]] - BHEAD[BI["lowerarm_" + s]]
        ax = np.cross(ua, la_)
        if np.linalg.norm(ax) < 1e-9:
            ax = mir([1, 0, 0])
        about("lowerarm_" + s, rot(ax, ae))
        about("thigh_" + s, rot(mir([0, 1, 0]), la) @ rot([1, 0, 0], lf))
        about("calf_" + s, rot([1, 0, 0], lk))
    M = [None] * NB
    for b in range(NB):
        M[b] = (M[BPAR[b]] if BPAR[b] >= 0 else np.eye(4)) @ G[b]
    return np.array(M)


def lbs(X, Wt, M):
    Xh = np.c_[X, np.ones(len(X))]
    A = np.einsum("vb,bij->vij", Wt, M)
    return np.einsum("vij,vj->vi", A, Xh)[:, :3], A


SOLE_Z = 0.10                                   # u: the template sole inside the flat boot sole


def glob(P, g):
    k, ty = np.exp(g[0]), g[1]
    tz = SOLE_Z - k * float(VA[BODY, 2].min())       # the sole is pinned; scale + depth + limbs are fitted
    return P * k + np.array([0.0, ty, tz])


# fit sample: torso / arms / legs / neck template verts
cand = bidx[~nodata[bidx]]
sub = cand[np.linspace(0, len(cand) - 1, 2500).astype(int)]
# initial similarity: MPFB's neck base (neck_01 head) onto s7's neck base, the sole 0.08 u above the floor (inside
# the boot sole); the articulated fit then refines scale / offset with a TWO-SIDED cost (one-sided lets it shrink)
NECK7 = CF["s7_neck_base_z"]
sole_m = float(VA[BODY, 2].min())
k0 = (NECK7 - 0.08) / (BHEAD[BI["neck_01"], 2] - sole_m)
g0 = [np.log(k0), 0.0, 0.08 - sole_m * k0]
rev = rng.choice(np.nonzero((SP[:, 2] > 0.25) & (SP[:, 2] < NECK7 - 0.1) & (SP[:, 1] < 0.22) & (np.abs(SP[:, 0]) < 0.85))[0], 4000, replace=False)  # not the (partly unlabelled) cape behind
SPr = SP[rev]


is_armv = np.array([n.startswith(("upperarm", "lowerarm", "hand", "index", "middle", "ring", "pinky", "thumb"))
                    for n in domn])
arm_sub = is_armv[sub] & (np.array([not n.startswith("upperarm") for n in domn[sub]]))   # forearm + hand: the swing
ARMCOL = (np.abs(SP[:, 0]) > 0.85) & (SP[:, 2] > 3.2) & (SP[:, 2] < 6.0)              # s7's arm column
KDA = cKDTree(SP[ARMCOL])
reva = rng.choice(np.nonzero(ARMCOL & (SP[:, 2] < 5.2))[0], 1500, replace=False)
SPa = SP[reva]


def cost(x):
    g, p = x[:3], x[3:]
    M = chain_mats(p)
    P, _ = lbs(VA[sub], W[sub], M)
    P = glob(P, g)
    d, _ = KD7.query(P[~arm_sub], distance_upper_bound=0.6)
    da, _ = KDA.query(P[arm_sub], distance_upper_bound=0.6)
    d = np.minimum(np.r_[d, da], 0.6)
    d2, _ = cKDTree(P).query(SPr, distance_upper_bound=0.6)
    d3, _ = cKDTree(P[arm_sub]).query(SPa, distance_upper_bound=0.6)
    d2 = np.minimum(np.r_[d2, d3], 0.6)
    pen = 50.0 * max(0.0, abs(g[0] - np.log(k0)) - 0.06) ** 2      # scale stays within ~6 % of the neck estimate
    return float(np.mean(np.minimum(d, 0.25) ** 2) + np.mean(np.minimum(d2, 0.15) ** 2) + pen)


# staged: global similarity first, then the limbs (Powell; symmetric parameters)
x = np.array(g0 + [0.3, 0, 0, 0, 0, 0, 0], float)
tq = time.time()
r = minimize(lambda g: cost(np.r_[g, x[3:]]), x[:3], method="Powell", options={"maxfev": 600, "xtol": 1e-4, "ftol": 1e-7})
x[:3] = r.x
print("pose global", np.round(r.x, 4), "cost", round(r.fun, 6), round(time.time() - tq, 1), "s", flush=True)
# coarse grid over the arm drop x elbow (the MPFB rest forearm is bent forward: the two trade off), then Powell
gbest = None
for raa in np.linspace(-1.5, 1.5, 13):
    for rae in np.linspace(-1.5, 1.5, 9):
        xx = x.copy(); xx[3] = raa; xx[5] = rae
        c_ = cost(xx)
        if gbest is None or c_ < gbest[0]:
            gbest = (c_, raa, rae)
x[3], x[5] = gbest[1], gbest[2]
print("pose grid", np.round(gbest, 4), flush=True)
best = minimize(cost, x, method="Powell", options={"maxfev": 2500, "xtol": 1e-4, "ftol": 1e-7})
print("pose all cost", round(best.fun, 6), "evals", best.nfev, round(time.time() - tq, 1), "s", flush=True)
xb = best.x
xb[2] = SOLE_Z - np.exp(xb[0]) * float(VA[BODY, 2].min())
pe = [0.35 + 0.55 * np.tanh(xb[3]), 0.15 * np.tanh(xb[4]), 0.9 * np.tanh(xb[5]), 0.3 * np.tanh(xb[6]),
      0.3 * np.tanh(xb[7]), 0.3 * np.tanh(xb[8])]
POSE = {"scale": float(np.exp(xb[0])), "ty": float(xb[1]), "tz": float(xb[2]),
        "arm_drop_deg": float(np.degrees(pe[0])), "arm_flex_deg": float(np.degrees(pe[1])),
        "elbow_deg": float(np.degrees(pe[2])), "leg_abd_deg": float(np.degrees(pe[3])),
        "leg_flex_deg": float(np.degrees(pe[4])), "knee_deg": float(np.degrees(pe[5])), "cost": float(best.fun)}
rep["pose_to_s7"] = POSE
print("POSE", json.dumps({k: round(v, 4) for k, v in POSE.items()}), round(time.time() - t0, 1), "s", flush=True)
Mp = chain_mats(xb[3:])
gk, gt = POSE["scale"], np.array([0.0, POSE["ty"], POSE["tz"]])
P0, A0 = lbs(VA, W, Mp)
P0 = P0 * gk + gt

# =========================================================================== 3. displacement fit in s7's pose
Fb = FQ
E = np.unique(np.sort(np.concatenate([Fb[:, [0, 1]], Fb[:, [1, 2]], Fb[:, [2, 3]], Fb[:, [3, 0]]]), 1), axis=0)
E = E[E[:, 0] != E[:, 1]]
nv = len(VA)
Adj = sparse.coo_matrix((np.ones(2 * len(E)), (np.r_[E[:, 0], E[:, 1]], np.r_[E[:, 1], E[:, 0]])), shape=(nv, nv)).tocsr()
deg = np.asarray(Adj.sum(1)).ravel(); deg[deg == 0] = 1
L = sparse.identity(nv) - sparse.diags(1.0 / deg) @ Adj
LtL = (L.T @ L).tocsr()
clear = RG.clearance(REG, CF)                  # per-vertex clearance (u) inside s7's surface
maxd = np.full(nv, CF["fit_max_dist"])
neck_v = (TPL[:, 2] > 5.3) & (np.abs(TPL[:, 0]) < 0.95)
maxd[neck_v] = 0.07                             # the neck: never snap to the (fused) flared collar standing off it
NR = vnormals(VA, FQ)
back_v = (NR[:, 1] > 0.45) & (TPL[:, 2] > 1.8)
maxd[back_v] = 0.05                             # back-facing skin above the hips: s7's cape is fused there (mantle hump)
rep["fit_back_capped_verts"] = int((back_v & BODY).sum())
axilla = (np.abs(TPL[:, 0]) > 1.0) & (np.abs(TPL[:, 0]) < 2.0) & (TPL[:, 2] > 3.4) & (TPL[:, 2] < 5.2) &          np.array([n.startswith(("spine_03", "upperarm", "clavicle")) for n in domn])
maxd[REG == RG.CODE["pauldron"]] = 0.06         # shoulder tops: the skin stays a shoulder; the pauldron piece takes s7's plate
maxd[axilla] = 0.03                             # armpit: arms-down in s7 = the cape / pauldron panels are right there
D = np.zeros((nv, 3))
fitlog = []
lam_seq = np.linspace(CF["fit_smooth"], CF["fit_smooth"] * 0.35, CF["fit_iters"])
for it, lam in enumerate(lam_seq):
    P = P0 + D
    N = vnormals(P, Fb)
    # an approximate RAY along the template normal: of the 48 nearest s7 samples, those close to the normal line
    # (perp < 0.02 + 0.12 |t|) with a compatible surface normal; the hit nearest along the line wins. Only the
    # normal component moves (no tangential sliding onto neighbouring armour / cape edges).
    d, j = KD7.query(P, k=48, distance_upper_bound=CF["fit_max_dist"])
    fin = np.isfinite(d)
    j2 = np.where(fin, j, 0)
    vq = SP[j2] - P[:, None, :]
    t = (vq * N[:, None, :]).sum(2)
    perp = np.linalg.norm(vq - t[..., None] * N[:, None, :], axis=2)
    comp = np.abs((SN[j2] * N[:, None, :]).sum(2)) > 0.5
    okc = fin & comp & (perp < 0.02 + 0.12 * np.abs(t)) & (t > -0.06) & (t < maxd[:, None])
    tt = np.where(okc, np.abs(t), 1e9)
    kbest = tt.argmin(1)
    has = okc[np.arange(nv), kbest]
    tb = t[np.arange(nv), kbest]
    tgt = P + N * np.where(has, tb, 0.0)[:, None]
    wt = np.where(has, 1.0 - (np.abs(tb) / CF["fit_max_dist"]) ** 2, 0.0)
    wt[nodata] = 0.0
    tgt = tgt - N * clear[:, None]
    Dd = tgt - P0
    # symmetrise the data (mirror pairs average; x flips)
    Dm = Dd[MIR] * np.array([-1, 1, 1]); wm = wt[MIR]
    ws = 0.5 * (wt + wm)
    Dd = np.where((wt + wm)[:, None] > 0, (Dd * wt[:, None] + Dm * wm[:, None]) / np.maximum(wt + wm, 1e-9)[:, None], 0)
    Cw = sparse.diags(ws + 1e-6)
    Aop = (lam * LtL + Cw).tocsc()
    D = np.stack([spsolve(Aop, Cw @ Dd[:, k]) for k in range(3)], 1)
    D = 0.5 * (D + D[MIR] * np.array([-1, 1, 1]))
    res = np.linalg.norm((P0 + D) - tgt, axis=1)[ws > 0]
    fitlog.append({"iter": it, "lambda": round(float(lam), 3), "data_verts": int((ws > 0).sum()),
                   "resid_p50": round(float(np.median(res)), 4), "resid_p95": round(float(np.percentile(res, 95)), 4)})
    print("FIT", fitlog[-1], flush=True)
rep["fit"] = fitlog
Pfit = P0 + D

# =========================================================================== 4. inverse LBS -> the A-pose
A = A0.copy()
A[:, :3, :] *= gk
A[:, :3, 3] += gt
Xh = np.linalg.solve(A[BODY], np.c_[Pfit[BODY], np.ones(BODY.sum())][:, :, None])[:, :, 0]
VR = VA * gk + gt                               # the unfitted template in the frame (A-pose)
# frame-rest -> s7-pose affine per vertex (P = R V + t): the armour step shrink-wraps its shells in s7's pose with it
RPOSE = A0[:, :3, :3].copy()
TPOSE = gk * A0[:, :3, 3] + gt - np.einsum("vij,j->vi", RPOSE, gt)
VR_fit = VR.copy()
VR_fit[BODY] = Xh[:, :3] * gk + gt
# soften the MPFB nipples (a bodysuit / plates cover them): neighbour-average the nipple + 3 rings
nip = np.zeros(nv, bool); nip[ZM["g_nipple"]] = True
for _ in range(3):
    nip = nip | (Adj @ nip.astype(float) > 0)
for _ in range(15):
    avg = (Adj @ VR_fit) / deg[:, None]
    VR_fit[nip] = 0.5 * VR_fit[nip] + 0.5 * avg[nip]
dR = VR_fit - VR
# joints: moved with the Gaussian-weighted local fit displacement
def move_pts(Q, sigma=0.12):
    out = Q.copy()
    for i, q in enumerate(Q):
        dd = np.linalg.norm(VR[bidx] - q, axis=1)
        w_ = np.exp(-(dd / sigma) ** 2); w_[dd > 3 * sigma] = 0
        if w_.sum() > 1e-9:
            out[i] = q + (w_[:, None] * dR[bidx]).sum(0) / w_.sum()
    return out


BH = move_pts(BHEAD * gk + gt); BT = move_pts(BTAIL * gk + gt)
# symmetrise the joints
for i, n in enumerate(BN):
    if n.endswith("_l"):
        j = BI[n[:-2] + "_r"]
        for arr in (BH, BT):
            a_, b_ = arr[i].copy(), arr[j].copy()
            arr[i] = 0.5 * (a_ + b_ * np.array([-1, 1, 1])); arr[j] = arr[i] * np.array([-1, 1, 1])
    elif not n.endswith("_r"):
        BH[i, 0] = 0.0; BT[i, 0] = 0.0
BM = BMAT.copy()
BM[:, :3, 3] = BH
rep["joints_moved_u"] = {"p50": round(float(np.median(np.linalg.norm(BH - (BHEAD * gk + gt), axis=1))), 4),
                         "max": round(float(np.linalg.norm(BH - (BHEAD * gk + gt), axis=1).max()), 4)}

# =========================================================================== 5. the head join
ZH = np.load(args.hyb)
HV, HF, nv0, HUV = ZH["V"], ZH["Fq"], int(ZH["nv0"]), ZH["UVq"]
Vb, Fb_, isb = ZB["V"], ZB["F"], ZB["isbody"]
fm = isb[Fb_].all(1) & (Vb[Fb_][:, :, 1].min(1) > 5.65)
u = np.unique(Fb_[fm])
assert len(u) == nv0, (len(u), nv0)
ty_hyb = TPL[u, 2]
# head scale from the sheet: iris spacing + eye->chin (front view, sheet units)
rows = CF["sheet_rows"]
iris_sheet = abs(CF["sheet_iris_px"][1] - CF["sheet_iris_px"][0]) / 100.0
eyechin_sheet = (rows["chin"] - rows["eye"]) / 100.0
bc = ZH["ball_c"]
iris_h = float(np.linalg.norm(bc[0] - bc[1]))
eye_z_h = float(bc[:, 2].mean())
lmk = os.path.join(os.path.dirname(args.hyb), "src_landmarks.json")
mid = np.abs(HV[:nv0, 0]) < 0.015
lowf = mid & (HV[:nv0, 2] < eye_z_h - 0.2) & (HV[:nv0, 2] > eye_z_h - 0.5)
yfront = HV[:nv0][lowf, 1].min()
chin_cand = lowf & (HV[:nv0, 1] < yfront + 0.07)
chin_z_h = float(HV[:nv0][chin_cand, 2].min())
if os.path.exists(lmk):
    rep["head_chin_check"] = {"mesh": round(chin_z_h, 4), "landmark": round(json.load(open(lmk))["chin"][2], 4)}
s_iris, s_chin = iris_sheet / iris_h, eyechin_sheet / (eye_z_h - chin_z_h)
s_head = 0.5 * (s_iris + s_chin)
# translation: least squares over the neck band at the cut (shared vertex identity)
VB = VR_fit.copy()
band = ty_hyb < 5.80
t_head = (VB[u[band]] - s_head * HV[:nv0][band]).mean(0)
t_head[0] = 0.0
Hm_ = s_head * HV + t_head                      # hybrid verts (incl. the lip duplicates) in the frame
a = smoothstep(CF["head_blend_y"][0], CF["head_blend_y"][1], ty_hyb)
newpos = (1 - a)[:, None] * VB[u] + a[:, None] * Hm_[:nv0]
step_at_cut = np.linalg.norm(VB[u[band]] - Hm_[:nv0][band], axis=1)
rep["head"] = {"scale_vs_head7_glb": round(s_head, 4), "scale_from_iris": round(s_iris, 4),
               "scale_from_eye_chin": round(s_chin, 4), "sheet_iris_u": iris_sheet, "sheet_eye_chin_u": eyechin_sheet,
               "hyb_iris": round(iris_h, 4), "hyb_eye_chin": round(eye_z_h - chin_z_h, 4),
               "translation": [round(float(v), 4) for v in t_head],
               "kit_reference": "kit head_graft scale 1.07 (hand) / R4 auto-fit 1.214 (s56's own head)",
               "neck_band_mismatch_before_blend_u": {"p50": round(float(np.median(step_at_cut)), 4),
                                                     "max": round(float(step_at_cut.max()), 4)},
               "blend_template_y": CF["head_blend_y"]}
print("HEAD", json.dumps(rep["head"]), flush=True)
# assemble the final skin: body faces outside fm + the hybrid's faces (its own topology incl. the ripped lips)
keep_f = ~fm & isb[Fb_].all(1)
body_faces = Fb_[keep_f]
vmap = -np.ones(len(VA), np.int64)
used = np.unique(np.concatenate([body_faces.ravel(), u]))
vmap[used] = np.arange(len(used))
Vout = VB[used].copy()
Vout[vmap[u]] = newpos
src = used.copy()                               # MPFB index per output vertex
hyb_extra = np.arange(nv0, len(HV))
dup_src = []
for i in hyb_extra:                             # lip duplicates: the vertex they were copied from
    d_ = np.linalg.norm(ZH["P0"][:nv0] - ZH["P0"][i], axis=1)
    dup_src.append(int(np.argmin(d_)))
Vout = np.vstack([Vout, Hm_[hyb_extra] * 1.0])
src = np.concatenate([src, u[dup_src]])
hmap = np.concatenate([vmap[u], len(used) + np.arange(len(hyb_extra))])
Fout = np.vstack([vmap[body_faces], hmap[HF]])
is_head_face = np.r_[np.zeros(len(body_faces), bool), np.ones(len(HF), bool)]
Wout = W[src]
TPLout = TPL[src].copy()
# ---- trim lines: slide the vertex nearest each crossing ONTO the costume line (leotard cut, boot top, high-neck top,
# gauntlet edge), so the painted boundaries / shell edges run along a smooth curve instead of the quad staircase.
# Pure vertex slides along existing edges (topology and vertex identity unchanged); the template coords slide too, so
# the costume map is re-evaluated consistently.
Eo = np.unique(np.sort(np.concatenate([Fout[:, [0, 1]], Fout[:, [1, 2]], Fout[:, [2, 3]], Fout[:, [3, 0]]]), 1), axis=0)
Eo = Eo[Eo[:, 0] != Eo[:, 1]]
domn_o = domn[src]
legz = np.array([n.startswith(("thigh", "calf", "foot", "ball", "pelvis")) for n in domn_o])
armz = np.array([n.startswith(("upperarm", "lowerarm", "clavicle")) for n in domn_o])
lines = {
    "leotard": (lambda T: T[:, 2] - RG.leotard_cut_z(T), legz & (TPLout[:, 2] < 1.9)),
    "boot_top": (lambda T: T[:, 2] - RG.boot_top_z(T), legz & (TPLout[:, 2] < 0.2)),
    "neck_top": (lambda T: T[:, 2] - (6.10 + 0.25 * RG.smoothstep(-0.2, 0.3, T[:, 1])), ~armz & (TPLout[:, 2] > 5.7)),
    "gauntlet": (lambda T: RG.arm_s(T)[0] - 0.60, armz),
}
moved = np.zeros(len(Vout), bool)
snaplog = {}
for nm, (g, zone) in lines.items():
    gv = g(TPLout)
    a_, b_ = Eo[:, 0], Eo[:, 1]
    cross = zone[a_] & zone[b_] & (np.sign(gv[a_]) != np.sign(gv[b_]))
    t_ = gv[a_[cross]] / (gv[a_[cross]] - gv[b_[cross]] + 1e-12)
    best = {}
    for (ea, eb), tt in zip(Eo[cross], t_):
        v_, w_ = (ea, tt) if tt < 0.5 else (eb, 1 - tt)
        o_ = eb if v_ == ea else ea
        if v_ not in best or w_ < best[v_][0]:
            best[v_] = (w_, o_)
    n_ = 0
    for v_, (w_, o_) in best.items():
        if moved[v_] or w_ > 0.45:
            continue
        Vout[v_] = Vout[v_] + w_ * (Vout[o_] - Vout[v_]) * 0.999
        TPLout[v_] = TPLout[v_] + w_ * (TPLout[o_] - TPLout[v_]) * 0.999
        moved[v_] = True; n_ += 1
    snaplog[nm] = n_
rep["trim_snap_verts"] = snaplog
REGout = RG.regions(TPLout, domn_o)
# blend weights of the head verts too: the head/neck weights already come from MPFB (same identity)
# the final mirror map (on the output topology)
kdo = cKDTree(TPLout + np.c_[np.zeros(len(src)), np.zeros(len(src)), np.zeros(len(src))])
_, MIRout = kdo.query(TPLout * np.array([-1, 1, 1]))
# open edges check (the shared loop must close)
from collections import Counter
cnt = Counter()
for f in Fout:
    for k in range(4):
        a_, b_ = int(f[k]), int(f[(k + 1) % 4])
        if a_ != b_:
            cnt[tuple(sorted((a_, b_)))] += 1
open_e = [e for e, c in cnt.items() if c == 1]
rep["skin"] = {"verts": int(len(Vout)), "quads": int(len(Fout)), "tris": int(2 * len(Fout)),
               "open_edges": len(open_e), "open_edges_note": "the hybrid's ripped lip line (~44) is intentional; the neck loop must be 0",
               "height_u": round(float(Vout[:, 2].max() - Vout[:, 2].min()), 4)}
print("SKIN", rep["skin"], flush=True)
np.savez_compressed(os.path.join(C.WORK, "body.npz"), V=Vout, F=Fout, W=Wout, SRC=src, REG=REGout, TPL=TPLout,
                    MIR=MIRout, HEADF=is_head_face, SNAP=moved, HUV=HUV, BN=np.array(BN), BPAR=BPAR, BH=BH, BT=BT, BM=BM,
                    PFIT=Pfit[src], P0=P0[src], RPOSE=RPOSE[src], TPOSE=TPOSE[src], POSEX=xb, ball_c=s_head * ZH["ball_c"] + t_head,
                    ball_r=s_head * ZH["ball_r"], VR_unfit=VR[src])
rep["seconds"] = round(time.time() - t0, 1)
json.dump(rep, open(os.path.join(C.WORK, "body.json"), "w"), indent=1)
print("DONE body", rep["seconds"], "s")
