"""Astra experiment 2: front-tabard albedo only (darken + desaturate toward the sheet's burgundy).

blender -b <master.blend> --python astra_exp2_tabard.py -- <OUT> [value_mul=0.6] [sat_mul=0.75]

Reads the master READ-ONLY. Selects body faces in the front-centre tabard box whose albedo is red, rasterises
them into a UV mask (dilated 3 px), weights each pixel by redness, edits only those texels (HSV value and
saturation scale), and writes:
  OUT/cand.blend        candidate (new texture packed; nothing else changed)
  OUT/maskscene.blend   tabard mask as white emission on the body, all else black (for footprint renders)
  OUT/tex_mask.png, OUT/exp2.json (texel diff stats, input hash)
"""
import bpy, sys, os, json, hashlib, collections
import numpy as np

a = sys.argv[sys.argv.index("--") + 1:]
OUT = a[0]; VMUL = float(a[1]) if len(a) > 1 else 0.6; SMUL = float(a[2]) if len(a) > 2 else 0.75
os.makedirs(OUT, exist_ok=True)
SRC = bpy.data.filepath; src_sha = hashlib.sha256(open(SRC, "rb").read()).hexdigest()
BOX = {"x": 0.045, "y_max": -0.035, "z": (-0.30, 0.14)}  # front = -Y; excludes collar (z>0.36) and side tassel

ob = bpy.data.objects["vw_body"]; me = ob.data; M = ob.matrix_world
mat = ob.material_slots[0].material
tex = next(n for n in mat.node_tree.nodes if n.type == "TEX_IMAGE" and any(l.to_socket.name == "Base Color" for l in n.outputs[0].links))
img = tex.image; W, H = img.size
px = np.array(img.pixels[:], np.float32).reshape(H, W, 4)   # 8-bit sRGB image: values are display-encoded

# ---- face selection
luv = np.zeros(len(me.loops) * 2, np.float32); me.uv_layers.active.data.foreach_get("uv", luv); luv = luv.reshape(-1, 2)
sel = []
for p in me.polygons:
    c = M @ p.center
    if abs(c.x) > BOX["x"] or c.y > BOX["y_max"] or not (BOX["z"][0] < c.z < BOX["z"][1]): continue
    u = luv[p.loop_start:p.loop_start + p.loop_total].mean(0)
    r, g, b = px[min(H - 1, int(u[1] * (H - 1))), min(W - 1, int(u[0] * (W - 1))), :3]
    if r > 0.08 and r > 1.6 * max(g, b): sel.append(p.index)

# ---- rasterise selected faces into UV mask
mask = np.zeros((H, W), bool)
for i in sel:
    p = me.polygons[i]; U = luv[p.loop_start:p.loop_start + p.loop_total] * [W - 1, H - 1]
    for t in range(1, len(U) - 1):
        tri = np.array([U[0], U[t], U[t + 1]])
        x0, y0 = np.floor(tri.min(0)).astype(int); x1, y1 = np.ceil(tri.max(0)).astype(int)
        xs, ys = np.meshgrid(np.arange(max(x0, 0), min(x1, W - 1) + 1), np.arange(max(y0, 0), min(y1, H - 1) + 1))
        P = np.stack([xs, ys], -1).astype(np.float32)
        def edge(a_, b_): return (b_[0] - a_[0]) * (P[..., 1] - a_[1]) - (b_[1] - a_[1]) * (P[..., 0] - a_[0])
        e0, e1, e2 = edge(tri[0], tri[1]), edge(tri[1], tri[2]), edge(tri[2], tri[0])
        inside = ((e0 >= -1) & (e1 >= -1) & (e2 >= -1)) | ((e0 <= 1) & (e1 <= 1) & (e2 <= 1))
        mask[ys[inside], xs[inside]] = True
for _ in range(3):  # 3 px dilation (texture filtering / seams)
    m2 = mask.copy(); m2[1:] |= mask[:-1]; m2[:-1] |= mask[1:]; m2[:, 1:] |= mask[:, :-1]; m2[:, :-1] |= mask[:, 1:]; mask = m2

# ---- per-texel weight: mask x redness (protects black trim / skin that share the box)
rgb = px[..., :3]; mx = rgb.max(-1); mn = rgb.min(-1); other = np.maximum(rgb[..., 1], rgb[..., 2])
ratio = rgb[..., 0] / np.maximum(other, 1e-4)
w = mask * np.clip((ratio - 1.3) / (1.8 - 1.3), 0, 1) * (rgb[..., 0] > 0.04)
# HSV-style edit in display space: scale value (max) and saturation (max-min)/max
sat = np.where(mx > 0, (mx - mn) / np.maximum(mx, 1e-6), 0)
grey = mx[..., None]                                       # value
new = grey - (grey - rgb) * (SMUL)                         # saturation * SMUL at same value
new = new * VMUL                                           # value * VMUL
out = rgb + (new - rgb) * w[..., None]
px2 = px.copy(); px2[..., :3] = out

d = np.abs(px2 - px)[..., :3].max(-1)
stats = {"faces_selected": len(sel), "mask_texels": int(mask.sum()), "weighted_texels": int((w > 0).sum()),
         "changed_texels": int((d > 1 / 512).sum()), "changed_outside_mask": int(((d > 0) & ~mask).sum())}
wsel = w > 0.5
for k, arr in (("before", px), ("after", px2)):
    c = arr[..., :3][wsel]; v = c.max(-1); s = (v - c.min(-1)) / np.maximum(v, 1e-6)
    stats[k] = {"median_rgb255": (np.median(c, 0) * 255).round().astype(int).tolist(), "median_value": round(float(np.median(v)), 4), "median_sat": round(float(np.median(s)), 4)}

# ---- candidate blend: new packed texture on the body only
new_img = bpy.data.images.new("vampwarrior_body_basecolor_v10b_tabard", W, H, alpha=True)
new_img.colorspace_settings.name = img.colorspace_settings.name
new_img.pixels.foreach_set(px2.ravel()); new_img.pack()
tex.image = new_img
bpy.ops.wm.save_as_mainfile(filepath=OUT + "/cand.blend", copy=True)

# mask PNG (for review) + footprint scene
mimg = bpy.data.images.new("tabard_mask", W, H, alpha=False)
mp = np.zeros((H, W, 4), np.float32); mp[..., :3] = w[..., None]; mp[..., 3] = 1
mimg.pixels.foreach_set(mp.ravel()); mimg.filepath_raw = OUT + "/tex_mask.png"; mimg.file_format = "PNG"; mimg.save(); mimg.pack()
def emis(name, color=None, image=None):
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; nt.nodes.clear()
    e = nt.nodes.new("ShaderNodeEmission"); o = nt.nodes.new("ShaderNodeOutputMaterial"); nt.links.new(e.outputs[0], o.inputs[0])
    if image is not None:
        t = nt.nodes.new("ShaderNodeTexImage"); t.image = image; t.interpolation = "Linear"; nt.links.new(t.outputs[0], e.inputs[0])
    else: e.inputs[0].default_value = color
    return m
black = emis("mask_black", (0, 0, 0, 1)); white = emis("mask_tabard", image=mimg)
for o in bpy.context.scene.objects:
    if o.type == "MESH":
        for s in o.material_slots: s.material = white if o is ob else black
bpy.ops.wm.save_as_mainfile(filepath=OUT + "/maskscene.blend", copy=True)

stats.update({"source_blend": SRC, "source_sha256": src_sha, "source_sha256_after": hashlib.sha256(open(SRC, "rb").read()).hexdigest(),
              "box": BOX, "value_mul": VMUL, "sat_mul": SMUL})
json.dump(stats, open(OUT + "/exp2.json", "w"), indent=1)
print("EXP2_DONE", json.dumps(stats))
