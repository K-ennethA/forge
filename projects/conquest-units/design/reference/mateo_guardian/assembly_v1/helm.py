"""Guardian assembly v1, stage 2 (helm + glowing eyes): blender -b asm_stage1.blend --python helm.py -- <out.blend>

Procedural, fitted to the civilian head + hair COPIES (gd_head / gd_hair / gd_hair_cap, never moved):
  * a clearance field B(theta, z) around the head's vertical axis: max(skin + 2.5 mm, hair + 3 mm, lens + 1.5 mm),
    dilated and smoothed (so every shell clears the face and the hair it covers);
  * each piece = a footprint polygon in (theta, z) filled with a quad grid whose border verts are snapped onto the outline,
    mapped onto B + offset, closed with an inner layer and side walls (inkable solid shells);
  * layers: mask [B, B+2.5 mm] < plate / cheek guards / back band [B+3, B+7] < insets / gem settings < gems.
Objects: gd_helm (rigid helm, materials gd_helm_gold / _black / _inset / _gem / _turq / _ear_inner),
gd_helm_crest (turquoise feathers, HIS LEFT (+X) side only), gd_eyes (jade lenses, material guardian_eye_glow, emission
strength keyable on its Principled 'Emission Strength' input). Hair-copy faces completely inside the helm are deleted."""
import bpy, bmesh, sys, os, json, math
import numpy as np
from mathutils import Vector, Matrix

OUT = sys.argv[sys.argv.index("--") + 1]; HERE = os.path.dirname(os.path.abspath(OUT)); LOG = {}
SC = json.load(open(os.path.join(HERE, "sheet_colours.json")))
CY = -0.005                       # head axis (x = 0, y = CY), theta 0 = front (-y), + = his left (+x)
R0 = 0.11                         # metres per radian for the (u, z) parameter plane
rng = np.random.default_rng(3)

# ------------------------------------------------------------------ surface samples of skin and hair
def samples(names, n):
    P = []
    for nm in names:
        o = bpy.data.objects[nm]; me = o.data; me.calc_loop_triangles()
        V = np.array([v.co for v in me.vertices]); T = np.zeros(len(me.loop_triangles) * 3, np.int64); me.loop_triangles.foreach_get("vertices", T); T = T.reshape(-1, 3)
        A, B_, C = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]; ar = np.linalg.norm(np.cross(B_ - A, C - A), axis=1) / 2
        idx = rng.choice(len(T), n, p=ar / ar.sum()); r1 = np.sqrt(rng.random(n)); r2 = rng.random(n)
        P.append(A[idx] * (1 - r1)[:, None] + B_[idx] * (r1 * (1 - r2))[:, None] + C[idx] * (r1 * r2)[:, None]); P.append(V)
    return np.vstack(P)
PS = samples(["gd_head"], 400000); PH = samples(["gd_hair", "gd_hair_cap"], 250000)
TH0, DT, Z0, DZ = -180.0, 1.0, 1.26, 0.002
NT, NZ = 360, int((1.62 - Z0) / DZ)
def binmax(P):
    th = np.degrees(np.arctan2(P[:, 0], -(P[:, 1] - CY))); r = np.hypot(P[:, 0], P[:, 1] - CY)
    i = ((th - TH0) / DT).astype(int) % NT; j = ((P[:, 2] - Z0) / DZ).astype(int); ok = (j >= 0) & (j < NZ)
    G = np.zeros((NT, NZ)); np.maximum.at(G, (i[ok], j[ok]), r[ok]); return G
RS = binmax(PS); RH = binmax(PH)
def dil(G, kt, kz):
    O = G.copy()
    for a in range(-kt, kt + 1):
        for b in range(-kz, kz + 1):
            S = np.roll(G, a, 0)
            if b > 0: S = np.concatenate([S[:, b:], np.zeros((NT, b))], 1)
            elif b < 0: S = np.concatenate([np.zeros((NT, -b)), S[:, :b]], 1)
            O = np.maximum(O, S)
    return O
def gauss(G, st, sz):
    def k1(s):
        n = max(1, int(3 * s)); x = np.arange(-n, n + 1); w = np.exp(-x * x / (2 * s * s)); return x, w / w.sum()
    x, w = k1(st); O = sum(np.roll(G, int(a), 0) * ww for a, ww in zip(x, w))
    x, w = k1(sz); P_ = np.pad(O, ((0, 0), (len(x) // 2, len(x) // 2)), mode="edge")
    return sum(P_[:, int(a) + len(x) // 2: int(a) + len(x) // 2 + NZ] * ww for a, ww in zip(x, w))
RSd = dil(RS, 2, 1); RHd = dil(RH, 2, 1)
for it in range(6):       # holes in the skin field (sparse sampling): neighbour max
    E = RSd == 0
    if not E.any(): break
    RSd[E] = dil(RSd, 1, 1)[E]
def thz(th, z):
    return (((np.asarray(th) - TH0) / DT) % NT, (np.asarray(z) - Z0) / DZ)
def bil(G, th, z):
    fi, fj = thz(th, z); fi = np.atleast_1d(fi).astype(float); fj = np.clip(np.atleast_1d(fj).astype(float), 0, NZ - 1.001)
    i0 = np.floor(fi).astype(int) % NT; j0 = np.floor(fj).astype(int); a = fi - np.floor(fi); b = fj - j0
    i1 = (i0 + 1) % NT
    v = (G[i0, j0] * (1 - a) + G[i1, j0] * a) * (1 - b) + (G[i0, j0 + 1] * (1 - a) + G[i1, j0 + 1] * a) * b
    return v

# ------------------------------------------------------------------ design (theta deg, z m) on Mateo's own features
EYE = {"c": (31.5, 1.392), "hw": 20.0, "top": 0.0185, "bot": 0.0150, "slant": 0.00045}   # opening (smaller than his eyes)
def almond(cx, cz, hw, top, bot, slant, n=28, grow=0.0, sgn=1):
    pts = []
    for k in range(n + 1):
        u = -1 + 2 * k / n; h = (1 - u * u) ** 0.65
        pts.append((cx + sgn * u * (hw + grow * 180 / math.pi / R0), cz + (top + grow) * h + slant * u * hw))
    for k in range(n - 1, 0, -1):
        u = -1 + 2 * k / n; h = (1 - u * u) ** 0.75
        pts.append((cx + sgn * u * (hw + grow * 180 / math.pi / R0), cz - (bot + grow) * h + slant * u * hw))
    return pts
def eye_poly(sg, grow=0.0):
    cx, cz = EYE["c"]; return almond(sg * cx, cz, EYE["hw"], EYE["top"], EYE["bot"], EYE["slant"] * sg, grow=grow)
def mirror_half(half):      # half from theta 0 to +side (list of (th, z) going round), mirrored to a closed loop
    return half + [(-t, z) for t, z in reversed(half) if abs(t) > 1e-6]
MASK = mirror_half([(0, 1.441), (72, 1.441), (82, 1.418), (81, 1.378), (70, 1.352), (50, 1.344), (28, 1.346), (12, 1.352), (5, 1.360), (0, 1.364)][::-1])
PLATE = mirror_half([(0, 1.398), (6, 1.414), (13, 1.430), (55, 1.433), (75, 1.437), (89, 1.442), (89, 1.488), (72, 1.484),
                     (42, 1.480), (17, 1.484), (9, 1.494), (0, 1.506)])
INSET = [(14, 1.443), (50, 1.443), (56, 1.452), (52, 1.473), (16, 1.474), (12, 1.462)]
CHEEK = [(54, 1.433), (78, 1.438), (80, 1.414), (78, 1.382), (74, 1.366), (72, 1.336), (67, 1.306), (62, 1.290), (58, 1.300), (58, 1.338), (55, 1.356), (56, 1.398)]
CHEEK_IN = [(62, 1.421), (73, 1.424), (75, 1.404), (73, 1.388), (69, 1.374), (67, 1.346), (64, 1.322), (63, 1.318), (62, 1.350), (61, 1.390)]
def band_poly():
    top, bot = [], []
    for k in range(0, 41):
        t = 92 + (268 - 92) * k / 40; c = math.cos(math.radians(t - 180))
        zc = 1.411 + 0.034 * ((1 - c) / 2) ** 1.3; h = 0.0145 + 0.003 * ((1 - c) / 2)
        e = max(0.0, 1 - min(t - 92, 268 - t) / 12.0)          # ends tuck under the ear discs
        zc += 0.008 * e; h -= 0.0035 * e
        top.append((t, zc + h)); bot.append((t, zc - h))
    return top + bot[::-1]
BAND = band_poly()
FGEM = {"th": 0.0, "z": 1.466, "w": 0.033, "h": 0.047}
BGEM = {"th": 180.0, "z": 1.411, "w": 0.038, "h": 0.042}
DISC = {"th": 94.0, "z": 1.440, "r": 0.0360}
EAR = {"th": 47.0, "z": 1.477}
LENS_POLYS = [eye_poly(1, 0.0035), eye_poly(-1, 0.0035)]

# ------------------------------------------------------------------ point-in-polygon + snapping in the (u, z) plane
def to_uv(poly): return np.array([(math.radians(t) * R0, z) for t, z in poly])
def inside(P, poly):
    x, y = P[:, 0], P[:, 1]; c = np.zeros(len(P), bool); n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]; x2, y2 = poly[(i + 1) % n]
        m = ((y1 > y) != (y2 > y)) & (x < (x2 - x1) * (y - y1) / ((y2 - y1) + 1e-12) + x1); c ^= m
    return c
def nearest_on(P, polys):
    best = np.full(len(P), 9.0); out = P.copy()
    for poly in polys:
        n = len(poly)
        for i in range(n):
            a = poly[i]; b = poly[(i + 1) % n]; ab = b - a; t = np.clip(((P - a) @ ab) / max(ab @ ab, 1e-12), 0, 1)
            q = a + t[:, None] * ab; d = np.linalg.norm(P - q, axis=1); m = d < best; best[m] = d[m]; out[m] = q[m]
    return out

# ------------------------------------------------------------------ shell builder: footprint -> grid -> snapped -> mapped, solid
def shell(bm, outer, holes, fmap, thick_layers, mat, h=0.0019):
    """outer / holes: polygons in (u, z). fmap(u, z, layer) -> Vector (layer 0 = outer face, 1 = inner face)."""
    lo = outer.min(0) - h; hi = outer.max(0) + h
    nu = int((hi[0] - lo[0]) / h) + 2; nz = int((hi[1] - lo[1]) / h) + 2
    gu = lo[0] + np.arange(nu) * h; gz = lo[1] + np.arange(nz) * h
    CU, CZ = np.meshgrid(gu[:-1] + h / 2, gz[:-1] + h / 2, indexing="ij"); cc = np.stack([CU.ravel(), CZ.ravel()], 1)
    keep = inside(cc, outer)
    for hp in holes: keep &= ~inside(cc, hp)
    keep = keep.reshape(nu - 1, nz - 1)
    used = np.zeros((nu, nz), bool)
    for di in (0, 1):
        for dj in (0, 1): used[di:nu - 1 + di, dj:nz - 1 + dj] |= keep
    # border nodes: touching a kept and a non-kept cell
    kp = np.pad(keep, 1); bord = np.zeros((nu, nz), bool)
    for di in (0, 1):
        for dj in (0, 1):
            bord |= ~kp[di:nu + di, dj:nz + dj] & used
    NODE = np.stack(np.meshgrid(gu, gz, indexing="ij"), -1).astype(float)
    bi = np.argwhere(bord); NODE[bi[:, 0], bi[:, 1]] = nearest_on(NODE[bi[:, 0], bi[:, 1]], [outer] + list(holes))
    vid = {}
    def V(i, j, layer):
        k = (i, j, layer)
        if k not in vid: vid[k] = bm.verts.new(fmap(NODE[i, j, 0], NODE[i, j, 1], layer))
        return vid[k]
    faces = []
    for i, j in np.argwhere(keep):
        q = [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)]
        for layer, order in ((0, q), (1, q[::-1])):
            vs = [V(a, b, layer) for a, b in order]
            if len(set(vs)) < 3: continue
            try: f = bm.faces.new(vs); f.material_index = mat; faces.append(f)
            except ValueError: pass
    # side walls on the border edges of the kept region
    for i, j in np.argwhere(keep):
        for (a, b), (c, d), (ni, nj) in ((((i, j), (i + 1, j)), (0, 0), (i, j - 1)), (((i + 1, j), (i + 1, j + 1)), (0, 0), (i + 1, j)),
                                         (((i + 1, j + 1), (i, j + 1)), (0, 0), (i, j + 1)), (((i, j + 1), (i, j)), (0, 0), (i - 1, j))):
            if 0 <= ni < nu - 1 and 0 <= nj < nz - 1 and keep[ni, nj]: continue
            vs = [V(*a, 0), V(*b, 0), V(*b, 1), V(*a, 1)]
            vs = [v for k_, v in enumerate(vs) if v not in vs[:k_]]
            if len(vs) < 3: continue
            try: f = bm.faces.new(vs[::-1]); f.material_index = mat; faces.append(f)
            except ValueError: pass
    return faces

def radial_map(off_out, off_in, extra=None, G=None):
    def f(u, z, layer):
        th = math.degrees(u / R0); r = float(bil(BF if G is None else G, th, z)[0]) + (off_out if layer == 0 else off_in)
        if extra: r += extra(th, z) * (1 if layer == 0 else 0)
        t = math.radians(th); return Vector((r * math.sin(t), CY - r * math.cos(t), z))
    return f

# ------------------------------------------------------------------ the clearance field B
RLens = gauss(dil(RS, 3, 2), 1.5, 1.5) + 0.0018
lens_mask = np.zeros((NT, NZ), bool)
TT, ZZ = np.meshgrid(TH0 + (np.arange(NT) + 0.5) * DT, Z0 + (np.arange(NZ) + 0.5) * DZ, indexing="ij")
cgrid = np.stack([np.radians(TT.ravel()) * R0, ZZ.ravel()], 1)
for lp in LENS_POLYS: lens_mask |= inside(cgrid, to_uv(lp)).reshape(NT, NZ)
lens_mask = dil(lens_mask.astype(float), 3, 3) > 0
B0 = np.maximum(RSd + 0.0025, np.where(RHd > 0, RHd + 0.003, 0))
B0 = np.where(lens_mask, np.maximum(B0, RLens + 0.0015), B0)
B1 = np.maximum(gauss(B0, 3.0, 2.5), B0); BF = np.maximum(gauss(B1, 1.5, 1.5), B0)
# the hard gold shells (plate, cheek guards, band, discs, ears) ride a much smoother field over the hair: a wide max filter
# then a wide blur, never below the face field + 3 mm (so they sit over the mask edge)
BH = gauss(dil(B0, 7, 5), 4.0, 4.0); BH = np.maximum(BH, B0); BH = gauss(BH, 2.0, 2.0)
BP = np.maximum(BH, BF + 0.003); BP = np.maximum(gauss(BP, 1.5, 1.5), BF + 0.003)
BC = np.maximum(gauss(BF, 3.5, 3.5), BF - 0.0008); BC = gauss(BC, 1.5, 1.5)        # cheek guards: hug the face field
LOG["field_front_mm"] = {"z%.2f" % z: round(1000 * float(bil(BF, 0, z)[0]), 1) for z in (1.36, 1.40, 1.44, 1.48)}

bmh = bmesh.new()       # gd_helm
MATS = ["gd_helm_gold", "gd_helm_black", "gd_helm_inset", "gd_helm_gem", "gd_helm_turq", "gd_helm_ear_inner"]
GOLD, BLACK, INSET_M, GEM, TURQ, EARIN = range(6)
holes_eye = [to_uv(p) for p in (eye_poly(1), eye_poly(-1))]
BM = gauss(BF, 3.0, 3.0); BM = np.maximum(BM, BF - 0.0012); BM = np.maximum(gauss(BM, 1.2, 1.2), BF - 0.0014)   # smooth mask surface
shell(bmh, to_uv(MASK), holes_eye, radial_map(0.0025, 0.0, G=BM), None, BLACK)
shell(bmh, to_uv(PLATE), [], radial_map(0.0040, 0.0, G=BP), None, GOLD)
for sg in (1, -1):
    shell(bmh, to_uv([(sg * t, z) for t, z in INSET][::sg]), [], radial_map(0.0052, 0.0030, G=BP), None, INSET_M)
    shell(bmh, to_uv([(sg * t, z) for t, z in CHEEK][::sg]), [], radial_map(0.0052, 0.0026, G=BC), None, GOLD)
    shell(bmh, to_uv([(sg * t, z) for t, z in CHEEK_IN][::sg]), [], radial_map(0.0063, 0.0045, G=BC), None, INSET_M)
shell(bmh, to_uv(BAND), [], radial_map(0.0040, 0.0, G=BP), None, GOLD)

def frame_at(th, z, off, G=None):
    G = BP if G is None else G; t = math.radians(th); r = float(bil(G, th, z)[0]) + off
    n = Vector((math.sin(t), -math.cos(t), 0)); p = Vector((r * math.sin(t), CY - r * math.cos(t), z))
    # tilt n with the field's slope in z (surface normal)
    dz = 0.004; dr = float(bil(G, th, z + dz)[0] - bil(G, th, z - dz)[0]) / (2 * dz); n = (n - Vector((0, 0, dr))).normalized()
    tng = Vector((math.cos(t), math.sin(t), 0)); up = n.cross(tng).normalized()
    if up.z < 0: up = -up
    return p, n, tng, up
def gem(bm, p, n, tu, tv, w, h, depth, mat, nside=8, table=0.55):
    ring = []
    for k in range(nside):
        a = 2 * math.pi * k / nside + math.pi / 2
        ring.append((math.cos(a) * w / 2, math.sin(a) * h / 2))
    base = [bm.verts.new(p + tu * x + tv * y) for x, y in ring]
    gird = [bm.verts.new(p + tu * x + tv * y + n * depth * 0.45) for x, y in ring]
    tab = [bm.verts.new(p + tu * x * table + tv * y * table + n * depth) for x, y in ring]
    fs = []
    for k in range(nside):
        k2 = (k + 1) % nside
        fs.append(bm.faces.new((base[k], base[k2], gird[k2], gird[k]))); fs.append(bm.faces.new((gird[k], gird[k2], tab[k2], tab[k])))
    fs.append(bm.faces.new(tab)); fs.append(bm.faces.new(base[::-1]))
    for f in fs: f.material_index = mat; f.smooth = False
    return fs
# front gem + its gold setting (a diamond plate on the brow plate)
def diamond(cth, cz, w, hh):
    dth = math.degrees(w / 2 / R0)
    return [(cth, cz + hh / 2), (cth + dth * 0.55, cz + hh * 0.22), (cth + dth, cz), (cth + dth * 0.45, cz - hh * 0.30), (cth, cz - hh / 2),
            (cth - dth * 0.45, cz - hh * 0.30), (cth - dth, cz), (cth - dth * 0.55, cz + hh * 0.22)]
def oval(cth, cz, w, hh, n=16):
    dth = math.degrees(w / 2 / R0)
    return [(cth + dth * math.cos(2 * math.pi * k / n + math.pi / 2), cz + hh / 2 * math.sin(2 * math.pi * k / n + math.pi / 2)) for k in range(n)]
shell(bmh, to_uv(oval(FGEM["th"], FGEM["z"], FGEM["w"] * 1.42, FGEM["h"] * 1.30)), [], radial_map(0.0075, 0.0030, G=BP), None, GOLD)
p, n, tg, up = frame_at(FGEM["th"], FGEM["z"], 0.0070); gem(bmh, p, n, tg, up, FGEM["w"], FGEM["h"], 0.0085, GEM)
shell(bmh, to_uv(diamond(BGEM["th"], BGEM["z"], BGEM["w"] * 1.6, BGEM["h"] * 1.55)), [], radial_map(0.0056, 0.0030, G=BP), None, GOLD)
for sg in (1, -1):      # turquoise inset strips along the back band either side of the gem
    zc = BGEM["z"]; strip = [(180 + sg * 14, zc + 0.006), (180 + sg * 58, zc + 0.007), (180 + sg * 62, zc + 0.002), (180 + sg * 58, zc - 0.004), (180 + sg * 14, zc - 0.006), (180 + sg * 11, zc)]
    shell(bmh, to_uv(strip if sg > 0 else strip[::-1]), [], radial_map(0.0052, 0.0030, G=BP), None, INSET_M)
p, n, tg, up = frame_at(BGEM["th"], BGEM["z"], 0.0050); gem(bmh, p, n, tg, up, BGEM["w"], BGEM["h"], 0.0040, GEM, nside=4, table=0.5)
# ear discs (gold ring + turquoise dome + gold pin), both sides
def lathe(bm, p, n, prof, mat, seg=40):
    n = n.normalized(); a = n.cross(Vector((0, 0, 1))).normalized(); b = n.cross(a)
    rings = [[bm.verts.new(p + (a * math.cos(2 * math.pi * k / seg) + b * math.sin(2 * math.pi * k / seg)) * r + n * hgt) for k in range(seg)] for r, hgt in prof]
    for r0, r1 in zip(rings, rings[1:]):
        for k in range(seg):
            k2 = (k + 1) % seg; f = bm.faces.new((r0[k], r0[k2], r1[k2], r1[k])); f.material_index = mat; f.smooth = True
    return rings
def cap(bm, ring, centre, mat):
    c = bm.verts.new(centre); fs = []
    for k in range(len(ring)):
        try: fs.append(bm.faces.new((ring[k], ring[(k + 1) % len(ring)], c)))
        except ValueError: pass
    for f in fs: f.material_index = mat; f.smooth = True
DR = DISC["r"]
for sg in (1, -1):
    th = sg * DISC["th"]; p, n, tg, up = frame_at(th, DISC["z"], 0.0005)
    rg = lathe(bmh, p, n, [(DR * 0.40, 0.0), (DR, 0.0), (DR, 0.0045), (DR * 0.95, 0.0070), (DR * 0.80, 0.0070), (DR * 0.78, 0.0058)], GOLD)
    cap(bmh, rg[0][::-1], p, GOLD)
    tr_ = lathe(bmh, p, n, [(DR * 0.78, 0.0058), (DR * 0.66, 0.0066), (DR * 0.56, 0.0064)], TURQ)
    g2 = lathe(bmh, p, n, [(DR * 0.56, 0.0064), (DR * 0.54, 0.0084), (DR * 0.44, 0.0088), (DR * 0.40, 0.0078)], GOLD)
    dm = lathe(bmh, p, n, [(DR * 0.40, 0.0078), (DR * 0.36, 0.0102), (DR * 0.24, 0.0120), (DR * 0.10, 0.0128)], TURQ)
    cap(bmh, dm[-1], p + n * 0.0130, TURQ)
    pin = lathe(bmh, p + n * 0.0124, n, [(DR * 0.10, 0.0), (DR * 0.09, 0.0020)], GOLD, seg=16); cap(bmh, pin[-1], p + n * 0.0146, GOLD)
# jaguar ears (gold, dark inner ear), both sides
EARP = [(-0.033, 0.0), (0.031, 0.0), (0.035, 0.026), (0.030, 0.056), (0.018, 0.084), (0.006, 0.104), (-0.002, 0.100), (-0.014, 0.080),
        (-0.025, 0.050), (-0.032, 0.022)]
EARI = [(-0.020, 0.012), (0.019, 0.012), (0.022, 0.032), (0.016, 0.058), (0.006, 0.082), (-0.002, 0.079), (-0.011, 0.058), (-0.018, 0.032)]
for sg in (1, -1):
    th = sg * EAR["th"]; t = math.radians(th); rb = float(bil(BP, th, EAR["z"])[0]) + 0.0015
    base = Vector((rb * math.sin(t), CY - rb * math.cos(t), EAR["z"]))
    out = Vector((math.sin(t), -math.cos(t), 0)); tf = math.radians(th - sg * 40); N = Vector((math.sin(tf), -math.cos(tf), 0))
    UPv = (Vector((0, 0, 1)) + out * 0.16 - N * 0.10).normalized(); U = UPv.cross(N).normalized()
    if U.x * sg < 0: U = -U
    N = U.cross(UPv).normalized()
    if N.dot(Vector((math.sin(tf), -math.cos(tf), 0))) < 0: N = -N
    def emap(a, b, layer, off=0.0):
        cup = -0.008 * (1 - min(1.0, (a / 0.034) ** 2)) * min(1.0, b / 0.025)
        return base + U * a + UPv * b + N * (cup + off - (0.0080 if layer == 1 else 0.0))
    fs = shell(bmh, np.array(EARP), [], lambda a, b, layer: emap(a, b, layer), None, GOLD, h=0.0022)
    shell(bmh, np.array(EARI), [], lambda a, b, layer: emap(a, b, layer, 0.0012 if layer == 0 else -0.0004), None, EARIN, h=0.0018)

bmesh.ops.remove_doubles(bmh, verts=bmh.verts, dist=0.00015)
bmesh.ops.dissolve_degenerate(bmh, edges=bmh.edges, dist=0.00005)
bmesh.ops.recalc_face_normals(bmh, faces=bmh.faces)
me = bpy.data.meshes.new("gd_helm"); bmh.to_mesh(me); bmh.free()
def mat(name, hexc, rough, metal, emis=None, es=0.0):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name); m.use_nodes = True; p = m.node_tree.nodes["Principled BSDF"]
    def lin(h):
        c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]; return tuple((x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4) for x in c) + (1,)
    p.inputs["Base Color"].default_value = lin(hexc); p.inputs["Roughness"].default_value = rough; p.inputs["Metallic"].default_value = metal
    if emis: p.inputs["Emission Color"].default_value = lin(emis); p.inputs["Emission Strength"].default_value = es
    return m
HEXES = {"gd_helm_gold": (SC["gold"]["hex"], 0.45, 0.8), "gd_helm_black": ("#121516", 0.68, 0.0), "gd_helm_inset": ("#155A5C", 0.35, 0.3),
         "gd_helm_gem": ("#078C42", 0.15, 0.0), "gd_helm_turq": (SC["feather"]["hex"], 0.2, 0.2), "gd_helm_ear_inner": ("#2B170A", 0.8, 0.0)}
for nm in MATS:
    hx, ro, mt = HEXES[nm]; me.materials.append(mat(nm, hx, ro, mt, emis=hx if nm == "gd_helm_gem" else None, es=0.35))
helm = bpy.data.objects.new("gd_helm", me); bpy.context.scene.collection.objects.link(helm)
for p_ in me.polygons: p_.use_smooth = True
me.set_sharp_from_angle(angle=math.radians(38))

# ------------------------------------------------------------------ eyes (jade lenses under the mask openings)
bme = bmesh.new()
def lens_map(u, z, layer):
    th = math.degrees(u / R0); r = float(bil(RLens, th, z)[0]) - (0.0012 if layer == 1 else 0.0)
    r = min(r, float(bil(BF, th, z)[0]) - 0.0008 - (0.0012 if layer == 1 else 0.0))
    t = math.radians(th); return Vector((r * math.sin(t), CY - r * math.cos(t), z))
for lp in LENS_POLYS: shell(bme, to_uv(lp), [], lens_map, None, 0, h=0.0016)
bmesh.ops.remove_doubles(bme, verts=bme.verts, dist=0.0001); bmesh.ops.recalc_face_normals(bme, faces=bme.faces)
eme = bpy.data.meshes.new("gd_eyes"); bme.to_mesh(eme); bme.free()
eg = mat("guardian_eye_glow", "#07703A", 0.45, 0.0, emis="#00E06A", es=1.2); eme.materials.append(eg)
eyes = bpy.data.objects.new("gd_eyes", eme); bpy.context.scene.collection.objects.link(eyes)
for p_ in eme.polygons: p_.use_smooth = True

# ------------------------------------------------------------------ feather crest (HIS LEFT only, sweeping up and back)
bmf = bmesh.new(); uvf = bmf.loops.layers.uv.new("UVMap"); fsl = bmf.verts.layers.float.new("fshade")
thf = DISC["th"] + 6; t = math.radians(thf)
out = Vector((math.sin(t), -math.cos(t), 0)); back = Vector((math.cos(t), math.sin(t), 0))
pd, nd, _, _ = frame_at(DISC["th"], DISC["z"], 0.0035)
FE = [(-8, 0.098, 0.020), (9, 0.122, 0.022), (26, 0.140, 0.024), (43, 0.150, 0.025), (60, 0.148, 0.025), (77, 0.134, 0.023), (93, 0.112, 0.020)]
for k, (phi, L, wmax) in enumerate(FE):
    ph = math.radians(phi); D = (back * math.cos(ph) * 0.85 + Vector((0, 0, 1)) * math.sin(ph) + out * 0.50).normalized()
    root = pd + nd * 0.002 + D * 0.010 + back * 0.004
    NN0 = (out * 0.72 - back * 0.70).normalized()        # blades face half forward, half out (read in front AND side)
    W = D.cross(NN0).normalized(); NN = W.cross(D).normalized()
    if NN.dot(NN0) < 0: NN = -NN
    NS, NA = 18, 6; grid = []
    for i in range(NS + 1):
        s = i / NS; w = wmax * math.sin(math.pi * min(1.0, s ** 0.75)) ** 0.85
        w = max(w, 0.003 * (1 - s))
        bend = 0.016 * s * s + 0.0020 * k          # curls outward, feathers layered (no crossing)
        row = []
        for j in range(NA + 1):
            a = -1 + 2 * j / NA; rib = 0.0022 * (1 - abs(a)) * (1 - s)
            pf = root + D * (L * s) + back * (0.018 * s * s) + W * (a * w / 2) + NN * (rib + bend)
            va, vb = bmf.verts.new(pf), bmf.verts.new(pf - NN * 0.0016); va[fsl] = vb[fsl] = (1.0 if k % 2 == 0 else 0.68); row.append((va, vb))
        grid.append(row)
    for i in range(NS):
        for j in range(NA):
            for lay, rev in ((0, False), (1, True)):
                q = [grid[i][j][lay], grid[i][j + 1][lay], grid[i + 1][j + 1][lay], grid[i + 1][j][lay]]
                f = bmf.faces.new(q[::-1] if rev else q)
                for lp_, (ii, jj) in zip(f.loops, ([(i, j), (i, j + 1), (i + 1, j + 1), (i + 1, j)][::-1] if rev else [(i, j), (i, j + 1), (i + 1, j + 1), (i + 1, j)])):
                    lp_[uvf].uv = (jj / NA, ii / NS)
    for i in range(NS):     # side walls
        for j in (0, NA):
            bmf.faces.new((grid[i][j][0], grid[i + 1][j][0], grid[i + 1][j][1], grid[i][j][1]))
    for j in range(NA): bmf.faces.new((grid[0][j][0], grid[0][j][1], grid[0][j + 1][1], grid[0][j + 1][0])); bmf.faces.new((grid[NS][j][0], grid[NS][j + 1][0], grid[NS][j + 1][1], grid[NS][j][1]))
bmesh.ops.remove_doubles(bmf, verts=bmf.verts, dist=0.00005); bmesh.ops.dissolve_degenerate(bmf, edges=bmf.edges, dist=0.00002); bmesh.ops.recalc_face_normals(bmf, faces=bmf.faces)
fme = bpy.data.meshes.new("gd_helm_crest"); bmf.to_mesh(fme); bmf.free()
fm = bpy.data.materials.new("gd_feather"); fm.use_nodes = True; N_ = fm.node_tree.nodes; L_ = fm.node_tree.links; pr = N_["Principled BSDF"]
uvn = N_.new("ShaderNodeUVMap"); sep = N_.new("ShaderNodeSeparateXYZ"); L_.new(uvn.outputs[0], sep.inputs[0])
ramp = N_.new("ShaderNodeValToRGB"); L_.new(sep.outputs[1], ramp.inputs[0])
def lin3(h): c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]; return tuple((x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4) for x in c) + (1,)
ramp.color_ramp.elements[0].color = lin3("#063A38"); ramp.color_ramp.elements[1].color = lin3("#1FB3A0"); ramp.color_ramp.elements.new(0.40).color = lin3("#0E7F75")
# per-feather shade (alternate feathers darker) and a darker midrib, via UV x (rib) and the feather attribute
rib = N_.new("ShaderNodeMath"); rib.operation = "PINGPONG"; L_.new(sep.outputs[0], rib.inputs[0]); rib.inputs[1].default_value = 0.5
rb2 = N_.new("ShaderNodeMapRange"); L_.new(rib.outputs[0], rb2.inputs[0]); rb2.inputs[1].default_value = 0.40; rb2.inputs[2].default_value = 0.50; rb2.inputs[3].default_value = 1.0; rb2.inputs[4].default_value = 0.6
at = N_.new("ShaderNodeAttribute"); at.attribute_name = "fshade"
mix = N_.new("ShaderNodeMix"); mix.data_type = "RGBA"; mix.blend_type = "MULTIPLY"; mix.inputs["Factor"].default_value = 1.0
L_.new(ramp.outputs[0], mix.inputs[6])
mul = N_.new("ShaderNodeMath"); mul.operation = "MULTIPLY"; L_.new(rb2.outputs[0], mul.inputs[0]); L_.new(at.outputs["Fac"], mul.inputs[1])
comb = N_.new("ShaderNodeCombineColor"); [L_.new(mul.outputs[0], comb.inputs[i]) for i in range(3)]; L_.new(comb.outputs[0], mix.inputs[7])
L_.new(mix.outputs[2], pr.inputs["Base Color"]); pr.inputs["Roughness"].default_value = 0.40
fme.materials.append(fm)
crest = bpy.data.objects.new("gd_helm_crest", fme); bpy.context.scene.collection.objects.link(crest)
for p_ in fme.polygons: p_.use_smooth = True
fme.set_sharp_from_angle(angle=math.radians(50))

# ------------------------------------------------------------------ hair-copy faces completely hidden inside the helm
cov = np.zeros((NT, NZ), bool)
for poly in [MASK, PLATE, BAND] + [[(sg * t, z) for t, z in CHEEK] for sg in (1, -1)]:
    cov |= inside(cgrid, to_uv(poly)).reshape(NT, NZ)
hair = bpy.data.objects["gd_hair"]; hb = bmesh.new(); hb.from_mesh(hair.data)
def hidden(v):
    th = math.degrees(math.atan2(v.co.x, -(v.co.y - CY))); fi, fj = thz(th, v.co.z); i = int(fi) % NT; j = int(fj)
    if not (0 <= j < NZ) or not cov[i, j]: return False
    return math.hypot(v.co.x, v.co.y - CY) < float(bil(BF, th, v.co.z)[0])
hid = {v: hidden(v) for v in hb.verts}
dead = [f for f in hb.faces if all(hid[v] for v in f.verts)]
bmesh.ops.delete(hb, geom=dead, context="FACES"); bmesh.ops.delete(hb, geom=[v for v in hb.verts if not v.link_faces], context="VERTS")
hb.to_mesh(hair.data); hb.free(); hair.data.update(); LOG["hair_faces_deleted_hidden"] = len(dead)

LOG["objects"] = {o.name: [len(o.data.vertices), len(o.data.polygons)] for o in (helm, eyes, crest)}
json.dump(LOG, open(os.path.join(HERE, "log_helm.json"), "w"), indent=1); print("HELM", json.dumps(LOG))
bpy.ops.wm.save_as_mainfile(filepath=OUT, compress=True)
