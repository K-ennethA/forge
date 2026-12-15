import bpy, numpy as np
o = [o for o in bpy.data.objects if o.type == "MESH"][0]; me = o.data; mw = o.matrix_world
im = [i for i in bpy.data.images if i.name == "Image_0"][0]; W, H = im.size
px = np.array(im.pixels[:], dtype=np.float32).reshape(H, W, 4)
uv = me.uv_layers.active.data
cs, cols = [], []
for p in me.polygons:
    c = mw @ p.center; u = sum((uv[i].uv for i in p.loop_indices), start=type(uv[0].uv)((0, 0))) / len(p.loop_indices)
    x, y = int(u.x * (W - 1)) % W, int(u.y * (H - 1)) % H
    cs.append((c.x, c.y, c.z)); cols.append(px[y, x, :3])
cs = np.array(cs); cols = np.array(cols)
print("BBOX", cs.min(0), cs.max(0))
v = cols.max(1)
front = cs[:, 1] < np.percentile(cs[:, 1], 25)
dark = (v < 0.12) & front
print("dark front faces", dark.sum())
h, e = np.histogram(cs[dark, 2], bins=30); print("Z hist dark", list(zip(np.round(e[:-1], 3), h)))
h, e = np.histogram(cs[dark, 0], bins=20); print("X hist dark", list(zip(np.round(e[:-1], 3), h)))
np.save(r"C:\Users\kenne\OneDrive\Desktop\git\forge\projects\conquest-units\design\reference\mateo_civilian\head_v2\tex\faces.npy", np.hstack([cs, cols]))
