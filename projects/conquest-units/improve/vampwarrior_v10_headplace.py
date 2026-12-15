"""vampwarrior_v10_headplace.py -- <spec.json> : place the look-only head (rawhead_v1 master, or the head7 fallback) on the LOCKED body.
Blender frame (front -y, up +z). Similarity ICP (scale + translation [+ rotation if spec.rotate]) of the head's upper part onto the body's
placeholder head (body verts above spec.head_from_h of body height), body->head nearest pairs, trimmed at 2.5x median.
spec: {"body": locked body glb, "head": head glb, "ring_report": export_report.json | null, "ring_key": "vampwarrior_head_master",
       "head_from_h": 0.915, "rotate": false, "iters": 60, "out": abs json}
Writes {matrix (4x4, head glb import frame -> body frame), scale, rotation_deg, rms_over_H, ring_body (placed ring points), ring_z_over_H, ...}."""
import bpy, sys, json, math, numpy as np, mathutils
from mathutils.kdtree import KDTree
SP = json.load(open(sys.argv[sys.argv.index("--") + 1]))


def load(glb):
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.ops.import_scene.gltf(filepath=glb); bpy.context.view_layer.update()
    P = []
    for o in bpy.context.scene.objects:
        if o.type == "MESH":
            V = np.empty(len(o.data.vertices) * 3); o.data.vertices.foreach_get("co", V)
            V = V.reshape(-1, 3); M = np.array(o.matrix_world)
            P.append(V @ M[:3, :3].T + M[:3, 3])
    return np.vstack(P)


bpy.ops.wm.read_factory_settings(use_empty=True)
B = load(SP["body"]); z0 = B[:, 2].min(); H = B[:, 2].max() - z0
Bh = B[B[:, 2] > z0 + SP.get("head_from_h", 0.915) * H]
Hd = load(SP["head"])
# ring (Blender frame) from the head's report (glb y-up -> blender (x, -z, y)); else the lowest boundary plane
ring = None
if SP.get("ring_report"):
    rr = json.load(open(SP["ring_report"]))[SP.get("ring_key", "vampwarrior_head_master")]["neck_ring"]
    g = np.array(rr["positions_glb"]); ring = np.c_[g[:, 0], -g[:, 2], g[:, 1]]
# init: match the head's top part to the body's placeholder head (bbox of points above the same relative level)
hz0, hz1 = Hd[:, 2].min(), Hd[:, 2].max()
bz1 = Bh[:, 2].max(); bzc = z0 + SP.get("head_from_h", 0.915) * H
# head above an equal fraction of its own top: choose the head level so widths match iteratively -> simple: scale by x-width of the top 35 %
def width(P, frac):
    t = P[P[:, 2] > P[:, 2].max() - frac * (P[:, 2].max() - P[:, 2].min())]
    return np.percentile(t[:, 0], 99) - np.percentile(t[:, 0], 1)
s = (np.percentile(Bh[:, 0], 99) - np.percentile(Bh[:, 0], 1)) / width(Hd, 0.45)
R = np.eye(3); t = np.array([np.median(Bh[:, 0]), np.median(Bh[:, 1]), bz1]) - s * np.array([np.median(Hd[:, 0]), np.median(Hd[:, 1]), hz1])
hist = []
for it in range(int(SP.get("iters", 60))):
    X = (s * Hd @ R.T) + t
    kd = KDTree(len(X))
    for i, p in enumerate(X):
        kd.insert(p, i)
    kd.balance()
    idx = np.empty(len(Bh), np.int64); dist = np.empty(len(Bh))
    for i, p in enumerate(Bh):
        co, j, d = kd.find(p); idx[i] = j; dist[i] = d
    keep = dist < 2.5 * np.median(dist)
    src = Hd[idx[keep]]; dst = Bh[keep]
    ms, md = src.mean(0), dst.mean(0); S0 = src - ms; D0 = dst - md
    if SP.get("rotate"):
        U, Sg, Vt = np.linalg.svd(D0.T @ S0)
        dd = np.sign(np.linalg.det(U @ Vt)); Dg = np.diag([1, 1, dd])
        R = U @ Dg @ Vt; s = (Sg * np.diag(Dg)).sum() / (S0 ** 2).sum()
    else:
        s = float((np.einsum("ij,ij->", S0 @ R.T, D0)) / (S0 ** 2).sum())
    t = md - s * ms @ R.T
    rms = float(np.sqrt((dist[keep] ** 2).mean())); hist.append(rms / H)
    if it > 5 and abs(hist[-2] - hist[-1]) < 1e-7:
        break
M = np.eye(4); M[:3, :3] = s * R; M[:3, 3] = t
ang = math.degrees(math.acos(max(-1, min(1, (np.trace(R) - 1) / 2))))
out = {"matrix": M.tolist(), "scale": float(s), "rotation_deg": ang, "rms_over_H": hist[-1], "iters": len(hist), "body_H": float(H), "body_z0": float(z0),
       "head_glb": SP["head"], "body_glb": SP["body"], "pairs_kept": int(keep.sum()), "pairs": int(len(keep))}
if ring is not None:
    rb = (s * ring @ R.T) + t
    out["ring_body"] = rb.tolist(); out["ring_z_over_H"] = float((rb[:, 2].mean() - z0) / H)
    out["ring_extent_body"] = {"x": [float(rb[:, 0].min()), float(rb[:, 0].max())], "y": [float(rb[:, 1].min()), float(rb[:, 1].max())]}
json.dump(out, open(SP["out"], "w"), indent=1)
print("PLACE", json.dumps({k: v for k, v in out.items() if k not in ("matrix", "ring_body")}))
