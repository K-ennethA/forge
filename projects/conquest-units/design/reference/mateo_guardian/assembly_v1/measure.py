"""Joint-landmark measurement (same algorithm on both meshes). blender -b <blend> --python measure.py -- <obj,obj> <out.json>
Dense area-weighted surface samples (600k) with Base Color texture colour (barycentric UV). Features per side: armpit
(highest z where the arm slice separates from the torso), fingertip, arm centreline x(z) + width, wrist (z where >50 % of
the arm slice is glove-black / skin), leg slices, crotch (back half), knee inset centroid; torso slices."""
import bpy, sys, json, numpy as np
a = sys.argv[sys.argv.index("--") + 1:]; NAMES = a[0].split(","); OUT = a[1]; NS = 600000
rng = np.random.default_rng(1)
def base_img(o):
    for m in o.data.materials:
        if not m or not m.use_nodes: continue
        for n in m.node_tree.nodes:
            if n.type == "TEX_IMAGE" and n.outputs[0].links and n.outputs[0].links[0].to_socket.name == "Base Color": return n.image
P = []; C = []
for nm in NAMES:
    o = bpy.data.objects[nm]; me = o.data; me.calc_loop_triangles(); M = np.array(o.matrix_world)
    V = np.array([v.co for v in me.vertices]); V = V @ M[:3, :3].T + M[:3, 3]
    T = np.zeros(len(me.loop_triangles) * 3, np.int64); me.loop_triangles.foreach_get("vertices", T); T = T.reshape(-1, 3)
    TL = np.zeros(len(me.loop_triangles) * 3, np.int64); me.loop_triangles.foreach_get("loops", TL); TL = TL.reshape(-1, 3)
    A, B, Cc = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]; ar = np.linalg.norm(np.cross(B - A, Cc - A), axis=1) / 2
    idx = rng.choice(len(T), NS // len(NAMES), p=ar / ar.sum()); r1 = np.sqrt(rng.random(len(idx))); r2 = rng.random(len(idx))
    w = np.stack([1 - r1, r1 * (1 - r2), r1 * r2], 1)
    pts = A[idx] * w[:, :1] + B[idx] * w[:, 1:2] + Cc[idx] * w[:, 2:]
    im = base_img(o); col = np.full((len(pts), 3), 0.5, np.float32)
    if im is not None:
        W, H = im.size; px = np.array(im.pixels[:], np.float32).reshape(H, W, 4)[:, :, :3]
        uv = np.zeros(len(me.loops) * 2, np.float32); me.uv_layers.active.data.foreach_get("uv", uv); uv = uv.reshape(-1, 2)
        u = (uv[TL[idx]] * w[:, :, None]).sum(1)
        col = px[(u[:, 1] * (H - 1)).astype(int) % H, (u[:, 0] * (W - 1)).astype(int) % W]
    P.append(pts); C.append(col)
P = np.vstack(P); C = np.vstack(C)
mx = C.max(1); mn = C.min(1); sat = (mx - mn) / np.maximum(mx, 1e-6)
black = (mx < 0.05)
skin = (C[:, 0] > C[:, 1] * 1.15) & (C[:, 1] > C[:, 2]) & (sat > 0.3) & (sat < 0.75) & (mx > 0.08) & (mx < 0.7)
def intervals(xs, gap=0.01):
    xs = np.sort(xs)
    if len(xs) == 0: return []
    br = np.where(np.diff(xs) > gap)[0]; st = np.r_[0, br + 1]; en = np.r_[br, len(xs) - 1]
    return [(float(xs[s]), float(xs[e])) for s, e in zip(st, en)]
R = {"sides": {}}
for side, sg in (("l", 1), ("r", -1)):
    d = {}; X = sg * P[:, 0]
    armpit = None; cl = []
    for z in np.arange(0.62, 1.32, 0.005):
        m = (np.abs(P[:, 2] - z) < 0.002) & (X > 0)
        iv = intervals(X[m])
        iv = [i for i in iv if i[1] - i[0] > 0.004]
        if len(iv) >= 2 and iv[-1][0] > 0.12:
            armpit = float(z); a0, a1 = iv[-1]; ma = m & (X >= a0 - 1e-6)
            fb = float(black[ma].mean()); fs = float(skin[ma].mean())
            cl.append([round(float(z), 3), round((a0 + a1) / 2, 4), round(a1 - a0, 4), round(fb, 3), round(fs, 3)])
    d["armpit_z"] = armpit; d["arm"] = cl
    arm = X > 0.2; i = np.argmin(np.where(arm, P[:, 2], 9)); d["fingertip"] = P[i].round(4).tolist()
    for key, col in (("wrist_black", 3), ("wrist_skin", 4)):
        zz = [c[0] for c in cl if c[col] > 0.5]; d[key] = max(zz) if zz else None
    gr = (C[:, 1] > C[:, 0] * 1.4) & (sat > 0.35) & (mx > 0.12)
    mk = gr & (X > 0.0) & (X < 0.2) & (P[:, 2] > 0.3) & (P[:, 2] < 0.65) & (P[:, 1] < -0.03)
    if mk.sum() > 10: d["knee_green"] = {"centroid": P[mk].mean(0).round(4).tolist(), "z_p10_p90": np.percentile(P[mk, 2], [10, 90]).round(4).tolist(), "n": int(mk.sum())}
    legs = {}
    for z in np.arange(0.05, 0.75, 0.05):
        m = (np.abs(P[:, 2] - z) < 0.002) & (X > -0.02) & (X < 0.22)
        legs["%.2f" % z] = [[round(a, 3), round(b, 3)] for a, b in intervals(X[m])]
        my = m & (X > 0.03)
        legs["%.2f_y" % z] = [round(float(P[my, 1].min()), 3), round(float(P[my, 1].max()), 3)] if my.sum() else None
    d["legs"] = legs; R["sides"][side] = d
yc = float(np.median(P[(P[:, 2] > 0.6) & (P[:, 2] < 0.9), 1])); R["y_centre"] = yc
crotch = None
for z in np.arange(0.45, 0.95, 0.0025):
    m = (np.abs(P[:, 2] - z) < 0.002) & (P[:, 1] > yc) & (np.abs(P[:, 0]) < 0.05)
    if m.sum() > 3 and np.abs(P[m, 0]).min() < 0.004: crotch = float(z); break
R["crotch_z"] = crotch
tw = {}
for z in np.arange(0.70, 1.32, 0.05):
    m = (np.abs(P[:, 2] - z) < 0.002); iv = intervals(P[m, 0]); c = [i for i in iv if i[0] < 0.01 and i[1] > -0.01]
    my = m & (np.abs(P[:, 0]) < 0.02)
    tw["%.2f" % z] = {"x": [round(v, 3) for v in c[0]] if c else None, "y": [round(float(P[my, 1].min()), 3), round(float(P[my, 1].max()), 3)] if my.sum() else None}
R["torso"] = tw
R["bbox"] = [P.min(0).round(4).tolist(), P.max(0).round(4).tolist()]
np.savez_compressed(OUT.replace(".json", "_pts.npz"), P=P.astype(np.float32), C=C.astype(np.float16))
json.dump(R, open(OUT, "w"), indent=1); print("WROTE", OUT)
