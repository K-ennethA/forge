"""Blightcap parametric parts (pure numpy, deterministic): the closed pieces that ride on the SDF body shell.

Copied idioms from firefly_parts.py (Part, open_edges, frame_from_axis, orient_outward); the blightcap's own generator
is `lathe2`, a surface of revolution with an EXPLICIT angle list and a per-vertex displacement callback, because every
blightcap part needs one of the two:
    cap      the domed scarlet cap: profile revolved about the cap axis; the callback lifts the FRONT brim (the sheet's
             cap is raised over the face, drooping at the sides / back) and makes it oval (wider than deep)
    gills    the violet gill skirt under the rim: explicit angles per fold (lobe centre .. crease) and the callback
             drops each lobe as a rounded tongue (semicircular cross-section, soft notch at the crease)
    pore     one spore pore: glowing violet disc + dark violet ring, a closed puck seated on the cap surface
    disc     a tiny closed puck (the eye highlights)
Every part is closed (poles on the axis): 0 open edges.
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


def lathe2(profile, seg_regions, thetas, centre, axis, up_hint, disp=None, face_region=None, su=1.0, sv=1.0):
    """profile [(r, h)] (an end with r == 0 is a pole); thetas: explicit ascending angle list in [0, 2pi) (theta 0 = the
    up_hint direction, +90 deg = axis x up_hint); disp(k, theta, r, h) -> (r', h') per vertex (poles get theta 0);
    face_region(k, j) -> region name overrides seg_regions[k] for the quad between angles j, j+1 of segment k.
    su / sv scale the radius along u / v (oval). Returns V, F, R, PARAM (per vertex (k, theta))."""
    a, u, v = frame_from_axis(axis, up_hint)
    c = np.asarray(centre, float)
    n = len(thetas)
    V, F, R, rings, PARAM = [], [], [], [], []
    for k, (r, h) in enumerate(profile):
        if r <= 1e-9:
            hh = disp(k, 0.0, 0.0, h)[1] if disp is not None else h
            rings.append([len(V)]); V.append(c + a * hh); PARAM.append((k, 0.0))
            continue
        idx = []
        for t in thetas:
            rr, hh = disp(k, t, r, h) if disp is not None else (r, h)
            idx.append(len(V))
            V.append(c + a * hh + rr * (math.cos(t) * su * u + math.sin(t) * sv * v))
            PARAM.append((k, t))
        rings.append(idx)
    for k in range(len(profile) - 1):
        A, B = rings[k], rings[k + 1]
        if len(A) == 1 and len(B) == 1:
            continue
        for i in range(n):
            reg = face_region(k, i) if face_region is not None else None
            reg = reg or seg_regions[k]
            i1 = (i + 1) % n
            if len(A) == 1:
                F.append([A[0], B[i1], B[i]])
            elif len(B) == 1:
                F.append([A[i], A[i1], B[0]])
            else:
                F.append([A[i], A[i1], B[i1], B[i]])
            R.append(reg)
    V = np.array(V)
    F = orient_outward(V, F, c + a * np.mean([p[1] for p in profile]))
    return V, F, R, PARAM


def fold_thetas(n_folds, offsets):
    """Explicit angles for a folded skirt: per fold period P the given offsets (fractions of P, ascending in [0, 1))."""
    P = 2.0 * math.pi / n_folds
    return [P * (f + o) for f in range(n_folds) for o in offsets]


def pore(centre, normal, r_glow, r_lip_in, r_lip_out, r_base, lip_h, glow_h, base_d, n, up_hint=(0.0, 0.0, 1.0)):
    """One spore pore: a closed puck seated on the cap. Top: the glowing disc (fan, 'pore_glow') at glow_h over the
    surface, a sloped inner wall up to the dark plum lip ridge ('pore_rim') at r_lip_out / lip_h, its outer slope down
    to the base ring buried base_d under the surface, a bottom pole: 6n tris. (r_lip_in is kept for the signature:
    the flat lip band it made cost 2n tris per pore and read the same at game scale.) Returns V, F, R."""
    prof = [(0.0, glow_h), (r_glow, glow_h), (r_lip_out, lip_h), (r_base, -base_d), (0.0, -base_d)]
    regs = ["pore_glow", "pore_rim", "pore_rim", "pore_rim"]
    th = [2.0 * math.pi * i / n for i in range(n)]
    V, F, R, _ = lathe2(prof, regs, th, centre, normal, up_hint)
    return V, F, R


def disc(centre, normal, r, h, d, n, region, up_hint=(0.0, 0.0, 1.0)):
    """A tiny closed puck on a surface: flat top at h over it (fan), side wall down to d under it, bottom pole: 4n
    tris, every face `region`. Returns V, F, R."""
    prof = [(0.0, h), (r, h), (r, -d), (0.0, -d)]
    th = [2.0 * math.pi * i / n for i in range(n)]
    V, F, R, _ = lathe2(prof, [region] * 3, th, centre, normal, up_hint)
    return V, F, R


def wedge(front_pts, normals, h, d, region):
    """A closed triangular wedge on a surface (the fangs): the 3 surface points lifted h / sunk d along their normals,
    2 caps + 3 side quads = 8 tris, oriented outward. Returns V, F, R."""
    P = np.asarray(front_pts, float); N = np.asarray(normals, float)
    V = np.vstack([P + N * h, P - N * d])
    F = [[0, 1, 2], [3, 5, 4]] + [[(i + 1) % 3, i, i + 3, (i + 1) % 3 + 3] for i in range(3)]
    F = orient_outward(V, F, V.mean(0))
    return V, F, [region] * len(F)
