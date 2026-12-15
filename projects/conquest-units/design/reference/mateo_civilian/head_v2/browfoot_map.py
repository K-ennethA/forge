"""On the ORIGINAL g3u geometry: rasterise into UV space (4096^2, image row order) the faces whose centroid lies within the
brow footprint (front-view x,z within 0.8 mm of a brow-coloured face) -> tex/brow_foot.npy. These include the strip's side walls."""
import bpy, numpy as np, sys
from mathutils import Vector
out = sys.argv[sys.argv.index("--") + 1]
o = [o for o in bpy.data.objects if o.type == "MESH"][0]; me = o.data; mw = o.matrix_world; uvl = me.uv_layers.active.data; N = 4096
tex = None
for n in o.active_material.node_tree.nodes:
    if n.type == "TEX_IMAGE" and n.outputs[0].links and n.outputs[0].links[0].to_socket.name == "Base Color": tex = n.image
W, H = tex.size; px = np.array(tex.pixels[:], dtype=np.float32).reshape(H, W, 4)
cs, uvs, dark = [], [], []
for p in me.polygons:
    c = mw @ p.center
    if not (0.004 < abs(c.x) < 0.10 and 0.176 < c.z < 0.222 and c.y < -0.04): continue
    uv = [uvl[i].uv.copy() for i in p.loop_indices]; u = sum(uv, Vector((0, 0))) / len(uv)
    cs.append((c.x, c.z)); uvs.append(uv); dark.append(px[int(u.y * (H - 1)) % H, int(u.x * (W - 1)) % W, :3].max() < 0.30 and c.z > 0.181)
cs = np.array(cs); dark = np.array(dark); D = cs[dark]
near = np.zeros(len(cs), bool)
for k in range(0, len(cs), 3000):
    blk = cs[k:k + 3000]; d = np.sqrt(((blk[:, None] - D[None]) ** 2).sum(-1)).min(1); near[k:k + 3000] = d < 0.0008
buf = np.zeros((N, N), np.uint8)
for uv in [uvs[i] for i in np.nonzero(near)[0]]:
    for k in range(1, len(uv) - 1):
        P = np.array([[uv[0].x, uv[0].y], [uv[k].x, uv[k].y], [uv[k + 1].x, uv[k + 1].y]]) * (N - 1)
        x0, y0 = np.maximum(np.floor(P.min(0)).astype(int) - 1, 0); x1, y1 = np.minimum(np.ceil(P.max(0)).astype(int) + 1, N - 1)
        if x1 < x0 or y1 < y0: continue
        XX, YY = np.meshgrid(np.arange(x0, x1 + 1), np.arange(y0, y1 + 1))
        d = (P[1, 1] - P[2, 1]) * (P[0, 0] - P[2, 0]) + (P[2, 0] - P[1, 0]) * (P[0, 1] - P[2, 1])
        if abs(d) < 1e-12: continue
        l1 = ((P[1, 1] - P[2, 1]) * (XX - P[2, 0]) + (P[2, 0] - P[1, 0]) * (YY - P[2, 1])) / d
        l2 = ((P[2, 1] - P[0, 1]) * (XX - P[2, 0]) + (P[0, 0] - P[2, 0]) * (YY - P[2, 1])) / d
        ins = (l1 >= -0.05) & (l2 >= -0.05) & (1 - l1 - l2 >= -0.05); buf[YY[ins], XX[ins]] = 1
np.save(out, buf[::-1]); print("FOOT faces", int(near.sum()), "dark", int(dark.sum()), "texels", int(buf.sum()))
