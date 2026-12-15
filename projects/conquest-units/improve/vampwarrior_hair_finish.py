"""vampwarrior_hair_finish.py -- <reg.glb> <out_dir> <master_tris> <conquest_tris>
Light finish of the registered raw hair (no remesh, no rebuild; the generator's surface + texture are kept):
0. weld the glTF seam splits (UVs are per-loop, kept); drop tiny floating crumbs (< CRUMB faces, not part of a lock);
1. drop the faces that can never be seen: no ray over the face's outer hemisphere escapes past the hair + the head
   (the scalp-facing inner shell, buried interior walls, hair inside the skull);
2. rest clearance: hair verts inside / closer than CLEAR to the head, body or cape are moved out along the nearest surface
   normal; the push spreads to the verts around each violator with a smooth spatial falloff (radius FALLOFF) so locks move
   as sheets (no spikes); numbers before / after;
3. colour: a gentle grade of the base-colour texture toward the sheet's warm platinum (luminance kept, chroma ratio pulled to
   the sheet's R:G:B, mix GRADE_MIX);
4. inner cap: a thin copy of the head's scalp faces that lie UNDER the hair (offset CAP_OFFSET), coloured the hair's root
   shade, so gaps between locks show shadowed hair, never scalp (the house rule); rigid on the head bone;
5. decimate directly (collapse) to the master / Conquest budgets; Conquest texture 1024;
writes vampwarrior_hair_master.glb, vampwarrior_hair_conquest.glb (vw_hair + vw_hair_cap), hair_clean.blend, finish.json."""
import bpy, bmesh, sys, os, json, math, time
import numpy as np, mathutils
from mathutils.kdtree import KDTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vampwarrior_hair_common import *

a = sys.argv[sys.argv.index("--") + 1:]
reg, out = a[0], a[1]; T_MASTER, T_CONQ = int(a[2]), int(a[3])
CLEAR_HEAD, CLEAR_BODY, FALLOFF, CRUMB = 0.0012, 0.0025, 0.035, 40
GRADE_RATIO, GRADE_MIX, GRADE_LIFT = (1.0, 0.93, 0.89), 1.0, 0.6   # lift: the darkest 15 % of the hair luminance pulled 60 % toward p15 (dark streaks)
CAP_OFFSET, CAP_T_MASTER, CAP_T_CONQ = 0.0009, 3000, 800
os.makedirs(out, exist_ok=True)
R = {"reg": reg}
bpy.ops.wm.read_factory_settings(use_empty=True)
v10 = bl_import(V10)
head = [o for o in v10 if "head" in o.name][0]; body = [o for o in v10 if "body" in o.name][0]; cape = [o for o in v10 if "cape" in o.name][0]
hair = bl_import(reg)[0]; bl_bake_world(hair); hair.name = "vw_hair"; hair.data.name = "vw_hair"
me = hair.data


def tris(o):
    return sum(len(p.vertices) - 2 for p in o.data.polygons)


R["raw_tris"] = tris(hair)
# ---- 0. weld + crumbs
bm = bmesh.new(); bm.from_mesh(me)
nv0 = len(bm.verts); bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
bm.faces.ensure_lookup_table()
seen = set(); crumbs = []; parts = 0
for f in bm.faces:
    if f.index in seen:
        continue
    comp = []; stack = [f]; seen.add(f.index)
    while stack:
        g = stack.pop(); comp.append(g)
        for e in g.edges:
            for h in e.link_faces:
                if h.index not in seen:
                    seen.add(h.index); stack.append(h)
    parts += 1
    if len(comp) < CRUMB:
        crumbs.extend(comp)
bmesh.ops.delete(bm, geom=crumbs, context="FACES")
bm.to_mesh(me); bm.free(); me.update()
R["weld"] = dict(verts_before=nv0, verts_after=len(me.vertices), parts=parts, crumb_faces_dropped=len(crumbs))
print("WELD", R["weld"], flush=True)

# ---- 1. rest clearance (BEFORE the cull, on the closed raw shell, so both sides of a lock move together)
# body + cape: along a smooth exit-direction field (exit_dir: back / front below the shoulders, radial then up at the
# shoulder top) a hair vert must lie outside the outermost body / cape surface by CLEAR; if not it moves out along that
# direction (the hair drapes over the cape and the shoulders). Independent of the cape's normal direction; coherent
# directions keep neighbouring verts of a lock moving together (an earlier min-exit test tore locks at the shoulders).
# head: nearest-surface push (closed skull).
# the moves spread to neighbouring verts with a cosine falloff (FALLOFF radius; HEAD_FALLOFF for the scalp) so locks move as sheets.
HEAD_FALLOFF = 0.006
union, _ = bl_bvh([body, cape]); hbvh0, _ = bl_bvh([head])
Z_SH, Y_MID = 0.335, -0.005   # the v10 shoulder-top height and the torso mid-plane (v10 frame)
SHOULDER_RADIAL = float(os.environ.get("VW_HAIR_SHOULDER_RADIAL", "0.0"))  # 0 (chosen, fin7) = front / back exits only; 1 = radial-up drape over the shoulder tops (fin6: puffy shoulder lobes)


def smoothstep(a, b, x):
    t = min(1.0, max(0.0, (x - a) / (b - a))); return t * t * (3 - 2 * t)


def exit_dir(p):
    """a smooth, lock-coherent exit direction field: below the shoulders straight back (+Y) or forward (-Y) from the torso
    mid-plane; toward the shoulder top it turns radial (out from the torso axis) and then up (+Z)."""
    wx = SHOULDER_RADIAL * smoothstep(Z_SH - 0.05, Z_SH + 0.01, p[2]); wz = SHOULDER_RADIAL * 0.7 * smoothstep(Z_SH - 0.02, Z_SH + 0.04, p[2])
    h = mathutils.Vector((p[0] * wx, p[1] - Y_MID, 0.0))
    if h.length < 1e-6:
        h = mathutils.Vector((0, 1, 0))
    d = h.normalized() * (1 - wz) + mathutils.Vector((0, 0, 1)) * wz
    return d.normalized()


def union_moves(P, clear):
    D = np.zeros_like(P); dep = np.zeros(len(P))
    for i, p in enumerate(P):
        v = mathutils.Vector(p); d = exit_dir(p)
        h = union.ray_cast(v + d * 3.0, -d, 6.0)[0]   # the outermost body / cape surface along the exit line
        if h is None:
            continue
        s_ = (h - v).dot(d)
        if s_ > -clear:
            D[i] = np.array(d) * (s_ + clear); dep[i] = s_
    return D, dep


def head_moves(P, clear, maxd=0.04):
    D = np.zeros_like(P); dep = np.zeros(len(P))
    for i, p in enumerate(P):
        v = mathutils.Vector(p); r = hbvh0.find_nearest(v)
        if r[0] is None or r[3] > maxd:
            continue
        sd = (v - r[0]).dot(r[1])
        if sd < clear:
            D[i] = np.array(r[1]) * (clear - sd); dep[i] = -sd
    return D, dep


def pen_stats(P):
    _, du = union_moves(P, 0.0); _, dh = head_moves(P, 0.0)
    return {"body_cape": dict(verts_inside=int((du > 0.0003).sum()), max_depth=float(max(du.max(), 0))),
            "head": dict(verts_inside=int((dh > 0.0003).sum()), max_depth=float(max(dh.max(), 0)))}


def spread(P, M, radius):
    viol = np.nonzero(np.linalg.norm(M, axis=1) > 0)[0]
    if len(viol) == 0:
        return M
    kd = KDTree(len(P))
    for i, p in enumerate(P):
        kd.insert(p, i)
    kd.balance()
    D = np.zeros_like(P); Dm = np.zeros(len(P))
    for i in viol:
        di = M[i]; mi = np.linalg.norm(di)
        for (co, j, dist) in kd.find_range(P[i], radius):
            w = 0.5 * (1 + math.cos(math.pi * dist / radius))
            if mi * w > Dm[j]:
                Dm[j] = mi * w; D[j] = di * w
    return D


P = np.array([v.co[:] for v in me.vertices])
R["penetration_before"] = pen_stats(P)
print("PEN before", R["penetration_before"], flush=True)
P0 = P.copy()
for it in range(5):
    Mu, du = union_moves(P, CLEAR_BODY)
    nu = int((np.linalg.norm(Mu, axis=1) > 0).sum())
    if nu:
        P = P + spread(P, Mu, FALLOFF)
    Mh, dh = head_moves(P, CLEAR_HEAD)
    nh = int((np.linalg.norm(Mh, axis=1) > 0).sum())
    if nh:
        P = P + spread(P, Mh, HEAD_FALLOFF)
    print("PUSH iter", it, "union violators", nu, "head violators", nh, flush=True)
    if nu == 0 and nh == 0:
        break
R["penetration_after"] = pen_stats(P)
mv = np.linalg.norm(P - P0, axis=1)
R["push"] = dict(moved_verts=int((mv > 1e-6).sum()), max_move=float(mv.max()), max_move_pct_body_h=float(100 * mv.max() / 0.986),
                 p90_move_of_moved=float(np.percentile(mv[mv > 1e-6], 90)) if (mv > 1e-6).any() else 0.0,
                 moved_over_1cm=int((mv > 0.01).sum()), share_moved_over_1cm=float((mv > 0.01).mean()))
for i, v in enumerate(me.vertices):
    v.co = P[i]
me.update()
print("PEN after", R["penetration_after"], R["push"], flush=True)


# ---- 2. hidden-face cull (after the push) (occluders: hair + head; the body / cape are NOT occluders because the hair moves over them)
t = time.time()
occ, _ = bl_bvh([hair, head])
gold = math.pi * (3 - math.sqrt(5)); K = 64
DIRS = [mathutils.Vector((math.cos(gold * i) * math.sqrt(1 - (1 - 2 * (i + .5) / K) ** 2), math.sin(gold * i) * math.sqrt(1 - (1 - 2 * (i + .5) / K) ** 2), 1 - 2 * (i + .5) / K)) for i in range(K)]
CULL_KEEP_RINGS = 2   # faces within 2 vertex-rings of a visible face are kept (no pin-holes at layer junctions)
visible = np.zeros(len(me.polygons), dtype=bool)
for p in me.polygons:
    c = p.center; n = p.normal
    samples = [c] + [me.vertices[i].co * 0.85 + c * 0.15 for i in p.vertices]   # centre + near each corner: a face
    vis = False                                                              # partly in view is kept
    for q in samples:
        for d in DIRS:
            if d.dot(n) <= 0.05:
                continue
            if occ.ray_cast(q + n * 2e-5 + d * 2e-5, d, 5.0)[0] is None:
                vis = True; break
        if vis:
            break
    visible[p.index] = vis
fv = [list(p.vertices) for p in me.polygons]
vf = [[] for _ in range(len(me.vertices))]
for fi, vs in enumerate(fv):
    for v in vs:
        vf[v].append(fi)
for _ in range(CULL_KEEP_RINGS):
    vv = np.zeros(len(me.vertices), dtype=bool)
    for fi in np.nonzero(visible)[0]:
        vv[fv[fi]] = True
    for fi, vs in enumerate(fv):
        if not visible[fi] and vv[vs].any():
            visible[fi] = True
hidden = [int(i) for i in np.nonzero(~visible)[0]]
bm = bmesh.new(); bm.from_mesh(me); bm.faces.ensure_lookup_table()
bmesh.ops.delete(bm, geom=[bm.faces[i] for i in hidden], context="FACES")
bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
bm.to_mesh(me); bm.free(); me.update()
R["cull"] = dict(hidden_faces=len(hidden), seconds=round(time.time() - t), tris_after=tris(hair))
print("CULL", R["cull"], flush=True)



# ---- 3. colour grade of the base-colour texture
base_img = None
for s in hair.material_slots:
    m = s.material
    for n in m.node_tree.nodes:
        if n.type == "BSDF_PRINCIPLED" and n.inputs["Base Color"].is_linked:
            src = n.inputs["Base Color"].links[0].from_node
            if src.type == "TEX_IMAGE":
                base_img = src.image
if base_img is not None:
    w, h = base_img.size
    px = np.empty(w * h * 4, dtype=np.float32); base_img.pixels.foreach_get(px); px = px.reshape(-1, 4)
    rgb = px[:, :3]; L = rgb @ np.array([0.2126, 0.7152, 0.0722])
    used = L > 0.08
    tr = np.array(GRADE_RATIO); tr = tr / (tr @ np.array([0.2126, 0.7152, 0.0722]))
    p15 = np.percentile(L[used], 15)
    L = np.where(used & (L < p15), L + (p15 - L) * GRADE_LIFT, L)
    tgt = L[:, None] * tr[None, :]
    new = rgb * (1 - GRADE_MIX) + tgt * GRADE_MIX
    before_mean = rgb[used].mean(0).tolist()
    rgb[used] = np.clip(new[used], 0, 1); px[:, :3] = rgb
    base_img.pixels.foreach_set(px.ravel()); base_img.update()
    gp = os.path.join(out, "hair_basecolor_graded.png")
    base_img.filepath_raw = gp; base_img.file_format = "PNG"; base_img.save()
    # the glTF exporter re-uses an imported image's packed original bytes: load the graded PNG as its own image and use it
    gimg = bpy.data.images.load(gp); gimg.colorspace_settings.name = "sRGB"; gimg.name = "hair_basecolor_graded"
    for s_ in hair.material_slots:
        for n_ in s_.material.node_tree.nodes:
            if n_.type == "TEX_IMAGE" and n_.image == base_img:
                n_.image = gimg
    R["grade"] = dict(image=base_img.name, size=[w, h], mean_before=before_mean, mean_after=rgb[used].mean(0).tolist(), ratio=GRADE_RATIO, mix=GRADE_MIX, lift=GRADE_LIFT,
                      root_shade=np.percentile(rgb[used], 15, axis=0).tolist())
    print("GRADE", R["grade"], flush=True)

# ---- 4. inner cap from the head's scalp faces that lie under the hair
hbvh_hair, _ = bl_bvh([hair])
hm = head.data; HM = head.matrix_world
cap_faces = []
_hz = [(HM @ v.co).z for v in hm.vertices]; ZTOP = max(_hz)
for p in hm.polygons:
    c = HM @ p.center; n = (HM.to_3x3() @ p.normal).normalized()
    if c.z < ZTOP - 0.085 or (n.y < -0.3 and c.z < ZTOP - 0.040):   # never the face (below the brow band, front-facing) or the neck
        continue
    hit = hbvh_hair.ray_cast(c + n * 1e-4, n, 0.010)              # only where the hair actually lies on the scalp
    if hit[0] is not None:
        cap_faces.append(p.index)
bm = bmesh.new(); bm.from_mesh(hm); bm.transform(HM); bm.faces.ensure_lookup_table()
keep = set(cap_faces)
bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.index not in keep], context="FACES")
bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
# keep the largest connected patch + any patch >= 200 faces (drop islands at the ear rims)
bm.normal_update()
for v in bm.verts:
    v.co += v.normal * CAP_OFFSET
cap_me = bpy.data.meshes.new("vw_hair_cap"); bm.to_mesh(cap_me); bm.free()
cap = bpy.data.objects.new("vw_hair_cap", cap_me); bpy.context.scene.collection.objects.link(cap)
shade = R.get("grade", {}).get("root_shade", [0.45, 0.40, 0.37])
cm = bpy.data.materials.new("hair_cap"); cm.use_nodes = True
cb = cm.node_tree.nodes["Principled BSDF"]; cb.inputs["Base Color"].default_value = (*[float(x) * 0.8 for x in shade], 1); cb.inputs["Roughness"].default_value = 0.8
cap_me.materials.append(cm)
for p in cap_me.polygons:
    p.use_smooth = True
# cap UVs: keep a UV map so exporters are happy (planar from above)
uv = cap_me.uv_layers.new(name="UVMap")
for l in cap_me.loops:
    co = cap_me.vertices[l.vertex_index].co; uv.data[l.index].uv = (co.x * 5 + 0.5, co.y * 5 + 0.5)
R["cap"] = dict(faces=len(cap_me.polygons), offset=CAP_OFFSET, colour=[float(x) * 0.8 for x in shade])
print("CAP", R["cap"], flush=True)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "hair_clean.blend"))


# ---- 5. decimate + export
def export(objs, path):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.hide_set(False); o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True)


def decimate(o, target):
    r = min(1.0, target / float(tris(o)))
    if r < 1.0:
        m = o.modifiers.new("dec", "DECIMATE"); m.decimate_type = "COLLAPSE"; m.ratio = r; m.use_collapse_triangulate = True
        bpy.context.view_layer.objects.active = o; bpy.ops.object.modifier_apply(modifier="dec")
    return tris(o)


for o in v10:
    bpy.data.objects.remove(o, do_unlink=True)
for p in me.polygons:
    p.use_smooth = True
lod = hair.copy(); lod.data = hair.data.copy(); bpy.context.scene.collection.objects.link(lod)
lcap = cap.copy(); lcap.data = cap.data.copy(); bpy.context.scene.collection.objects.link(lcap)
def head_clear(o):
    n = 0
    for v in o.data.vertices:
        r = hbvh0.find_nearest(v.co)
        if r[0] is not None and r[3] < 0.03:
            sd = (v.co - r[0]).dot(r[1])
            if sd < CLEAR_HEAD * 0.5:
                v.co = v.co + r[1] * (CLEAR_HEAD * 0.5 - sd); n += 1
    o.data.update(); return n


m_tris = decimate(hair, T_MASTER); mc_tris = decimate(cap, CAP_T_MASTER)
R["post_decimate_head_clear"] = {"master": head_clear(hair), "master_cap": head_clear(cap)}
export([hair, cap], os.path.join(out, "vampwarrior_hair_master.glb"))
c_tris = decimate(lod, T_CONQ); cc_tris = decimate(lcap, CAP_T_CONQ)
R["post_decimate_head_clear"]["conquest"] = head_clear(lod); R["post_decimate_head_clear"]["conquest_cap"] = head_clear(lcap)
_Pl = np.array([v.co[:] for v in lod.data.vertices]); _Mu, _ = union_moves(_Pl, CLEAR_BODY * 0.5)
for i in np.nonzero(np.linalg.norm(_Mu, axis=1) > 0)[0]:
    lod.data.vertices[int(i)].co = mathutils.Vector((_Pl[i] + _Mu[i]).tolist())
lod.data.update(); R["post_decimate_union_clear_conquest"] = int((np.linalg.norm(_Mu, axis=1) > 0).sum())
for s in lod.material_slots:  # Conquest: 1024 texture
    if s.material and s.material.use_nodes:
        s.material = s.material.copy()
        for n in s.material.node_tree.nodes:
            if n.type == "TEX_IMAGE" and n.image:
                im = n.image.copy(); im.scale(1024, 1024); im.name = n.image.name + "_1k"; n.image = im
lod.name = "vw_hair"; lcap.name = "vw_hair_cap"
hair.name = "vw_hair_master"; cap.name = "vw_hair_cap_master"
export([lod, lcap], os.path.join(out, "vampwarrior_hair_conquest.glb"))
R["tris"] = dict(master_hair=m_tris, master_cap=mc_tris, master=m_tris + mc_tris, conquest_hair=c_tris, conquest_cap=cc_tris, conquest=c_tris + cc_tris)
jdump(R, os.path.join(out, "finish.json"))
print("FINISH", json.dumps(R))
