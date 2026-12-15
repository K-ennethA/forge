"""blender -b mateo_asm_v1.blend --python skin_match.py -- <out.blend>: the body's skin texels (hands) moved to the head's
skin colour statistics (per-channel mean/std in linear RGB over skin-classified, visible texels), feathered by a soft skin
mask; the result is loaded as a NEW image on the body's Base Color node (packed images are never reloaded in place)."""
import bpy, sys, numpy as np, os
OUT = sys.argv[sys.argv.index("--") + 1]
def base_img(o):
    for n in o.active_material.node_tree.nodes:
        if n.type == "TEX_IMAGE" and n.outputs[0].links and n.outputs[0].links[0].to_socket.name == "Base Color": return n
def face_samples(o, sel):
    n = base_img(o); im = n.image; W, H = im.size; px = np.array(im.pixels[:], np.float32).reshape(H, W, 4)[:, :, :3]
    uvl = o.data.uv_layers.active.data; M = o.matrix_world; out = []
    for p in o.data.polygons:
        c = M @ p.center
        if not sel(c): continue
        for i in p.loop_indices:
            u = uvl[i].uv; out.append(px[int(u.y * (H - 1)) % H, int(u.x * (W - 1)) % W])
    return np.array(out)
def skin(c3):
    r, g, b = c3[:, 0], c3[:, 1], c3[:, 2]; mx = c3.max(1); s = (mx - c3.min(1)) / np.maximum(mx, 1e-6)
    return (r > g) & (g > b) & (s > 0.25) & (mx > 0.2)
head = bpy.data.objects["mateo_head"]; body = bpy.data.objects["mateo_body"]
# head: cheeks + jaw + neck (below the eyes, away from lips / brows)
hs = face_samples(head, lambda c: 1.22 < c.z < 1.37 and abs(c.x) > 0.025); hs = hs[skin(hs)]
bs = face_samples(body, lambda c: c.z < 1.0 and abs(c.x) > 0.25); bs = bs[skin(bs)]   # hands
print("SKIN head n%d mean %s std %s" % (len(hs), hs.mean(0).round(3), hs.std(0).round(3)))
print("SKIN hand n%d mean %s std %s" % (len(bs), bs.mean(0).round(3), bs.std(0).round(3)))
n = base_img(body); im = n.image; W, H = im.size; px = np.array(im.pixels[:], np.float32).reshape(H, W, 4)
c3 = px[:, :, :3].reshape(-1, 3); r, g, b = c3[:, 0], c3[:, 1], c3[:, 2]; mx = c3.max(1); s = (mx - c3.min(1)) / np.maximum(mx, 1e-6)
# soft mask: hue in the skin wedge, saturation and value ramps
w = np.clip((s - 0.18) / 0.10, 0, 1) * np.clip((mx - 0.15) / 0.10, 0, 1) * ((r > g) & (g > b * 1.02)).astype(np.float32)
hm, hsd, bm, bsd = hs.mean(0), hs.std(0), bs.mean(0), bs.std(0)
tgt = (c3 - bm) * np.clip(hsd / np.maximum(bsd, 1e-4), 0.6, 1.4) + hm
c3n = c3 + (np.clip(tgt, 0, 1) - c3) * w[:, None]
px[:, :, :3] = c3n.reshape(H, W, 3)
# stage 2: the old neck-base skin kept inside the collar -> the NEW neck's base colour (head skin, z 1.215-1.26), so the
# join reads as one surface; texels found from those faces' UV boxes, gated by the skin mask
hn = face_samples(head, lambda c: 1.215 < c.z < 1.26); hn = hn[skin(hn)]
mask = np.zeros((H, W), bool); uvb = body.data.uv_layers.active.data; Mb = body.matrix_world; nf = 0
for p in body.data.polygons:
    c = Mb @ p.center
    if not (c.z > 1.19 and (c.x ** 2 + (c.y + 0.005) ** 2) ** 0.5 < 0.12): continue
    us = np.array([uvb[i].uv[:] for i in p.loop_indices])
    x0, y0 = np.floor(us.min(0) * [W - 1, H - 1]).astype(int); x1, y1 = np.ceil(us.max(0) * [W - 1, H - 1]).astype(int)
    mask[max(y0, 0):y1 + 1, max(x0, 0):x1 + 1] = True; nf += 1
w2 = (mask.ravel().astype(np.float32)) * w
sel = w2 > 0.5
if sel.sum() > 10:
    nm, nsd = c3n[sel].mean(0), c3n[sel].std(0)
    t2 = (c3n - nm) * np.clip(hn.std(0) / np.maximum(nsd, 1e-4), 0.6, 1.4) + hn.mean(0)
    c3n = c3n + (np.clip(t2, 0, 1) - c3n) * w2[:, None]; px[:, :, :3] = c3n.reshape(H, W, 3)
print("SKIN neck-base faces %d texels %d target %s" % (nf, int(sel.sum()), hn.mean(0).round(3)))
new = bpy.data.images.new("mateo_body_base_skin", W, H, alpha=True); new.pixels[:] = px.ravel()
p = os.path.join(os.path.dirname(OUT), "tex", "body_base_skin.png"); os.makedirs(os.path.dirname(p), exist_ok=True)
new.filepath_raw = p; new.file_format = "PNG"; new.save(); new.colorspace_settings.name = im.colorspace_settings.name
n.image = new; new.pack()
print("SKIN texels moved (w>0.5):", int((w > 0.5).sum()))
bs2 = face_samples(body, lambda c: c.z < 1.0 and abs(c.x) > 0.25); bs2 = bs2[skin(bs2)]; print("SKIN hand after mean", bs2.mean(0).round(3))
bpy.ops.wm.save_as_mainfile(filepath=OUT)
