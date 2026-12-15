"""Vineweave parametric parts (pure numpy, deterministic): the closed pieces that ride on the SDF body shell.

Copied idioms from firefly_parts.py / blightcap_parts.py (Part, open_edges, frame_from_axis, orient_outward, lathe2);
vineweave's own generators:
    sweep      a closed tube along a spine: per-station elliptical section (a = width in the 'side' frame direction,
               b = thickness), pole caps at both ends (an end whose radius reaches 0 is a sharp point = a leaf tip);
               per-face region by arc fraction. Tendrils (round vine -> flat lime leaf blade / blunt lime cap).
    loop_tube  a closed tube along a CLOSED spine (no caps): the twisted vine-band strands.
    lathe2     surface of revolution with an explicit angle list (eye glow discs, eye rims, band knots).
Every part is closed: 0 open edges.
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


def orient_outward(V, F, inside_pt):
    """Flip the whole face list if the signed volume about inside_pt is negative (the path ran the other way)."""
    vol = 0.0
    for f in F:
        p0 = V[f[0]] - inside_pt
        for i in range(1, len(f) - 1):
            vol += np.dot(p0, np.cross(V[f[i]] - inside_pt, V[f[i + 1]] - inside_pt))
    return F if vol >= 0 else [f[::-1] for f in F]


def lathe2(profile, seg_regions, thetas, centre, axis, up_hint, disp=None, su=1.0, sv=1.0):
    """profile [(r, h)] (an end with r == 0 is a pole); thetas: explicit ascending angle list in [0, 2pi);
    disp(k, theta, r, h) -> (r', h'). Returns V, F, R."""
    a, u, v = frame_from_axis(axis, up_hint)
    c = np.asarray(centre, float)
    n = len(thetas)
    V, F, R, rings = [], [], [], []
    for k, (r, h) in enumerate(profile):
        if r <= 1e-9:
            hh = disp(k, 0.0, 0.0, h)[1] if disp is not None else h
            rings.append([len(V)]); V.append(c + a * hh)
            continue
        idx = []
        for t in thetas:
            rr, hh = disp(k, t, r, h) if disp is not None else (r, h)
            idx.append(len(V))
            V.append(c + a * hh + rr * (math.cos(t) * su * u + math.sin(t) * sv * v))
        rings.append(idx)
    for k in range(len(profile) - 1):
        A, B = rings[k], rings[k + 1]
        if len(A) == 1 and len(B) == 1:
            continue
        for i in range(n):
            i1 = (i + 1) % n
            if len(A) == 1:
                F.append([A[0], B[i1], B[i]])
            elif len(B) == 1:
                F.append([A[i], A[i1], B[0]])
            else:
                F.append([A[i], A[i1], B[i1], B[i]])
            R.append(seg_regions[k])
    V = np.array(V)
    F = orient_outward(V, F, c + a * np.mean([p[1] for p in profile]))
    return V, F, R


def _frames(C, side_ref, closed=False):
    """Per-station tangent T, width direction W (perpendicular to T, closest to side_ref x T ... i.e. W = unit(T x side_ref)
    flipped consistently), thickness direction B = W x T."""
    if closed:
        T = np.roll(C, -1, 0) - np.roll(C, 1, 0)
    else:
        T = np.gradient(C, axis=0)
    T = np.array([unit(t) for t in T])
    sr = np.asarray(side_ref, float)
    W = np.array([unit(np.cross(t, sr)) for t in T])
    for i in range(1, len(W)):                       # keep the width direction continuous (no flips)
        if np.dot(W[i], W[i - 1]) < 0:
            W[i] = -W[i]
    Bn = np.array([unit(np.cross(w, t)) for w, t in zip(W, T)])
    return T, W, Bn


def sweep(C, a, b, nseg, regions_of, side_ref=(0.0, 1.0, 0.0), cap0=0.0, cap1=0.0, shape=None, regions2=None):
    """Closed tube along the open spine C (n, 3): station i is an ellipse with half-axes a[i] (along W = the width
    direction, perpendicular to the tangent and to side_ref) and b[i] (along B = thickness). The ends are poles:
    C[0] - T0 * cap0 and C[-1] + T1 * cap1 (cap 0 = a flat-ish fan; a tip whose a, b -> 0 is a sharp point).
    regions_of(s_mid) -> region name per face (s = arc fraction 0..1 at the face). Returns V, F, R, S (arc fraction per
    vertex, used by the vine weights).
    shape(i, ph) -> (kw, kb): optional per-station / per-angle multipliers of the two half-axes (e.g. a leaf midrib);
    regions2(s_mid, ph_mid) -> region: optional per-face region by arc fraction AND section angle (overrides regions_of)."""
    C = np.asarray(C, float)
    n = len(C)
    T, W, Bn = _frames(C, side_ref)
    al = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(C, axis=0), axis=1))])
    s = al / al[-1]
    V, S, rings = [], [], []
    p0 = len(V); V.append(C[0] - T[0] * cap0); S.append(0.0)
    for i in range(n):
        idx = []
        for j in range(nseg):
            ph = 2.0 * math.pi * j / nseg
            kw, kb = shape(i, ph) if shape is not None else (1.0, 1.0)
            V.append(C[i] + kw * a[i] * math.cos(ph) * W[i] + kb * b[i] * math.sin(ph) * Bn[i]); S.append(s[i])
            idx.append(len(V) - 1)
        rings.append(idx)
    p1 = len(V); V.append(C[-1] + T[-1] * cap1); S.append(1.0)
    F, R = [], []
    for j in range(nseg):
        j1 = (j + 1) % nseg
        F.append([p0, rings[0][j1], rings[0][j]]); R.append(regions_of(0.0))
    for i in range(n - 1):
        sm = 0.5 * (s[i] + s[i + 1])
        reg = regions_of(sm)
        for j in range(nseg):
            j1 = (j + 1) % nseg
            F.append([rings[i][j], rings[i][j1], rings[i + 1][j1], rings[i + 1][j]])
            R.append(regions2(sm, 2.0 * math.pi * (j + 0.5) / nseg) if regions2 is not None else reg)
    for j in range(nseg):
        j1 = (j + 1) % nseg
        F.append([rings[-1][j], rings[-1][j1], p1]); R.append(regions_of(1.0))
    V = np.array(V)
    S = np.array(S)
    Fo = []                                           # every face points away from its local spine point
    for f in F:
        q = V[f]
        nrm = np.cross(q[1] - q[0], q[2] - q[0])
        if len(f) == 4:
            nrm = nrm + np.cross(q[2] - q[0], q[3] - q[0])
        k = int(np.clip(np.searchsorted(s, float(np.mean(S[f]))), 0, n - 1))
        ref = C[k]
        if f[-1] == p1 or f[0] == p0:                  # pole fans: reference slightly inside the tube
            ref = C[-1] - T[-1] * 0.01 if p1 in f else C[0] + T[0] * 0.01
        Fo.append(f if np.dot(nrm, q.mean(0) - ref) >= 0 else f[::-1])
    return V, Fo, R, S


def loop_tube(C, r, nseg, region, side_ref=(0.0, 0.0, 1.0)):
    """Closed tube (torus-like, no caps) along the CLOSED spine C (n, 3) with radius r (scalar or per station)."""
    C = np.asarray(C, float)
    n = len(C)
    rr = np.broadcast_to(np.asarray(r, float), (n,))
    T, W, Bn = _frames(C, side_ref, closed=True)
    V, rings = [], []
    for i in range(n):
        idx = []
        for j in range(nseg):
            ph = 2.0 * math.pi * j / nseg
            V.append(C[i] + rr[i] * (math.cos(ph) * W[i] + math.sin(ph) * Bn[i])); idx.append(len(V) - 1)
        rings.append(idx)
    V = np.array(V)
    F = []
    for i in range(n):
        i1 = (i + 1) % n
        for j in range(nseg):
            j1 = (j + 1) % nseg
            f = [rings[i][j], rings[i][j1], rings[i1][j1], rings[i1][j]]
            q = V[f]
            nrm = np.cross(q[1] - q[0], q[2] - q[0]) + np.cross(q[2] - q[0], q[3] - q[0])
            F.append(f if np.dot(nrm, q.mean(0) - 0.5 * (C[i] + C[i1])) >= 0 else f[::-1])
    return V, F, [region] * len(F)
