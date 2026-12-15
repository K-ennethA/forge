# vampwarrior face v3 step 3 (service venv): the AUTHORED feature paint (house way: clean analytic strokes on the hm08 UVs,
# nothing baked from any source head). Every feature is defined in the face plane (front x / z, pupil spacing = 1) from the
# FINAL geometry: the visible eye aperture (front z-buffer of the skin vs the eyeball), the lip loops, the ball centres.
#   python vampwarrior_face_paint.py <tag>
# -> work/<tag>_albedo.png (2048, skin + liner / upper lash band + wing, thin lower liner, lid shade + crease, brows, lips,
#    nostril shade), work/<tag>_eye.png (eyeball: sclera, red iris, limbal ring, pupil, highlight), work/<tag>_paint.json
import os, sys, json
import numpy as np
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vampwarrior_face_cfg as C
import vampwarrior_face_lib as L

TAG = sys.argv[1]
SIZE = 2048
Z = np.load(os.path.join(C.WORK, TAG + "_face_fit.npz"))
V, Fq, UVq = Z["V"], Z["Fq"], Z["UVq"]
nv0 = int(Z["nv0"])
bc, br = Z["ball_c"], Z["ball_r"]
sp = float(abs(bc[0][0] - bc[1][0]))
ss = L.ss
COL = {   # sRGB; skin = the sheet swatch; the rest sampled from the face panel and lifted by swatch / panel skin (x1.33)
    "skin": (176, 164, 156), "liner": (34, 26, 28), "liner_lo": (92, 58, 60), "lidshade": (150, 134, 134),
    "crease": (122, 106, 106), "brow": (66, 58, 58), "lip_up": (124, 94, 96), "lip_lo": (152, 120, 116),
    "lip_in": (92, 62, 64), "nostril": (118, 100, 98), "socket": (40, 30, 32)}
COLf = {k: np.array(v, float) / 255.0 for k, v in COL.items()}

tri, fid = L.quads_to_tris(Fq)
corner_of = {}
UVt = np.zeros((len(tri), 3, 2))
for t, (f, tr) in enumerate(zip(fid, tri)):
    q = list(Fq[f])
    UVt[t] = [UVq[f][q.index(v)] for v in tr]
TI, BA = L.raster_uv(UVt, SIZE)
cov = TI >= 0
ti = TI[cov]; ba = BA[cov].astype(float)
N = L.vnormals(V, tri)
X = (V[tri[ti]] * ba[:, :, None]).sum(1)
NX = (N[tri[ti]] * ba[:, :, None]).sum(1); NX /= np.linalg.norm(NX, axis=1, keepdims=True) + 1e-12
FID = fid[ti]
print("raster", int(cov.sum()), "texels", flush=True)

img = np.tile(COLf["skin"], (len(X), 1))


def mix(m, col, a=1.0):
    m = np.clip(np.asarray(m, float) * a, 0, 1)[:, None]
    img[:] = img * (1 - m) + COLf[col] * m if isinstance(col, str) else img * (1 - m) + np.asarray(col) * m


# ---------------------------------------------------------------- the visible aperture (left eye; mirrored)
c, R = bc[0], float(br[0])
ap = L.aperture(V, tri[(tri < nv0).all(1)], c, R, sp)
ok = ~np.isnan(ap["top"])
xs, top, bot = ap["xs"][ok], ap["top"][ok], ap["bot"][ok]
xi, xo = float(xs.min()), float(xs.max())                # inner (toward the nose) / outer corner x (left eye: + x)
if c[0] < 0:
    raise SystemExit("ball_c[0] must be the +x eye")
zi = 0.5 * (top[0] + bot[0]); zo = 0.5 * (top[-1] + bot[-1])
ax = np.abs(X[:, 0]); xz = X[:, 2]
front = (NX[:, 1] < -0.15) & (X[:, 1] < c[1] + 0.6 * R)
s_eye = (ax - xi) / (xo - xi)
inx = (ax >= xi) & (ax <= xo)
U = np.interp(ax, xs, top); Lw = np.interp(ax, xs, bot)
d_up = (xz - U) / sp; d_lo = (Lw - xz) / sp
near_eye = front & (np.abs(xz - c[2]) < 0.45 * sp) & (ax > xi - 0.08 * sp) & (ax < xo + 0.2 * sp)
# lid shade (soft, above the lash band; stronger outward) + a faint crease line
t_up = 0.016 + 0.024 * ss(0.0, 0.55, s_eye) - 0.006 * ss(0.88, 1.0, s_eye)
ws = ss(-0.05, 0.25, s_eye) * ss(1.25, 1.0, s_eye)
img_m = near_eye & (s_eye > -0.1) & (s_eye < 1.15)
shade = ss(0.16, 0.06, d_up) * ss(-0.01, 0.02, d_up) * ws
mix(img_m * shade, "lidshade", 0.85)
crease = np.exp(-((d_up - (0.085 + 0.012 * s_eye)) / 0.006) ** 2) * ss(0.12, 0.3, s_eye) * ss(1.05, 0.9, s_eye)
mix(img_m * crease, "crease", 0.45)
# upper lash band: from just inside the rim (hidden lid skin too) up to t_up, edge-softened
band = inx & near_eye & (d_up > -0.004) & (d_up < t_up) & (NX[:, 1] < -0.35)
soft = ss(t_up, t_up - 0.004, d_up)
mix(band * soft, "liner")
# wing: a tapered flick from the outer corner, outward and up
A = np.array([xo - 0.04 * sp, zo + 0.016 * sp]); Bw = np.array([xo + 0.13 * sp, zo + 0.065 * sp])
Pq = np.stack([ax, xz], 1)
tt = np.clip(((Pq - A) @ (Bw - A)) / ((Bw - A) @ (Bw - A)), 0, 1)
dw = np.linalg.norm(Pq - (A + tt[:, None] * (Bw - A)), axis=1) / sp
rw = 0.026 * (1 - tt) ** 1.1 + 0.0015
mix(near_eye * ss(rw, rw - 0.004, dw), "liner")
# thin lower liner: the outer 60 %, joining the wing
t_lo = 0.007 * ss(0.3, 0.65, s_eye)
lo_band = inx & near_eye & (d_lo > -0.012) & (d_lo < t_lo) & (s_eye > 0.3)
mix(lo_band * ss(t_lo, t_lo - 0.003, d_lo), "liner_lo")
# skin inside the socket behind the ball (never visible; dark so a gap never reads as skin)
sock = (X[:, 1] > c[1] + 0.25 * R) & (np.linalg.norm(np.stack([ax - c[0], X[:, 1] - c[1], xz - c[2]], 1), axis=1) < 1.05 * R)
mix(sock * 1.0, "socket")
# ---------------------------------------------------------------- brows (eye-local: dx outward from the pupil, dz up)
BP = np.array([(-0.29, 0.175), (-0.14, 0.225), (0.02, 0.28), (0.15, 0.322), (0.25, 0.335), (0.32, 0.31)])
BW = np.array([0.034, 0.034, 0.030, 0.023, 0.014, 0.003])
P2 = np.stack([(ax - c[0]) / sp, (xz - c[2]) / sp], 1)
best_d = np.full(len(X), 9.0); best_r = np.zeros(len(X)); best_end = np.zeros(len(X), bool)
for k in range(len(BP) - 1):
    a_, b_ = BP[k], BP[k + 1]
    t_ = ((P2 - a_) @ (b_ - a_)) / ((b_ - a_) @ (b_ - a_))
    tc = np.clip(t_, 0, 1)
    d_ = np.linalg.norm(P2 - (a_ + tc[:, None] * (b_ - a_)), axis=1)
    r_ = BW[k] + tc * (BW[k + 1] - BW[k])
    better = d_ - r_ < best_d - best_r
    best_d = np.where(better, d_, best_d); best_r = np.where(better, r_, best_r)
    if k == 0:
        best_end = np.where(better, t_ < 0, best_end)
brow_front = (NX[:, 1] < -0.2) & (X[:, 1] < c[1] + 0.2 * R)
inner_cap = ss(BP[0][0] - 0.004, BP[0][0] + 0.006, P2[:, 0])     # a squared inner end
mix(brow_front * ss(best_r, best_r - 0.006, best_d) * inner_cap, "brow")
# ---------------------------------------------------------------- lips
lu, ll = Z["lip_up_line"], Z["lip_lo_line"]
LU = V[lu][np.argsort(V[lu, 0])]; LLn = V[ll][np.argsort(V[ll, 0])]
xc = float(np.abs(LU[:, 0]).max())
xq = X[:, 0]
inm = np.abs(xq) < xc
zu0 = np.interp(xq, LU[:, 0], LU[:, 2]); zl0 = np.interp(xq, LLn[:, 0], LLn[:, 2])
yfront_up = np.interp(xq, LU[:, 0], LU[:, 1])
q = np.clip(1 - (xq / xc) ** 2, 0, 1)
hu = 0.068 * sp * q ** 0.7 * (1 - 0.22 * np.exp(-(xq / (0.06 * sp)) ** 2))
hl = 0.085 * sp * q ** 0.5
mouth_front = (NX[:, 1] < 0.3)
upm = inm & (xz > zu0 - 0.03 * sp) & (xz < zu0 + hu) & mouth_front
lom = inm & (xz < zl0 + 0.03 * sp) & (xz > zl0 - hl) & mouth_front
mix(upm * ss(zu0 + hu, zu0 + hu - 0.008 * sp, xz) * ss(xc, xc - 0.04 * sp, np.abs(xq)), "lip_up")
mix(lom * ss(zl0 - hl, zl0 - hl + 0.010 * sp, xz) * ss(xc, xc - 0.05 * sp, np.abs(xq)), "lip_lo")
# lip inner surfaces (rolled in behind the lip front) darker
upf = np.isin(FID, Z["up_f"]); lof = np.isin(FID, Z["lo_f"])
zmid = 0.5 * (zu0 + zl0)
inner = (upf | lof) & (X[:, 1] > yfront_up + 0.03 * sp) & inm & (np.abs(xz - zmid) < 0.07 * sp)
mix(inner * 1.0, "lip_in")
# ---------------------------------------------------------------- nostril shade
nz = np.array([v for v in V[:nv0] if abs(v[0]) < 0.004])
mzv = float(LU[:, 2].mean())
nose_cand = nz[(nz[:, 2] > mzv + 0.05 * sp) & (nz[:, 2] < c[2])]
ntip = nose_cand[np.argmin(nose_cand[:, 1])]
nos = (np.abs(xq) < 0.16 * sp) & (xz < ntip[2] + 0.02 * sp) & (xz > ntip[2] - 0.12 * sp) & (NX[:, 2] < -0.35)
pass                                                         # (nostril shade dropped: Codex review 1)

# ---------------------------------------------------------------- write
out = np.zeros((SIZE, SIZE, 3), float); out[cov] = img
out = L.fill_empty(out, cov)
Image.fromarray(np.clip(out * 255 + 0.5, 0, 255).astype(np.uint8)).save(os.path.join(C.WORK, TAG + "_albedo.png"))

# ---------------------------------------------------------------- eyeball texture: u = azimuth about the gaze axis, v = 1 - polar/pi
EW, EH = 1024, 512
th = (np.arange(EH) + 0.5) / EH * 180.0                    # polar angle from the front pole (deg), row 0 = the pole
ph = (np.arange(EW) + 0.5) / EW * 360.0                    # azimuth: 0 = +x (screen right), 90 = up
PH, TH = np.meshgrid(ph, th)
IRIS, PUP, LIMB = 19.5, 7.5, 2.2
ecol = np.tile(np.array([214, 205, 199], float) / 255, (EH, EW, 1))
ecol *= (1 - 0.10 * ss(40, 90, TH))[..., None]             # sclera darkens toward the rim
up = np.sin(np.radians(PH)) * (TH / IRIS)                 # + = upper iris
iris_c = np.array([150, 62, 66]) / 255; iris_d = np.array([92, 34, 40]) / 255; iris_l = np.array([182, 84, 82]) / 255
ir = np.clip(TH / IRIS, 0, 1)
icol = iris_c[None, None] * (1 - ss(0.0, 0.8, up))[..., None] + iris_d[None, None] * ss(0.0, 0.8, up)[..., None]
icol = icol * (1 - ss(-0.1, -0.8, up))[..., None] + iris_l[None, None] * ss(-0.1, -0.8, up)[..., None]
icol *= (0.92 + 0.08 * np.cos(np.radians(PH * 24)))[..., None] * (1 - 0.0 * ir)[..., None]   # faint radial fibres
m_iris = ss(IRIS + 0.6, IRIS - 0.6, TH)
ecol = ecol * (1 - m_iris[..., None]) + icol * m_iris[..., None]
m_limb = ss(IRIS - LIMB - 0.8, IRIS - LIMB + 0.4, TH) * m_iris
ecol = ecol * (1 - 0.55 * m_limb[..., None]) + np.array([60, 20, 26]) / 255 * 0.55 * m_limb[..., None]
m_pup = ss(PUP + 0.5, PUP - 0.5, TH)
ecol = ecol * (1 - m_pup[..., None]) + np.array([30, 14, 18]) / 255 * m_pup[..., None]
# highlight dot (up-outer of the screen; the same on both eyes)
hx, hz = np.cos(np.radians(55)) * 10.5, np.sin(np.radians(55)) * 10.5
ex = TH * np.cos(np.radians(PH)); ez = TH * np.sin(np.radians(PH))
m_hi = ss(2.6, 1.9, np.hypot(ex - hx, ez - hz))
ecol = ecol * (1 - m_hi[..., None]) + np.array([250, 244, 240]) / 255 * m_hi[..., None]
Image.fromarray(np.clip(ecol * 255 + 0.5, 0, 255).astype(np.uint8)).save(os.path.join(C.WORK, TAG + "_eye.png"))
rep = {"aperture_sp": {"w": round(ap["w_sp"], 3), "h_pupil": round(ap["h_pupil_sp"], 3)}, "sheet": {"w": 0.49, "h": 0.17},
       "iris_deg": IRIS, "pupil_deg": PUP, "colours": COL, "texels": int(cov.sum())}
json.dump(rep, open(os.path.join(C.WORK, TAG + "_paint.json"), "w"), indent=1)
print("PAINT", json.dumps(rep["aperture_sp"]))
