"""Mortis parametric parts (pure numpy, deterministic): the closed pieces that ride on / around the robe SDF shell.

Copied from firefly_parts.py (Part, open_edges, lathe, orient_outward, torus, frame_from_axis, ell_point) plus the
unit's own generators. Every generator returns V (n,3) float, F list of vertex-index lists (tris / quads), R list of
per-face region names; every piece is a CLOSED solid (0 open edges).

    mirror_x       the -X twin of a +X part (x negated, faces reversed): the rest pose is mirror-symmetric by construction
    tube           tapered closed tube along a polyline (pole caps): wisp ribbons
    box            oriented cuboid: rune strokes, book spine bits
    grid_solid     closed solid between a TOP and a BOTTOM vertex grid (same topology): page blocks, cover boards
    faceted_slab   the grave slab: rocky rings of N facets, every ring's radius jitter mirror-symmetric (hash of |i|)
    hand_prims     SDF primitive list of a hand (human: fleshy fingers + palm; bony: separate metacarpals, knuckle
                   spheres, phalanx rods) at a wrist frame, for the build's per-part SDF grids
"""
import math
import numpy as np


def unit(v):
    v = np.asarray(v, float)
    return v / max(np.linalg.norm(v), 1e-12)


def frame_from_axis(axis, up_hint=(0.0, 0.0, 1.0)):
    """-> (a, u, v): a = axis, u = the up_hint made perpendicular (the local 'up' of an oval), v = a x u."""
    a = unit(axis)
    u = np.asarray(up_hint, float) - a * float(np.dot(up_hint, a))
    if np.linalg.norm(u) < 1e-6:
        u = np.cross(a, [1.0, 0.0, 0.0])
    u = unit(u)
    return a, u, np.cross(a, u)


class Part:
    def __init__(self, name, V, F, R, bone=None):
        self.name = name
        self.V = np.asarray(V, float)
        self.F = [list(map(int, f)) for f in F]
        self.R = list(R)
        self.bone = bone
        assert len(self.F) == len(self.R), name

    def tris(self):
        return int(sum(len(f) - 2 for f in self.F))


def open_edges(F):
    cnt = {}
    for f in F:
        for i in range(len(f)):
            e = (min(f[i], f[(i + 1) % len(f)]), max(f[i], f[(i + 1) % len(f)]))
            cnt[e] = cnt.get(e, 0) + 1
    return int(sum(1 for c in cnt.values() if c == 1))


def mirror_x(V, F):
    V = np.asarray(V, float) * np.array([-1.0, 1.0, 1.0])
    return V, [list(f)[::-1] for f in F]


def orient_outward(V, F, inside_pt):
    """Flip the whole face list if the signed volume about inside_pt is negative (the path ran the other way)."""
    vol = 0.0
    for f in F:
        p0 = V[f[0]] - inside_pt
        for i in range(1, len(f) - 1):
            vol += np.dot(p0, np.cross(V[f[i]] - inside_pt, V[f[i + 1]] - inside_pt))
    return F if vol >= 0 else [f[::-1] for f in F]


def lathe(profile, seg_regions, n, centre, axis, up_hint=(0, 0, 1), su=1.0, sv=1.0, rmod=None, phase=0.0):
    """profile: [(r, h), ...] path; an end with r == 0 becomes a pole. seg_regions: region per profile segment.
    su / sv scale the radius along the local up (u) / side (v) axes (oval). rmod(k, theta) -> radius multiplier."""
    a, u, v = frame_from_axis(axis, up_hint)
    c = np.asarray(centre, float)
    th = phase + 2 * math.pi * np.arange(n) / n
    V, F, R, rings = [], [], [], []
    for k, (r, h) in enumerate(profile):
        if r <= 1e-9:
            rings.append([len(V)]); V.append(c + a * h)
            continue
        idx = []
        for t in th:
            m = rmod(k, t) if rmod is not None else 1.0
            idx.append(len(V))
            V.append(c + a * h + r * m * (math.cos(t) * su * u + math.sin(t) * sv * v))
        rings.append(idx)
    for k in range(len(profile) - 1):
        A, B = rings[k], rings[k + 1]
        reg = seg_regions[k]
        if len(A) == 1 and len(B) == 1:
            continue
        if len(A) == 1:
            for i in range(n):
                F.append([A[0], B[(i + 1) % n], B[i]]); R.append(reg)
        elif len(B) == 1:
            for i in range(n):
                F.append([A[i], A[(i + 1) % n], B[0]]); R.append(reg)
        else:
            for i in range(n):
                F.append([A[i], A[(i + 1) % n], B[(i + 1) % n], B[i]]); R.append(reg)
    V = np.array(V)
    F = orient_outward(V, F, c + a * np.mean([p[1] for p in profile]))
    return V, F, R


def torus(R0, r, n_major, n_minor, centre, axis, up_hint=(0, 0, 1), su=1.0, sv=1.0, region="rim"):
    a, u, v = frame_from_axis(axis, up_hint)
    c = np.asarray(centre, float)
    V, F = [], []
    for i in range(n_major):
        t = 2 * math.pi * i / n_major
        radial = unit(math.cos(t) * su * u + math.sin(t) * sv * v)
        ring_c = c + R0 * (math.cos(t) * su * u + math.sin(t) * sv * v)
        for j in range(n_minor):
            p = 2 * math.pi * j / n_minor
            V.append(ring_c + r * (math.cos(p) * radial + math.sin(p) * a))
    for i in range(n_major):
        for j in range(n_minor):
            i1, j1 = (i + 1) % n_major, (j + 1) % n_minor
            F.append([i * n_minor + j, i1 * n_minor + j, i1 * n_minor + j1, i * n_minor + j1])
    V = np.array(V)
    f0 = F[0]
    nrm = np.cross(V[f0[1]] - V[f0[0]], V[f0[2]] - V[f0[0]])
    tube_c = c + R0 * (su * u)
    if np.dot(nrm, V[f0[0]] - tube_c) < 0:
        F = [f[::-1] for f in F]
    return V, F, [region] * len(F)


def ell_point(c, radii, d):
    """Ray from the ellipsoid centre along d -> the surface point and its outward normal."""
    d = unit(d)
    r = np.asarray(radii, float)
    lam = 1.0 / math.sqrt(float(np.sum((d / r) ** 2)))
    p = np.asarray(c, float) + lam * d
    n = unit((p - c) / (r * r))
    return p, n


# --------------------------------------------------------------------------- tube (wisps)
def tube(C, radii, nseg, region):
    """Closed tapered tube along the polyline C (n,3) with per-point radii; pole caps at both ends (rotation-minimising
    frames, so the ribbon does not twist). Returns V, F, R."""
    C = np.asarray(C, float)
    radii = np.asarray(radii, float)
    T = np.gradient(C, axis=0)
    T = np.array([unit(t) for t in T])
    n0 = np.cross(T[0], [0.0, 0.0, 1.0])
    if np.linalg.norm(n0) < 1e-6:
        n0 = np.cross(T[0], [1.0, 0.0, 0.0])
    N = [unit(n0)]
    for i in range(1, len(C)):                       # double-reflection-free parallel transport (projection)
        n = N[-1] - T[i] * float(np.dot(N[-1], T[i]))
        N.append(unit(n))
    N = np.array(N)
    B = np.cross(T, N)
    V, F, rings = [], [], []
    V.append(C[0] - T[0] * radii[0] * 0.6)
    for i in range(len(C)):
        ids = []
        for k in range(nseg):
            t = 2 * math.pi * k / nseg
            ids.append(len(V)); V.append(C[i] + radii[i] * (math.cos(t) * N[i] + math.sin(t) * B[i]))
        rings.append(ids)
    tip = len(V); V.append(C[-1] + T[-1] * max(radii[-1], 1e-4) * 0.6)
    for k in range(nseg):
        F.append([0, rings[0][(k + 1) % nseg], rings[0][k]])
    for a_, b_ in zip(rings[:-1], rings[1:]):
        for k in range(nseg):
            F.append([a_[k], a_[(k + 1) % nseg], b_[(k + 1) % nseg], b_[k]])
    for k in range(nseg):
        F.append([rings[-1][k], rings[-1][(k + 1) % nseg], tip])
    V = np.array(V)
    Fo = []
    for f in F:                                      # every face away from its nearest centreline point
        q = V[f]
        nrm = np.cross(q[1] - q[0], q[2] - q[0])
        j = int(np.argmin(np.linalg.norm(C - q.mean(0), axis=1)))
        Fo.append(f if np.dot(nrm, q.mean(0) - C[j]) >= 0 else f[::-1])
    return V, Fo, [region] * len(Fo)


# --------------------------------------------------------------------------- box
def box(centre, axes, half, region):
    """Oriented cuboid: axes = 3 world vectors (rows), half = half extents along them."""
    c = np.asarray(centre, float)
    A = np.asarray(axes, float)
    h = np.asarray(half, float)
    V = []
    for sx in (-1, 1):
        for sy in (-1, 1):
            for sz in (-1, 1):
                V.append(c + sx * h[0] * A[0] + sy * h[1] * A[1] + sz * h[2] * A[2])
    V = np.array(V)
    idx = lambda sx, sy, sz: (sx > 0) * 4 + (sy > 0) * 2 + (sz > 0)
    F = [[idx(-1, -1, -1), idx(-1, -1, 1), idx(-1, 1, 1), idx(-1, 1, -1)],
         [idx(1, -1, -1), idx(1, 1, -1), idx(1, 1, 1), idx(1, -1, 1)],
         [idx(-1, -1, -1), idx(1, -1, -1), idx(1, -1, 1), idx(-1, -1, 1)],
         [idx(-1, 1, -1), idx(-1, 1, 1), idx(1, 1, 1), idx(1, 1, -1)],
         [idx(-1, -1, -1), idx(-1, 1, -1), idx(1, 1, -1), idx(1, -1, -1)],
         [idx(-1, -1, 1), idx(1, -1, 1), idx(1, 1, 1), idx(-1, 1, 1)]]
    F = orient_outward(V, F, c)
    return V, F, [region] * 6


# --------------------------------------------------------------------------- grid solid (book pages / covers)
def grid_solid(TOP, BOT, top_region, bot_region, side_region):
    """Closed solid between two (nu+1, nv+1, 3) vertex grids of the same topology. top_region(i, j) -> region of the top
    quad (i, j). The side walls connect the two grids' boundary loops. Returns V, F, R (faces oriented outward)."""
    TOP = np.asarray(TOP, float); BOT = np.asarray(BOT, float)
    nu, nv = TOP.shape[0] - 1, TOP.shape[1] - 1
    n_g = (nu + 1) * (nv + 1)
    V = np.vstack([TOP.reshape(-1, 3), BOT.reshape(-1, 3)])
    gid = lambda i, j: i * (nv + 1) + j
    F, R = [], []
    for i in range(nu):
        for j in range(nv):
            F.append([gid(i, j), gid(i + 1, j), gid(i + 1, j + 1), gid(i, j + 1)]); R.append(top_region(i, j))
            F.append([n_g + gid(i, j), n_g + gid(i, j + 1), n_g + gid(i + 1, j + 1), n_g + gid(i + 1, j)]); R.append(bot_region)
    loop = [(i, 0) for i in range(nu)] + [(nu, j) for j in range(nv)] + [(i, nv) for i in range(nu, 0, -1)] + \
           [(0, j) for j in range(nv, 0, -1)]
    for k in range(len(loop)):
        a = gid(*loop[k]); b = gid(*loop[(k + 1) % len(loop)])
        F.append([a, n_g + a, n_g + b, b]); R.append(side_region)
    # orient: top quads point to +top normal (away from the bottom), the rest follows the signed volume
    Fo = []
    cen = V.mean(0)
    mid_top = TOP.reshape(-1, 3); mid_bot = BOT.reshape(-1, 3)
    for f, r in zip(F, R):
        q = V[f]
        nrm = np.cross(q[1] - q[0], q[2] - q[0]) + np.cross(q[2] - q[0], q[3] - q[0])
        # local interior point: the mid point between the matching top / bottom vertices of this face
        ids = [x % n_g for x in f]
        inner = 0.5 * (mid_top[ids].mean(0) + mid_bot[ids].mean(0))
        if np.linalg.norm(q.mean(0) - inner) < 1e-9:
            inner = cen
        Fo.append(f if np.dot(nrm, q.mean(0) - inner) >= 0 else f[::-1])
    return V, Fo, R


# --------------------------------------------------------------------------- grave slab
def _h01(i, seed):
    return (math.sin(i * 12.9898 + seed * 78.233) * 43758.5453) % 1.0


def faceted_slab(rings, n, centre, jitter, seed, regions):
    """Rocky faceted slab. rings: [(z, r), ...] top rim -> bottom; the top cap is a centre pole at rings[0] z (flat top),
    the bottom a pole at the last z. Ring k's vertices sit at theta = (2 pi i + (k % 2) pi) / n from the FRONT (-Y)
    toward +X, radius r (1 + jitter * (hash(min(i, n - i - k%2)) - 0.5)): the vertex set and every radius are mirror-
    symmetric about x = 0. regions: (top, side, bottom). Returns V, F, R."""
    c = np.asarray(centre, float)
    V, F, R, ring_ids = [], [], [], []
    top_c = len(V); V.append(c + np.array([0.0, 0.0, rings[0][0]]))
    for k, (z, r) in enumerate(rings):
        ids = []
        off = (k % 2) * math.pi / n
        for i in range(n):
            t = 2 * math.pi * i / n + off
            key = min(i, n - i - (k % 2)) if (k % 2) else min(i, (n - i) % n)
            rr = r * (1.0 + jitter * (_h01(key + 17 * k, seed) - 0.5))
            ids.append(len(V)); V.append(c + np.array([rr * math.sin(t), -rr * math.cos(t), z]))
        ring_ids.append(ids)
    bot_c = len(V); V.append(c + np.array([0.0, 0.0, rings[-1][0]]))
    for i in range(n):
        F.append([top_c, ring_ids[0][i], ring_ids[0][(i + 1) % n]]); R.append(regions[0])
    for k in range(len(rings) - 1):
        A, B = ring_ids[k], ring_ids[k + 1]
        # ring k+1 is offset half a step from ring k when parities differ -> zig-zag triangles (rock facets)
        for i in range(n):
            if (k % 2) == 0:                     # B[i] sits between A[i] and A[i+1]
                F.append([A[i], B[i], A[(i + 1) % n]]); R.append(regions[1])
                F.append([A[(i + 1) % n], B[i], B[(i + 1) % n]]); R.append(regions[1])
            else:                                # A[i] sits between B[i] and B[i+1]
                F.append([A[i], B[(i + 1) % n], A[(i + 1) % n]]); R.append(regions[1])
                F.append([A[i], B[i], B[(i + 1) % n]]); R.append(regions[1])
    for i in range(n):
        F.append([bot_c, ring_ids[-1][(i + 1) % n], ring_ids[-1][i]]); R.append(regions[2])
    V = np.array(V)
    Fo = []
    for f in F:
        q = V[f]
        nrm = np.cross(q[1] - q[0], q[2] - q[0])
        if top_c in f:
            d = np.array([0.0, 0.0, 1.0])
        elif bot_c in f:
            d = np.array([0.0, 0.0, -1.0])
        else:
            d = q.mean(0) - np.array([c[0], c[1], q[:, 2].mean()])     # radial
        Fo.append(f if np.dot(nrm, d) >= 0 else f[::-1])
    return V, Fo, R


# --------------------------------------------------------------------------- hands (SDF primitive lists)
# finger table: (side offset in palm half-widths, metacarpal share of the hand length, phalanx shares, radius scale,
# fan angle deg). Index ... pinky; the thumb is separate.
FINGERS = [("index", 0.62, 0.40, (0.24, 0.15, 0.11), 1.00, -9.0),
           ("middle", 0.20, 0.41, (0.26, 0.16, 0.12), 1.04, -2.0),
           ("ring", -0.22, 0.40, (0.24, 0.15, 0.11), 0.98, 5.0),
           ("pinky", -0.60, 0.37, (0.19, 0.12, 0.10), 0.88, 13.0)]


def _rot(axis, ang):
    a = unit(axis)
    c, s = math.cos(ang), math.sin(ang)
    x, y, z = a
    return np.array([[c + x * x * (1 - c), x * y * (1 - c) - z * s, x * z * (1 - c) + y * s],
                     [y * x * (1 - c) + z * s, c + y * y * (1 - c), y * z * (1 - c) - x * s],
                     [z * x * (1 - c) - y * s, z * y * (1 - c) + x * s, c + z * z * (1 - c)]])


def hand_prims(wrist, along, palm_n, length, width, curl, spread, bony, thumb_curl=0.4, thumb_open=40.0, r_scale=1.0):
    """Primitive list [('cone', a, b, r1, r2) | ('sphere', c, r)] of one hand.
    wrist: the wrist point; along: wrist -> middle knuckle direction; palm_n: the palm's outward normal (fingers curl
    TOWARD it); length: wrist -> middle fingertip (straight); width: palm width; curl: per finger (index..pinky) total
    curl in radians, spread over the three phalanges 0.35 / 0.35 / 0.30; spread: fan multiplier on the table angles;
    bony: skeletal hand (separate metacarpal rods + knuckle spheres + a carpal blob) vs a fleshy human hand.
    Returns (prims, tips) - tips = fingertip points (for reports / focus boxes)."""
    W = np.asarray(wrist, float)
    a0 = unit(along)
    n0 = unit(np.asarray(palm_n, float) - a0 * float(np.dot(palm_n, a0)))
    s0 = np.cross(n0, a0)                                    # across the palm (index side = +s0)
    prims, tips = [], []
    half_w = 0.5 * width
    if bony:
        rb = 0.012 * r_scale * length / 0.30
        prims.append(("sphere", W + a0 * 0.05 * length, 2.0 * rb))            # carpal blob
        prims.append(("sphere", W + a0 * 0.10 * length + s0 * 0.15 * half_w, 1.9 * rb))
        prims.append(("sphere", W + a0 * 0.10 * length - s0 * 0.15 * half_w, 1.9 * rb))
    else:
        rb = 0.018 * r_scale * length / 0.45
        pc = W + a0 * 0.22 * length
        # palm: a flattened slab of round cones (fleshy), thinner along the palm normal
        for off in (-0.45, -0.15, 0.15, 0.45):
            prims.append(("cone", W + a0 * 0.04 * length + s0 * off * half_w * 0.6 - n0 * 0.01 * length,
                          W + a0 * 0.40 * length + s0 * off * half_w - n0 * 0.01 * length, 1.25 * rb, 1.15 * rb))
        prims.append(("cone", W - a0 * 0.10 * length, pc, 1.6 * rb, 1.5 * rb))           # wrist into the palm
    for k, (nm, soff, mc, ph, rs, fan) in enumerate(FINGERS):
        d = _rot(n0, math.radians(fan * spread)) @ a0
        base = W + s0 * soff * half_w * (0.35 if bony else 0.55) + a0 * (0.06 if bony else 0.04) * length
        knuck = W + s0 * soff * half_w + d * mc * length
        r = rb * rs
        if bony:
            prims.append(("cone", base, knuck, 0.75 * r, 0.85 * r))                   # metacarpal rod
            prims.append(("sphere", knuck, 1.25 * r))                                 # knuckle
        p = knuck
        dd = d.copy()
        side = unit(np.cross(dd, n0))
        shares = (0.35, 0.35, 0.30)
        for j, (L_, sh) in enumerate(zip(ph, shares)):
            dd = _rot(side, -curl[k] * sh) @ dd                                       # curl toward the palm normal
            q = p + dd * L_ * length
            rr0 = r * (1.0 - 0.12 * j) * (0.85 if bony else 1.0)
            rr1 = r * (1.0 - 0.12 * (j + 1)) * (0.85 if bony else 1.0)
            prims.append(("cone", p, q, rr0, rr1))
            if bony and j < 2:
                prims.append(("sphere", q, 1.15 * rr1))
            p = q
        tips.append(p)
    # thumb: leaves the palm base on the index side, opens away from the palm plane, two segments + a metacarpal
    t_dir = unit(_rot(n0, math.radians(-thumb_open)) @ a0 + n0 * 0.35)
    tb = W + s0 * 0.55 * half_w + a0 * 0.06 * length
    tk = tb + t_dir * 0.24 * length
    r = rb * 1.1
    if bony:
        prims.append(("cone", tb, tk, 0.8 * r, 0.9 * r)); prims.append(("sphere", tk, 1.2 * r))
    else:
        prims.append(("cone", tb, tk, 1.3 * r, 1.05 * r))
    p, dd = tk, t_dir
    side = unit(np.cross(dd, n0))
    for j, L_ in enumerate((0.17, 0.13)):
        dd = _rot(side, -thumb_curl * 0.5) @ dd
        q = p + dd * L_ * length
        prims.append(("cone", p, q, r * (1 - 0.15 * j) * (0.85 if bony else 1.0), r * (1 - 0.15 * (j + 1)) * (0.85 if bony else 1.0)))
        if bony and j == 0:
            prims.append(("sphere", q, 1.1 * r * 0.85))
        p = q
    tips.append(p)
    return prims, tips
