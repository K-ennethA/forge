import bpy, numpy as np, math
o = [o for o in bpy.data.objects if o.type == "MESH"][0]; me = o.data; M = o.matrix_world
tex = [n.image for n in o.active_material.node_tree.nodes if n.type == "TEX_IMAGE" and n.outputs[0].links and n.outputs[0].links[0].to_socket.name == "Base Color"][0]
W, H = tex.size; px = np.array(tex.pixels[:], np.float32).reshape(H, W, 4); uvl = me.uv_layers.active.data
R = []
for p in me.polygons:
    c = M @ p.center
    if c.z < 1.20 or c.z > 1.36 or abs(c.x) > 0.25 or abs(c.y) > 0.25: continue
    u = sum((uvl[i].uv for i in p.loop_indices), type(uvl[0].uv)((0, 0))) / len(p.loop_indices)
    r, g, b = px[int(u.y * (H - 1)) % H, int(u.x * (W - 1)) % W, :3]; mx = max(r, g, b); s = (mx - min(r, g, b)) / max(mx, 1e-6)
    cls = 1 if (r > g > b and s > 0.25 and mx > 0.35) else (2 if (b > r + 0.02 and mx < 0.45) else (3 if mx < 0.12 else (4 if mx > 0.6 and s < 0.2 else 0)))
    R.append((c.x, c.y, c.z, cls, p.normal.z))
R = np.array(R); yc = -0.005
ang = np.degrees(np.arctan2(R[:, 0], R[:, 1] - yc)); rad = np.hypot(R[:, 0], R[:, 1] - yc)
names = {1: "skin", 2: "navy", 3: "black", 4: "white", 0: "other"}
for a0 in range(-180, 180, 30):
    m = (ang >= a0) & (ang < a0 + 30)
    out = []
    for k in (2, 3, 1):
        q = m & (R[:, 3] == k)
        if q.sum(): out.append("%s n%d z%.3f..%.3f r%.3f..%.3f" % (names[k], q.sum(), np.percentile(R[q, 2], 2), np.percentile(R[q, 2], 98), np.percentile(rad[q], 5), np.percentile(rad[q], 95)))
    print("SECT %4d" % a0, " | ".join(out))
# navy top height by angle in 15 deg bins, outer shell only (rad > 0.07)
for a0 in range(-180, 180, 15):
    q = (ang >= a0) & (ang < a0 + 15) & (R[:, 3] == 2) & (rad > 0.07)
    if q.sum() > 5: print("NAVYTOP %4d z98 %.3f zmax %.3f n %d" % (a0, np.percentile(R[q, 2], 98), R[q, 2].max(), q.sum()))
