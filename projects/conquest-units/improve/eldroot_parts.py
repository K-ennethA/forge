"""Eldroot parametric parts (pure numpy, deterministic): the closed RIGID-WOOD pieces that ride on the SDF bark shell
(stump head + trunk torso + shoulders + legs + root feet). Part class, open_edges, orient_outward, lathe, the swept-tube
family (transport frames, tube, curve_tube) and mirror_x are copied from barkling_parts.py / firefly_parts.py; slab,
ell_prism, snapped_trunk and sprig are this unit's own generators (the moss caps are a second SDF in eldroot_build.py).

Every generator returns (V (n,3), F list of vertex-index lists, R per-face region names) and every part is CLOSED
(0 open edges): rings between two poles, or a two-skin slab whose rim is stitched. Winding is consistent by
construction and one signed-volume test per part flips the whole list outward (orient_outward). No bmesh anywhere
(face order is the construction order: deterministic twins).

    slab          ONE bark plate: a thick two-skin slab laid on a surface callable pt(s, v, w) (s across [-1, 1], v down
                  the plate, w outward), its bottom (or top) edge CUT / JAGGED per column, flaring off the surface
    ell_prism     a faceted elliptical prism along a polyline (arm cores, the palm): flat-ish end caps
    snapped_trunk a faceted cylinder with a JAGGED splintered crown (the shoulder trunks, the calf stumps)
    curve_tube    a tapered faceted tube through stations (the wooden talons)
    sprig         a leaf sprig: a thin stem + flattened-diamond leaves (closed accents)
    mirror_x      x -> -x with reversed winding (the rest pose is mirror-symmetric: +X is built, -X mirrored)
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
    def __init__(self, name, V, F, R, zone=None):
        self.name = name
        self.V = np.asarray(V, float)
        self.F = [list(map(int, f)) for f in F]
        self.R = list(R)
        self.zone = zone              # weight zone (eldroot_build.zone_weights)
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


def tri_split(F, R):
    """quads -> two triangles each (fixed diagonal: deterministic, no non-planar quads reach Blender)"""
    F2, R2 = [], []
    for f, r in zip(F, R):
        if len(f) == 3:
            F2.append(f); R2.append(r)
        else:
            for i in range(1, len(f) - 1):
                F2.append([f[0], f[i], f[i + 1]]); R2.append(r)
    return F2, R2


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


# --------------------------------------------------------------------------- swept sections (barkling)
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


def curve_tube(C, radii, regions, sides=5, ref=(0.0, 0.0, 1.0), base_cap=0.6):
    """A faceted tube through station points C (radius per station, a zero last radius = the tip pole)."""
    V, F, R, S, _ = tube(np.asarray(C, float), np.asarray(radii, float), sides, regions, ref=ref,
                         phase=math.pi / sides, base_cap=base_cap)
    return V, F, R, S


# --------------------------------------------------------------------------- bark plate (this unit)
JAG = {                                   # bottom-edge cut per column (5 columns, s = -1 .. 1), x plate length
    "flat":  (0.00, 0.03, 0.01, 0.04, 0.00),
    "point": (0.00, 0.12, 0.24, 0.12, 0.00),
    "notch": (0.00, 0.15, 0.02, 0.17, 0.03),
    "slant": (0.00, 0.07, 0.14, 0.21, 0.28),
    "tooth": (0.05, 0.00, 0.20, 0.06, 0.12),
}


def mirror_jag(name):
    """the jag a mirrored plate gets (its columns run the other way)"""
    return {"slant": "slant_r", "tooth": "tooth_r", "slant_r": "slant", "tooth_r": "tooth"}.get(name, name)


def jag_values(name):
    if name.endswith("_r"):
        return tuple(reversed(JAG[name[:-2]]))
    return JAG[name]


def slab(pt, length, proud, bury, jag, top_jit=(0, 0, 0, 0, 0), flare=0.0, nrow=2, face="bark", edge="plate_edge"):
    """One closed bark plate on the surface callable pt(s, v, w) -> 3D point (s across in [-1, 1], v the distance down
    the plate from its top edge, w outward off the surface). 5 columns; the bottom edge of column j sits at
    v = length x (1 - jag[j]) (a cut / jagged end), the top edge at v = top_jit[j]. Outer skin at w = proud (+ flare x
    (v / length)^2: the plate's foot lifts off the body like an overlapping shingle), inner skin at w = -bury (buried).
    Rows: nrow stations from top to bottom per column. Faces: outer skin -> `face`, inner skin + rim -> `edge`."""
    jv = jag_values(jag) if isinstance(jag, str) else tuple(jag)
    S = np.linspace(-1.0, 1.0, 5)
    grid_o, grid_i, V = [], [], []
    for j, s in enumerate(S):
        v0 = top_jit[j]
        v1 = length * (1.0 - jv[j])
        col_o, col_i = [], []
        for r in range(nrow):
            v = v0 + (v1 - v0) * r / (nrow - 1)
            wo = proud + flare * (v / length) ** 2
            col_o.append(len(V)); V.append(pt(s, v, wo))
            col_i.append(len(V)); V.append(pt(s, v, -bury))
        grid_o.append(col_o); grid_i.append(col_i)
    V = np.array(V)
    F, R = [], []
    nc = len(S)
    for j in range(nc - 1):
        for r in range(nrow - 1):
            a, b, c, d = grid_o[j][r], grid_o[j + 1][r], grid_o[j + 1][r + 1], grid_o[j][r + 1]
            F.append([a, b, c, d]); R.append(face)
            a, b, c, d = grid_i[j][r], grid_i[j + 1][r], grid_i[j + 1][r + 1], grid_i[j][r + 1]
            F.append([a, d, c, b]); R.append(edge)
        # top rim (row 0) and bottom rim (last row)
        F.append([grid_o[j][0], grid_i[j][0], grid_i[j + 1][0], grid_o[j + 1][0]]); R.append(edge)
        F.append([grid_o[j][-1], grid_o[j + 1][-1], grid_i[j + 1][-1], grid_i[j][-1]]); R.append(edge)
    for r in range(nrow - 1):                            # side walls
        F.append([grid_o[0][r], grid_o[0][r + 1], grid_i[0][r + 1], grid_i[0][r]]); R.append(edge)
        F.append([grid_o[-1][r], grid_i[-1][r], grid_i[-1][r + 1], grid_o[-1][r + 1]]); R.append(edge)
    F, R = tri_split(F, R)
    c = V.mean(0)
    return V, orient_outward(V, F, c), R


# --------------------------------------------------------------------------- faceted prism (arm cores, palms)
def ell_prism(C, rx, ry, sides, region, lat_ref, phase=None, cap=0.25):
    """Closed faceted elliptical prism along polyline C (per-station half axes rx (along lat_ref made perpendicular
    to the tangent) and ry); both ends closed by a pole pushed out cap x min radius (near-flat ends)."""
    C = np.asarray(C, float)
    rx = np.broadcast_to(np.asarray(rx, float), (len(C),)); ry = np.broadcast_to(np.asarray(ry, float), (len(C),))
    T = np.array([unit(t) for t in np.gradient(C, axis=0)])
    ph = math.pi / sides if phase is None else phase
    th = ph + 2 * math.pi * np.arange(sides) / sides
    V, rings = [], []
    rings.append([len(V)]); V.append(C[0] - T[0] * min(rx[0], ry[0]) * cap)
    for i in range(len(C)):
        u = np.asarray(lat_ref, float) - T[i] * float(np.dot(lat_ref, T[i])); u = unit(u)
        w = np.cross(T[i], u)
        idx = []
        for t in th:
            idx.append(len(V)); V.append(C[i] + rx[i] * math.cos(t) * u + ry[i] * math.sin(t) * w)
        rings.append(idx)
    rings.append([len(V)]); V.append(C[-1] + T[-1] * min(rx[-1], ry[-1]) * cap)
    V = np.array(V)
    F, R = _sweep(rings, [region] * (len(rings) - 1), V)
    F, R = tri_split(F, R)
    return V, F, R


# --------------------------------------------------------------------------- snapped trunk (shoulders, calves)
def snapped_trunk(base, tip, r0, r1, sides, jag, seed, side_reg="bark", crown_reg="heartwood", band=0.10,
                  spikes=2, lat_ref=(1.0, 0.0, 0.0), bury=0.25, rjit=0.08, splinter=False, crown_flare=1.0):
    """A faceted cylinder base -> tip (radius r0 -> r1, per-vertex radius jitter rjit) whose top is SNAPPED: a
    straight bark ring `band` below the tip, then a jagged crown ring (every vertex at its own height in
    [0.25, 1] x jag above that ring, `spikes` of them pushed to 1.6 x jag and leaned inward = splinters) and a fan to
    a sunken core point. The base is pushed `bury` back along -axis (sunk into the body). Crown band + fan ->
    crown_reg; the rest -> side_reg. splinter=True (broken-off shoulder trunks): low ragged crown (0.12-0.42 x jag)
    with `spikes` tall splinters (0.85-1.3 x jag) spread round it, the crown flared by crown_flare, a sunken crater."""
    rng = np.random.default_rng(seed)
    base = np.asarray(base, float); tip = np.asarray(tip, float)
    a = unit(tip - base)
    u = np.asarray(lat_ref, float) - a * float(np.dot(lat_ref, a)); u = unit(u)
    w = np.cross(a, u)
    L = float(np.linalg.norm(tip - base))
    th = math.pi / sides + 2 * math.pi * np.arange(sides) / sides
    rj = 1.0 + rjit * (rng.random(sides) * 2.0 - 1.0)
    hs = 0.30 + 0.70 * rng.random(sides)
    hs[::2] = np.minimum(hs[::2] + 0.30, 1.0)       # zig-zag splinter teeth: tall / short alternate
    hs[1::2] *= 0.35
    sp = rng.permutation(sides)[:spikes]
    if splinter:
        hs = 0.12 + 0.30 * rng.random(sides)
        sp = sorted(int(i_) for i_ in rng.permutation(sides)[:spikes])      # irregular spacing: broken, not a crown
        for j_, i_ in enumerate(sp):
            hs[i_] = (1.30, 0.95, 0.70, 0.85)[j_ % 4] * (0.9 + 0.2 * rng.random())
    V, rings = [], []
    b0 = base - a * bury
    rings.append([len(V)]); V.append(b0 - a * 0.02)

    def ring(c, r, k_in=None):
        idx = []
        for i, t in enumerate(th):
            rr = r * rj[i] * (0.7 if (k_in is not None and i in k_in) else 1.0)
            idx.append(len(V)); V.append(c + rr * (math.cos(t) * u + math.sin(t) * w))
        return idx
    rings.append(ring(b0, r0))
    stations = [0.0, 0.55, 1.0]
    for s_ in stations[1:]:
        z = (L - band) * s_
        rings.append(ring(base + a * z, r0 + (r1 - r0) * s_))
    regs = [side_reg] * len(rings)
    # jagged crown
    crown = []
    for i, t in enumerate(th):
        if splinter:
            hh = jag * hs[i]
            rr = r1 * rj[i] * crown_flare * (0.92 if i in sp else 1.0)
        else:
            hh = jag * (1.3 if i in sp else hs[i])
            rr = r1 * rj[i] * (0.85 if i in sp else 0.97)
        crown.append(len(V)); V.append(base + a * (L - band + band + hh) + rr * (math.cos(t) * u + math.sin(t) * w))
    rings.append(crown)
    rings.append([len(V)]); V.append(base + a * ((L - 0.3 * band) if splinter else (L + 0.15 * jag)))
    V = np.array(V)
    seg = [side_reg] * (len(rings) - 3) + [crown_reg, crown_reg]
    F, R = _sweep(rings, seg, V)
    F, R = tri_split(F, R)
    return V, F, R


# --------------------------------------------------------------------------- leaf sprig (closed accents)
def leaf(base, direction, normal, length, width, thick):
    """a flattened diamond (octahedron) leaf: 6 verts, 8 tris"""
    d = unit(direction); n = unit(np.asarray(normal, float) - d * float(np.dot(normal, d)))
    s = np.cross(d, n)
    b = np.asarray(base, float)
    V = np.array([b, b + d * length, b + d * 0.45 * length + s * width, b + d * 0.45 * length - s * width,
                  b + d * 0.45 * length + n * thick, b + d * 0.45 * length - n * thick])
    F = [[0, 2, 4], [2, 1, 4], [1, 3, 4], [3, 0, 4], [0, 5, 2], [2, 5, 1], [1, 5, 3], [3, 5, 0]]
    return V, orient_outward(V, F, V.mean(0))


def sprig(base, direction, length, leaf_len, seed, stem_r=0.014, region_stem="leaf_stem", region_leaf="leaf"):
    """a short stem along `direction` with three leaves (two side, one tip); returns V, F, R"""
    rng = np.random.default_rng(seed)
    d = unit(direction)
    side = unit(np.cross(d, [0.0, 0.0, 1.0])) if abs(d[2]) < 0.95 else np.array([1.0, 0.0, 0.0])
    tip = np.asarray(base, float) + d * length
    Vs, Fs, Rs, _ = curve_tube([base, 0.5 * (np.asarray(base, float) + tip), tip], [stem_r, stem_r * 0.85, stem_r * 0.7],
                               [region_stem] * 4, sides=4, base_cap=0.5)
    V, F, R = [Vs], [list(f) for f in Fs], list(Rs)
    o = len(Vs)
    lv = []
    for k, (at, sg) in enumerate(((0.55, 1.0), (0.80, -1.0), (1.0, 0.0))):
        p = np.asarray(base, float) + d * length * at
        ld = unit(d * (1.0 if sg == 0 else 0.55) + side * sg * 0.85 + 0.1 * (rng.random(3) - 0.5))
        nrm = np.cross(ld, side) if sg != 0 else side
        Vl, Fl = leaf(p, ld, nrm, leaf_len * (1.15 if sg == 0 else 1.0), leaf_len * 0.42, leaf_len * 0.06)
        V.append(Vl); F += [[i + o for i in f] for f in Fl]; R += [region_leaf] * len(Fl); o += len(Vl)
    V = np.vstack(V)
    F, R = tri_split(F, R)
    return V, F, R


def mirror_x(V, F):
    V = np.asarray(V, float).copy()
    V[:, 0] *= -1.0
    return V, [f[::-1] for f in F]
