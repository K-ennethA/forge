"""Rasterise UV-space region masks for g3: eye region and brow region (by face 3D position), 4096^2, saved as PNG."""
import bpy, numpy as np, sys
out = sys.argv[sys.argv.index("--") + 1]
o = [o for o in bpy.data.objects if o.type == "MESH"][0]; me = o.data; mw = o.matrix_world
uvl = me.uv_layers.active.data; N = 4096
regions = {"eye": lambda c: 0.010 < abs(c.x) < 0.072 and 0.143 < c.z < 0.180 and c.y < -0.05,
           "brow": lambda c: 0.006 < abs(c.x) < 0.095 and 0.172 < c.z < 0.218 and c.y < -0.05}
for name, f in regions.items():
    img = bpy.data.images.new("m_" + name, N, N, alpha=False); buf = np.zeros((N, N), np.float32)
    tris = []
    for p in me.polygons:
        if f(mw @ p.center):
            uv = [uvl[i].uv for i in p.loop_indices]
            for k in range(1, len(uv) - 1): tris.append((uv[0], uv[k], uv[k + 1]))
    for a, b, c in tris:
        P = np.array([[a.x, a.y], [b.x, b.y], [c.x, c.y]]) * (N - 1)
        x0, y0 = np.floor(P.min(0)).astype(int) - 1; x1, y1 = np.ceil(P.max(0)).astype(int) + 1
        x0, y0 = max(x0, 0), max(y0, 0); x1, y1 = min(x1, N - 1), min(y1, N - 1)
        if x1 < x0 or y1 < y0: continue
        X, Y = np.meshgrid(np.arange(x0, x1 + 1), np.arange(y0, y1 + 1))
        d = (P[1, 1] - P[2, 1]) * (P[0, 0] - P[2, 0]) + (P[2, 0] - P[1, 0]) * (P[0, 1] - P[2, 1])
        if abs(d) < 1e-12: continue
        l1 = ((P[1, 1] - P[2, 1]) * (X - P[2, 0]) + (P[2, 0] - P[1, 0]) * (Y - P[2, 1])) / d
        l2 = ((P[2, 1] - P[0, 1]) * (X - P[2, 0]) + (P[0, 0] - P[2, 0]) * (Y - P[2, 1])) / d
        ins = (l1 >= -0.02) & (l2 >= -0.02) & (1 - l1 - l2 >= -0.02)
        buf[Y[ins], X[ins]] = 1
    np.save(out + "/mask_%s.npy" % name, buf[::-1])  # flip to image row order (top = v 1)
    print("MASK", name, len(tris), "tris", int(buf.sum()), "px")
