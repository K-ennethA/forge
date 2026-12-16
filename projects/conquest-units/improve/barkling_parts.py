"""Barkling parametric parts (pure numpy, deterministic): the closed pieces that ride on the SDF bark shell (trunk +
shoulders + stump head + the four root legs + the central nub). Structure, Part class, lathe, tube, transport frames,
curve_tube and orient_outward copied from mycothrall_parts.py / firefly_parts.py; branch / twig are this unit's own
generators (the orange MASK is a second SDF in barkling_build.py, polygonised + decimated there: also closed).

Every generator returns (V (n,3), F list of vertex-index lists, R per-face region names) and every part is CLOSED
(0 open edges): rings between two poles. Winding is consistent by construction and one signed-volume test per part
flips the whole list outward (orient_outward). Every generator takes `dense`: False = the game LOW, True = the bake
HIGH twin of the same surface (more sides, Catmull-Rom subdivided stations) so the flat low bakes a round normal map.

    lathe        profile (r, h) revolved about an axis; ends on the axis become poles (the leaf bud)
    tube         a swept round section along a centre line (parallel-transport frames), radius per station, base pole
                 pushed back + tip pole
    curve_tube   tube through coarse stations; dense = Catmull-Rom subdivided (radii / regions interpolated)
    twig         one twig claw: a tapered twig neck swelling into a pointed leaf-bud tip (branch -> fade -> leaf)
    mirror_x     x -> -x with reversed winding (the rest pose is mirror-symmetric: the +X side is built, -X mirrored)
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
        self.chain = None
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
    """profile (r, h) revolved about axis through centre; su / sv stretch the section along u / v."""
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


# --------------------------------------------------------------------------- swept sections (petalfang / mycothrall)
def _sweep(rings, seg_regions, V):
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


def tube(C, radii, m, seg_regions, ref=(0.0, 0.0, 1.0), phase=0.0, base_cap=0.6):
    """Closed tube along centre line C (n stations). Station 0 gets a base pole pushed back base_cap x radius along -T;
    a station with radius 0 is the tip pole; a last station with radius > 0 gets an end pole pushed out base_cap x
    radius along +T. seg_regions: one region per band (index 0 = the base fan, k = the band between station k-1 and k).
    Returns V, F, R, s (arc length per vertex), station arc lengths."""
    C = np.asarray(C, float)
    radii = np.asarray(radii, float)
    T, U, W = transport_frames(C, ref)
    s_st = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(C, axis=0), axis=1))])
    V, S, rings = [], [], []
    rings.append([len(V)]); V.append(C[0] - T[0] * radii[0] * base_cap); S.append(0.0)
    th = phase + 2 * math.pi * np.arange(m) / m
    tipped = False
    for i in range(len(C)):
        if radii[i] <= 1e-9:
            rings.append([len(V)]); V.append(C[i]); S.append(s_st[i])
            tipped = True
            break
        idx = []
        for t in th:
            idx.append(len(V)); V.append(C[i] + radii[i] * (math.cos(t) * U[i] + math.sin(t) * W[i])); S.append(s_st[i])
        rings.append(idx)
    if not tipped:
        rings.append([len(V)]); V.append(C[-1] + T[-1] * radii[-1] * base_cap); S.append(s_st[-1])
    V = np.array(V)
    regs = [seg_regions[min(k, len(seg_regions) - 1)] for k in range(len(rings) - 1)]
    F, R = _sweep(rings, regs, V)
    return V, F, R, np.array(S), s_st


def curve_tube(C, radii, regions, dense, sides=6, dense_sides=16, dense_k=4, ref=(0.0, 0.0, 1.0), base_cap=0.6):
    """A tube through station points C (radius per station, a zero last radius = the tip pole); region per band.
    dense: Catmull-Rom subdivided x dense_k between stations (radii / regions interpolated per sub-band).
    -> V, F, R, S (arc length per vertex along the station polyline actually used)."""
    C = np.asarray(C, float)
    radii = np.asarray(radii, float)
    if not dense:
        V, F, R, S, s_st = tube(C, radii, sides, regions, ref=ref, phase=math.pi / sides, base_cap=base_cap)
        return V, F, R, S
    import magmoo_sdf as SD
    Cd = SD.catmull(C, dense_k)
    u_st = np.arange(len(C), dtype=float)
    u_d = np.linspace(0.0, len(C) - 1, len(Cd))
    rd = np.interp(u_d, u_st, radii)
    rd[-1] = radii[-1]
    reg_d = [regions[0]] + [regions[min(int(math.ceil(u_d[b] - 1e-9)), len(regions) - 1)] for b in range(1, len(Cd))]
    V, F, R, S, s_st = tube(Cd, rd, dense_sides, reg_d, ref=ref, phase=math.pi / dense_sides, base_cap=base_cap)
    return V, F, R, S


# --------------------------------------------------------------------------- twig claw (barkling)
def twig(base, ctrl, tip, prof, regs_at, dense, sides=6, ref=(0.0, 0.0, 1.0)):
    """One twig claw: a quadratic Bezier centre line base -> ctrl -> tip; prof = [(u, radius)] stations along the curve
    (u = curve share; the last radius 0 = the pointed leaf tip); regs_at(u_mid) -> region of the band ending at u.
    Low: one ring per prof station; dense: 4 sub-stations per band (Catmull-Rom) + 16 sides."""
    base, ctrl, tip = (np.asarray(p, float) for p in (base, ctrl, tip))
    us = np.array([p[0] for p in prof]); rs = np.array([p[1] for p in prof])
    C = np.array([(1 - u) ** 2 * base + 2 * (1 - u) * u * ctrl + u ** 2 * tip for u in us])
    regs = [regs_at(us[0])] + [regs_at(0.5 * (us[k - 1] + us[k])) for k in range(1, len(us))]
    return curve_tube(C, rs, regs, dense, sides=sides, ref=ref, base_cap=0.8)


def mirror_x(V, F):
    V = np.asarray(V, float).copy()
    V[:, 0] *= -1.0
    return V, [f[::-1] for f in F]
