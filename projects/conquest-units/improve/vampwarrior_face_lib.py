# vampwarrior face v3: numpy helpers shared by the face scripts (service venv; no Blender).
import numpy as np


def ss(e0, e1, x):
    t = np.clip((np.asarray(x, float) - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def quads_to_tris(Fq):
    t = np.concatenate([Fq[:, [0, 1, 2]], Fq[:, [0, 2, 3]]])
    fid = np.r_[np.arange(len(Fq)), np.arange(len(Fq))]
    ok = (t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 0] != t[:, 2])
    return t[ok], fid[ok]


def vnormals(V, tri):
    n = np.cross(V[tri[:, 1]] - V[tri[:, 0]], V[tri[:, 2]] - V[tri[:, 0]])
    N = np.zeros_like(V)
    for k in range(3):
        np.add.at(N, tri[:, k], n)
    return N / (np.linalg.norm(N, axis=1, keepdims=True) + 1e-15)


def zbuffer_front(V, tri, xs, zs):
    """front (looking +y) depth buffer: min y of the triangles over the (zs x xs) grid; inf where no hit."""
    X, Zg = np.meshgrid(xs, zs)
    dep = np.full(X.shape, np.inf)
    dx, dz = xs[1] - xs[0], zs[1] - zs[0]
    P = V[tri]
    keep = (P[:, :, 0].max(1) >= xs[0]) & (P[:, :, 0].min(1) <= xs[-1]) & \
           (P[:, :, 2].max(1) >= min(zs[0], zs[-1])) & (P[:, :, 2].min(1) <= max(zs[0], zs[-1]))
    for a, b, c in P[keep]:
        i0 = int(np.floor((min(a[0], b[0], c[0]) - xs[0]) / dx)); i1 = int(np.ceil((max(a[0], b[0], c[0]) - xs[0]) / dx))
        j0 = int(np.floor((min(a[2], b[2], c[2]) - zs[0]) / dz)); j1 = int(np.ceil((max(a[2], b[2], c[2]) - zs[0]) / dz))
        if dz < 0:
            j0, j1 = j1, j0
        i0, i1 = max(i0, 0), min(i1 + 1, len(xs)); j0, j1 = max(j0, 0), min(j1 + 1, len(zs))
        if i0 >= i1 or j0 >= j1:
            continue
        px, pz = X[j0:j1, i0:i1], Zg[j0:j1, i0:i1]
        d = (b[0] - a[0]) * (c[2] - a[2]) - (c[0] - a[0]) * (b[2] - a[2])
        if abs(d) < 1e-18:
            continue
        l1 = ((px - a[0]) * (c[2] - a[2]) - (c[0] - a[0]) * (pz - a[2])) / d
        l2 = ((b[0] - a[0]) * (pz - a[2]) - (px - a[0]) * (b[2] - a[2])) / d
        ins = (l1 >= -1e-9) & (l2 >= -1e-9) & (l1 + l2 <= 1 + 1e-9)
        y = a[1] + l1 * (b[1] - a[1]) + l2 * (c[1] - a[1])
        sub = dep[j0:j1, i0:i1]
        sub[ins] = np.minimum(sub[ins], y[ins])
    return dep


def aperture(V, tri, c, R, sp, px_frac=0.004):
    """the visible eyeball (front view) for the ball (c, R): per column x the top / bottom of the visible region.
    -> dict xs, top, bot (nan where none), w_sp, h_pupil_sp, area."""
    px = px_frac * sp
    xs = np.arange(c[0] - 1.3 * R, c[0] + 1.3 * R, px); zs = np.arange(c[2] + 1.1 * R, c[2] - 1.1 * R, -px)
    dep = zbuffer_front(V, tri, xs, zs)
    X, Zg = np.meshgrid(xs, zs)
    r2 = (X - c[0]) ** 2 + (Zg - c[2]) ** 2
    yb = np.where(r2 < R * R, c[1] - np.sqrt(np.maximum(R * R - r2, 0)), np.inf)
    vis = yb < dep - 1e-6 * sp
    top = np.full(len(xs), np.nan); bot = np.full(len(xs), np.nan)
    for i in range(len(xs)):
        r = np.nonzero(vis[:, i])[0]
        if len(r):
            top[i] = zs[r.min()]; bot[i] = zs[r.max()]
    cols = np.nonzero(vis.any(0))[0]
    jc = int(np.argmin(np.abs(xs - c[0])))
    return {"xs": xs, "top": top, "bot": bot, "vis": vis, "zs": zs,
            "w_sp": float((np.ptp(cols) + 1) * px / sp) if len(cols) else 0.0,
            "h_pupil_sp": float(vis[:, jc].sum() * px / sp), "area_sp2": float(vis.sum() * px * px / sp / sp)}


def raster_uv(UVt, size):
    """UVt (n_tri, 3, 2) Blender UVs -> per texel: triangle index (-1 empty) + barycentrics (l0, l1, l2)."""
    H = W = size
    TI = -np.ones((H, W), np.int64); BA = np.zeros((H, W, 3), np.float32)
    P = np.stack([UVt[:, :, 0] * W - 0.5, (1.0 - UVt[:, :, 1]) * H - 0.5], 2)     # pixel coords (col, row)
    for t, (a, b, c) in enumerate(P):
        c0 = int(np.floor(min(a[0], b[0], c[0]))); c1 = int(np.ceil(max(a[0], b[0], c[0])))
        r0 = int(np.floor(min(a[1], b[1], c[1]))); r1 = int(np.ceil(max(a[1], b[1], c[1])))
        c0, r0 = max(c0, 0), max(r0, 0); c1, r1 = min(c1 + 1, W), min(r1 + 1, H)
        if c0 >= c1 or r0 >= r1:
            continue
        cc, rr = np.meshgrid(np.arange(c0, c1), np.arange(r0, r1))
        d = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
        if abs(d) < 1e-12:
            continue
        l1 = ((cc - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (rr - a[1])) / d
        l2 = ((b[0] - a[0]) * (rr - a[1]) - (cc - a[0]) * (b[1] - a[1])) / d
        l0 = 1 - l1 - l2
        ins = (l0 >= -0.02) & (l1 >= -0.02) & (l2 >= -0.02)
        first = ins & (TI[r0:r1, c0:c1] < 0)
        TI[r0:r1, c0:c1][first] = t
        BA[r0:r1, c0:c1][first] = np.stack([l0, l1, l2], -1)[first]
    return TI, BA


def fill_empty(img, covered):
    """every empty texel takes the colour of the nearest covered texel (seam padding)."""
    from scipy import ndimage
    _, idx = ndimage.distance_transform_edt(~covered, return_indices=True)
    return img[idx[0], idx[1]]
