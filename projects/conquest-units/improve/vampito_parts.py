"""Vampito parametric parts (pure numpy, deterministic): the closed pieces that ride on the SDF body shell (skull +
neck + thorax + abdomen). Structure, Part class, lathe, tube, transport frames, mirror_x and orient_outward copied from
mycothrall_parts.py / firefly_parts.py; flat_tube / tuft / membrane / compound_eye are this unit's own generators.

Every generator returns (V (n,3), F list of vertex-index lists, R per-face region names) and every part is CLOSED
(0 open edges): rings between two poles, or (membrane) a two-sheet slab whose every boundary edge carries a wall quad.
Winding is consistent by construction and one signed-volume test per part flips the whole list outward. Generators take
`dense`: False = the game LOW, True = the bake HIGH twin of the same surface (more sides / stations).

    lathe         profile (r, h) revolved about an axis; ends on the axis become poles
    tube          a swept ROUND section along a centre line (parallel-transport frames), base pole + tip pole
    curve_tube    tube through station points (dense: Catmull-Rom subdivided)
    flat_tube     a swept ELLIPTICAL section (half width in a given plane, half depth along its normal): the wing bones
    tuft          one fur card: a flattened leaf (blunt root, pointed tip) along a drooping centre line
    membrane      the wing membrane: a thin two-sheet slab over a (u, v) patch between the trailing edge and the bone
                  line, cells inside the tear holes dropped, every boundary edge walled (closed)
    compound_eye  a closed eye ball whose front cells alternate two reds (the facet pattern)
    mirror_x      x -> -x with reversed winding (the rest pose is mirror-symmetric: the +X side is built, -X mirrored)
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
        self.kind = None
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


def mirror_x(V, F):
    V = np.asarray(V, float).copy()
    V[:, 0] *= -1.0
    return V, [f[::-1] for f in F]


def _h01(i, seed):
    return (math.sin(i * 12.9898 + seed * 78.233) * 43758.5453) % 1.0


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
    """Closed round tube along C; station 0 gets a base pole pushed back base_cap x radius; a zero radius = tip pole.
    seg_regions: one region per band (0 = the base fan). Returns V, F, R, s (arc per vertex), station arcs."""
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
        for t in th:
            idx.append(len(V)); V.append(C[i] + radii[i] * (math.cos(t) * U[i] + math.sin(t) * W[i])); S.append(s_st[i])
        rings.append(idx)
    if len(rings[-1]) > 1:                              # no zero radius: close with a rounded tip pole
        rings.append([len(V)]); V.append(C[-1] + T[-1] * radii[-1] * base_cap); S.append(s_st[-1])
    V = np.array(V)
    regs = [seg_regions[min(k, len(seg_regions) - 1)] for k in range(len(rings) - 1)]
    F, R = _sweep(rings, regs, V)
    return V, F, R, np.array(S), s_st


def catmull(points, n_per):
    P = np.asarray(points, float)
    Pe = np.vstack([2 * P[0] - P[1], P, 2 * P[-1] - P[-2]])
    out = []
    for i in range(1, len(Pe) - 2):
        p0, p1, p2, p3 = Pe[i - 1], Pe[i], Pe[i + 1], Pe[i + 2]
        for t in np.linspace(0, 1, n_per, endpoint=False):
            t2, t3 = t * t, t * t * t
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 + (-p0 + 3 * p1 - 3 * p2 + p3) * t3))
    out.append(P[-1])
    return np.array(out)


def curve_tube(C, radii, regions, dense, sides=6, dense_sides=14, dense_k=4, ref=(0.0, 0.0, 1.0), base_cap=0.6):
    """A tube through station points C (radius per station; a zero last radius = the tip pole); region per band.
    dense: Catmull-Rom subdivided x dense_k between stations (radii / regions follow the coarse band)."""
    C = np.asarray(C, float)
    radii = np.asarray(radii, float)
    if not dense:
        V, F, R, S, s_st = tube(C, radii, sides, regions, ref=ref, phase=math.pi / sides, base_cap=base_cap)
        return V, F, R, S
    Cd = catmull(C, dense_k)
    u_st = np.arange(len(C), dtype=float)
    u_d = np.linspace(0.0, len(C) - 1, len(Cd))
    rd = np.interp(u_d, u_st, radii)
    rd[-1] = radii[-1]
    reg_d = [regions[0]] + [regions[min(int(math.ceil(u_d[b] - 1e-9)), len(regions) - 1)] for b in range(1, len(Cd))]
    V, F, R, S, s_st = tube(Cd, rd, dense_sides, reg_d, ref=ref, phase=math.pi / dense_sides, base_cap=base_cap)
    return V, F, R, S


# --------------------------------------------------------------------------- flat (elliptical) tube: wing bones
def flat_tube(C, half_w, half_d, plane_n, regions, sides, base_cap=0.5, tip_cap=0.5):
    """Closed tube along C with an elliptical section: half width half_w[i] IN the plane whose normal is plane_n
    (perpendicular to the tangent), half depth half_d[i] along that normal. A zero half width at the last station =
    a pointed tip pole; otherwise a rounded tip pole tip_cap x half width past the end. Base pole base_cap x w back."""
    C = np.asarray(C, float)
    hw = np.asarray(half_w, float); hd = np.asarray(half_d, float)
    n = unit(plane_n)
    T = np.gradient(C, axis=0)
    T = np.array([unit(t) for t in T])
    B = np.array([unit(np.cross(n, t)) for t in T])              # in-plane width direction
    N = np.array([unit(np.cross(t, b)) for t, b in zip(T, B)])  # the plane normal, re-orthogonalised
    s_st = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(C, axis=0), axis=1))])
    V, S, rings = [], [], []
    rings.append([len(V)]); V.append(C[0] - T[0] * hw[0] * base_cap); S.append(0.0)
    th = math.pi / sides + 2 * math.pi * np.arange(sides) / sides
    for i in range(len(C)):
        if hw[i] <= 1e-9:
            rings.append([len(V)]); V.append(C[i]); S.append(s_st[i])
            break
        idx = []
        for t in th:
            idx.append(len(V)); V.append(C[i] + hw[i] * math.cos(t) * B[i] + hd[i] * math.sin(t) * N[i]); S.append(s_st[i])
        rings.append(idx)
    if len(rings[-1]) > 1:
        rings.append([len(V)]); V.append(C[-1] + T[-1] * hw[-1] * tip_cap); S.append(s_st[-1])
    V = np.array(V)
    regs = [regions[min(k, len(regions) - 1)] for k in range(len(rings) - 1)]
    F, R = _sweep(rings, regs, V)
    return V, F, R, np.array(S), s_st


# --------------------------------------------------------------------------- fur tuft (card)
def tuft(root, direction, length, width, thick, droop_bend, tip_share, regions, dense, seed=0.0):
    """One chunky fur card: a flattened leaf along a quadratic centre line from root along direction, bent down by
    droop_bend (world z at the middle). Width: blunt root (60 %), widest at 35 %, then a pointed tip; flat across the
    horizontal tangent (the card lies on the shoulder). regions = (base, tip): the last tip_share of the card is the
    lighter tip tone (a cut between stations, a straight line across the card)."""
    r0 = np.asarray(root, float)
    d = unit(direction)
    tip = r0 + d * length
    mid = (r0 + tip) / 2 + np.array([0.0, 0.0, -droop_bend])
    ns = 9 if dense else 5
    s = np.linspace(0.0, 1.0, ns)
    C = ((1 - s) ** 2)[:, None] * r0 + (2 * (1 - s) * s)[:, None] * mid + (s ** 2)[:, None] * tip
    prof = np.where(s < 0.35, 0.60 + 0.40 * np.sin(0.5 * math.pi * s / 0.35), np.cos(0.5 * math.pi * (s - 0.35) / 0.65) ** 0.8)
    hw = width * 0.5 * prof
    hw[-1] = 0.0
    hd = thick * 0.5 * np.maximum(prof, 0.25)
    side_h = np.cross([0.0, 0.0, 1.0], d)
    if np.linalg.norm(side_h) < 1e-6:
        side_h = np.array([1.0, 0.0, 0.0])
    n = unit(np.cross(d, side_h))                       # card normal (outward / up), so the width runs horizontally
    regs = [regions[0]] + [regions[1] if s[k] > 1.0 - tip_share + 1e-9 else regions[0] for k in range(1, ns)]
    V, F, R, S, s_st = flat_tube(C, hw, hd, n, regs, 10 if dense else 5, base_cap=0.4)
    return V, F, R


# --------------------------------------------------------------------------- wing membrane slab
def inside_poly(P, poly):
    """even-odd point-in-polygon for points P (n, 2) against poly (m, 2)"""
    P = np.asarray(P, float); q = np.asarray(poly, float)
    x, z = P[:, 0], P[:, 1]
    ins = np.zeros(len(P), bool)
    for k in range(len(q)):
        a, b = q[k], q[(k + 1) % len(q)]
        cross = (a[1] > z) != (b[1] > z)
        xi = a[0] + (z - a[1]) * (b[0] - a[0]) / np.where(np.abs(b[1] - a[1]) < 1e-12, 1e-12, b[1] - a[1])
        ins ^= cross & (x < xi)
    return ins


def nearest_on_poly(p, poly):
    q = np.asarray(poly, float)
    best, bd = None, 1e9
    for k in range(len(q)):
        a, b = q[k], q[(k + 1) % len(q)]
        ab = b - a
        t = float(np.clip(np.dot(p - a, ab) / max(np.dot(ab, ab), 1e-12), 0.0, 1.0))
        c = a + t * ab
        d = float(np.linalg.norm(p - c))
        if d < bd:
            best, bd = c, d
    return best, bd


def torn_hole(cx, cz, rx, rz, n, jag, seed, rot=0.0):
    """an irregular torn outline: n points round an ellipse, radius alternating in / out (jag) with hash noise"""
    out = []
    for k in range(n):
        t = rot + 2 * math.pi * k / n + 0.35 * (2 * math.pi / n) * (2 * _h01(k, seed + 3) - 1)
        r = 1.0 - (jag * (0.55 + 0.45 * _h01(k, seed + 7)) if k % 2 else 0.12 * _h01(k, seed + 11))
        out.append((cx + rx * r * math.cos(t), cz + rz * r * math.sin(t)))
    return np.array(out)


def membrane(top2, bot2, us, nv, ypos, thick, holes, rag, seed, region_of_v, rag_cols=20, snap_max=0.45):
    """Wing membrane in the wing's (x, z) plane, lifted to 3D by ypos(x, z, v) -> y. top2 / bot2: (n, 2) polylines
    (the bone line and the trailing edge), both running root -> tip, sampled by arc-length share at the column
    stations us (sorted, 0 .. 1; extra close pairs = thin vein columns); P(u, v) = (1 - v) Bot(u) + v Top(u).
    rag: ragged trailing edge depth -- notches on a regular rag_cols grid, interpolated to the stations (a vein
    station never makes its own sliver notch). holes: torn outlines (polygons in x, z): cells whose centre falls
    inside are dropped; the rim vertices snap toward the outline (at most snap_max x the local cell size) so a hole
    follows its jagged polygon, not the grid. Two sheets thick apart along y; every boundary edge of the kept cells
    gets a wall quad -> closed. Returns V, F, R, UV (per vertex (u, v)), info."""
    us = np.asarray(us, float)
    nu = len(us) - 1

    def sample(P, u):
        P = np.asarray(P, float)
        L = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
        t = u * L[-1]
        return np.stack([np.interp(t, L, P[:, 0]), np.interp(t, L, P[:, 1])], 1)
    Tp = sample(top2, us)
    Bp = sample(bot2, us)
    ug = np.linspace(0.0, 1.0, rag_cols + 1)
    kg = np.array([(0.35 + 0.65 * _h01(i + 1, seed)) * (1.0 if i % 2 == 1 else 0.25) for i in range(rag_cols + 1)])
    kg[0] = kg[-1] = 0.0
    kk = np.interp(us, ug, kg)
    Bp = Bp + (Tp - Bp) * (rag * kk)[:, None]
    vs = np.linspace(0.0, 1.0, nv + 1)
    P2 = (1 - vs)[None, :, None] * Bp[:, None, :] + vs[None, :, None] * Tp[:, None, :]     # (nu+1, nv+1, 2)
    keep = np.ones((nu, nv), bool)
    cen = (P2[:-1, :-1] + P2[1:, :-1] + P2[:-1, 1:] + P2[1:, 1:]) / 4.0
    dropped = 0
    for poly in holes:
        inside = inside_poly(cen.reshape(-1, 2), poly).reshape(nu, nv)
        dropped += int((inside & keep).sum())
        keep &= ~inside
    # torn rims: interior vertices touching both a kept and a dropped cell snap toward the nearest hole outline
    t_drop = np.zeros((nu + 1, nv + 1), bool); t_keep = np.zeros((nu + 1, nv + 1), bool)
    for i in range(nu):
        for j in range(nv):
            (t_keep if keep[i, j] else t_drop)[i:i + 2, j:j + 2] = True
    moved = 0
    P0 = P2.copy()
    for i in range(1, nu):
        for j in range(1, nv):
            if t_drop[i, j] and t_keep[i, j]:
                p = P0[i, j]
                cands = [nearest_on_poly(p, poly) for poly in holes]
                c, d = min(cands, key=lambda cd: cd[1])
                h = min(np.linalg.norm(P0[i + 1, j] - P0[i - 1, j]), np.linalg.norm(P0[i, j + 1] - P0[i, j - 1])) * 0.5
                lim = snap_max * h
                if d > 1e-9:
                    P2[i, j] = p + (c - p) * min(1.0, lim / d)
                    moved += 1
    # vertices (only those used by a kept cell): two sheets
    used = np.zeros((nu + 1, nv + 1), bool)
    for i in range(nu):
        for j in range(nv):
            if keep[i, j]:
                used[i:i + 2, j:j + 2] = True
    idx = -np.ones((nu + 1, nv + 1, 2), int)
    V, UV = [], []
    for i in range(nu + 1):
        for j in range(nv + 1):
            if not used[i, j]:
                continue
            x, z = P2[i, j]
            y = ypos(x, z, vs[j])
            for sh, off in ((0, -0.5 * thick), (1, 0.5 * thick)):
                idx[i, j, sh] = len(V); V.append((x, y + off, z)); UV.append((us[i], vs[j]))
    V = np.array(V)
    F, R = [], []

    def add(face, reg, out_dir):
        q = V[face]
        nrm = np.cross(q[1] - q[0], q[2] - q[0]) + np.cross(q[2] - q[0], q[3] - q[0])
        F.append(face if np.dot(nrm, out_dir) >= 0 else face[::-1]); R.append(reg)
    for i in range(nu):
        for j in range(nv):
            if not keep[i, j]:
                continue
            reg = region_of_v(0.5 * (vs[j] + vs[j + 1]), 0.5 * (us[i] + us[i + 1]))
            c0 = [idx[i, j, 0], idx[i + 1, j, 0], idx[i + 1, j + 1, 0], idx[i, j + 1, 0]]
            c1 = [idx[i, j, 1], idx[i + 1, j, 1], idx[i + 1, j + 1, 1], idx[i, j + 1, 1]]
            add(c0, reg, np.array([0.0, -1.0, 0.0]))
            add(c1, reg, np.array([0.0, 1.0, 0.0]))
            cc = V[c0].mean(0)
            for a0, b0, (ni, nj) in (((i, j), (i + 1, j), (i, j - 1)), ((i + 1, j), (i + 1, j + 1), (i + 1, j)),
                                     ((i + 1, j + 1), (i, j + 1), (i, j + 1)), ((i, j + 1), (i, j), (i - 1, j))):
                if 0 <= ni < nu and 0 <= nj < nv and keep[ni, nj]:
                    continue
                w = [idx[a0[0], a0[1], 0], idx[b0[0], b0[1], 0], idx[b0[0], b0[1], 1], idx[a0[0], a0[1], 1]]
                em = (V[w[0]] + V[w[1]]) / 2
                add(w, reg, em - cc)
    info = {"cells": int(nu * nv), "kept_cells": int(keep.sum()), "hole_cells_dropped": dropped, "rim_snapped": moved,
            "top_len": round(float(np.linalg.norm(np.diff(Tp, axis=0), axis=1).sum()), 4),
            "trailing_len": round(float(np.linalg.norm(np.diff(Bp, axis=0), axis=1).sum()), 4)}
    return V, F, R, np.array(UV), info


# --------------------------------------------------------------------------- compound eye
def compound_eye(centre, axis, radius, dense, up_hint=(0.0, 0.0, 1.0), facets=("eye", "eye_facet")):
    """Closed eye ball (lathe sphere, front pole on +axis). The front cells alternate the two facet regions in a
    checker over (ring, sector): the compound-eye facet pattern as two close reds (no crease lines). The back half
    (buried in the skull) is the base region."""
    n_ring = 14 if dense else 7
    n_sec = 24 if dense else 14
    prof = []
    for k in range(n_ring + 1):
        a = math.pi * k / n_ring                      # 0 = front pole .. pi = back pole
        prof.append((radius * math.sin(a), radius * math.cos(a)))
    prof[0] = (0.0, radius); prof[-1] = (0.0, -radius)
    a_, u_, v_ = frame_from_axis(axis, up_hint)
    c = np.asarray(centre, float)
    th = math.pi / n_sec + 2 * math.pi * np.arange(n_sec) / n_sec
    V, rings = [], []
    for (r, h) in prof:
        if r <= 1e-9:
            rings.append([len(V)]); V.append(c + a_ * h); continue
        idx = []
        for t in th:
            idx.append(len(V)); V.append(c + a_ * h + r * (math.cos(t) * u_ + math.sin(t) * v_))
        rings.append(idx)
    F, R = [], []
    for k in range(n_ring):
        A, B = rings[k], rings[k + 1]
        front = k < (n_ring * 0.62)
        for i in range(n_sec):
            reg = facets[(k + i) % 2] if (front and k > 0) else facets[0]
            if dense:
                reg = facets[((k // 2) + (i // 2)) % 2] if (front and k > 1) else facets[0]
            if len(A) == 1:
                F.append([A[0], B[(i + 1) % n_sec], B[i]])
            elif len(B) == 1:
                F.append([A[i], A[(i + 1) % n_sec], B[0]])
            else:
                F.append([A[i], A[(i + 1) % n_sec], B[(i + 1) % n_sec], B[i]])
            R.append(reg)
    V = np.array(V)
    return V, orient_outward(V, F, c), R
