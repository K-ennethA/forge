# vampwarrior face v3 step 2 (service venv: numpy + scipy): the AUTHORED face geometry + the join file.
#   python vampwarrior_face_build.py <tag>
# In:  work/<tag>_mpfb.npz (the MPFB human with the v8 macros + face dials; VBL / VBR = MPFB's own lid closure units)
#      the hm08 head/neck subset definition (template y > 5.65, exactly vampwarrior_v8_body.py's `fm`) and the v2 hybrid's
#      TOPOLOGY ONLY (Fq with the ripped lip line, P0, index sets) -- no generated-head positions are used.
# Geometry (house way, Wren-style geometric edits on clean MPFB planes; all symmetric):
#   1. eye socket + eyeball scaled together about the cornea pole (EYE_SCALE), blended out over the orbit (a FIELD, so the
#      closed-lid targets scale identically);
#   2. lower face shortened toward the sheet ratios (eye->nose / mouth / chin, pupil spacing = 1): a smooth vertical
#      remap below the eye line, full on the face front, none behind the ears or at the neck loop;
#   3. mouth narrowed to MOUTH_W; lips slightly parted (the lower lip loop down by LIP_PART at the centre, 0 at corners);
#   4. mirror-symmetrised on the template mirror map; the neck loop is NOT moved by any edit (checked).
# Out: work/<tag>_face_fit.npz -- the v8 join format (V, Fq, UVq, P0, nv0, ball_c, ball_r + index sets) in the head7 glb
#      f-frame scale (so vampwarrior_v8_body.py --hyb takes it unchanged), plus VBL / VBR (blink targets), parts (teeth,
#      tongue, fangs) and work/<tag>_face_fit.json (ratios vs the sheet, neck-loop drift, frame).
import os, sys, json
import numpy as np
from scipy.spatial import cKDTree
from scipy.interpolate import PchipInterpolator
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vampwarrior_face_cfg as C

TAG = sys.argv[1]
P = {"EYE_SCALE": 1.22, "EYE_ZONE": (1.15, 2.25),        # full scale within 1.15 R of the ball centre, none beyond 2.25 R
     "EYE_NOSE": None, "EYE_MOUTH": 0.92, "EYE_CHIN": 1.57,   # targets (pupil spacing = 1); panel 0.40 / 0.87 / 1.54
     "MOUTH_W": 0.68, "LIP_PART": 0.05, "UNDEREYE_SMOOTH": 30, "VTAPER": 0.12, "FIELD_SMOOTH": 30,                   # panel 0.60; the panel's lips part ~0.07 at the centre
     "FANG": {"x_sp": 0.19, "len": 0.10, "r": 0.024, "back": 0.012}}
ov = os.path.join(C.WORK, "build_overrides.json")
if os.path.exists(ov):
    P.update(json.load(open(ov)))
rep = {"tag": TAG, "params": P}


def ss(e0, e1, x):
    t = np.clip((np.asarray(x, float) - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def sphere_fit(Q):
    A = np.c_[2 * Q, np.ones(len(Q))]; b = (Q ** 2).sum(1)
    s = np.linalg.lstsq(A, b, rcond=None)[0]; c = s[:3]
    return c, float(np.sqrt(s[3] + c @ c))


# ------------------------------------------------------------------ topology (hm08 subset + the lip rip)
ZB = np.load(C.MPFB_BASE)
Vb, Fb, isb, VT, FT = ZB["V"], ZB["F"], ZB["isbody"], ZB["VT"], ZB["FT"]
fm = isb[Fb].all(1) & (Vb[Fb][:, :, 1].min(1) > 5.65)
u = np.unique(Fb[fm])
T = np.load(C.TOPO_FIT)
nv0 = int(T["nv0"]); Fq = T["Fq"]; P0t = T["P0"]
assert len(u) == nv0
TPL = np.stack([Vb[:, 0], -Vb[:, 2], Vb[:, 1]], 1)
dupsrc = np.array([int(np.argmin(np.linalg.norm(P0t[:nv0] - P0t[i], axis=1))) for i in range(nv0, len(P0t))])
src = np.r_[np.arange(nv0), dupsrc]                     # head-vertex -> its non-duplicate head vertex
P0 = TPL[u][src]                                         # the clean template positions (v2's P0 carried ear edits)
rm = -np.ones(len(Vb), np.int64); rm[u] = np.arange(nv0)
assert (src[Fq] == rm[Fb[fm]]).all(), "Fq is not the hm08 subset"
UVq = VT[FT[fm]]
NH = len(P0)
# neck loop = boundary edges of the subset that are not the lip rip
from collections import Counter
cnt = Counter()
for f in Fq:
    for k in range(4):
        a, b = int(f[k]), int(f[(k + 1) % 4])
        if a != b:
            cnt[tuple(sorted((a, b)))] += 1
bnd = np.unique([v for e, c in cnt.items() if c == 1 for v in e])
neck = bnd[TPL[u[src[bnd]], 2] < 5.9]                    # the 56-vertex hm08 neck cut loop
lipv = np.setdiff1d(bnd, neck)                            # the ripped lip line (+ its two corner ends)
assert len(neck) == 56, len(neck)
rep["open_edges"] = {"neck_loop_verts": int(len(neck)), "lip_rip_verts": int(len(lipv))}
# mirror map (template)
kd = cKDTree(TPL[u])
dm, MIR0 = kd.query(TPL[u] * np.array([-1, 1, 1]))
assert dm.max() < 1e-4
MIR = np.r_[MIR0, np.arange(nv0, NH)]
for i in range(nv0, NH):                                 # duplicates mirror to the duplicate of the mirrored source
    j = MIR0[dupsrc[i - nv0]]
    k = np.nonzero(dupsrc == j)[0]
    MIR[i] = nv0 + k[0] if len(k) else i

# ------------------------------------------------------------------ positions (metres, Blender frame)
Z = np.load(os.path.join(C.WORK, TAG + "_mpfb.npz"))
Vall = Z["V"]
H = Vall[u][src].copy()
HBL = Z["VBL"][u][src].copy(); HBR = Z["VBR"][u][src].copy()
HPL = Z["VPLAIN"][u][src].copy()
hf = {k: np.load(p) for k, p in C.HELPER_FACES.items()}
parts = {k: (np.unique(Fb[f]), Fb[f]) for k, f in hf.items()}
eyes = {}
for s, g in (("l", "g_helper_l_eye"), ("r", "g_helper_r_eye")):
    eyes[s] = sphere_fit(Vall[Z[g]])
sp0 = abs(eyes["l"][0][0] - eyes["r"][0][0])
rep["mpfb_eye"] = {"spacing_m": round(sp0, 5), "ball_r_m": round(eyes["l"][1], 5)}


# ---- 1. eye scale field
def eye_field(X):
    X = X.copy()
    for s in ("l", "r"):
        c, R = eyes[s]
        pole = c + np.array([0.0, -R, 0.0])
        d = np.linalg.norm(X - c, axis=1)
        w = ss(P["EYE_ZONE"][1] * R, P["EYE_ZONE"][0] * R, d)
        X = X + (w * (P["EYE_SCALE"] - 1.0))[:, None] * (X - pole)
    return X


H1 = eye_field(H); HBL1 = eye_field(HBL); HBR1 = eye_field(HBR)
ball = {}
for s in ("l", "r"):
    c, R = eyes[s]; pole = c + np.array([0.0, -R, 0.0])
    ball[s] = (pole + P["EYE_SCALE"] * (c - pole), R * P["EYE_SCALE"])
rep["neck_move_after_eye_m"] = float(np.linalg.norm(H1[neck] - H[neck], axis=1).max())


# ---- measurements
def measure(X, bl):
    sp = abs(bl["l"][0][0] - bl["r"][0][0]); ez = 0.5 * (bl["l"][0][2] + bl["r"][0][2])
    lu = X[T["lip_up_line"]]; ll = X[T["lip_lo_line"]]
    mz = float(lu[:, 2].mean())
    mid = (np.abs(X[:, 0]) < 0.004) & (np.arange(len(X)) < nv0)
    up = mid & (X[:, 2] > mz + 0.25 * sp) & (X[:, 2] < ez)     # (not the upper lip: it can stand proud)
    nose = X[up][np.argmin(X[up, 1])]
    lowf = mid & (X[:, 2] < mz) & (X[:, 2] > mz - 0.12)
    yf = X[lowf, 1].min(); chin = float(X[lowf & (X[:, 1] < yf + 0.02), 2].min())
    return {"spacing_m": round(sp, 5), "eye_nose": round((ez - nose[2]) / sp, 3), "eye_mouth": round((ez - mz) / sp, 3),
            "eye_chin": round((ez - chin) / sp, 3), "mouth_w": round(float(np.ptp(lu[:, 0])) / sp, 3),
            "_z": {"eye": ez, "nose": float(nose[2]), "mouth": mz, "chin": chin, "nose_y": float(nose[1]), "sp": sp}}


m0 = measure(H1, ball)
rep["ratios_mpfb_after_eye_scale"] = {k: v for k, v in m0.items() if k != "_z"}

# ---- 2. lower-face vertical remap (per-vertex displacement on the rest; added to the blink targets unchanged)
zz = m0["_z"]; sp = zz["sp"]; ez = zz["eye"]
# the nose is kept (no field above its base); the mouth and chin rise, the philtrum + chin band take the shortening
z_nb = zz["nose"] - 0.10 * sp                              # nose base (alar) height
anc_z = np.array([zz["chin"], zz["mouth"], z_nb, ez])
anc_t = np.array([ez - P["EYE_CHIN"] * sp, ez - P["EYE_MOUTH"] * sp, z_nb, ez])
dz_f = PchipInterpolator(anc_z, anc_t - anc_z, extrapolate=False)
z = H1[:, 2]
dz = np.where(z >= z_nb, 0.0, np.where(z <= zz["chin"], anc_t[0] - anc_z[0], np.nan_to_num(dz_f(np.clip(z, anc_z[0], ez)))))
ears_v = rm[Z["g_ears"]]; ears_v = ears_v[ears_v >= 0]
y_ear = float(np.median(H1[ears_v, 1]))
y_front = float(H1[:nv0, 1].min())
wf = ss(y_ear + 0.02, y_ear - 0.07, H1[:, 1])           # full on the face, none at / behind the ear plane
neck_z = float(H1[neck, 2].max())
wn = ss(neck_z + 0.01, zz["chin"] - 0.005, H1[:, 2])    # the neck loop never moves; the chin moves fully
D2 = np.zeros_like(H1); D2[:, 2] = dz * wf * wn * float(P.get("REMAP", True))
# V-taper: the lower face narrows toward the chin (the sheet's tapered jaw), none at the cheekbones / the neck loop
kv = 1.0 - P["VTAPER"] * ss(ez - 0.45 * sp, zz["chin"] + 0.05 * sp, H1[:, 2])
D2[:, 0] = -H1[:, 0] * (1 - kv) * wf * wn
rep["remap_anchors"] = {"from_sp": [round((ez - a) / sp, 3) for a in anc_z], "to_sp": [round((ez - a) / sp, 3) for a in anc_t]}
H2 = H1 + D2
# the remap + taper field smoothed over the mesh (no ridge along the weight bands); the neck loop stays pinned
_nb = [set() for _ in range(NH)]
for f_ in Fq:
    for k in range(4):
        a, b = int(f_[k]), int(f_[(k + 1) % 4])
        if a != b:
            _nb[a].add(b); _nb[b].add(a)
_r = np.concatenate([[i] * len(x) for i, x in enumerate(_nb)]).astype(np.int64)
_c = np.concatenate([list(x) for x in _nb]).astype(np.int64)
_dg = np.maximum(np.bincount(_r, minlength=NH), 1)
for _ in range(P["FIELD_SMOOTH"]):
    acc = np.zeros_like(D2); np.add.at(acc, _r, D2[_c]); acc /= _dg[:, None]
    D2 = 0.5 * D2 + 0.5 * acc
    D2[neck] = 0.0
H2 = H1 + D2
# ---- 3. mouth: narrow + part
m1 = measure(H2, ball)
kx = P["MOUTH_W"] / m1["mouth_w"]
mz = m1["_z"]["mouth"]
wm = np.exp(-((H2[:, 2] - mz) / (0.16 * sp)) ** 2) * ss(0.75 * sp, 0.35 * sp, np.abs(H2[:, 0])) * \
    ss(y_ear - 0.02, y_ear - 0.05, H2[:, 1])
D3 = np.zeros_like(H2); D3[:, 0] = -H2[:, 0] * (1 - kx) * wm
H3 = H2 + D3
lu, ll = T["lip_up_line"], T["lip_lo_line"]
upv = np.unique(Fq[T["up_f"]]); lov = np.unique(Fq[T["lo_f"]])
xc = float(np.abs(H3[lu, 0]).max())
LL = H3[ll][np.argsort(H3[ll, 0])]
zl = np.interp(np.clip(H3[:, 0], -xc, xc), LL[:, 0], LL[:, 2])
prof = np.clip(1 - (H3[:, 0] / xc) ** 2, 0, 1)
wl = ss(zl - 0.30 * sp, zl - 0.02 * sp, H3[:, 2]) * ss(y_ear - 0.03, y_ear - 0.06, H3[:, 1])
wl[upv] = 0.0; wl[lu] = 0.0; wl[lov] = np.maximum(wl[lov], 1.0); wl[ll] = 1.0
wl[T["bag"]] *= 0.0
D4 = np.zeros_like(H3); D4[:, 2] = -P["LIP_PART"] * sp * prof * wl
H4 = H3 + D4
# ---- 3b. clean lip loops: each loop's height and depth replaced by an even polynomial fit in x (the hm08 contact line
# zig-zags), the first ring off each loop takes half the correction (no fold)
nbr = [set() for _ in range(NH)]
for f_ in Fq:
    for k in range(4):
        a, b = int(f_[k]), int(f_[(k + 1) % 4])
        if a != b:
            nbr[a].add(b); nbr[b].add(a)
D5 = np.zeros_like(H4)
for loop in (lu, ll):
    Q = H4[loop]; xx = Q[:, 0] / xc
    A_ = np.stack([np.ones_like(xx), xx ** 2, xx ** 4], 1)
    for ax_ in (1, 2):
        co = np.linalg.lstsq(A_, Q[:, ax_], rcond=None)[0]
        D5[loop, ax_] = A_ @ co - Q[:, ax_]
loopset = set(np.r_[lu, ll].tolist())
for v in list(loopset):
    for w_ in nbr[v]:
        if w_ not in loopset and w_ not in neck:
            D5[w_] = np.where(np.abs(D5[w_]) > 0, D5[w_], 0.5 * D5[v])
rep["lip_loop_smooth_max_sp"] = round(float(np.abs(D5).max() / sp), 4)
H4 = H4 + D5
DPV = D2 + D3 + D4 + D5                                  # per-vertex (index) displacements: rest -> final
assert np.linalg.norm(DPV[neck], axis=1).max() < 1e-9, "an edit moved the neck loop"
# ---- 3c. under-eye: the lower-orbit roll / hollow smoothed flat (house rule: flat under-eye; y only, zone faded,
# the lid margin rings 0-1 pinned) -- a per-vertex displacement, so the blink targets carry it
ring = T["ring"]
D7 = np.zeros_like(H4)
if P["UNDEREYE_SMOOTH"]:
    wz = np.zeros(NH)
    for k_, s_ in enumerate(("l", "r")):
        c_ = ball[s_][0]
        dx_ = np.abs(H4[:, 0] - c_[0]) / sp; dz_ = (c_[2] - H4[:, 2]) / sp
        w_ = ss(0.45, 0.30, dx_) * ss(0.02, 0.12, dz_) * ss(0.55, 0.40, dz_) * (H4[:, 1] < c_[1])
        rk = ring[k_][src] if ring.shape[1] == NH else ring[k_]
        w_[(rk >= 0) & (rk <= 1)] = 0.0
        wz = np.maximum(wz, w_)
    y_ = H4[:, 1].copy()
    for _ in range(P["UNDEREYE_SMOOTH"]):
        acc = np.zeros(NH); np.add.at(acc, _r, y_[_c]); acc /= _dg
        y_ = y_ + 0.5 * wz * (acc - y_)
    D7[:, 1] = y_ - H4[:, 1]
    rep["undereye_move_max_sp"] = round(float(np.abs(D7).max() / sp), 4)
H4 = H4 + D7
DPV = DPV + D7
# ---- 4. symmetrise
Hs = 0.5 * (H4 + H4[MIR] * np.array([-1, 1, 1]))
Hs[neck] = H[neck]                                       # exact MPFB neck loop (template identity)
rep["symmetrise_max_m"] = float(np.linalg.norm(Hs - H4, axis=1).max())
VBLf = Hs + (HBL1 + DPV - H4); VBRf = Hs + (HBR1 + DPV - H4)
mF = measure(Hs, ball)
rep["ratios_final"] = {k: v for k, v in mF.items() if k != "_z"}
rep["ratios_sheet"] = C.SHEET_RATIO
rep["ratios_plain_mpfb"] = {k: v for k, v in measure(HPL, {s: sphere_fit(Z["VPLAIN"][Z[g]]) for s, g in
                                                           (("l", "g_helper_l_eye"), ("r", "g_helper_r_eye"))}).items() if k != "_z"}


# ---- parts (teeth / tongue follow the same field + a smooth carry of the nearest head displacement)
kdh = cKDTree(H1[:nv0])
def carry(X):
    X1 = eye_field(X)
    d, j = kdh.query(X1, k=6)
    w = 1.0 / (d + 1e-4); w /= w.sum(1, keepdims=True)
    return X1 + (DPV[j] * w[..., None]).sum(1)


PARTS = {}
for k, (vi, F) in parts.items():
    rmp = -np.ones(len(Vb), np.int64); rmp[vi] = np.arange(len(vi))
    Xp = carry(Vall[vi]); Xp = 0.5 * (Xp + Xp[cKDTree(Xp).query(Xp * np.array([-1, 1, 1]))[1]] * np.array([-1, 1, 1]))
    PARTS[k] = (Xp, rmp[F])
# teeth set back so they read only as a hint between the parted lips
lip_front_y = float(Hs[lu, 1].min())
for k in ("upper-teeth", "lower-teeth"):
    Xp, F = PARTS[k]
    sh = max(0.0, (lip_front_y + 0.24 * sp) - Xp[:, 1].min())
    PARTS[k] = (Xp + np.array([0, sh, 0]), F)
# fangs: two small tapered, slightly curved cones; root hidden behind the upper lip, tip at the lower lip line
LUf = Hs[lu][np.argsort(Hs[lu, 0])]; LLf = Hs[ll][np.argsort(Hs[ll, 0])]
xcf = float(np.abs(LUf[:, 0]).max())
FV, FF = [], []
for sgn in (1, -1):
    x = sgn * P["FANG"]["x_sp"] * sp
    zu = float(np.interp(x, LUf[:, 0], LUf[:, 2])); zlw = float(np.interp(x, LLf[:, 0], LLf[:, 2]))
    yl = float(np.interp(x, LUf[:, 0], LUf[:, 1])) + P["FANG"]["back"] * sp
    root = np.array([x, yl, zu + 0.035 * sp]); tip = np.array([x - sgn * 0.006 * sp, yl - 0.006 * sp, max(zu - P["FANG"]["len"] * sp, zlw - 0.005 * sp)])
    n_ax, n_rg = 10, 6
    base = len(FV)
    for i in range(n_rg):
        t = i / (n_rg - 1)
        c = root + t * (tip - root) + np.array([0, -0.008 * sp * np.sin(np.pi * t), 0])
        r = P["FANG"]["r"] * sp * (1 - t) ** 0.8 + 1e-5
        for j in range(n_ax):
            a = 2 * np.pi * j / n_ax
            FV.append(c + np.array([r * np.cos(a), 0.6 * r * np.sin(a), 0]))
    FV.append(tip + np.array([0, 0, -0.002 * sp]))
    ti = len(FV) - 1
    for i in range(n_rg - 1):
        for j in range(n_ax):
            a, b = base + i * n_ax + j, base + i * n_ax + (j + 1) % n_ax
            FF.append([a, b, b + n_ax, a + n_ax])
    for j in range(n_ax):
        a, b = base + (n_rg - 1) * n_ax + j, base + (n_rg - 1) * n_ax + (j + 1) % n_ax
        FF.append([a, b, ti, ti])
FV = np.array(FV); FF = np.array(FF)
rep["fang"] = {"len_sp": round(float(np.linalg.norm(tip - root)) / sp, 3), "x_sp": round(float(abs(x)) / sp, 3)}

# ------------------------------------------------------------------ frame: the head7 glb f-frame scale (v8 join units)
bj = json.load(open(os.path.join(C.V8_WORK, "body.json")))
gk = float(bj["pose_to_s7"]["scale"])                    # MPFB metres -> sheet units in the v8 body
S = gk / 1.0458                                          # head7 f-frame units per metre (v8 head scale 1.0458 / head7)
Th = np.load(C.TOPO_FIT)["V"]
off = Th[neck].mean(0) - S * Hs[neck].mean(0); off[0] = 0.0
f = lambda X: S * X + off
ball_c = np.array([f(ball["l"][0]), f(ball["r"][0])]); ball_r = np.array([S * ball["l"][1]] * 2)
k_join = 0.5 * (0.256 / float(np.linalg.norm(ball_c[0] - ball_c[1])) +
                0.345 / (S * (mF["_z"]["eye"] - mF["_z"]["chin"])))   # predicted join scale (sheet u per f-unit)
rep["frame"] = {"S_f_per_m": round(S, 5), "offset": [round(float(v), 5) for v in off], "v8_body_gk": gk,
                "predicted_head_scale_in_join": round(float(k_join), 4),
                "head_vs_body_scale": round(float(k_join * S / gk), 4),
                "note": "z up, front -y, x = mirror plane; the join re-derives its own similarity from the sheet iris "
                        "spacing + eye->chin, so only the orientation and rough size of this frame matter"}
out = {"V": f(Hs), "Fq": Fq, "UVq": UVq, "P0": P0, "nv0": np.int32(nv0), "ball_c": ball_c, "ball_r": ball_r,
       "VBL": f(VBLf), "VBR": f(VBRf), "neck": neck, "MIR": MIR, "src_u": u[src],
       "FANG_V": f(FV), "FANG_F": FF}
for k in ("lip_up_line", "lip_lo_line", "bag", "up_f", "lo_f", "eye_up_l", "eye_lo_l", "eye_up_r", "eye_lo_r", "eye_corners",
          "pocket_l", "pocket_r", "ring"):
    out[k] = T[k]
for k, (Xp, F) in PARTS.items():
    nm = {"upper-teeth": "TU", "lower-teeth": "TL", "tongue": "TG"}[k]
    out[nm + "_V"] = f(Xp); out[nm + "_F"] = F
gl = rm[Z["g_lips"]]; out["lips_v"] = gl[gl >= 0]
out["ears_v"] = ears_v
np.savez_compressed(os.path.join(C.WORK, TAG + "_face_fit.npz"), **out)
rep["neck_loop_vs_mpfb_plain_m"] = round(float(np.linalg.norm(Hs[neck] - HPL[neck], axis=1).max()), 6)
rep["verts"] = int(NH); rep["quads"] = int(len(Fq))
json.dump(rep, open(os.path.join(C.WORK, TAG + "_face_fit.json"), "w"), indent=1, default=float)
print("BUILD", json.dumps({k: rep[k] for k in ("ratios_final", "ratios_sheet", "frame", "neck_loop_vs_mpfb_plain_m",
                                                   "symmetrise_max_m", "open_edges", "fang")}, default=float))
