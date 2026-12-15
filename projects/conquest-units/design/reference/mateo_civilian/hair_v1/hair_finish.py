"""blender -b --factory-startup --python hair_finish.py -- <head.glb> <raw_hair.glb> <fit.json> <out_dir> [master_tris=60000]
Light finish of Mateo's registered raw hair, after the Vampire Warrior hair finish (no remesh, generator surface + texture kept):
0 place (fit matrix), weld seam splits, drop crumbs; 1 head clearance (hair verts within CLEAR of the scalp pushed out along the
nearest normal, spread with a cosine falloff so clumps move as sheets); 2 hidden-face cull (no ray escapes past hair + head);
3 inner cap: the head's scalp faces under the hair, offset, in the hair's root shade (gaps read as hair shadow, never scalp);
4 decimate the master; writes mateo_hair_master.glb, hair_clean.blend (head + hair + cap), finish.json."""
import bpy, bmesh, sys, os, json, math, time
import numpy as np, mathutils
from mathutils.kdtree import KDTree
from mathutils.bvhtree import BVHTree
a = sys.argv[sys.argv.index("--") + 1:]
HEAD, RAW, FIT, OUT = a[:4]; T_MASTER = int(a[4]) if len(a) > 4 else 60000
CLEAR, FALLOFF, CRUMB, CAP_OFFSET = 0.0010, 0.006, 40, 0.0008
os.makedirs(OUT, exist_ok=True); R = {}
bpy.ops.wm.read_factory_settings(use_empty=True)
def imp(p):
    before = set(bpy.context.scene.objects); bpy.ops.import_scene.gltf(filepath=p)
    new = [o for o in set(bpy.context.scene.objects) - before if o.type == "MESH"]
    for o in new:
        mw = o.matrix_world.copy(); o.parent = None; o.data.transform(mw); o.matrix_world = mathutils.Matrix()
    for o in [o for o in set(bpy.context.scene.objects) - before if o.type != "MESH"]: bpy.data.objects.remove(o)
    return new
def bvh(objs):
    bm = bmesh.new()
    for o in objs:
        t = bmesh.new(); t.from_mesh(o.data); t.transform(o.matrix_world); me = bpy.data.meshes.new("t"); t.to_mesh(me); t.free(); bm.from_mesh(me); bpy.data.meshes.remove(me)
    return BVHTree.FromBMesh(bm)
def tris(o): return sum(len(p.vertices) - 2 for p in o.data.polygons)
head = imp(HEAD)[0]; head.name = "mateo_head"
hs = imp(RAW)
if len(hs) > 1:
    bpy.ops.object.select_all(action="DESELECT")
    for o in hs: o.select_set(True)
    bpy.context.view_layer.objects.active = hs[0]; bpy.ops.object.join()
hair = hs[0]; hair.name = "mateo_hair"; me = hair.data
me.transform(mathutils.Matrix(json.load(open(FIT))["matrix"])); me.update()
R["raw_tris"] = tris(hair)
# 0 weld + crumbs
bm = bmesh.new(); bm.from_mesh(me); nv0 = len(bm.verts); bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6); bm.faces.ensure_lookup_table()
seen, crumbs, parts = set(), [], 0
for f in bm.faces:
    if f.index in seen: continue
    comp, st = [], [f]; seen.add(f.index)
    while st:
        g = st.pop(); comp.append(g)
        for e in g.edges:
            for h in e.link_faces:
                if h.index not in seen: seen.add(h.index); st.append(h)
    parts += 1
    if len(comp) < CRUMB: crumbs.extend(comp)
bmesh.ops.delete(bm, geom=crumbs, context="FACES"); bm.to_mesh(me); bm.free(); me.update()
R["weld"] = dict(verts_before=nv0, verts_after=len(me.vertices), parts=parts, crumb_faces=len(crumbs)); print("WELD", R["weld"], flush=True)
# 1 head clearance
hb = bvh([head])
# 0.5 COMB (artist 2026-12-15 "Fix clumps first", env MATEO_COMB=1): on the back + crown only (the fringe and the sides in
# front of the ears untouched), each hair vertex moves along the scalp tangent toward "down and back", in proportion to its
# height above the scalp (roots stay, tips lie down: the back flows downward like the sheet); tips standing higher than
# SHELL above the scalp are also pressed toward it (the crown hooks flatten, the hollows under them close).
COMB = os.environ.get("MATEO_COMB") == "1"
if COMB:
    K_TAN, SHELL, K_PRESS, HREF = [float(x) for x in os.environ.get("MATEO_COMB_K", "0.006,0.020,0.30,0.025").split(",")]
    P = np.array([v.co[:] for v in me.vertices]); D = np.zeros_like(P); zt = max(v.co.z for v in head.data.vertices)
    def sm(a, b, x): t = min(1.0, max(0.0, (x - a) / (b - a))); return t * t * (3 - 2 * t)
    for i, p in enumerate(P):
        q = hb.find_nearest(mathutils.Vector(p))
        if q[0] is None: continue
        n = q[1]; h = (mathutils.Vector(p) - q[0]).dot(n)
        if h <= 0: continue
        # region: the back half and the crown; fades out toward the face side (fringe) and the temples
        w = sm(-0.045, 0.005, p[1]) * sm(0.10, 0.14, p[2])
        if w <= 0: continue
        g = mathutils.Vector((0.0, 0.55, -1.0)).normalized(); t = g - n * g.dot(n)
        if t.length < 1e-4: continue
        t.normalize(); hn = min(h / HREF, 1.6)
        zc = sm(zt - 0.045, zt - 0.015, p[2])            # 1 on the crown top, 0 on the mid / lower back
        kt = K_TAN * (1.0 + 0.6 * (1 - zc)) * (1 - 0.55 * zc)   # comb harder where the pinwheel is, gently on the crown
        d = t * (kt * hn * w)
        if h > SHELL: d -= n * ((h - SHELL) * K_PRESS * w)
        D[i] = d[:]
    # smooth the field so clumps move as sheets
    kd = KDTree(len(P))
    for i, p in enumerate(P): kd.insert(p, i)
    kd.balance(); D2 = np.zeros_like(D)
    for i, p in enumerate(P):
        nb = kd.find_range(p, 0.004); ws = np.array([1 - dd / 0.004 for _, _, dd in nb]); idx = [j for _, j, _ in nb]
        D2[i] = (D[idx] * ws[:, None]).sum(0) / ws.sum()
    for i, v in enumerate(me.vertices): v.co = mathutils.Vector((P[i] + D2[i]).tolist())
    me.update(); mvc = np.linalg.norm(D2, axis=1)
    R["comb"] = dict(moved=int((mvc > 1e-5).sum()), max_mm=float(mvc.max() * 1000), p90_mm=float(np.percentile(mvc[mvc > 1e-5], 90) * 1000))
    print("COMB", R["comb"], flush=True)
def head_moves(P, clear, maxd=0.03):
    Dm = np.zeros_like(P); dep = np.zeros(len(P))
    for i, p in enumerate(P):
        r = hb.find_nearest(mathutils.Vector(p))
        if r[0] is None or r[3] > maxd: continue
        sd = (mathutils.Vector(p) - r[0]).dot(r[1])
        if sd < clear: Dm[i] = np.array(r[1]) * (clear - sd); dep[i] = -sd
    return Dm, dep
def spread(P, Mv, radius):
    viol = np.nonzero(np.linalg.norm(Mv, axis=1) > 0)[0]
    if not len(viol): return Mv
    kd = KDTree(len(P))
    for i, p in enumerate(P): kd.insert(p, i)
    kd.balance(); Dd = np.zeros_like(P); Dm = np.zeros(len(P))
    for i in viol:
        di = Mv[i]; mi = np.linalg.norm(di)
        for (co, j, dist) in kd.find_range(P[i], radius):
            w = 0.5 * (1 + math.cos(math.pi * dist / radius))
            if mi * w > Dm[j]: Dm[j] = mi * w; Dd[j] = di * w
    return Dd
P = np.array([v.co[:] for v in me.vertices]); P0 = P.copy()
_, dep = head_moves(P, 0.0); R["pen_before"] = dict(verts_inside=int((dep > 0.0003).sum()), max_depth_mm=float(max(dep.max(), 0) * 1000))
for it in range(5):
    Mh, _ = head_moves(P, CLEAR); n = int((np.linalg.norm(Mh, axis=1) > 0).sum()); print("PUSH", it, n, flush=True)
    if not n: break
    P = P + spread(P, Mh, FALLOFF)
_, dep = head_moves(P, 0.0); R["pen_after"] = dict(verts_inside=int((dep > 0.0003).sum()), max_depth_mm=float(max(dep.max(), 0) * 1000))
mv = np.linalg.norm(P - P0, axis=1); R["push"] = dict(moved=int((mv > 1e-6).sum()), max_mm=float(mv.max() * 1000), p90_mm=float(np.percentile(mv[mv > 1e-6], 90) * 1000) if (mv > 1e-6).any() else 0)
for i, v in enumerate(me.vertices): v.co = P[i]
me.update(); print("PEN", R["pen_before"], R["pen_after"], R["push"], flush=True)
# 2 hidden-face cull
t = time.time(); occ = bvh([hair, head])
gold = math.pi * (3 - math.sqrt(5)); K = 48
DIRS = [mathutils.Vector((math.cos(gold * i) * math.sqrt(1 - (1 - 2 * (i + .5) / K) ** 2), math.sin(gold * i) * math.sqrt(1 - (1 - 2 * (i + .5) / K) ** 2), 1 - 2 * (i + .5) / K)) for i in range(K)]
vis = np.zeros(len(me.polygons), bool)
for p in me.polygons:
    c, n = p.center, p.normal
    for q in [c] + [me.vertices[i].co * 0.85 + c * 0.15 for i in p.vertices]:
        if any(d.dot(n) > 0.05 and occ.ray_cast(q + n * 2e-5 + d * 2e-5, d, 5.0)[0] is None for d in DIRS): vis[p.index] = True; break
fv = [list(p.vertices) for p in me.polygons]
for _ in range(2):
    vv = np.zeros(len(me.vertices), bool)
    for fi in np.nonzero(vis)[0]: vv[fv[fi]] = True
    for fi, vs in enumerate(fv):
        if not vis[fi] and vv[vs].any(): vis[fi] = True
hidden = np.nonzero(~vis)[0]
bm = bmesh.new(); bm.from_mesh(me); bm.faces.ensure_lookup_table()
bmesh.ops.delete(bm, geom=[bm.faces[int(i)] for i in hidden], context="FACES"); bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
bm.to_mesh(me); bm.free(); me.update(); R["cull"] = dict(hidden=len(hidden), s=round(time.time() - t), tris=tris(hair)); print("CULL", R["cull"], flush=True)
# root shade from the hair texture
shade = [0.03, 0.03, 0.035]
for s in hair.material_slots:
    for n in s.material.node_tree.nodes:
        if n.type == "BSDF_PRINCIPLED" and n.inputs["Base Color"].is_linked and n.inputs["Base Color"].links[0].from_node.type == "TEX_IMAGE":
            im = n.inputs["Base Color"].links[0].from_node.image; px = np.empty(im.size[0] * im.size[1] * 4, np.float32); im.pixels.foreach_get(px); rgb = px.reshape(-1, 4)[:, :3]
            L = rgb @ np.array([0.2126, 0.7152, 0.0722]); u = (L > 0.003) & (L < 0.6); shade = np.percentile(rgb[u], 20, axis=0).tolist()
R["root_shade"] = shade
if os.environ.get("MATEO_GRADE") == "1":   # even out the blue-purple highlights: chroma pulled toward a cool blue-black, bright streaks compressed
    for s_ in hair.material_slots:
        for n_ in s_.material.node_tree.nodes:
            if n_.type == "BSDF_PRINCIPLED" and n_.inputs["Base Color"].is_linked and n_.inputs["Base Color"].links[0].from_node.type == "TEX_IMAGE":
                tn = n_.inputs["Base Color"].links[0].from_node; im = tn.image; w_, h_ = im.size
                px = np.empty(w_ * h_ * 4, np.float32); im.pixels.foreach_get(px); px = px.reshape(-1, 4); rgb = px[:, :3]
                L = rgb @ np.array([0.2126, 0.7152, 0.0722]); used = L < 0.6
                p50, p90 = np.percentile(L[used], [50, 90]); Ln = np.where(L > p50, p50 + (L - p50) * 0.55, L)
                tint = np.array([0.92, 0.96, 1.10]); tint = tint / (tint @ np.array([0.2126, 0.7152, 0.0722]))
                new = rgb * 0.35 + (Ln[:, None] * tint[None]) * 0.65
                rgb[used] = np.clip(new[used], 0, 1); px[:, :3] = rgb; im.pixels.foreach_set(px.ravel()); im.update()
                gp = os.path.join(OUT, "hair_basecolor_graded.png"); im.filepath_raw = gp; im.file_format = "PNG"; im.save()
                g = bpy.data.images.load(gp); g.colorspace_settings.name = "sRGB"; tn.image = g
                R["grade"] = dict(p50=float(p50), p90=float(p90)); print("GRADE", R["grade"], flush=True)
# 3 inner cap: scalp faces of the head with hair right above them
hbh = bvh([hair]); hm = head.data; ztop = max(v.co.z for v in hm.vertices); keep = []
for p in hm.polygons:
    c, n = p.center, p.normal
    if (c.z < ztop - 0.13 and not (n.y > 0.15 and c.z > ztop - 0.19 and abs(c.x) < 0.062)) or (n.y < -0.35 and c.z < ztop - float(os.environ.get('MATEO_CAP_FRONT', '0.075'))): continue   # never the face or the front neck; the back reaches the nape
    if hbh.ray_cast(c + n * 1e-4, n, 0.05 if n.y > 0.15 else 0.03)[0] is not None: keep.append(p.index); continue
    # an opening in the hair right above: keep it when the hair surrounds it (tilted rays hit hair close by), so the gap shows cap
    t1 = n.orthogonal().normalized(); t2 = n.cross(t1).normalized()
    hits = sum(hbh.ray_cast(c + n * 1e-4, (n + t * 0.8).normalized(), 0.05)[0] is not None for t in (t1, -t1, t2, -t2, (t1 + t2).normalized(), -(t1 + t2).normalized()))
    if hits >= 4: keep.append(p.index)
bm = bmesh.new(); bm.from_mesh(hm); bm.faces.ensure_lookup_table(); ks = set(keep)
bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.index not in ks], context="FACES"); bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6); bm.normal_update()
for v in bm.verts: v.co += v.normal * CAP_OFFSET
cme = bpy.data.meshes.new("mateo_hair_cap"); bm.to_mesh(cme); bm.free()
cap = bpy.data.objects.new("mateo_hair_cap", cme); bpy.context.scene.collection.objects.link(cap)
cm = bpy.data.materials.new("hair_cap"); cm.use_nodes = True; cb = cm.node_tree.nodes["Principled BSDF"]
cb.inputs["Base Color"].default_value = (*[float(x) for x in shade], 1); cb.inputs["Roughness"].default_value = 0.85; cme.materials.append(cm)
for p in cme.polygons: p.use_smooth = True
uv = cme.uv_layers.new(name="UVMap")
for l in cme.loops: co = cme.vertices[l.vertex_index].co; uv.data[l.index].uv = (co.x * 4 + 0.5, co.y * 4 + 0.5)
R["cap"] = dict(faces=len(cme.polygons)); print("CAP", R["cap"], flush=True)
for p in me.polygons: p.use_smooth = True
# 4 decimate the master
r = min(1.0, T_MASTER / float(tris(hair)))
if r < 1.0:
    m = hair.modifiers.new("dec", "DECIMATE"); m.decimate_type = "COLLAPSE"; m.ratio = r; m.use_collapse_triangulate = True
    bpy.context.view_layer.objects.active = hair; bpy.ops.object.modifier_apply(modifier="dec")
n = 0
for v in me.vertices:
    q = hb.find_nearest(v.co)
    if q[0] is not None and q[3] < 0.02:
        sd = (v.co - q[0]).dot(q[1])
        if sd < CLEAR * 0.5: v.co = v.co + q[1] * (CLEAR * 0.5 - sd); n += 1
me.update(); R["post_dec_clear"] = n; R["master_tris"] = tris(hair) + tris(cap)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "hair_clean.blend"))
bpy.ops.object.select_all(action="DESELECT"); hair.select_set(True); cap.select_set(True); bpy.context.view_layer.objects.active = hair
bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, "mateo_hair_master.glb"), export_format="GLB", use_selection=True)
json.dump(R, open(os.path.join(OUT, "finish.json"), "w"), indent=1); print("FINISH", json.dumps(R))
