"""Petalfang parametric parts (pure numpy, deterministic): the closed pieces that ride on the SDF body shell
(rosette core + neck + spathe head). Structure, Part class, lathe and orient_outward copied from firefly_parts.py.

Every generator returns (V (n,3), F list of vertex-index lists, R per-face region names) and every part is CLOSED
(0 open edges): rings between two poles (lathe), or swept sections between a base pole and a tip pole (tube, blade).
Winding is consistent by construction (quads [A_i, A_i+1, B_i+1, B_i], start fan [P, A_i+1, A_i], end fan
[B_i, B_i+1, P]) and one signed-volume test per part flips the whole list outward (orient_outward).

    lathe      profile (r, h) path revolved about an axis; ends on the axis become poles (eyes, fangs)
    tube       a swept round section along a centre line, parallel-transport frames, radius per station; a zero radius at
               the end = the tip pole (the vines: thick green base buried in the rosette -> curled claw tip)
    blade      a swept flat section (leaf / petal): per station half-width + thickness + cup curvature, poles at both
               ends; the section list picks the shape (leaf: edge / rib / ridge / rib / edge / back; petal: diamond)
    pyramid    a 4-sided closed spike (the ivory thorns; base buried in the vine)
    mirror_x   x -> -x with reversed winding (the rest pose is mirror-symmetric: the +X side is built, -X mirrored)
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


def orient_outward(V, F, inside_pt=(0.0, 0.0, 0.0)):
    """Flip the whole face list if the signed volume is negative (closed mesh: the reference point does not matter)."""
    vol = 0.0
    ip = np.asarray(inside_pt, float)
    for f in F:
        p0 = V[f[0]] - ip
        for i in range(1, len(f) - 1):
            vol += np.dot(p0, np.cross(V[f[i]] - ip, V[f[i + 1]] - ip))
    return F if vol >= 0 else [f[::-1] for f in F]


# --------------------------------------------------------------------------- lathe (firefly)
def lathe(profile, seg_regions, n, centre, axis, up_hint=(0, 0, 1), su=1.0, sv=1.0, phase=0.0):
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
            idx.append(len(V))
            V.append(c + a * h + r * (math.cos(t) * su * u + math.sin(t) * sv * v))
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
    return V, orient_outward(V, F, c), R


# --------------------------------------------------------------------------- swept sections
def _sweep(rings, seg_regions, V):
    """rings: list of vertex-index lists (a 1-list = a pole) -> closed faces with consistent winding."""
    F, R = [], []
    for k in range(len(rings) - 1):
        A, B = rings[k], rings[k + 1]
        reg = seg_regions[k]
        if len(A) == 1:
            n = len(B)
            for i in range(n):
                F.append([A[0], B[(i + 1) % n], B[i]]); R.append(reg)
        elif len(B) == 1:
            n = len(A)
            for i in range(n):
                F.append([A[i], A[(i + 1) % n], B[0]]); R.append(reg)
        else:
            n = len(A)
            for i in range(n):
                F.append([A[i], A[(i + 1) % n], B[(i + 1) % n], B[i]]); R.append(reg)
    return orient_outward(V, F, V.mean(0)), R


def transport_frames(C, ref=(0.0, 0.0, 1.0)):
    """Parallel-transport frames along a polyline -> T, U, W (unit tangent + two normals), no twist."""
    C = np.asarray(C, float)
    T = np.gradient(C, axis=0)
    T = np.array([unit(t) for t in T])
    U = np.zeros_like(C)
    u0 = np.cross(T[0], ref)
    if np.linalg.norm(u0) < 1e-6:
        u0 = np.cross(T[0], [1.0, 0.0, 0.0])
    U[0] = unit(u0)
    for i in range(1, len(C)):
        u = U[i - 1] - T[i] * float(np.dot(T[i], U[i - 1]))
        U[i] = unit(u) if np.linalg.norm(u) > 1e-9 else U[i - 1]
    W = np.cross(T, U)
    return T, U, W


def tube(C, radii, m, seg_regions, ref=(0.0, 0.0, 1.0), phase=0.0, base_cap=0.6, stretch=None, stretch_dir=None):
    """Closed tube along centre line C (n stations). Station 0 gets a base pole pushed back base_cap x radius along
    -T (the buried root); a station with radius 0 is the tip pole. seg_regions: n regions (index 0 = the base fan,
    k = the band between station k-1 and k; the tip fan uses the last). stretch (n,) widens station i by that factor
    along stretch_dir (made perpendicular to the tangent) -- a flat leaf-like flare. Returns V, F, R, s (arc length
    per vertex), frames (T, U, W) and the station arc lengths."""
    C = np.asarray(C, float)
    radii = np.asarray(radii, float)
    T, U, W = transport_frames(C, ref)
    s_st = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(C, axis=0), axis=1))])
    V, S, rings = [], [], []
    rings.append([len(V)]); V.append(C[0] - T[0] * radii[0] * base_cap); S.append(0.0)
    th = phase + 2 * math.pi * np.arange(m) / m
    for i in range(len(C)):
        if radii[i] <= 1e-9:
            rings.append([len(V)]); V.append(C[i]); S.append(s_st[i])
            break
        idx = []
        e = None
        if stretch is not None and stretch[i] != 1.0:
            e = np.asarray(stretch_dir, float) - T[i] * np.dot(stretch_dir, T[i])
            e = e / max(np.linalg.norm(e), 1e-12)
        for t in th:
            d = radii[i] * (math.cos(t) * U[i] + math.sin(t) * W[i])
            if e is not None:
                d = d + (stretch[i] - 1.0) * np.dot(d, e) * e
            idx.append(len(V)); V.append(C[i] + d); S.append(s_st[i])
        rings.append(idx)
    V = np.array(V)
    regs = [seg_regions[min(k, len(seg_regions) - 1)] for k in range(len(rings) - 1)]
    F, R = _sweep(rings, regs, V)
    return V, F, R, np.array(S), (T, U, W), s_st


# leaf section: (t across the width, offset along the outward normal as a fraction of the thickness, region key)
LEAF_SECTION = [(-1.0, 0.0), (-0.14, 0.85), (0.0, 1.0), (0.14, 0.85), (1.0, 0.0), (0.0, -0.55)]
PETAL_SECTION = [(-1.0, 0.0), (0.0, 1.0), (1.0, 0.0), (0.0, -1.0)]


def blade(C, Wd, Nd, half_w, thick, curv, section, face_region):
    """Swept flat section along C: station i places section point (t, nf) at C + Wd t w_i + Nd (nf th_i - sag),
    sag = the cup (edges curl toward -Nd on a circle of curvature curv_i: r - sqrt(r^2 - (t w)^2)). Stations 0 and n-1
    are poles. face_region(k_seg, j_side) -> region (j_side = index of the section edge j -> j+1)."""
    C = np.asarray(C, float)
    n = len(C)
    V, rings = [], []
    rings.append([len(V)]); V.append(C[0])
    for i in range(1, n - 1):
        idx = []
        for t, nf in section:
            x = t * half_w[i]
            k = curv[i]
            sag = (1.0 / k - math.sqrt(max(1.0 / k ** 2 - x * x, 0.0))) if k > 1e-9 else 0.0
            idx.append(len(V)); V.append(C[i] + Wd[i] * x + Nd[i] * (nf * thick[i] - sag))
        rings.append(idx)
    rings.append([len(V)]); V.append(C[-1])
    V = np.array(V)
    F, R = [], []
    m = len(section)
    for k in range(len(rings) - 1):
        A, B = rings[k], rings[k + 1]
        for j in range(m):
            j1 = (j + 1) % m
            if len(A) == 1:
                F.append([A[0], B[j1], B[j]])
            elif len(B) == 1:
                F.append([A[j], A[j1], B[0]])
            else:
                F.append([A[j], A[j1], B[j1], B[j]])
            R.append(face_region(k, j))
    return V, orient_outward(V, F, V.mean(0)), R


def pyramid(base_c, axis, length, half, up_hint=(0.0, 0.0, 1.0), region="thorn"):
    """4-sided closed spike: square base (half-size 'half', centred on base_c, normal 'axis') + apex."""
    a, u, v = frame_from_axis(axis, up_hint)
    c = np.asarray(base_c, float)
    V = [c + half * (u * math.cos(t) + v * math.sin(t)) for t in (np.arange(4) * math.pi / 2 + math.pi / 4)]
    V.append(c + a * length)
    V = np.array(V)
    F = [[0, 1, 4], [1, 2, 4], [2, 3, 4], [3, 0, 4], [0, 2, 1], [0, 3, 2]]
    return V, orient_outward(V, F, c + a * length * 0.25), [region] * len(F)


def mirror_x(V, F):
    V = np.asarray(V, float).copy()
    V[:, 0] *= -1.0
    return V, [f[::-1] for f in F]
