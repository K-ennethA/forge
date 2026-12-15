"""Gem Knight parametric parts (pure numpy, deterministic): every gem is a CLOSED faceted solid, the arcs closed tubes.

Copied from firefly_parts.py (unit, frame_from_axis, Part, open_edges, orient_outward) + the unit's own generators:

    ring_gem     faceted crystal along a spine: one n-gon ring per interior spine point (half-width along the ring's
                 side axis, half-depth along its depth axis), the two spine ends are POLES (pointed tips). Head, arm
                 shards, leg shards, the core diamond.
    pillow_gem   a flat-outlined gem (the V-shaped chest): a closed outline ring (the girdle) + inset rings stepping
                 toward a front apex and a back apex; the girdle can be swept (shoulder tips swept back).
    facet_pocket a slanted (parallelogram) pocket RECESSED into one quad facet of a closed gem: the facet becomes a
                 frame of 4 quads round the rim, 4 walls and a floor (the head's two light slits; stays closed).
    arc_tube     a jagged closed tube (square section, capped) from point A to point B: the electric arcs.
    mirror_x     the creature's right side = its left side mirrored through x = 0 (winding flipped).
"""
import math
import numpy as np


def unit(v):
    v = np.asarray(v, float)
    return v / max(np.linalg.norm(v), 1e-12)


def frame_from_axis(axis, up_hint=(0.0, 0.0, 1.0)):
    """-> (a, u, v): a = axis, u = the up_hint made perpendicular, v = a x u."""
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


def signed_volume(V, F):
    c = V.mean(0)
    vol = 0.0
    for f in F:
        p0 = V[f[0]] - c
        for i in range(1, len(f) - 1):
            vol += np.dot(p0, np.cross(V[f[i]] - c, V[f[i + 1]] - c))
    return vol / 6.0


def orient_outward(V, F):
    """Flip the whole face list if the signed volume is negative (any closed, consistently wound surface)."""
    return F if signed_volume(V, F) >= 0 else [f[::-1] for f in F]


def hash01(*a):
    """deterministic pseudo-random in [0, 1) from numbers (no global RNG state)"""
    s = math.sin(sum((k + 1) * 12.9898 * float(x) for k, x in enumerate(a)) + 78.233) * 43758.5453
    return s - math.floor(s)


# --------------------------------------------------------------------------- ring gem
def ring_gem(spine, hw, hd, n, phase_deg=-90.0, side_hint=(1.0, 0.0, 0.0), jitter=0.0, seed=0.0, region="gem"):
    """spine: [p0, p1, ..., pm] (p0 / pm = the two POLES). hw / hd: per INTERIOR point the silhouette half-width (seen
    along the depth axis) and half-depth (seen along the side axis): the ring is scaled so its n-gon extents equal them.
    phase_deg: angle of the first ring vertex, measured from the side axis toward the depth axis (-90 = a vertex/ridge
    pointing to -depth, i.e. the FRONT for a vertical spine). jitter: +- radial fraction per vertex (deterministic)."""
    P = [np.asarray(p, float) for p in spine]
    m = len(P) - 1
    assert len(hw) == len(hd) == m - 1
    th = math.radians(phase_deg) + 2 * math.pi * np.arange(n) / n
    cx, cy = np.abs(np.cos(th)).max(), np.abs(np.sin(th)).max()
    V = [P[0]]
    rings = []
    for k in range(1, m):
        t = unit(P[k + 1] - P[k - 1])
        s = np.asarray(side_hint, float) - t * float(np.dot(side_hint, t))
        s = unit(s)
        d = np.cross(t, s)                       # vertical spine, side +x -> d = z x x = +y (back): -d is the front
        idx = []
        for j, a in enumerate(th):
            jf = 1.0 + jitter * (2.0 * hash01(seed, k, j) - 1.0)
            idx.append(len(V))
            V.append(P[k] + jf * (hw[k - 1] / cx * math.cos(a) * s + hd[k - 1] / cy * math.sin(a) * d))
        rings.append(idx)
    V.append(P[m])
    top = len(V) - 1
    F = []
    for i in range(n):
        F.append([0, rings[0][(i + 1) % n], rings[0][i]])
    for k in range(len(rings) - 1):
        A, B = rings[k], rings[k + 1]
        for i in range(n):
            F.append([A[i], A[(i + 1) % n], B[(i + 1) % n], B[i]])
    for i in range(n):
        F.append([rings[-1][i], rings[-1][(i + 1) % n], top])
    V = np.array(V)
    F = orient_outward(V, F)
    return V, F, [region] * len(F), rings


# --------------------------------------------------------------------------- pillow gem (the chest)
def pillow_gem(outline, centre, girdle_y, rings_front, rings_back, region="gem", centre_back=None, apex_dy=(None, None),
               depth_k=None):
    """outline: closed list of (x, z) girdle points (any winding, star-shaped about centre (x, z)). girdle_y(x, z) -> the
    girdle's y. rings_front / rings_back: [(scale toward the centre, y offset from the girdle y at the SCALED point), ...]
    or (scale x, scale z, y offset) for an anisotropic ring (a tall narrow inner ring = a vertical keel)
    from the girdle inward; each side ends in an apex at the centre (y = girdle_y(centre) + the last offset x 1.08).
    centre_back: the back rings step toward this (x, z) instead (a back bulge higher than the front one). apex: (front,
    back) apex_dy: apex y offsets off the girdle (None = 1.08 x the last ring's). depth_k(x, z) -> a multiplier on every
    ring offset at the scaled point, a (front, back) pair (a gem thinner toward its points)."""
    O = np.asarray(outline, float)
    n = len(O)
    V = [(x, girdle_y(x, z), z) for x, z in O]
    girdle = list(range(n))
    sides = []
    for rings, sg in ((rings_front, -1.0), (rings_back, 1.0)):
        c = np.asarray(centre if (sg < 0 or centre_back is None) else centre_back, float)
        prev = girdle
        F_ = []
        dk = None if depth_k is None else depth_k[0 if sg < 0 else 1]
        for ring in rings:
            sx, sz, dy = ring if len(ring) == 3 else (ring[0], ring[0], ring[1])
            idx = []
            for x, z in O:
                q = c + np.array([sx, sz]) * (np.array([x, z]) - c)
                k_ = 1.0 if dk is None else dk(q[0], q[1])
                idx.append(len(V)); V.append((q[0], girdle_y(q[0], q[1]) + dy * k_, q[1]))
            for i in range(n):
                F_.append([prev[i], prev[(i + 1) % n], idx[(i + 1) % n], idx[i]])
            prev = idx
        apex = len(V)
        a_dy = apex_dy[0 if sg < 0 else 1]
        k_ = 1.0 if dk is None else dk(c[0], c[1])
        V.append((c[0], girdle_y(c[0], c[1]) + (rings[-1][-1] * 1.08 if a_dy is None else a_dy) * k_, c[1]))
        for i in range(n):
            F_.append([prev[i], prev[(i + 1) % n], apex])
        sides.append(F_ if sg < 0 else [f[::-1] for f in F_])
    V = np.array(V)
    F = orient_outward(V, sides[0] + sides[1])
    return V, F, [region] * len(F)


# --------------------------------------------------------------------------- slit pocket in a facet
def facet_pocket(V, F, A, B, C, D, rim_uv, depth):
    """Cut a pocket into the quad facet whose vertex set is {A, B, C, D} (vertex ids; A-B = lower edge with A at u=0,
    D-C = upper edge). rim_uv: the pocket's 4 rim corners as (u, v) on the bilinear patch, one per facet corner in the
    order A, B, C, D (any convex quad: a parallelogram makes a slanted slit). The floor sits `depth` below the rim
    along the facet's outward normal. -> V', F', ids of the 8 pocket vertices (rim then floor). Stays closed."""
    V = np.asarray(V, float)
    P4 = [V[A], V[B], V[C], V[D]]

    def bil(u, v):
        return (1 - v) * ((1 - u) * P4[0] + u * P4[1]) + v * ((1 - u) * P4[3] + u * P4[2])
    corners = [A, B, C, D]
    fi = [k for k, f in enumerate(F) if len(f) == 4 and set(int(x) for x in f) == set(corners)]
    assert len(fi) == 1, ("facet not found", corners)
    f = [int(x) for x in F[fi[0]]]
    nrm = np.zeros(3)
    for k in range(4):                                    # Newell normal of the facet in its own (outward) winding
        p, q = V[f[k]], V[f[(k + 1) % 4]]
        nrm += np.cross(p, q)
    nrm = unit(nrm)
    if np.dot(nrm, V[f].mean(0) - V.mean(0)) < 0:         # (closed gem, star-shaped about its mean: sanity flip)
        nrm = -nrm
    rim = {c: bil(*rim_uv[k]) for k, c in enumerate(corners)}
    Vl = list(V)
    rid, fid = {}, {}
    for c in corners:
        rid[c] = len(Vl); Vl.append(rim[c])
    for c in corners:
        fid[c] = len(Vl); Vl.append(rim[c] - nrm * depth)
    F2 = [list(map(int, g)) for k, g in enumerate(F) if k != fi[0]]
    for k in range(4):
        a, b = f[k], f[(k + 1) % 4]
        F2.append([a, b, rid[b], rid[a]])                 # frame round the rim
        F2.append([rid[a], rid[b], fid[b], fid[a]])       # wall (down into the facet)
    F2.append([fid[c] for c in f])                        # floor, facing out like the facet
    return np.array(Vl), F2, [rid[c] for c in corners] + [fid[c] for c in corners]


# --------------------------------------------------------------------------- electric arc
def arc_path(a, b, n_seg, amp, seed, plane_hint=(0.0, -1.0, 0.0), depth_amp=0.25):
    """jagged polyline a -> b: n_seg segments (stations jittered along the line), amp in SEGMENT LENGTHS; interior points
    pushed sideways (in the plane spanned by the a->b line
    and the side axis perpendicular to it and plane_hint) by alternating-sign, hash-varied amounts; a smaller push
    along plane_hint gives it some depth. Ends stay exact."""
    a = np.asarray(a, float); b = np.asarray(b, float)
    t = unit(b - a)
    side = unit(np.cross(t, plane_hint)) if np.linalg.norm(np.cross(t, plane_hint)) > 1e-6 else unit(np.cross(t, [1, 0, 0]))
    dep = unit(np.cross(side, t))
    pts = []
    seg = float(np.linalg.norm(b - a)) / n_seg
    sgn = -1.0
    for k in range(n_seg + 1):
        s = (k + (0.6 * (hash01(seed, k, 1.3) - 0.5) if 0 < k < n_seg else 0.0)) / n_seg
        p = a + (b - a) * s
        if 0 < k < n_seg:
            env = math.sin(math.pi * s) ** 0.5
            sgn = -sgn if (k == 1 or hash01(seed, k, 5.3) > 0.22) else sgn   # mostly alternating, sometimes a repeat
            mag = amp * seg * env * (0.3 + 1.2 * hash01(seed, k, 3.1))
            p = p + side * sgn * mag + dep * depth_amp * amp * seg * env * (2.0 * hash01(seed, k, 7.7) - 1.0)
        pts.append(p)
    return np.array(pts)


def arc_tube(pts, r, sides=4, region="arc"):
    """closed tube along the polyline pts (mitred section frames, square section by default), each end capped by a pole
    pushed r out along the end tangent. Returns V, F, R and per-vertex arc parameter s in [0, 1] (0 at pts[0])."""
    pts = np.asarray(pts, float)
    m = len(pts)
    L = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
    T = []
    for k in range(m):
        if k == 0:
            T.append(unit(pts[1] - pts[0]))
        elif k == m - 1:
            T.append(unit(pts[-1] - pts[-2]))
        else:
            T.append(unit(unit(pts[k] - pts[k - 1]) + unit(pts[k + 1] - pts[k])))
    # parallel-transport frame
    u = np.cross(T[0], [0.0, 0.0, 1.0])
    if np.linalg.norm(u) < 1e-6:
        u = np.cross(T[0], [1.0, 0.0, 0.0])
    u = unit(u)
    V, S, rings = [], [], []
    for k in range(m):
        if k > 0:
            u = unit(u - T[k] * float(np.dot(u, T[k])))
        v = np.cross(T[k], u)
        idx = []
        for j in range(sides):
            a_ = 2 * math.pi * (j + 0.5) / sides
            idx.append(len(V)); V.append(pts[k] + r * (math.cos(a_) * u + math.sin(a_) * v)); S.append(L[k] / L[-1])
        rings.append(idx)
    p0 = len(V); V.append(pts[0] - T[0] * r); S.append(0.0)
    p1 = len(V); V.append(pts[-1] + T[-1] * r); S.append(1.0)
    F = []
    for i in range(sides):
        F.append([p0, rings[0][(i + 1) % sides], rings[0][i]])
    for k in range(m - 1):
        A, B = rings[k], rings[k + 1]
        for i in range(sides):
            F.append([A[i], A[(i + 1) % sides], B[(i + 1) % sides], B[i]])
    for i in range(sides):
        F.append([rings[-1][i], rings[-1][(i + 1) % sides], p1])
    V = np.array(V)
    F = orient_outward(V, F)
    return V, F, [region] * len(F), np.array(S)


def mirror_x(V, F):
    V2 = np.asarray(V, float).copy()
    V2[:, 0] *= -1.0
    return V2, [list(f[::-1]) for f in F]
