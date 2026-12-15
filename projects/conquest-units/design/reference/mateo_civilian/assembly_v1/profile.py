"""blender -b <blend> --python profile.py -- <out.json> <zmin> <zmax>: per-5mm z slices of the meshes: x range, y range (world)."""
import bpy, sys, json, numpy as np
a = sys.argv[sys.argv.index("--") + 1:]; out, z0, z1 = a[0], float(a[1]), float(a[2])
P = []
for o in bpy.data.objects:
    if o.type != "MESH": continue
    M = np.array(o.matrix_world); V = np.array([v.co[:] for v in o.data.vertices]); P.append(V @ M[:3, :3].T + M[:3, 3])
P = np.concatenate(P); rows = []
for z in np.arange(z0, z1, 0.005):
    m = (P[:, 2] >= z) & (P[:, 2] < z + 0.005)
    if m.sum() < 5: continue
    q = P[m]; rows.append([round(z, 3), round(q[:, 0].min(), 4), round(q[:, 0].max(), 4), round(q[:, 1].min(), 4), round(q[:, 1].max(), 4), int(m.sum())])
json.dump(rows, open(out, "w")); print("PROFILE", len(rows), "bbox", P.min(0).round(3).tolist(), P.max(0).round(3).tolist())
