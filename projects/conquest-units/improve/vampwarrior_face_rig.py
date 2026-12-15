# vampwarrior face v3 step 4 (Blender, factory): assemble + rig the authored head.
#   blender -b --factory-startup --python vampwarrior_face_rig.py -- <tag> [outdir]
# Objects (f-frame = Blender world; glTF export +Y up = the head7 glb frame the v8 join reads):
#   head (hm08 subset quads + the ripped lips, template UVs, materials skin (painted albedo) / mouth_in (the mouth bag)),
#   eye.L / eye.R (lathe spheres, gaze -y, own UVs + the painted eye texture), fang.L / fang.R, teeth_upper,
#   teeth_lower, tongue. Armature head_rig: head -> jaw, eye.L, eye.R.
# Weights: head = 1 - jaw; jaw = lower lip + chin + lower bag, smooth fade over the cheeks / jaw back / throat, upper lip 0,
#   corners 0.35; eyes rigid on their bones; upper teeth + fangs on head; lower teeth + tongue on jaw.
# Shape keys (head): blink_L, blink_R only (MPFB's own eye closure units, carried through the same eye-scale field).
# Tests: rest / blink_L / blink_R / jaw 15 deg (bone LBS) / eyes look +-20 deg: edge stretch, flipped tris, lid verts
#   inside the eyeball, self-intersections (skin, neighbours excluded). -> <tag>_rig.json, <tag>_head.glb, <tag>_rigged.blend
import bpy, sys, os, json, math
import numpy as np
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vampwarrior_face_cfg as C

argv = sys.argv[sys.argv.index("--") + 1:]
TAG = argv[0]; OUTD = argv[1] if len(argv) > 1 else C.WORK
os.makedirs(OUTD, exist_ok=True)
Z = np.load(os.path.join(C.WORK, TAG + "_face_fit.npz"))
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
V0 = Z["V"].copy(); Fq = Z["Fq"]; nv = len(V0); nv0 = int(Z["nv0"])
bc, br = Z["ball_c"], Z["ball_r"]
sp = float(abs(bc[0][0] - bc[1][0]))
rep = {"tag": TAG}


def ss(e0, e1, x):
    t = np.clip((np.asarray(x, float) - e0) / (e1 - e0), 0, 1); return t * t * (3 - 2 * t)


def mesh(name, V, F, uv=None):
    me = bpy.data.meshes.new(name)
    polys = [list(dict.fromkeys(int(i) for i in f)) for f in F]
    me.from_pydata(np.asarray(V).tolist(), [], polys)
    if uv is not None:
        ul = me.uv_layers.new(name="UVMap")
        flat = []
        for p, f, fu in zip(polys, F, uv):
            fl = [int(i) for i in f]
            for v in p:
                flat.append(fu[fl.index(v)])
        ul.data.foreach_set("uv", np.array(flat, np.float32).ravel())
    me.update()
    ob = bpy.data.objects.new(name, me); sc.collection.objects.link(ob)
    me.polygons.foreach_set("use_smooth", np.ones(len(me.polygons), bool)); me.update()
    return ob


def material(name, col=None, tex=None, rough=0.55, spec=0.3, emit=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; pb = nt.nodes["Principled BSDF"]
    pb.inputs["Roughness"].default_value = rough
    if "Specular IOR Level" in pb.inputs:
        pb.inputs["Specular IOR Level"].default_value = spec
    if tex and not os.path.exists(tex):
        tex = None; col = col or (176, 164, 156)
    if tex:
        ti = nt.nodes.new("ShaderNodeTexImage"); ti.image = bpy.data.images.load(tex); ti.image.name = os.path.basename(tex)
        nt.links.new(ti.outputs[0], pb.inputs["Base Color"])
    elif col:
        pb.inputs["Base Color"].default_value = (*[(c / 255.0) ** 2.2 for c in col], 1.0)
    return m


# ---------------------------------------------------------------- head
head = mesh("head", V0, Fq, Z["UVq"])
head.data.materials.append(material("vampwarrior_face_skin", tex=os.path.join(C.WORK, TAG + "_albedo.png"), rough=0.6))
head.data.materials.append(material("vampwarrior_face_mouth_in", col=(48, 26, 30), rough=0.8, spec=0.1))
bagf = np.zeros(len(Fq), bool)
bagv = np.zeros(nv, bool); bagv[Z["bag"]] = True
bagf = bagv[Fq].all(1)
head.data.polygons.foreach_set("material_index", bagf.astype(np.int32)); head.data.update()


# ---------------------------------------------------------------- eyes (lathe: gaze -y, UV u = azimuth, v = 1 - polar / 180)
def eyeball(name, c, R, nseg=32, nring=16):
    th = np.r_[np.linspace(0, 40, 9)[:-1], np.linspace(40, 180, nring - 7)]
    ph = np.linspace(0, 2 * np.pi, nseg + 1)
    Vs, UVs, F, FU = [], [], [], []
    for i, t in enumerate(np.radians(th)):
        for j, p in enumerate(ph):
            d = np.array([np.sin(t) * np.cos(p), -np.cos(t), np.sin(t) * np.sin(p)])
            Vs.append(c + R * d); UVs.append((p / (2 * np.pi), 1 - t / np.pi))
    W = nseg + 1
    for i in range(len(th) - 1):
        for j in range(nseg):
            a = i * W + j
            F.append([a, a + 1, a + 1 + W, a + W])
    Vs = np.array(Vs); UVs = np.array(UVs)
    # weld the seam / poles for geometry, keep UVs per corner
    key = np.round(Vs / (R * 1e-4)).astype(np.int64)
    _, inv = np.unique(key, axis=0, return_inverse=True); inv = inv.ravel()
    Fw = inv[np.array(F)]; UVc = UVs[np.array(F)]
    uniq = np.zeros(inv.max() + 1, np.int64); uniq[inv] = np.arange(len(inv))
    ob = mesh(name, Vs[uniq], Fw, UVc)
    ob.data.materials.append(EYE_M)
    return ob


EYE_M = material("vampwarrior_face_eye", tex=os.path.join(C.WORK, TAG + "_eye.png"), rough=0.25, spec=0.5)
eL = eyeball("eye.L", bc[0], float(br[0])); eR = eyeball("eye.R", bc[1], float(br[1]))
TOOTH = material("vampwarrior_face_teeth", col=(226, 220, 212), rough=0.35, spec=0.4)
fang = mesh("fangs", Z["FANG_V"], Z["FANG_F"]); fang.data.materials.append(TOOTH)
tu = mesh("teeth_upper", Z["TU_V"], Z["TU_F"]); tu.data.materials.append(TOOTH)
tl = mesh("teeth_lower", Z["TL_V"], Z["TL_F"]); tl.data.materials.append(TOOTH)
tg = mesh("tongue", Z["TG_V"], Z["TG_F"]); tg.data.materials.append(material("vampwarrior_face_tongue", col=(120, 56, 60), rough=0.5))

# ---------------------------------------------------------------- jaw weights
nbr = [set() for _ in range(nv)]
for f in Fq:
    for k in range(4):
        a, b = int(f[k]), int(f[(k + 1) % 4])
        if a != b:
            nbr[a].add(b); nbr[b].add(a)
rows = np.concatenate([[i] * len(x) for i, x in enumerate(nbr)]).astype(np.int64)
cols = np.concatenate([list(x) for x in nbr]).astype(np.int64)
deg = np.maximum(np.array([len(x) for x in nbr]), 1)
lu, ll = Z["lip_up_line"], Z["lip_lo_line"]
upv = np.unique(Fq[Z["up_f"]]); lov = np.unique(Fq[Z["lo_f"]])
LU = V0[lu][np.argsort(V0[lu, 0])]; LL = V0[ll][np.argsort(V0[ll, 0])]
xc0, xc1 = LU[0, 0], LU[-1, 0]
zline = lambda P, Lc: np.interp(np.clip(P[:, 0], xc0, xc1), Lc[:, 0], Lc[:, 2])
ears = Z["ears_v"]; y_ear = float(np.median(V0[ears, 1])); z_ear = float(np.median(V0[ears, 2]))
neck = Z["neck"]; neck_z = float(V0[neck, 2].max())
mid = (np.abs(V0[:nv0, 0]) < 0.01 * sp)
mz = float(LU[:, 2].mean())
lowf = mid & (V0[:nv0, 2] < mz) & (V0[:nv0, 2] > mz - 1.0 * sp)
chin_z = float(V0[:nv0][lowf & (V0[:nv0, 1] < V0[:nv0][lowf, 1].min() + 0.08 * sp), 2].min())
hinge = np.array([0.0, y_ear - 0.10 * sp, z_ear - 0.05 * sp])
zl = zline(V0, LL)
wv = ss(zl + 0.02 * sp, zl - 0.12 * sp, V0[:, 2])
wb = ss(hinge[1] + 0.05 * sp, hinge[1] - 0.25 * sp, V0[:, 1])
wn = ss(neck_z + 0.25 * (chin_z - neck_z), chin_z - 0.05 * sp, V0[:, 2])
wn = np.where(V0[:, 1] < hinge[1] - 0.45 * sp, 1.0, wn)
wj = wv * wb * wn
forced = np.zeros(nv, bool)
wj[lov] = 1.0; wj[upv] = 0.0; wj[ll] = 1.0; wj[lu] = 0.0
corners = [int(lu[np.argmin(V0[lu, 0])]), int(lu[np.argmax(V0[lu, 0])])]
wj[corners] = 0.35
# lower lip ramps toward the corners (the opening reads as an oval, not a box)
xl = np.clip(np.abs(V0[lov, 0]) / max(abs(xc0), abs(xc1)), 0, 1)
wj[lov] = 1.0 - 0.6 * xl ** 2
xl2 = np.clip(np.abs(V0[ll, 0]) / max(abs(xc0), abs(xc1)), 0, 1); wj[ll] = 1.0 - 0.6 * xl2 ** 2
forced[lov] = forced[upv] = forced[ll] = forced[lu] = True; forced[corners] = True
bag = Z["bag"]
bz = V0[bag, 2] < 0.5 * (zline(V0[bag], LU) + zline(V0[bag], LL))
wj[bag] = np.where(bz, 1.0, 0.0); forced[bag] = True
wj[neck] = 0.0; forced[neck] = True
for _ in range(14):
    a_ = np.zeros(nv); np.add.at(a_, rows, wj[cols]); a_ /= deg
    wj[~forced] = 0.5 * wj[~forced] + 0.5 * a_[~forced]
wj = np.clip(wj, 0, 1)
rep["jaw_weights"] = {"verts_gt_0.5": int((wj > 0.5).sum()), "verts_gt_0.01": int((wj > 0.01).sum()),
                      "hinge": [round(float(v), 4) for v in hinge]}

# ---------------------------------------------------------------- armature
arm_d = bpy.data.armatures.new("head_rig"); arm = bpy.data.objects.new("head_rig", arm_d); sc.collection.objects.link(arm)
bpy.context.view_layer.objects.active = arm
for o in bpy.data.objects:
    o.select_set(o is arm)
bpy.ops.object.mode_set(mode="EDIT")
eb = arm_d.edit_bones
top_z = float(V0[:nv0, 2].max())
bh = eb.new("head"); bh.head = (0, y_ear, neck_z); bh.tail = (0, y_ear, top_z)
bj = eb.new("jaw"); bj.head = tuple(hinge); bj.tail = (0, hinge[1] - 0.9 * sp, chin_z); bj.parent = bh
for c_, nm in ((bc[0], "eye.L"), (bc[1], "eye.R")):
    be = eb.new(nm); be.head = tuple(c_); be.tail = tuple(c_ + np.array([0, -0.3 * sp, 0])); be.parent = bh
bpy.ops.object.mode_set(mode="OBJECT")


def bind(ob, groups):
    for g, w in groups.items():
        vg = ob.vertex_groups.new(name=g)
        w = np.broadcast_to(np.asarray(w, float), (len(ob.data.vertices),))
        for i, wi in enumerate(w):
            if wi > 1e-4:
                vg.add([i], float(wi), "REPLACE")
    m = ob.modifiers.new("Armature", "ARMATURE"); m.object = arm
    ob.parent = arm


bind(head, {"head": 1.0 - wj, "jaw": wj})
bind(eL, {"eye.L": 1.0}); bind(eR, {"eye.R": 1.0})
for ob in (tu, fang):
    bind(ob, {"head": 1.0})
for ob in (tl, tg):
    bind(ob, {"jaw": 1.0})

# ---------------------------------------------------------------- shape keys: blink only
head.shape_key_add(name="Basis")
for nm, key in (("blink_L", "VBL"), ("blink_R", "VBR")):
    kb = head.shape_key_add(name=nm); kb.data.foreach_set("co", Z[key].astype(np.float32).ravel()); kb.value = 0.0


# ---------------------------------------------------------------- tests
def rot_about(P, piv, axis, ang):
    R_ = np.array(Matrix.Rotation(float(ang), 3, Vector(axis / np.linalg.norm(axis))))
    return piv + (P - piv) @ R_.T


tri = []
for f in Fq:
    q = list(dict.fromkeys(int(i) for i in f))
    for t in range(1, len(q) - 1):
        tri.append([q[0], q[t], q[t + 1]])
tri = np.array(tri)
E = np.unique(np.sort(np.concatenate([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]]), 1), axis=0)
skin_v = np.ones(nv, bool); skin_v[bag] = False
for s_ in ("l", "r"):
    skin_v[Z["pocket_" + s_]] = False
face_box = (V0[:, 1] < y_ear - 0.1 * sp) & (V0[:, 2] > chin_z - 0.2 * sp)


def selfx(P):
    t = BVHTree.FromPolygons(P.tolist(), tri.tolist())
    n = 0; where = {"eyes": 0, "mouth": 0, "ears": 0, "other": 0}
    for i, j in t.overlap(t):
        if i < j and not (set(tri[i]) & set(tri[j])) and skin_v[tri[i]].all() and skin_v[tri[j]].all():
            n += 1; cc = P[tri[i]].mean(0)
            if min(np.linalg.norm(cc - bc[0]), np.linalg.norm(cc - bc[1])) < 2.0 * br[0]: where["eyes"] += 1
            elif abs(cc[0]) < 0.5 * sp and abs(cc[2] - mz) < 0.25 * sp: where["mouth"] += 1
            elif abs(cc[0]) > 0.9 * sp: where["ears"] += 1
            else: where["other"] += 1
    return n, where


def test(P, Pball=None):
    em = face_box[E[:, 0]] & skin_v[E[:, 0]] & skin_v[E[:, 1]]
    l0 = np.linalg.norm(V0[E[em, 0]] - V0[E[em, 1]], axis=1); l1 = np.linalg.norm(P[E[em, 0]] - P[E[em, 1]], axis=1)
    r = l1 / np.maximum(l0, 1e-12)
    n0 = np.cross(V0[tri[:, 1]] - V0[tri[:, 0]], V0[tri[:, 2]] - V0[tri[:, 0]])
    n1 = np.cross(P[tri[:, 1]] - P[tri[:, 0]], P[tri[:, 2]] - P[tri[:, 0]])
    flips = int((((n0 * n1).sum(1) < 0) & skin_v[tri].all(1)).sum())
    pen = 0
    for k in range(2):
        d = np.linalg.norm(P - bc[k], axis=1)
        pen += int(((d < br[k] * 0.995) & skin_v & (np.arange(nv) < nv0)).sum())
    nx, where = selfx(P)
    return {"stretch_p99": round(float(np.percentile(r, 99)), 3), "stretch_max": round(float(r.max()), 3),
            "edges_over_1.5x": int((r > 1.5).sum()), "flipped_tris": flips, "lid_verts_inside_eyeball": pen,
            "self_intersections": nx, "self_x_where": where}


tests = {"rest": test(V0), "blink_L": test(Z["VBL"]), "blink_R": test(Z["VBR"])}
JAW_DEG = 15.0
Pj = V0 + wj[:, None] * (rot_about(V0, hinge, np.array([1.0, 0, 0]), math.radians(JAW_DEG)) - V0)
tests["jaw_%d" % JAW_DEG] = test(Pj)
# blink closure: per eye, the visible ball fraction left when closed (front rays through the aperture)
for nm, key, k in (("blink_L", "VBL", 0), ("blink_R", "VBR", 1)):
    P = Z[key]; t = BVHTree.FromPolygons(P.tolist(), tri.tolist()); t0 = BVHTree.FromPolygons(V0.tolist(), tri.tolist())
    c_, R_ = bc[k], float(br[k]); vis0 = vis1 = 0
    for x in np.linspace(c_[0] - R_, c_[0] + R_, 41):
        for z in np.linspace(c_[2] - R_, c_[2] + R_, 41):
            r2 = (x - c_[0]) ** 2 + (z - c_[2]) ** 2
            if r2 >= R_ * R_:
                continue
            yb = c_[1] - math.sqrt(R_ * R_ - r2)
            o = Vector((x, c_[1] - 3 * R_, z)); d = Vector((0, 1, 0))
            h0 = t0.ray_cast(o, d, 10); h1 = t.ray_cast(o, d, 10)
            vis0 += int(h0[0] is None or h0[0].y > yb); vis1 += int(h1[0] is None or h1[0].y > yb)
    tests[nm]["ball_visible_rest_vs_closed_samples"] = [vis0, vis1]
rep["tests"] = tests
print("TESTS", json.dumps(tests))
# ---------------------------------------------------------------- export
for o in bpy.data.objects:
    o.select_set(o.type in ("MESH", "ARMATURE"))
bpy.context.view_layer.objects.active = arm
bpy.ops.export_scene.gltf(filepath=os.path.join(OUTD, TAG + "_head.glb"), export_format="GLB", use_selection=True,
                          export_yup=True, export_apply=False, export_morph=True, export_skins=True,
                          export_animations=False, export_texcoords=True, export_normals=True,
                          export_materials="EXPORT", export_image_format="AUTO")
for im in bpy.data.images:
    if im.filepath:
        im.filepath = os.path.abspath(bpy.path.abspath(im.filepath))
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUTD, TAG + "_rigged.blend"))
rep["tris"] = {o.name: int(sum(len(p.vertices) - 2 for p in o.data.polygons)) for o in bpy.data.objects if o.type == "MESH"}
rep["tris_total"] = int(sum(rep["tris"].values()))
rep["bones"] = {b.name: {"head": [round(c, 4) for c in b.head_local], "parent": b.parent.name if b.parent else None}
                for b in arm_d.bones}
rep["jaw_test_deg"] = JAW_DEG
json.dump(rep, open(os.path.join(OUTD, TAG + "_rig.json"), "w"), indent=1)
print("RIG", json.dumps({k: rep[k] for k in ("jaw_weights", "tris_total")}))
