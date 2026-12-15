"""Rasterise per-texel world |x| and z for brow-box faces into UV space (4096^2, image row order) -> tex/brow_xz.npy"""
import bpy, numpy as np, sys
out = sys.argv[sys.argv.index("--") + 1]
o = [o for o in bpy.data.objects if o.type == "MESH"][0]; me = o.data; mw = o.matrix_world; uvl = me.uv_layers.active.data; N = 4096
X = np.zeros((N, N), np.float32); Z = np.zeros((N, N), np.float32)
for p in me.polygons:
    c = mw @ p.center
    if not (0.004 < abs(c.x) < 0.10 and 0.170 < c.z < 0.225 and c.y < -0.05): continue
    uv = [uvl[i].uv for i in p.loop_indices]
    for k in range(1, len(uv) - 1):
        P = np.array([[uv[0].x, uv[0].y], [uv[k].x, uv[k].y], [uv[k + 1].x, uv[k + 1].y]]) * (N - 1)
        x0, y0 = np.maximum(np.floor(P.min(0)).astype(int) - 1, 0); x1, y1 = np.minimum(np.ceil(P.max(0)).astype(int) + 1, N - 1)
        if x1 < x0 or y1 < y0: continue
        XX, YY = np.meshgrid(np.arange(x0, x1 + 1), np.arange(y0, y1 + 1))
        d = (P[1, 1] - P[2, 1]) * (P[0, 0] - P[2, 0]) + (P[2, 0] - P[1, 0]) * (P[0, 1] - P[2, 1])
        if abs(d) < 1e-12: continue
        l1 = ((P[1, 1] - P[2, 1]) * (XX - P[2, 0]) + (P[2, 0] - P[1, 0]) * (YY - P[2, 1])) / d
        l2 = ((P[2, 1] - P[0, 1]) * (XX - P[2, 0]) + (P[0, 0] - P[2, 0]) * (YY - P[2, 1])) / d
        ins = (l1 >= -0.02) & (l2 >= -0.02) & (1 - l1 - l2 >= -0.02)
        X[YY[ins], XX[ins]] = abs(c.x); Z[YY[ins], XX[ins]] = c.z
np.save(out, np.stack([X[::-1], Z[::-1]])); print("XZ", int((X > 0).sum()))
