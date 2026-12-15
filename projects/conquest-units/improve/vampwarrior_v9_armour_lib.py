# vampwarrior v9 ARMOUR PROOF: the authored hard-surface plate toolkit (Blender python: numpy + mathutils BVH).
# A plate is DESIGNED in a 2D parameter space laid on a body region (u = arc length round the region axis, v = length
# along it): an outline (sweep grid between two traced chains, or a quad cage subdivided per facet) + a per-vertex
# height (ridges / keels). It is then CONFORMED: the reference surface under it = max(skin + clearance, the outer surface
# of the plates below + gap), processed into a designed form (concave-envelope 'hull' along v = straight facets that
# bridge creases instead of following soft anatomy; row hull = convex cross-sections; inflate-only smoothing), and
# SOLIDIFIED: top surface at thickness + height, a chamfer loop (bevel) outside the outline, a wall, and the inner
# surface. Sharp edges on the outline / chamfer / ridges, flat palette materials per face (trim polygons / ridge strips).
import math
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree


# ----------------------------------------------------------------------------------------------- small mesh helpers
def tri_list(F):
    T = []
    for f in F:
        for k in range(1, len(f) - 1):
            T.append([f[0], f[k], f[k + 1]])
    return T


def vnormals(V, F):
    N = np.zeros_like(V)
    for f in F:
        for k in range(1, len(f) - 1):
            n = np.cross(V[f[k]] - V[f[0]], V[f[k + 1]] - V[f[0]])
            for i in (f[0], f[k], f[k + 1]):
                N[i] += n
    return N / (np.linalg.norm(N, axis=1, keepdims=True) + 1e-12)


def boundary_loops(F):
    """oriented boundary loops (faces CCW -> loops CCW, interior on the left)."""
    cnt = {}
    for f in F:
        for k in range(len(f)):
            a, b = f[k], f[(k + 1) % len(f)]
            cnt[(a, b)] = cnt.get((a, b), 0) + 1
    nxt = {}
    for (a, b) in cnt:
        if (b, a) not in cnt:
            nxt[a] = b
    loops, seen = [], set()
    for s in list(nxt):
        if s in seen:
            continue
        L = [s]; seen.add(s); c = nxt[s]
        while c != s and c not in seen:
            L.append(c); seen.add(c); c = nxt.get(c, s)
        loops.append(L)
    return loops


def signed_volume(V, F):
    s = 0.0
    for a, b, c in tri_list(F):
        s += np.dot(V[a], np.cross(V[b], V[c]))
    return s / 6.0


def smoothstep(e0, e1, x):
    t = np.clip((np.asarray(x, float) - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def pl_interp(pts, x):
    """piecewise-linear chain [(x, y), ...] (x ascending) evaluated at x."""
    p = np.asarray(pts, float)
    return np.interp(x, p[:, 0], p[:, 1])


def seg_dist(P, A, B):
    P = np.atleast_2d(P); A = np.asarray(A, float); B = np.asarray(B, float)
    d = B - A; L2 = max(float(d @ d), 1e-12)
    t = np.clip(((P - A) @ d) / L2, 0, 1)
    return np.linalg.norm(P - (A + t[:, None] * d), axis=1)


def poly_dist(P, poly):
    return np.min([seg_dist(P, poly[i], poly[i + 1]) for i in range(len(poly) - 1)], axis=0)


def inside(P, poly):
    P = np.atleast_2d(P); poly = np.asarray(poly, float)
    x, y = P[:, 0], P[:, 1]; res = np.zeros(len(P), bool)
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]; x2, y2 = poly[(i + 1) % n]
        c = ((y1 > y) != (y2 > y)) & (x < (x2 - x1) * (y - y1) / (y2 - y1 + 1e-12) + x1)
        res ^= c
    return res


# ----------------------------------------------------------------------------------------------- region frames
class Region:
    """a body region with an axis polyline (bottom -> top, or elbow -> wrist), parallel-transported frames and a
    cylindrical raster of reference radii. param: u = theta * Rn (theta 0 = F0 direction, + toward F1 = T x F0),
    v = arc length along the axis from its first point."""

    def __init__(self, name, axis_pts, front, Rn, dv=0.01, dth_deg=2.0, period=True):
        self.name = name
        P = np.asarray(axis_pts, float)
        # densify (linear), then smooth the interior so the frames turn gently at polyline corners
        seg = np.linalg.norm(np.diff(P, axis=0), axis=1)
        L = float(seg.sum())
        n = max(int(L / 0.01), 8)
        s = np.r_[0, np.cumsum(seg)]
        ss = np.linspace(0, L, n + 1)
        Q = np.stack([np.interp(ss, s, P[:, k]) for k in range(3)], 1)
        for _ in range(30):
            Q[1:-1] = 0.5 * Q[1:-1] + 0.25 * (Q[:-2] + Q[2:])
        seg = np.linalg.norm(np.diff(Q, axis=0), axis=1)
        self.s = np.r_[0, np.cumsum(seg)]
        self.Q = Q
        T = np.gradient(Q, axis=0); T /= np.linalg.norm(T, axis=1, keepdims=True)
        self.T = T
        F0 = np.zeros_like(Q)
        f = np.asarray(front, float)
        f = f - T[0] * (f @ T[0]); f /= np.linalg.norm(f)
        F0[0] = f
        for i in range(1, len(Q)):              # parallel transport
            f = F0[i - 1] - T[i] * (F0[i - 1] @ T[i]); f /= np.linalg.norm(f); F0[i] = f
        self.F0 = F0
        self.F1 = np.cross(T, F0)
        self.L = float(self.s[-1])
        self.Rn = float(Rn)
        self.dv = dv; self.dth = math.radians(dth_deg)
        self.period = period

    def frame(self, v):
        v = np.clip(np.asarray(v, float), 0, self.L)
        idx = lambda A: np.stack([np.interp(v, self.s, A[:, k]) for k in range(3)], -1)
        P, T, F0, F1 = idx(self.Q), idx(self.T), idx(self.F0), idx(self.F1)
        return P, T, F0, F1

    def dirs(self, u, v):
        th = np.asarray(u, float) / self.Rn
        P, T, F0, F1 = self.frame(v)
        D = np.cos(th)[..., None] * F0 + np.sin(th)[..., None] * F1
        return P, D

    def point(self, u, v, r):
        P, D = self.dirs(u, v)
        return P + D * np.asarray(r, float)[..., None]

    def uv_of(self, X):
        """world points -> (u, v, r) (nearest axis sample; for diagnostics / stamping)."""
        X = np.atleast_2d(X)
        d = ((X[:, None, :] - self.Q[None, :, :]) ** 2).sum(2)
        i = d.argmin(1)
        rel = X - self.Q[i]
        v = self.s[i] + (rel * self.T[i]).sum(1)
        a = (rel * self.F0[i]).sum(1); b = (rel * self.F1[i]).sum(1)
        return np.arctan2(b, a) * self.Rn, v, np.hypot(a, b)


class HRegion(Region):
    """a near-vertical region (torso, leg) with HORIZONTAL slices: v = z - z0, frames fixed (F0 = front -y, F1 = +x,
    T = +z), the axis point at each height interpolated from axis_pts (any order). theta + toward +x."""

    def __init__(self, name, axis_pts, Rn, z0, dv=0.01, dth_deg=2.0):
        P = np.asarray(axis_pts, float)
        P = P[np.argsort(P[:, 2])]
        self.name = name
        self.Pz = P
        self.z0 = float(z0)
        self.Rn = float(Rn)
        self.dv = dv; self.dth = math.radians(dth_deg)
        self.L = float(P[-1, 2] - z0)
        self.period = True
        zs = np.linspace(P[0, 2], P[-1, 2], 400)
        self.Q = np.stack([np.interp(zs, P[:, 2], P[:, 0]), np.interp(zs, P[:, 2], P[:, 1]), zs], 1)
        self.s = zs - self.z0
        self.T = np.tile([0.0, 0.0, 1.0], (len(zs), 1))
        self.F0 = np.tile([0.0, -1.0, 0.0], (len(zs), 1))
        self.F1 = np.tile([1.0, 0.0, 0.0], (len(zs), 1))

    def frame(self, v):
        z = self.z0 + np.asarray(v, float)
        P = np.stack([np.interp(z, self.Pz[:, 2], self.Pz[:, 0]), np.interp(z, self.Pz[:, 2], self.Pz[:, 1]), z], -1)
        sh = P.shape
        T = np.broadcast_to(np.array([0.0, 0.0, 1.0]), sh)
        F0 = np.broadcast_to(np.array([0.0, -1.0, 0.0]), sh)
        F1 = np.broadcast_to(np.array([1.0, 0.0, 0.0]), sh)
        return P, T, F0, F1


def ray_first(bvh, o, d, maxd):
    h = bvh.ray_cast(Vector(o), Vector(d), maxd)
    return None if h[0] is None else h[3]


def ray_last(bvh, o, d, maxd):
    """the farthest hit along the ray within maxd (open shells: inner then outer wall)."""
    best = None; start = Vector(o); dd = Vector(d); travelled = 0.0
    for _ in range(12):
        h = bvh.ray_cast(start, dd, maxd - travelled)
        if h[0] is None:
            break
        travelled += h[3]
        best = travelled
        start = h[0] + dd * 1e-4; travelled += 1e-4
    return best


class Raster:
    """reference radii on a (theta, v) grid of a region: r = max(skin_first_hit + clear, plate_last_hit + gap),
    then processed. Sampled bilinearly (theta periodic when the window is the full turn)."""

    def __init__(self, reg, th0, th1, v0, v1, skin_bvh, clear, plates=(), gap=0.010, rmax=1.6, full=False,
                 skin_rmax=None, dilate=2):
        self.reg = reg
        self.full = full
        if full:
            nth = int(round(2 * math.pi / reg.dth))
            self.th = -math.pi + np.arange(nth) * (2 * math.pi / nth)
        else:
            nth = max(int(math.ceil((th1 - th0) / reg.dth)) + 1, 3)
            self.th = np.linspace(th0, th1, nth)
        nv = max(int(math.ceil((v1 - v0) / reg.dv)) + 1, 3)
        self.v = np.linspace(v0, v1, nv)
        TH, VV = np.meshgrid(self.th, self.v, indexing="ij")
        P, D = reg.dirs(TH * reg.Rn, VV)
        R = np.full(TH.shape, np.nan)
        RP = np.full(TH.shape, -1.0)
        srm = skin_rmax or rmax
        for i in range(TH.shape[0]):
            for j in range(TH.shape[1]):
                r = ray_first(skin_bvh, P[i, j], D[i, j], srm)
                if r is not None:
                    R[i, j] = r + clear
                for pb in plates:
                    rp = ray_last(pb, P[i, j], D[i, j], rmax)
                    if rp is not None:
                        RP[i, j] = max(RP[i, j], rp + gap)
        # dilate the plates-below layer by `dilate` cells (a 3x3 max filter): a bilinear sample between a cell on a
        # lower plate and one off it must not ramp through that plate's edge
        for _ in range(dilate if plates else 0):
            Rp_ = np.pad(RP, 1, mode="wrap" if full else "edge")
            if full:
                Rp_[:, 0] = Rp_[:, 1]; Rp_[:, -1] = Rp_[:, -2]
            st_ = [Rp_[1 + di:Rp_.shape[0] - 1 + di, 1 + dj:Rp_.shape[1] - 1 + dj] for di in (-1, 0, 1) for dj in (-1, 0, 1)]
            RP = np.max(np.stack(st_), 0)
        self.skin_miss = int(np.isnan(R).sum())
        R = self._fill(R)
        self.R0 = R.copy()
        self.RP = RP
        self.R = np.maximum(R, RP)

    def _fill(self, R):
        R = R.copy()
        if np.isnan(R).all():
            return np.full(R.shape, 0.2)
        for _ in range(200):
            m = np.isnan(R)
            if not m.any():
                break
            Rp = np.pad(R, 1, mode="edge")
            nb = np.stack([Rp[:-2, 1:-1], Rp[2:, 1:-1], Rp[1:-1, :-2], Rp[1:-1, 2:]])
            with np.errstate(all="ignore"):
                mean = np.nanmean(nb, 0)
            R[m] = mean[m]
        return R

    def grid(self):
        """(theta, v) arrays matching R (for designed radial offsets / minimum radii)."""
        return np.meshgrid(self.th, self.v, indexing="ij")

    def apply(self, fn, mode="add"):
        TH, VV = self.grid()
        x = fn(TH, VV)
        self.R = self.R + x if mode == "add" else np.maximum(self.R, x)
        if mode == "max":
            self.R0 = np.maximum(self.R0, x)

    # ---- designed-form processing
    def hull_v(self, max_lift=None):
        """per theta column: the upper concave envelope of r(v) -> straight facets over creases / under the bust.
        max_lift(theta) (optional): 0..1 weight on the lift per column (the back hugs: no slab over the lumbar)."""
        R_in = self.R.copy()
        for i in range(self.R.shape[0]):
            r = self.R[i]; v = self.v
            # upper hull (monotone chain) of points (v, r)
            H = []
            for k in range(len(v)):
                while len(H) >= 2:
                    (x1, y1), (x2, y2) = (v[H[-2]], r[H[-2]]), (v[H[-1]], r[H[-1]])
                    if (x2 - x1) * (r[k] - y1) - (y2 - y1) * (v[k] - x1) >= 0:
                        H.pop()
                    else:
                        break
                H.append(k)
            self.R[i] = np.interp(v, v[H], r[H])
            if max_lift is not None:                 # a per-column WEIGHT on the lift (no kinks along v)
                self.R[i] = R_in[i] + (self.R[i] - R_in[i]) * max_lift(self.th[i])

    def hull_row(self):
        """per v row (full turn only): the convex hull of the cross-section, re-sampled in theta."""
        assert self.full
        for j in range(self.R.shape[1]):
            r = self.R[:, j]
            X = np.stack([r * np.cos(self.th), r * np.sin(self.th)], 1)
            hv = _convex_hull(X)
            P = X[hv]
            # ray from the origin at each theta to the hull polygon (the origin is inside: one forward crossing)
            out = r.copy()
            for i, t in enumerate(self.th):
                d = np.array([math.cos(t), math.sin(t)])
                for k in range(len(P)):
                    a, b = P[k], P[(k + 1) % len(P)]
                    e = b - a
                    den = d[0] * (-e[1]) + d[1] * e[0]
                    if abs(den) < 1e-12:
                        continue
                    s_ = (a[0] * (-e[1]) + a[1] * e[0]) / den
                    w_ = (d[0] * a[1] - d[1] * a[0]) / den
                    if s_ > 0 and -1e-9 <= w_ <= 1 + 1e-9:
                        out[i] = max(r[i], s_)
                        break
            self.R[:, j] = out

    def inflate(self, it=10, lam=0.5):
        for _ in range(it):
            Rp = np.pad(self.R, ((1, 1), (1, 1)), mode="wrap" if self.full else "edge")
            if self.full:
                Rp[:, 0] = Rp[:, 1]; Rp[:, -1] = Rp[:, -2]
            avg = 0.25 * (Rp[:-2, 1:-1] + Rp[2:, 1:-1] + Rp[1:-1, :-2] + Rp[1:-1, 2:])
            self.R = np.maximum(self.R, self.R + lam * (avg - self.R))

    def smooth(self, it=4, lam=0.5, keep_min=True):
        base = self.R.copy()
        for _ in range(it):
            Rp = np.pad(self.R, ((1, 1), (1, 1)), mode="wrap" if self.full else "edge")
            if self.full:
                Rp[:, 0] = Rp[:, 1]; Rp[:, -1] = Rp[:, -2]
            avg = 0.25 * (Rp[:-2, 1:-1] + Rp[2:, 1:-1] + Rp[1:-1, :-2] + Rp[1:-1, 2:])
            self.R = self.R + lam * (avg - self.R)
        if keep_min:                            # never below the reference (skin + clearance / plates below + gap)
            self.R = np.maximum(self.R, np.maximum(self.R0, self.RP))

    def sample(self, u, v):
        th = np.asarray(u, float) / self.reg.Rn
        v = np.asarray(v, float)
        if self.full:
            per = 2 * math.pi
            x = (th - self.th[0]) % per / (per / len(self.th))
            i0 = np.floor(x).astype(int) % len(self.th); i1 = (i0 + 1) % len(self.th); fx = x - np.floor(x)
        else:
            x = np.clip((th - self.th[0]) / (self.th[1] - self.th[0]), 0, len(self.th) - 1 - 1e-9)
            i0 = np.floor(x).astype(int); i1 = i0 + 1; fx = x - i0
        y = np.clip((v - self.v[0]) / (self.v[1] - self.v[0]), 0, len(self.v) - 1 - 1e-9)
        j0 = np.floor(y).astype(int); j1 = j0 + 1; fy = y - j0
        R = self.R
        return ((1 - fx) * (1 - fy) * R[i0, j0] + fx * (1 - fy) * R[i1, j0] + (1 - fx) * fy * R[i0, j1]
                + fx * fy * R[i1, j1])


def _convex_hull(X):
    idx = sorted(range(len(X)), key=lambda i: (X[i, 0], X[i, 1]))

    def cross(o, a, b):
        return (X[a, 0] - X[o, 0]) * (X[b, 1] - X[o, 1]) - (X[a, 1] - X[o, 1]) * (X[b, 0] - X[o, 0])
    lo, up = [], []
    for i in idx:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], i) <= 0:
            lo.pop()
        lo.append(i)
    for i in reversed(idx):
        while len(up) >= 2 and cross(up[-2], up[-1], i) <= 0:
            up.pop()
        up.append(i)
    return lo[:-1] + up[:-1]


# ----------------------------------------------------------------------------------------------- 2D plate meshes
class Mesh2D:
    def __init__(self, UV, F, H=None, sharp=None, period=None):
        self.UV = np.asarray(UV, float)
        self.F = [list(f) for f in F]
        self.H = np.zeros(len(self.UV)) if H is None else np.asarray(H, float)
        self.sharp = list(sharp or [])          # (a, b) vertex pairs: ridges / creases
        self.period = period                    # u period (closed wrap meshes)
        self._orient()

    def _du(self, a, b):
        d = self.UV[b] - self.UV[a]
        if self.period:
            d[0] = (d[0] + self.period / 2) % self.period - self.period / 2
        return d

    def _orient(self):
        for k, f in enumerate(self.F):
            A = 0.0
            for i in range(len(f)):
                p = self._du(f[0], f[i]); q = self._du(f[0], f[(i + 1) % len(f)])
                A += p[0] * q[1] - p[1] * q[0]
            if A < 0:
                self.F[k] = f[::-1]


def sweep_grid(s_vals, lo, hi, c_fracs, s_is_u=True, wrap_period=None, tip_eps=0.004):
    """rows along s (the sweep coordinate) between two chains lo(s) < hi(s) in the other coordinate; columns at
    c_fracs (0..1 across). A row whose width < tip_eps collapses to ONE vertex (a pointed tip: triangles, no slivers).
    returns Mesh2D + the index grid G[i][k] (i along s, k across)."""
    s_vals = np.asarray(s_vals, float)
    UV, G = [], []
    for s in s_vals:
        a, b = float(lo(s)), float(hi(s))
        if b - a < tip_eps:
            m = 0.5 * (a + b)
            idx = len(UV); UV.append((s, m) if s_is_u else (m, s))
            G.append([idx] * len(c_fracs))
            continue
        row = []
        for c in c_fracs:
            x = a + (b - a) * c
            row.append(len(UV)); UV.append((s, x) if s_is_u else (x, s))
        G.append(row)
    n_s = len(s_vals)
    F = []
    rng = range(n_s) if wrap_period else range(n_s - 1)
    for i in rng:
        i2 = (i + 1) % n_s
        for k in range(len(c_fracs) - 1):
            q = [G[i][k], G[i2][k], G[i2][k + 1], G[i][k + 1]]
            q = list(dict.fromkeys(q))
            if len(q) >= 3:
                F.append(q)
    return Mesh2D(UV, F, period=wrap_period), G


def cage_mesh(CV, CQ, k=4, H=None, ridge_edges=None, kmap=None):
    """a designed quad cage (CV (m,2) uv, CQ quads, H (m,) per-vertex height) subdivided k x k per facet (bilinear;
    shared cage edges share their points). Cage edges listed in ridge_edges (default: every interior cage edge) become
    sharp chains. Triangles may be given as quads with a repeated vertex [a, b, c, c]."""
    CV = np.asarray(CV, float); H = np.zeros(len(CV)) if H is None else np.asarray(H, float)
    UV = [tuple(p) for p in CV]; HH = list(H)
    epts = {}

    def edge_pts(a, b):
        key = (min(a, b), max(a, b))
        if key not in epts:
            ids = []
            for t in range(1, k):
                f = t / k
                p = CV[key[0]] * (1 - f) + CV[key[1]] * f
                ids.append(len(UV)); UV.append(tuple(p)); HH.append(H[key[0]] * (1 - f) + H[key[1]] * f)
            epts[key] = ids
        ids = epts[key]
        return ids if a < b else ids[::-1]

    F = []
    for q in CQ:
        q = list(q)
        if len(set(q)) == 3:                   # triangle: subdivide as a fan of strips
            a, b, c = list(dict.fromkeys(q))
            # rows parallel to bc, apex a
            rows = [[a]]
            ab, ac = [a] + edge_pts(a, b) + [b], [a] + edge_pts(a, c) + [c]
            for t in range(1, k + 1):
                if t == k:
                    row = [b] + edge_pts(b, c) + [c]
                else:
                    row = [ab[t]]
                    for s_ in range(1, t):
                        f = s_ / t
                        p = np.array(UV[ab[t]]) * (1 - f) + np.array(UV[ac[t]]) * f
                        h = HH[ab[t]] * (1 - f) + HH[ac[t]] * f
                        row.append(len(UV)); UV.append(tuple(p)); HH.append(h)
                    row.append(ac[t])
                rows.append(row)
            for t in range(k):
                r0, r1 = rows[t], rows[t + 1]
                for s_ in range(t + 1):
                    F.append([r0[s_], r1[s_], r1[s_ + 1]])
                for s_ in range(t):
                    F.append([r0[s_], r1[s_ + 1], r0[s_ + 1]])
            continue
        a, b, c, d = q
        e_ab, e_bc, e_dc, e_ad = edge_pts(a, b), edge_pts(b, c), edge_pts(d, c), edge_pts(a, d)
        grid = [[None] * (k + 1) for _ in range(k + 1)]   # grid[i][j]: i along ab, j along ad
        grid[0][0], grid[k][0], grid[k][k], grid[0][k] = a, b, c, d
        for t in range(1, k):
            grid[t][0] = e_ab[t - 1]; grid[k][t] = e_bc[t - 1]; grid[t][k] = e_dc[t - 1]; grid[0][t] = e_ad[t - 1]
        for i in range(1, k):
            for j in range(1, k):
                fu, fv = i / k, j / k
                p = ((1 - fu) * (1 - fv) * CV[a] + fu * (1 - fv) * CV[b] + fu * fv * CV[c] + (1 - fu) * fv * CV[d])
                h = ((1 - fu) * (1 - fv) * H[a] + fu * (1 - fv) * H[b] + fu * fv * H[c] + (1 - fu) * fv * H[d])
                grid[i][j] = len(UV); UV.append(tuple(p)); HH.append(h)
        for i in range(k):
            for j in range(k):
                F.append([grid[i][j], grid[i + 1][j], grid[i + 1][j + 1], grid[i][j + 1]])
    # sharp chains along the ridge cage edges
    cnt = {}
    for q in CQ:
        qq = list(dict.fromkeys(q))
        for i in range(len(qq)):
            e = (min(qq[i], qq[(i + 1) % len(qq)]), max(qq[i], qq[(i + 1) % len(qq)]))
            cnt[e] = cnt.get(e, 0) + 1
    if ridge_edges is None:
        ridge_edges = [e for e, c in cnt.items() if c == 2]
    sharp = []
    for a, b in ridge_edges:
        chain = [a] + edge_pts(a, b) + [b]
        sharp += list(zip(chain[:-1], chain[1:]))
    return Mesh2D(UV, F, HH, sharp)


# ----------------------------------------------------------------------------------------------- solidify
class Plate:
    """3D solid plate from a Mesh2D on a Region raster."""

    def __init__(self, name, m2, reg, ras, thick, bevel=None, mat="plate", top_mat_fn=None, bevel_mat_fn=None,
                 normal_lift=None, planar=False):
        self.name = name
        UV, F, H = m2.UV, m2.F, m2.H
        n = len(UV)
        base = reg.point(UV[:, 0], UV[:, 1], ras.sample(UV[:, 0], UV[:, 1]))
        N = vnormals(base, F)
        plane = None
        if planar:                               # a flat plate (brooch / setting): base -> the plane through its
            pn = N.mean(0); pn /= np.linalg.norm(pn)          # outermost point along the mean normal
            dmax = float((base @ pn).max())
            base = base + np.outer(dmax - base @ pn, pn)
            N = np.tile(pn, (n, 1)); plane = (pn, dmax)
        top = base + N * (thick + H)[:, None]
        bevel = 0.45 * thick if bevel is None else bevel
        loops = boundary_loops(F)
        V = [top, base]                       # top 0..n-1, inner n..2n-1
        Fo, M = [], []
        for f in F:
            Fo.append(list(f))
            c = UV[f].mean(0)
            M.append(top_mat_fn(c) if top_mat_fn else mat)
            Fo.append([i + n for i in f[::-1]]); M.append(mat)
        nxt = 2 * n
        extra = []
        sharp = [(a, b) for a, b in m2.sharp]
        for L in loops:
            m = len(L)
            bev_uv = np.zeros((m, 2))
            for i, vi in enumerate(L):
                a, b = L[i - 1], L[(i + 1) % m]
                d1 = m2._du(a, vi); d2 = m2._du(vi, b)
                n1 = np.array([d1[1], -d1[0]]); n1 /= np.linalg.norm(n1) + 1e-12
                n2 = np.array([d2[1], -d2[0]]); n2 /= np.linalg.norm(n2) + 1e-12
                nn = n1 + n2
                if np.linalg.norm(nn) < 1e-6:
                    nn = n1
                nn /= np.linalg.norm(nn)
                cosh = max(float(nn @ n1), 0.4)
                bev_uv[i] = UV[vi] + nn * (bevel / cosh)
            bb = reg.point(bev_uv[:, 0], bev_uv[:, 1], ras.sample(bev_uv[:, 0], bev_uv[:, 1]))
            if plane is not None:
                bb = bb + np.outer(plane[1] - bb @ plane[0], plane[0])
            Nb = N[L]
            hb = (0.40 * thick + 0.40 * H[L])
            bev3 = bb + Nb * hb[:, None]
            wal3 = bb + Nb * 0.0
            ib, iw = nxt, nxt + m
            extra += [bev3, wal3]; nxt += 2 * m
            for i in range(m):
                j = (i + 1) % m
                a, b = L[i], L[j]
                bm = bevel_mat_fn(UV[a], UV[b]) if bevel_mat_fn else mat
                Fo.append([b, a, ib + i, ib + j]); M.append(bm)
                Fo.append([ib + j, ib + i, iw + i, iw + j]); M.append(mat)
                Fo.append([iw + j, iw + i, a + n, b + n]); M.append(mat)
                sharp += [(a, b), (ib + i, ib + j), (iw + i, iw + j)]
        Vall = np.vstack(V + extra)
        Fo = [list(dict.fromkeys(f)) for f in Fo]
        keep = [len(f) >= 3 for f in Fo]
        Fo = [f for f, k_ in zip(Fo, keep) if k_]; M = [m_ for m_, k_ in zip(M, keep) if k_]
        if signed_volume(Vall, Fo) < 0:
            Fo = [f[::-1] for f in Fo]
        self.V, self.F, self.M, self.sharp = Vall, Fo, M, sharp
        self.n_top = n
        self.UVtop = UV
        self.uv = None
        # per-vertex 2D uv for the UV map: top / inner from the param, chamfer + wall loops from their uv
        uvv = np.zeros((len(Vall), 2))
        uvv[:n] = UV; uvv[n:2 * n] = UV
        k_ = 2 * n
        for L, e in zip(loops, range(len(loops))):
            m = len(L)
            uvv[k_:k_ + m] = UV[L]; uvv[k_ + m:k_ + 2 * m] = UV[L]
            k_ += 2 * m
        self.uvv = uvv
        self.period = m2.period
        self.W = None

    def outer_bvh(self):
        Ft = [f for f, m in zip(self.F, range(len(self.F)))]
        return BVHTree.FromPolygons(self.V.tolist(), tri_list(self.F))

    def tris(self):
        return sum(len(f) - 2 for f in self.F)
