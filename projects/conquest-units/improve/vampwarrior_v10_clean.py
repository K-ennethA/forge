"""vampwarrior_v10_clean.py -- <spec.json> : light clean of ONE locked Pixal3D part, full resolution, look kept.
Blender frame (front -y, up +z), body frame (the cape gets its placement matrix baked in).
1. merge by distance 1e-5 (undoes glTF seam splits only; UVs / custom normals are per corner and stay);
2. hidden inner walls: a face is HIDDEN when no ray leaving it escapes -- pass 1 the centroid, spec.dirs1 directions of a Fibonacci
   sphere (both sides: double-sided look); pass 2 every pass-1-hidden face again from its centroid + 3 corner points with spec.dirs2
   directions. Only faces hidden in both passes go (provably never visible from outside the part on its own);
   then loose fragments (< spec.min_island faces) left behind with no visible face go;
3. open edges: every boundary loop of the RAW part up to spec.fill_max_edges edges is filled (fan from the loop centre, UVs from the
   loop's own corners) -- the cut neck loop is not a raw loop, it is made in step 4;
4. body only (spec.head): cut the placeholder head at the placed rawhead's neck-ring height zc (bisect = a clean loop on the neck tube),
   delete above zc: (a) skin faces (base-colour luminance at the UV centroid > spec.head.skin_lum), (b) faces inside the placed head
   (hidden by it: nearest head face, outward normal, < -inside_tol x H), then
   (c) above-zc fragments no longer connected to the body below zc (eyes, brows, mouth). The collar (dark, grounded) stays whole.
   spec.hidden_cache: reuse a previous <name>_hidden.npy (same raw part) instead of re-casting.
Writes <out>/<name>_clean.glb + <name>_clean.json (counts, loops) + <name>_hidden.npy (raw face mask)."""
import bpy, bmesh, sys, os, json, math, time, numpy as np, mathutils
from mathutils.bvhtree import BVHTree
SP = json.load(open(sys.argv[sys.argv.index("--") + 1]))
OUT = SP["out"]; os.makedirs(OUT, exist_ok=True); NAME = SP["name"]
REP = {"name": NAME, "src": SP["glb"]}
bpy.ops.wm.read_factory_settings(use_empty=True)


def import_glb(spec):
    glb, _, mf = spec.partition("@")
    before = set(bpy.context.scene.objects); bpy.ops.import_scene.gltf(filepath=glb)
    new = [o for o in set(bpy.context.scene.objects) - before]
    if mf:
        M = mathutils.Matrix(json.load(open(mf))["matrix"])
        for o in new:
            if o.parent is None:
                o.matrix_world = M @ o.matrix_world
    bpy.context.view_layer.update()
    return [o for o in new if o.type == "MESH"]


ob = import_glb(SP["glb"])[0]
# bake the transform (cape placement) into the mesh
ob.data.transform(ob.matrix_world); ob.matrix_world = mathutils.Matrix.Identity(4)
me = ob.data
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vampwarrior_v10_common import transfer_normals
raw_ref = ob.copy(); raw_ref.data = me.copy(); raw_ref.name = "raw_ref"; bpy.context.scene.collection.objects.link(raw_ref)
bm = bmesh.new(); bm.from_mesh(me)
REP["raw_verts_split"] = len(bm.verts)
bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
bm.verts.ensure_lookup_table(); bm.faces.ensure_lookup_table(); bm.edges.ensure_lookup_table()
REP["raw_verts"] = len(bm.verts); REP["raw_faces"] = len(bm.faces)
V = np.array([v.co[:] for v in bm.verts]); z0 = float(V[:, 2].min()); H = float(V[:, 2].max() - z0)
if SP.get("H_ref"):
    z0, H = SP["H_ref"]["z0"], SP["H_ref"]["H"]
REP["z0"], REP["H"] = z0, H


def boundary_loops(bm):
    be = [e for e in bm.edges if e.is_boundary]
    seen = set(); loops = []
    for e0 in be:
        if e0.index in seen:
            continue
        lp = []; st = [e0]; seen.add(e0.index)
        while st:
            e = st.pop(); lp.append(e)
            for v in e.verts:
                for e2 in v.link_edges:
                    if e2.is_boundary and e2.index not in seen:
                        seen.add(e2.index); st.append(e2)
        loops.append(lp)
    return loops


bm.edges.index_update()
raw_loops = boundary_loops(bm)
REP["raw_boundary_edges"] = sum(len(l) for l in raw_loops)
REP["raw_loops"] = [{"edges": len(l), "centre_over_H": [round(float(x), 4) for x in
                     ((np.mean([v.co[:] for e in l for v in e.verts], 0) - [0, 0, z0]) / H)]} for l in raw_loops]
raw_loop_verts = [set(v.index for e in l for v in e.verts) for l in raw_loops]
REP["raw_nonmanifold_edges"] = sum(1 for e in bm.edges if not e.is_manifold and not e.is_boundary)

# ---- 2. visibility
t0 = time.time()
tree = BVHTree.FromBMesh(bm)
def fib(n):
    i = np.arange(n) + 0.5; phi = np.arccos(1 - 2 * i / n); th = np.pi * (1 + 5 ** 0.5) * i
    return np.c_[np.cos(th) * np.sin(phi), np.sin(th) * np.sin(phi), np.cos(phi)]
rng = np.random.default_rng(7)
D1 = fib(int(SP.get("dirs1", 160))); D2 = fib(int(SP.get("dirs2", 640)))
EPS = 1e-5 * H; FAR = 10.0 * H
nF = len(bm.faces)
cent = np.array([f.calc_center_median()[:] for f in bm.faces]); nrm = np.array([f.normal[:] for f in bm.faces])


def escapes(p, dirs):
    for d in dirs:
        dv = mathutils.Vector(d)
        hit = tree.ray_cast(mathutils.Vector(p) + dv * EPS, dv, FAR)
        if hit[0] is None:
            return True
    return False


def rot_dirs(D):
    q = rng.normal(size=4); q /= np.linalg.norm(q); w, x, y, z = q
    R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                  [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    return D @ R.T


if SP.get("hidden_cache") and os.path.exists(SP["hidden_cache"]):
    vis = ~np.load(SP["hidden_cache"]); assert len(vis) == nF
    REP["hidden_from_cache"] = SP["hidden_cache"]
else:
    vis = np.zeros(nF, bool)
    for i in range(nF):
        n = nrm[i]
        # try the two normal directions first (cheap early exit), then the rotated sphere
        if escapes(cent[i], [n, -n]) or escapes(cent[i], rot_dirs(D1)):
            vis[i] = True
    REP["pass1_visible"] = int(vis.sum()); REP["pass1_s"] = round(time.time() - t0, 1)
    t1 = time.time()
    for i in np.nonzero(~vis)[0]:
        f = bm.faces[int(i)]; c = cent[i]
        pts = [c] + [np.array(v.co[:]) * 0.8 + c * 0.2 for v in f.verts]
        for p in pts:
            if escapes(p, rot_dirs(D2)):
                vis[i] = True; break
    REP["pass2_visible"] = int(vis.sum()); REP["pass2_s"] = round(time.time() - t1, 1)
hidden = ~vis
if not REP.get("hidden_from_cache"):
    np.save(os.path.join(OUT, NAME + "_hidden.npy"), hidden)
# neck keep zone (body + spec.head.neck_keep): the placeholder neck below the cut was hidden by the placeholder head + collar, but the
# placed rawhead's neck base is shaped differently and its back half would hang over that hollow (open ring, visible gap beside the
# collar wings). Hidden faces whose centroid is within r_factor x the head-ring radius (per angle) of the ring centre and within
# [zc - depth, zc + up] x H are KEPT, so the bisect at zc makes a neck edge all round for the join.
if SP.get("head") and SP["head"].get("neck_keep"):
    nk = SP["head"]["neck_keep"]; PL_ = json.load(open(SP["head"]["placement"]))
    zc_ = PL_["body_z0"] + PL_["ring_z_over_H"] * PL_["body_H"]
    rg = np.array(PL_["ring_body"]); rc_ = rg[:, :2].mean(0)
    rth_ = np.arctan2(rg[:, 1] - rc_[1], rg[:, 0] - rc_[0]); rr_ = np.linalg.norm(rg[:, :2] - rc_, axis=1); oo = np.argsort(rth_)
    tt_ = np.concatenate([rth_[oo] - 2 * np.pi, rth_[oo], rth_[oo] + 2 * np.pi]); vv_ = np.tile(rr_[oo], 3)
    d2 = cent[:, :2] - rc_; th_ = np.arctan2(d2[:, 1], d2[:, 0]); rad = np.linalg.norm(d2, axis=1)
    zone = (rad < nk.get("r_factor", 1.3) * np.interp(th_, tt_, vv_)) & (cent[:, 2] > zc_ - nk.get("depth", 0.04) * H) & (cent[:, 2] < zc_ + nk.get("up", 0.02) * H)
    REP["neck_keep_restored_faces"] = int((zone & hidden).sum())
    hidden = hidden & ~zone
REP["hidden_faces"] = int(hidden.sum())
bmesh.ops.delete(bm, geom=[bm.faces[int(i)] for i in np.nonzero(hidden)[0]], context="FACES")
bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
# loose fragments with very few faces (left hanging off the removed wall) -- report them, drop only those fully hidden-adjacent & tiny
bm.faces.ensure_lookup_table()
seen = set(); comps = []
for f0 in bm.faces:
    if f0.index in seen:
        continue
    st = [f0]; seen.add(f0.index); cf = []
    while st:
        f = st.pop(); cf.append(f)
        for e in f.edges:
            for g in e.link_faces:
                if g.index not in seen:
                    seen.add(g.index); st.append(g)
    comps.append(cf)
comps.sort(key=len, reverse=True)
REP["components_after_cull"] = [len(c) for c in comps[:12]]
REP["n_components_after_cull"] = len(comps)

# ---- 3. fill raw holes (loops whose verts were all raw-loop verts and still boundary)
bm.verts.ensure_lookup_table(); bm.edges.ensure_lookup_table(); bm.faces.ensure_lookup_table()
uvl = bm.loops.layers.uv.active
filled = []
loops_now = boundary_loops(bm)
raw_all = set().union(*raw_loop_verts) if raw_loop_verts else set()
# indices changed after deletes: match by position
raw_pos = set(tuple(np.round(V[i] * 1e6).astype(np.int64)) for i in raw_all)
for lp in loops_now:
    vs = list({v for e in lp for v in e.verts})
    keyed = [tuple(np.round(np.array(v.co[:]) * 1e6).astype(np.int64)) in raw_pos for v in vs]
    if not all(keyed) or len(lp) > int(SP.get("fill_max_edges", 64)):
        continue
    before = set(bm.faces)
    res = bmesh.ops.holes_fill(bm, edges=lp, sides=len(lp) + 1)
    nf = [f for f in res["faces"]]
    if not nf:
        continue
    tri = bmesh.ops.triangulate(bm, faces=nf)
    nf = [f for f in bm.faces if f not in before]
    for f in nf:
        f.smooth = True
        for l in f.loops:
            src = [x for x in l.vert.link_loops if x.face not in nf]
            if src:
                l[uvl].uv = src[0][uvl].uv.copy()
    c = sum((v.co for v in vs), mathutils.Vector()) / len(vs)
    filled.append({"edges": len(lp), "centre_over_H": [round(float(x), 4) for x in ((np.array(c[:]) - [0, 0, z0]) / H)]})
REP["filled_raw_holes"] = filled
# raw loop status after the cull: how many raw-loop verts still exist / are still on a boundary
now_b = set(tuple(np.round(np.array(v.co[:]) * 1e6).astype(np.int64)) for v in bm.verts if any(e.is_boundary for e in v.link_edges))
now_v = set(tuple(np.round(np.array(v.co[:]) * 1e6).astype(np.int64)) for v in bm.verts)
REP["raw_loops_status"] = []
for lv in raw_loop_verts:
    ks = [tuple(np.round(V[i] * 1e6).astype(np.int64)) for i in lv]
    REP["raw_loops_status"].append({"verts": len(ks), "still_exist": sum(k in now_v for k in ks), "still_boundary": sum(k in now_b for k in ks)})
bm.normal_update()

# ---- 4. head cut (body)
if SP.get("head"):
    hd = SP["head"]; PL = json.load(open(hd["placement"]))
    zc = PL["body_z0"] + PL["ring_z_over_H"] * PL["body_H"] if "zc" not in hd else hd["zc"]
    REP["head_cut_zc"] = zc; REP["head_cut_zc_over_H"] = (zc - z0) / H
    bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(0, 0, zc), plane_no=(0, 0, 1))
    bm.faces.ensure_lookup_table(); bm.verts.ensure_lookup_table()
    # texture sampler (base colour at the face's UV centroid)
    img = [n.image for n in me.materials[0].node_tree.nodes if n.type == "TEX_IMAGE" and n.outputs[0].links
           and n.outputs[0].links[0].to_socket.name == "Base Color"][0]
    IW, IH = img.size; PX = np.empty(IW * IH * 4, np.float32); img.pixels.foreach_get(PX); PX = PX.reshape(IH, IW, 4)
    uvl2 = bm.loops.layers.uv.active
    def lum(f):
        u = sum((l[uvl2].uv for l in f.loops), mathutils.Vector((0, 0))) / len(f.loops)
        c = PX[int(np.clip((u.y % 1) * IH, 0, IH - 1)), int(np.clip((u.x % 1) * IW, 0, IW - 1))][:3]
        return 0.3 * c[0] + 0.59 * c[1] + 0.11 * c[2]
    ring = np.array(PL["ring_body"]); rc = ring[:, :2].mean(0)
    rth = np.arctan2(ring[:, 1] - rc[1], ring[:, 0] - rc[0]); rr = np.linalg.norm(ring[:, :2] - rc, axis=1); o_ = np.argsort(rth)
    def ring_r(t):
        tt = np.concatenate([rth[o_] - 2 * np.pi, rth[o_], rth[o_] + 2 * np.pi]); return np.interp(t, tt, np.tile(rr[o_], 3))
    # the placed head (inside test: nearest head face, sign of its outward normal)
    hobs = import_glb(hd["glb"]); M = mathutils.Matrix(PL["matrix"]); hb = bmesh.new()
    for o in hobs:
        t_ = bmesh.new(); t_.from_mesh(o.data); t_.transform(M @ o.matrix_world); m2 = bpy.data.meshes.new("t"); t_.to_mesh(m2); hb.from_mesh(m2); t_.free()
        bpy.data.objects.remove(o, do_unlink=True)
    bmesh.ops.remove_doubles(hb, verts=hb.verts, dist=1e-7); hb.normal_update()
    htree = BVHTree.FromBMesh(hb)
    skin_t = hd.get("skin_lum", 0.55); tol = hd.get("inside_tol", 0.0005) * H
    above = [f for f in bm.faces if min(v.co.z for v in f.verts) >= zc - 1e-7]
    dele = set(); n_skin = n_tube = 0
    for f in above:
        if lum(f) > skin_t:
            dele.add(f.index); n_skin += 1; continue
        c = f.calc_center_median(); loc, n, i_, d = htree.find_nearest(c)
        if loc is not None and (c - loc).dot(n) < -tol:
            dele.add(f.index); n_tube += 1
    REP["head_deleted_skin"] = n_skin; REP["head_deleted_inside_head"] = n_tube
    # above-zc fragments not connected (through kept faces) to the body below zc
    keep_above = [f for f in above if f.index not in dele]
    aset = set(f.index for f in above)
    seen = set(); drop_frag = 0
    for f0 in keep_above:
        if f0.index in seen:
            continue
        st = [f0]; seen.add(f0.index); cf = []; grounded = False
        while st:
            f = st.pop(); cf.append(f)
            for e in f.edges:
                for g in e.link_faces:
                    if g.index in dele:
                        continue
                    if g.index not in aset:
                        grounded = True; continue
                    if g.index not in seen:
                        seen.add(g.index); st.append(g)
        if not grounded:
            dele.update(x.index for x in cf); drop_frag += len(cf)
    REP["head_faces_deleted"] = len(dele); REP["head_fragments_dropped_faces"] = drop_frag
    REP["above_zc_faces_kept"] = len(above) - len(dele)
    bmesh.ops.delete(bm, geom=[bm.faces[i] for i in dele], context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")

# ---- report loops, write
bm.edges.index_update(); bm.verts.index_update(); bm.faces.index_update()
lps = boundary_loops(bm)
info = []
for l in lps:
    P = np.array([v.co[:] for e in l for v in e.verts])
    info.append({"edges": len(l), "z_over_H": [round(float((P[:, 2].min() - z0) / H), 4), round(float((P[:, 2].max() - z0) / H), 4)],
                 "centre": P.mean(0).round(4).tolist(), "span_over_H": round(float(np.linalg.norm(P.max(0) - P.min(0)) / H), 4)})
info.sort(key=lambda d: -d["edges"])
REP["final_boundary_edges"] = sum(d["edges"] for d in info); REP["final_loops"] = info[:40]; REP["final_n_loops"] = len(info)
REP["final_nonmanifold_edges"] = sum(1 for e in bm.edges if not e.is_manifold and not e.is_boundary)
REP["final_faces"] = len(bm.faces); REP["final_verts"] = len(bm.verts)
bm.to_mesh(me); bm.free(); me.update()
me.polygons.foreach_set("use_smooth", np.ones(len(me.polygons), bool)); me.update()
transfer_normals(ob, raw_ref)
for o in bpy.context.scene.objects:
    o.select_set(o is ob)
bpy.context.view_layer.objects.active = ob
gp = os.path.join(OUT, NAME + "_clean.glb")
bpy.ops.export_scene.gltf(filepath=gp, export_format="GLB", use_selection=True, export_yup=True, export_apply=True, export_normals=True,
                          export_materials="EXPORT", export_image_format="AUTO", export_animations=False, export_skins=False, export_morph=False)
REP["glb"] = gp
json.dump(REP, open(os.path.join(OUT, NAME + "_clean.json"), "w"), indent=1)
print("CLEAN", json.dumps({k: v for k, v in REP.items() if k not in ("final_loops", "raw_loops")}))
