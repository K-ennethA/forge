# vampwarrior face v3 step 2b (Blender, factory): the head's OWN UV layout (the hm08 body-atlas UVs give the face ~5 % of a
# texture; the house rule is a high-density face zone). Seams = the template's head-subset UV islands (head, eyelids L / R,
# lips, neck) + a face / scalp split + the mouth bag; conformal unwrap, then per-island texel density by region
# (DENSITY, relative), packed into 0..1. Rewrites UVq in work/<tag>_face_fit.npz (the join file carries these UVs).
#   blender -b --factory-startup --python vampwarrior_face_uv.py -- <tag>
import bpy, bmesh, sys, os, json
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vampwarrior_face_cfg as C

TAG = sys.argv[sys.argv.index("--") + 1]
DENSITY = {"face": 1.0, "lids": 1.0, "lips": 1.0, "scalp": 0.3, "neck": 0.25, "bag": 0.2}
fp = os.path.join(C.WORK, TAG + "_face_fit.npz")
Z = dict(np.load(fp))
V, Fq, UV0 = Z["V"], Z["Fq"], Z["UVq"]
nf = len(Fq)
bc = Z["ball_c"]; sp = float(abs(bc[0][0] - bc[1][0])); ez = float(bc[:, 2].mean())
# ---- template islands (shared corner UVs)
key = np.round(UV0.reshape(-1, 2) * 1e5).astype(np.int64)
_, inv = np.unique(key, axis=0, return_inverse=True); inv = inv.reshape(-1, 4)
par = np.arange(inv.max() + 1)


def find(a):
    while par[a] != a:
        par[a] = par[par[a]]; a = par[a]
    return a


for f in inv:
    for k in range(1, 4):
        ra, rb = find(f[0]), find(f[k])
        if ra != rb:
            par[rb] = ra
isl = np.array([find(f[0]) for f in inv])
ids, isl = np.unique(isl, return_inverse=True)
cen = V[Fq].mean(1)
sizes = np.bincount(isl)
label = np.empty(nf, object)
ears = Z["ears_v"]; y_ear = float(np.median(V[ears, 1]))
lips_f = np.zeros(nf, bool); lips_f[Z["up_f"]] = True; lips_f[Z["lo_f"]] = True
for i in range(len(ids)):
    m = isl == i; c = cen[m].mean(0)
    if sizes[i] == sizes.max():
        label[m] = "scalp"
    elif np.linalg.norm(c[[0, 2]] - bc[0][[0, 2]]) < 0.5 * sp or np.linalg.norm(c[[0, 2]] - bc[1][[0, 2]]) < 0.5 * sp:
        label[m] = "lids"
    elif (lips_f[m]).mean() > 0.5 or np.linalg.norm(c - V[Z["lip_up_line"]].mean(0)) < 0.6 * sp:
        label[m] = "lips"
    else:
        label[m] = "neck"
chin_z = float(V[np.abs(V[:, 0]) < 0.02 * sp][:, 2].min()) if False else None
facez = (cen[:, 2] < ez + 0.95 * sp) & (cen[:, 2] > ez - 1.85 * sp) & (cen[:, 1] < y_ear - 0.22 * sp)
label[(label == "scalp") & facez] = "face"
bagv = np.zeros(len(V), bool); bagv[Z["bag"]] = True
label[bagv[Fq].all(1) & (label != "lids")] = "bag"
# lid islands are kept separate per eye (two "lids" components): sub-label by side for the seam test
sub = np.array([l + ("L" if (l == "lids" and c[0] > 0) else "") for l, c in zip(label, cen)])
# ---- mesh
bpy.ops.wm.read_factory_settings(use_empty=True)
me = bpy.data.meshes.new("h"); me.from_pydata(V.tolist(), [], Fq.tolist()); me.update()
ob = bpy.data.objects.new("h", me); bpy.context.scene.collection.objects.link(ob)
assert len(me.polygons) == nf and all(len(p.vertices) == 4 for p in me.polygons)
bm = bmesh.new(); bm.from_mesh(me); bm.faces.ensure_lookup_table()
nseam = 0
for e in bm.edges:
    fs = [f.index for f in e.link_faces]
    if len(fs) == 2 and sub[fs[0]] != sub[fs[1]]:
        e.seam = True; nseam += 1
    elif len(fs) == 2:
        # template island cuts inside one label (e.g. the head island's own back cut): keep them
        a, b = fs
        va = [v.index for v in e.verts]
        ua = {int(Fq[a][k]): tuple(key[a * 4 + k]) for k in range(4)}
        ub = {int(Fq[b][k]): tuple(key[b * 4 + k]) for k in range(4)}
        if any(ua[v] != ub[v] for v in va):
            e.seam = True; nseam += 1
bm.to_mesh(me); bm.free()
me.uv_layers.new(name="UVMap")
bpy.context.view_layer.objects.active = ob; ob.select_set(True)
bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.uv.unwrap(method="CONFORMAL", margin=0.002)
bpy.ops.object.mode_set(mode="OBJECT")
uv = np.empty(len(me.loops) * 2); me.uv_layers.active.data.foreach_get("uv", uv); uv = uv.reshape(nf, 4, 2)


# ---- per-island density: connected components of the new UVs, each scaled to DENSITY x (3d area / uv area)
def tri_area2(Q):
    a = Q[:, 1] - Q[:, 0]; b = Q[:, 2] - Q[:, 0]; c = Q[:, 3] - Q[:, 0]
    if Q.shape[-1] == 2:
        cr = lambda p, q: p[:, 0] * q[:, 1] - p[:, 1] * q[:, 0]
        return 0.5 * (np.abs(cr(a, b)) + np.abs(cr(b, c)))
    return 0.5 * (np.linalg.norm(np.cross(a, b), axis=1) + np.linalg.norm(np.cross(b, c), axis=1))


k2 = np.round(uv.reshape(-1, 2) * 1e6).astype(np.int64)
_, inv2 = np.unique(np.c_[k2, np.repeat(np.arange(nf), 4)[:, None] * 0], axis=0, return_inverse=True)
inv2 = inv2.reshape(-1, 4)
par = np.arange(inv2.max() + 1)
for f in inv2:
    for k in range(1, 4):
        ra, rb = find(f[0]), find(f[k])
        if ra != rb:
            par[rb] = ra
isl2 = np.unique(np.array([find(f[0]) for f in inv2]), return_inverse=True)[1]
A3 = tri_area2(V[Fq]); A2 = tri_area2(uv)
info = {}
for i in range(isl2.max() + 1):
    m = isl2 == i
    lab = label[m][0]
    s = np.sqrt(A3[m].sum() / max(A2[m].sum(), 1e-12)) * DENSITY[lab]
    c0 = uv[m].reshape(-1, 2).mean(0)
    uv[m] = (uv[m] - c0) * s + c0
    info.setdefault(lab, 0); info[lab] += 1
me.uv_layers.active.data.foreach_set("uv", uv.ravel())
bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.uv.select_all(action="SELECT")
bpy.ops.uv.pack_islands(rotate=True, scale=True, margin=0.006)
bpy.ops.object.mode_set(mode="OBJECT")
uv = np.empty(len(me.loops) * 2); me.uv_layers.active.data.foreach_get("uv", uv); uv = uv.reshape(nf, 4, 2)
A2 = tri_area2(uv)
dens = {lab: round(float(np.sqrt(A2[label == lab].sum() / A3[label == lab].sum())), 3) for lab in DENSITY}
Z["UVq"] = uv
Z["UV_label"] = np.array(label, dtype="<U8")
np.savez_compressed(fp, **Z)
rep = {"seams": nseam, "islands_by_label": info, "density_uv_per_f_unit": dens,
       "uv_coverage": round(float(A2.sum()), 3), "faces_by_label": {k: int((label == k).sum()) for k in DENSITY}}
json.dump(rep, open(os.path.join(C.WORK, TAG + "_uv.json"), "w"), indent=1)
print("UV", json.dumps(rep))
