import bpy, numpy as np, math
o = bpy.data.objects["mateo_body"]; me = o.data
n = [n for n in o.active_material.node_tree.nodes if n.type == "TEX_IMAGE" and n.outputs[0].links and n.outputs[0].links[0].to_socket.name == "Base Color"][0]
im = n.image; W, H = im.size; px = np.array(im.pixels[:], np.float32).reshape(H, W, 4); uvl = me.uv_layers.active.data
R = []
for p in me.polygons:
    c = o.matrix_world @ p.center
    if c.z < 1.20 or abs(c.x) > 0.12 or abs(c.y) > 0.12: continue
    u = sum((uvl[i].uv for i in p.loop_indices), type(uvl[0].uv)((0, 0))) / len(p.loop_indices)
    col = px[int(u.y * (H - 1)) % H, int(u.x * (W - 1)) % W, :3]
    R.append((c.x, c.y, c.z, col.max(), (col.max() - col.min()) / max(col.max(), 1e-6), col[2] - col[0], p.area))
R = np.array(R); a = np.degrees(np.arctan2(R[:, 0], R[:, 1] + 0.005)); r = np.hypot(R[:, 0], R[:, 1] + 0.005)
light = R[:, 3] > 0.45
for a0 in range(-180, 180, 20):
    m = light & (a >= a0) & (a < a0 + 20)
    if m.sum(): print("LIGHT %4d n%4d z %.3f..%.3f (p90 %.3f) r %.3f..%.3f" % (a0, m.sum(), R[m, 2].min(), R[m, 2].max(), np.percentile(R[m, 2], 90), r[m].min(), r[m].max()))
