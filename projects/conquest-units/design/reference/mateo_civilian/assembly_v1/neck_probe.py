import bpy, numpy as np
for o in bpy.data.objects: print("OBJ", o.name, o.type, o.parent.name if o.parent else None, len(o.data.vertices) if o.type == "MESH" else "")
o = [o for o in bpy.data.objects if o.type == "MESH"][0]; me = o.data; M = o.matrix_world
tex = [n.image for n in o.active_material.node_tree.nodes if n.type == "TEX_IMAGE" and n.outputs[0].links and n.outputs[0].links[0].to_socket.name == "Base Color"][0]
W, H = tex.size; px = np.array(tex.pixels[:], np.float32).reshape(H, W, 4); uvl = me.uv_layers.active.data
rows = []
for p in me.polygons:
    c = M @ p.center
    if not (1.15 < c.z < 1.34 and abs(c.x) < 0.15): continue
    u = sum((uvl[i].uv for i in p.loop_indices), type(uvl[0].uv)((0, 0))) / len(p.loop_indices)
    col = px[int(u.y * (H - 1)) % H, int(u.x * (W - 1)) % W, :3]; rows.append((c.x, c.y, c.z, *col))
R = np.array(rows); r, g, b = R[:, 3], R[:, 4], R[:, 5]; mx = R[:, 3:6].max(1); mn = R[:, 3:6].min(1); s = (mx - mn) / np.maximum(mx, 1e-6)
skin = (r > g) & (g > b) & (s > 0.25) & (mx > 0.35)
for z in np.arange(1.20, 1.33, 0.01):
    m = skin & (R[:, 2] >= z) & (R[:, 2] < z + 0.01)
    if m.sum(): print("NECK z %.2f n %d x %.3f..%.3f y %.3f..%.3f" % (z, m.sum(), R[m, 0].min(), R[m, 0].max(), R[m, 1].min(), R[m, 1].max()))
print("SKINCOL body mean", R[skin, 3:6].mean(0).round(3))
