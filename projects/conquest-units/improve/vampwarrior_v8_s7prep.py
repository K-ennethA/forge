# vampwarrior v8 step 1 (Blender, factory): s7 -> arrays + the cape label.
#   blender -b --factory-startup --python vampwarrior_v8_s7prep.py
# Reads the LOCKED s7 glb (proxy_v6_bald/vamp_body6b_s7.glb) and writes work/s7_raw.npz:
#   V (Blender coords of the glb, z up), F (tris), FUV (per-corner uv), FCOL (texture colour at the face centre),
#   CAPE (bool per face: hit by a ray through a cape-mask pixel in the front / left / right / back reference view),
#   plus the image->mesh registration of each reference view (Pixal3D's input canvases, 1024 x 1536).
import bpy, bmesh, sys, os, json, math, time
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vampwarrior_v8_cfg as C

t0 = time.time()
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=C.S7_GLB)
obs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
assert len(obs) >= 1
Vs, Fs, UVs, off = [], [], [], 0
img = None
for o in obs:
    me = o.data
    bm = bmesh.new(); bm.from_mesh(me); bmesh.ops.triangulate(bm, faces=bm.faces[:]); bm.to_mesh(me); bm.free()
    mw = np.array(o.matrix_world)
    co = np.empty(len(me.vertices) * 3); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
    co = co @ mw[:3, :3].T + mw[:3, 3]
    lv = np.empty(len(me.loops), np.int64); me.loops.foreach_get("vertex_index", lv)
    uv = np.zeros((len(me.loops), 2))
    if me.uv_layers:
        u_ = np.empty(len(me.loops) * 2); me.uv_layers.active.data.foreach_get("uv", u_); uv = u_.reshape(-1, 2)
    Vs.append(co); Fs.append(lv.reshape(-1, 3) + off); UVs.append(uv.reshape(-1, 3, 2)); off += len(co)
    for m in me.materials:
        if m and m.use_nodes:
            for n in m.node_tree.nodes:
                if n.type == "TEX_IMAGE" and n.image and img is None:
                    img = n.image
V = np.vstack(Vs); F = np.vstack(Fs); FUV = np.vstack(UVs)
print("S7", len(V), "verts", len(F), "tris", "bbox", V.min(0).round(4), V.max(0).round(4))

# ---- texture colour at each face centre
FCOL = np.zeros((len(F), 3), np.float32)
if img is not None:
    W_, H_ = img.size
    px = np.empty(W_ * H_ * 4, np.float32); img.pixels.foreach_get(px); px = px.reshape(H_, W_, 4)
    c = FUV.mean(1)
    xi = np.clip((c[:, 0] % 1.0) * W_, 0, W_ - 1).astype(int); yi = np.clip((c[:, 1] % 1.0) * H_, 0, H_ - 1).astype(int)
    FCOL = px[yi, xi, :3]
    img.filepath_raw = os.path.join(C.WORK, "s7_albedo.png"); img.file_format = "PNG"; img.save()

# ---- reference view canvases -> mesh registration (figure bbox in the image vs the mesh's projection)
def load_px(p):
    im = bpy.data.images.load(p)
    w, h = im.size
    a = np.empty(w * h * 4, np.float32); im.pixels.foreach_get(a)
    a = a.reshape(h, w, 4)[::-1]          # row 0 = top
    bpy.data.images.remove(im)
    return a


reg = {}
proj = {"front": (0, 1.0), "side_left": (1, 1.0), "back": (0, -1.0)}   # image x <- (mesh axis, sign)
for v, (ax, sg) in proj.items():
    a = load_px(C.REF_IMG[v])[:, :, :3]
    bg = a[5, 5]
    fig = np.abs(a - bg).max(2) > 18.0 / 255.0
    ys, xs = np.nonzero(fig)
    x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
    hor = sg * V[:, ax]
    s = (y1 - y0) / (V[:, 2].max() - V[:, 2].min())            # px per mesh unit (height)
    bx = x0 - s * hor.min()                                     # left edge aligned (width check below)
    bx2 = x1 - s * hor.max()
    reg[v] = {"px_per_u": float(s), "bx": float(0.5 * (bx + bx2)), "by": float(y0 + s * V[:, 2].max()),
              "img_bbox": [int(x0), int(y0), int(x1), int(y1)], "width_mismatch_px": float(bx2 - bx)}
print("REG", json.dumps(reg))

# ---- cape label: rays through every 2nd cape-mask pixel; the first face hit is cape
bvh = BVHTree.FromPolygons(V.tolist(), F.tolist())
CAPE = np.zeros(len(F), bool)
hits_per_view = {}
# (the mirrored right profile is not used: s7 is not mirror-exact, so the mirrored mask lands on the arm / torso)
views = [("front", "front", False), ("side_left", "side_left", False), ("back", "back", False)]


def erode(m, k):
    for _ in range(k):
        m = m & np.roll(m, 1, 0) & np.roll(m, -1, 0) & np.roll(m, 1, 1) & np.roll(m, -1, 1)
    return m

for mkey, vname, mirror in views:
    m = erode(load_px(C.CAPE_MASK[mkey])[:, :, 0] > 0.5, 4)      # 4 px off the outline: no grazing hits on the body
    r = reg[mkey]
    ys, xs = np.nonzero(m)
    sel = ((ys % 2) == 0) & ((xs % 2) == 0)
    ys, xs = ys[sel], xs[sel]
    if mirror:
        xs = (m.shape[1] - 1) - xs
    hor = (xs - r["bx"]) / r["px_per_u"]
    z = (r["by"] - ys) / r["px_per_u"]
    n = 0
    for h_, z_ in zip(hor, z):
        if vname == "front":
            o, d = Vector((h_, -5.0, z_)), Vector((0, 1, 0))
        elif vname == "back":
            o, d = Vector((-h_, 5.0, z_)), Vector((0, -1, 0))
        elif vname == "side_left":       # viewed from +x: image x grows with +y
            o, d = Vector((5.0, h_, z_)), Vector((-1, 0, 0))
        else:                            # right profile = the left mask mirrored, viewed from -x
            o, d = Vector((-5.0, h_, z_)), Vector((1, 0, 0))
        hit = bvh.ray_cast(o, d, 20.0)
        if hit[0] is not None:
            CAPE[hit[2]] = True; n += 1
    hits_per_view[vname] = n
print("CAPE hits", hits_per_view, "faces", int(CAPE.sum()))

# keep only big connected cape patches (speckles on the body = registration grazes), then grow a few rings
def face_components(Fm, nv):
    par = np.arange(nv)
    def find(x):
        r = x
        while par[r] != r:
            r = par[r]
        while par[x] != r:
            par[x], x = r, par[x]
        return r
    for f in Fm:
        a_, b_, c_ = find(f[0]), find(f[1]), find(f[2])
        par[b_] = a_; par[find(c_)] = a_
    return np.array([find(f[0]) for f in Fm])


idx = np.nonzero(CAPE)[0]
lab = face_components(F[idx], len(V))
u_, inv, cnt = np.unique(lab, return_inverse=True, return_counts=True)
keep = cnt[inv] >= 400
CAPE[:] = False; CAPE[idx[keep]] = True
print("CAPE components", len(u_), "kept", int((cnt >= 400).sum()), "faces", int(CAPE.sum()))
# grow the label a few rings and close small holes (vertex-face adjacency)
nv = len(V)
for _ in range(C.CFG["fit_cape_dilate"]):
    vm = np.zeros(nv, bool); vm[F[CAPE].ravel()] = True
    CAPE |= vm[F].sum(1) >= 2
np.savez_compressed(os.path.join(C.WORK, "s7_raw.npz"), V=V, F=F, FUV=FUV.astype(np.float32), FCOL=FCOL, CAPE=CAPE)
json.dump({"reg_views": reg, "cape_hits": hits_per_view, "cape_faces": int(CAPE.sum()), "faces": int(len(F)),
           "verts": int(len(V)), "glb_sha": C.file_sha(C.S7_GLB), "seconds": round(time.time() - t0, 1)},
          open(os.path.join(C.WORK, "s7_raw.json"), "w"), indent=1)
print("DONE s7prep", round(time.time() - t0, 1), "s")
