"""Guardian rig v1 step 3b+4 (blender -b --python build_rig.py -- <cfg.json>): the Guardian on Mateo's OWN skeleton.
 - kit weights (humanoid_rig_kit.py on gd_body+gloves, Mateo's joints.json) copied onto gd_body (body share only);
 - mateo_rig appended from the LOCKED civilian rig v2b blend (same 49 bones, rest, rolls, hip-helper constraints) and checked
   bone-by-bone against the kit's skeleton;
 - head + hair-cap copies: the civilian weights by vertex index (same vertex order); hair copy: by nearest civilian vertex
   (the copy = civilian minus deleted faces); gloves: civilian body weights interpolated on the nearest civilian surface
   (gloves = Mateo's hand shell + 1.2 mm), blended into the Guardian vambrace weights where the glove bridges into the cuff;
 - helm, eyes, crest: 100 % head;
 - tail: EXTRA bones tail_01..tail_N (pelvis child) on gd_tail's ring centreline, gd_tail skinned by arc-length hats,
   the embedded root rides the pelvis and blends into tail_01.
cfg keys: kit_blend, civ_blend, out, report, tail_n, tail_s0, tail_root_blend, glove_cuff_mm [full, fade] ([0, 0] = civilian only),
  tail_root_from_body [s_full, s_end], tail_parent, shoulder_helpers {name, influence, length},
  split_fused {seed, tol},
  zones [{name, seed, sided, mirror_of_other, d_in, d_out, mix | move, x/y/z_min/max, absx_min}] (hard-armour shells)."""
import bpy, sys, json, math
import numpy as np
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree
C = json.load(open(sys.argv[sys.argv.index("--") + 1]))
bpy.ops.wm.open_mainfile(filepath=C["kit_blend"])
sc = bpy.context.scene; rep = {}
def V(o):
    a = np.empty(len(o.data.vertices) * 3); o.data.vertices.foreach_get("co", a); a = a.reshape(-1, 3)
    M = np.array(o.matrix_world); return a @ M[:3, :3].T + M[:3, 3]
def getW(o, names):
    idx = {n: i for i, n in enumerate(names)}; W = np.zeros((len(o.data.vertices), len(names))); gi = {g.index: g.name for g in o.vertex_groups}
    for v in o.data.vertices:
        for g in v.groups:
            n = gi[g.group]
            if n in idx: W[v.index, idx[n]] = g.weight
    return W
def setW(o, W, names, prune=1e-4, maxinf=4):
    W = W.copy(); W[W < prune] = 0
    o_ = np.argsort(-W, 1); keep = np.zeros_like(W, bool); np.put_along_axis(keep, o_[:, :maxinf], True, 1); W[~keep] = 0
    W = W / np.maximum(W.sum(1, keepdims=True), 1e-12)
    o.vertex_groups.clear()
    for j in np.where(W.sum(0) > 0)[0]:
        g = o.vertex_groups.new(name=names[j]); col = W[:, j]; nz = np.where(col > 0)[0]
        for i in nz: g.add([int(i)], float(col[i]), "REPLACE")
    return W
# ---- the civilian skeleton + meshes (read only: appended copies)
with bpy.data.libraries.load(C["civ_blend"]) as (src, dst):
    dst.objects = ["mateo_rig", "mt_body", "mt_head", "mt_hair", "mt_hair_cap"]
civ = {o.name: o for o in dst.objects}
rig = civ["mateo_rig"]; sc.collection.objects.link(rig)
for n in ("mt_body", "mt_head", "mt_hair", "mt_hair_cap"): sc.collection.objects.link(civ[n])
BN = [b.name for b in rig.data.bones]
kit = bpy.data.objects["kit_rig"]
dm = 0.0
for b in kit.data.bones:
    m = rig.data.bones[b.name].matrix_local; dm = max(dm, max(abs(x - y) for ra, rb in zip(m, b.matrix_local) for x, y in zip(ra, rb)))
rep["kit_vs_mateo_rig_bone_matrix_maxdiff"] = dm
rep["mateo_rig_bones"] = len(BN)
# ---- extra shoulder helpers (config 'shoulder_helpers' {name, influence, length}): like the hip helpers - a short deform bone at the
# upperarm head, parented to the clavicle, COPY_ROTATION of the upperarm (LOCAL/LOCAL) at 'influence'; the pauldron shells ride it
# rigidly. Extra bones only: the 49 Mateo bones are untouched; clips drive it through the constraint (bake on export).
SHH = C.get("shoulder_helpers")
if SHH:
    bpy.context.view_layer.objects.active = rig
    for o_ in sc.objects: o_.select_set(o_ is rig)
    bpy.ops.object.mode_set(mode="EDIT"); eb = rig.data.edit_bones
    for s in ("_l", "_r"):
        ua = eb["upperarm" + s]; e = eb.new(SHH.get("name", "shoulder_helper") + s); d = (ua.tail - ua.head).normalized()
        e.head = ua.head.copy(); e.tail = ua.head + d * SHH.get("length", 0.06); e.roll = ua.roll; e.parent = eb["clavicle" + s]; e.use_connect = False; e.use_deform = True
    bpy.ops.object.mode_set(mode="OBJECT")
    for s in ("_l", "_r"):
        pb = rig.pose.bones[SHH.get("name", "shoulder_helper") + s]; pb.rotation_mode = "QUATERNION"
        c = pb.constraints.new("COPY_ROTATION"); c.target = rig; c.subtarget = "upperarm" + s; c.owner_space = "LOCAL"; c.target_space = "LOCAL"
        c.mix_mode = "REPLACE"; c.influence = SHH.get("influence", 0.5)
    BN = [b.name for b in rig.data.bones]
rep["helper_constraints"] = {pb.name: [(c.type, c.subtarget, c.target.name if c.target else None) for c in pb.constraints] for pb in rig.pose.bones if pb.constraints}

# ---- hard-armour zones (config 'zones'): shells ride a fixed bone mix (or a stripped copy of their own weights) and the
# surface within d_in of the shell follows it, fading back to the kit weights by d_out (no rubber pauldrons, no shell
# passing through the body under it). Shell = the loose part nearest 'seed' (its mirror for a fused twin: 'mirror').
def islands(o):
    me = o.data; n = len(me.vertices); E = np.empty(len(me.edges) * 2, np.int64); me.edges.foreach_get("vertices", E); E = E.reshape(-1, 2)
    par = np.arange(n)
    def find(x):
        while par[x] != x:
            par[x] = par[par[x]]; x = par[x]
        return x
    for a_, b_ in E:
        ra, rb_ = find(a_), find(b_)
        if ra != rb_: par[ra] = rb_
    return np.array([find(i) for i in range(n)])
def apply_zones(o, W, names):
    Vo = V(o); lab = islands(o); out = {}
    def sfx(b, s): return b + s if b + s in names else b
    for z in C.get("zones", []):
        sides = (("_l", 1), ("_r", -1)) if z.get("sided", True) else (("", 1),)
        for s, sx in sides:
            seed = np.array(z["seed"], float) * np.array([sx, 1, 1]); mir = z.get("mirror_of_other", False) and sx == 1
            sd = seed * np.array([-1, 1, 1]) if mir else seed
            small = np.bincount(lab, minlength=len(lab))[lab] <= z.get("max_island", 5000)        # loose parts only
            i0 = int(np.argmin(np.where(small, np.linalg.norm(Vo - sd, axis=1), 1e9))); isl = lab == lab[i0]
            S = Vo[isl] * (np.array([-1, 1, 1]) if mir else 1)
            kd = KDTree(len(S))
            for i, p in enumerate(S): kd.insert(p, i)
            kd.balance(); d = np.array([kd.find(p)[2] for p in Vo])
            w = 1 - np.clip((d - z["d_in"]) / (z["d_out"] - z["d_in"]), 0, 1); w = w * w * (3 - 2 * w)
            sw = z.get("soft", 0.015)          # soft bounds (a hard cut inside a fade tears the mesh)
            def ramp(x, e): t_ = np.clip(x / sw + 0.5, 0, 1); return t_ * t_ * (3 - 2 * t_)
            for ax, k in (("x", 0), ("y", 1), ("z", 2)):
                if ax + "_min" in z: w *= ramp(Vo[:, k] - z[ax + "_min"], sw)
                if ax + "_max" in z: w *= ramp(z[ax + "_max"] - Vo[:, k], sw)
            if "absx_min" in z: w *= ramp(np.abs(Vo[:, 0]) - z["absx_min"], sw)
            def mixvec(mx):
                T_ = np.zeros(len(names))
                for b, v in mx.items(): T_[names.index(sfx(b, s))] = v
                return T_ / T_.sum()
            if "mix" in z:
                T = np.tile(mixvec(z["mix"]), (len(Vo), 1))
                if "mix_top" in z:     # graded along z: 'mix' at grade_z[0] -> 'mix_top' at grade_z[1]
                    g0, g1 = z["grade_z"]; u = np.clip((Vo[:, 2] - g0) / (g1 - g0), 0, 1)[:, None]
                    T = (1 - u) * T + u * mixvec(z["mix_top"])[None, :]
            else:      # 'move': {from bone: to bone} - strip a joint's share (e.g. the elbow / wrist band off a vambrace)
                T = W.copy()
                for fb, tb in z["move"].items():
                    T[:, names.index(sfx(tb, s))] += T[:, names.index(sfx(fb, s))]; T[:, names.index(sfx(fb, s))] = 0
            W = (1 - w)[:, None] * W + w[:, None] * T
            out[z["name"] + s] = {"shell_verts": int(isl.sum()), "full": int((w > 0.99).sum()), "partial": int(((w > 0.01) & (w <= 0.99)).sum())}
    rep["zones"] = out
    return W
# ---- body: kit weights (body share of kit_body)
kb = bpy.data.objects["kit_body"]; body = bpy.data.objects["gd_body"]; nb = len(body.data.vertices)
assert np.abs(V(kb)[:nb] - V(body)).max() < 1e-7
Wk = getW(kb, BN)[:nb]
SPL = C.get("split_fused")      # {seed, tol}: cut a fused shell (the left pauldron) off the suit along its border - faces whose verts all
if SPL:                         # lie within tol of the MIRRORED loose twin are separated (edges split; no vertex moves); weights carried over
    import bmesh
    Vo = V(body); lab = islands(body); small = np.bincount(lab, minlength=len(lab))[lab] <= 5000
    sd = np.array(SPL["seed"], float); i0 = int(np.argmin(np.where(small, np.linalg.norm(Vo - sd, axis=1), 1e9))); tw = Vo[lab == lab[i0]] * np.array([-1, 1, 1])
    kdt = KDTree(len(tw))
    for i_, p in enumerate(tw): kdt.insert(p, i_)
    kdt.balance(); dv = np.array([kdt.find(p)[2] for p in Vo]); near = dv <= SPL.get("tol", 0.005)
    bm = bmesh.new(); bm.from_mesh(body.data); bm.verts.ensure_lookup_table(); bm.faces.ensure_lookup_table()
    sel = {f.index for f in bm.faces if all(near[v.index] for v in f.verts) and lab[f.verts[0].index] != lab[i0]}
    # keep the largest connected patch only (stray matches elsewhere on the suit stay put)
    import collections
    adj = collections.defaultdict(list)
    for e in bm.edges:
        fs = [f.index for f in e.link_faces if f.index in sel]
        if len(fs) == 2: adj[fs[0]].append(fs[1]); adj[fs[1]].append(fs[0])
    seen, best = set(), []
    for f0 in sel:
        if f0 in seen: continue
        comp, st = [], [f0]; seen.add(f0)
        while st:
            x_ = st.pop(); comp.append(x_)
            for y_ in adj[x_]:
                if y_ not in seen: seen.add(y_); st.append(y_)
        if len(comp) > len(best): best = comp
    sel = set(best)
    border = [e for e in bm.edges if len({f.index in sel for f in e.link_faces}) == 2]
    n0 = len(bm.verts); bmesh.ops.split_edges(bm, edges=border); bm.verts.ensure_lookup_table()
    P0 = np.array([v.co[:] for v in bm.verts]); assert np.abs(P0[:n0] - np.array([v.co[:] for v in body.data.vertices])).max() < 1e-9
    bm.to_mesh(body.data); bm.free(); body.data.update()
    kdo = KDTree(n0)
    for i_ in range(n0): kdo.insert(P0[i_], i_)
    kdo.balance(); src = np.array([i_ if i_ < n0 else kdo.find(P0[i_])[1] for i_ in range(len(P0))])
    Wk = Wk[src]; nb = len(body.data.vertices)
    rep["split_fused"] = {"faces": len(sel), "border_edges": len(border), "new_verts": int(len(P0) - n0), "max_dup_dist": float(max(kdo.find(P0[i_])[2] for i_ in range(n0, len(P0))) if len(P0) > n0 else 0.0)}
Wk = apply_zones(body, Wk, BN); Wb = setW(body, Wk, BN)
glv = bpy.data.objects["gd_gloves"]; Wkg = getW(kb, BN)[len(kb.data.vertices) - len(glv.data.vertices):]
bpy.data.objects.remove(kb, do_unlink=True); bpy.data.objects.remove(kit, do_unlink=True)
# ---- head / cap by index, hair by nearest
for gd, mt in (("gd_head", "mt_head"), ("gd_hair_cap", "mt_hair_cap")):
    a, b = bpy.data.objects[gd], civ[mt]; assert len(a.data.vertices) == len(b.data.vertices)
    setW(a, getW(b, BN), BN); rep[gd] = "civilian weights by index"
a, b = bpy.data.objects["gd_hair"], civ["mt_hair"]; Vb = V(b); kd = KDTree(len(Vb))
for i, p in enumerate(Vb): kd.insert(p, i)
kd.balance(); Va = V(a); nn = np.array([kd.find(p)[1] for p in Va]); dd = np.linalg.norm(Va - Vb[nn], axis=1)
setW(a, getW(b, BN)[nn], BN); rep["gd_hair"] = {"nearest_max_mm": round(float(dd.max()) * 1000, 4)}
# ---- gloves: civilian surface weights, Guardian vambrace weights at the cuff bridge
def surf_interp(src, P, Wsrc):
    me = src.data; me.calc_loop_triangles(); Vs = V(src)
    tris = np.array([t.vertices[:] for t in me.loop_triangles]); bvh = BVHTree.FromPolygons([Vector(p) for p in Vs], tris.tolist())
    out = np.zeros((len(P), Wsrc.shape[1])); dist = np.zeros(len(P))
    for i, p in enumerate(P):
        loc, nrm, ti, d = bvh.find_nearest(Vector(p)); t = tris[ti]; A, B_, C_ = (Vector(Vs[k]) for k in t)
        from mathutils.geometry import barycentric_transform
        bc = barycentric_transform(loc, A, B_, C_, Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1)))
        w = np.clip(np.array(bc[:]), 0, None); w /= max(w.sum(), 1e-9)
        out[i] = w @ Wsrc[t]; dist[i] = d
    return out, dist
Pg = V(glv)
Wciv, dciv = surf_interp(civ["mt_body"], Pg, getW(civ["mt_body"], BN))
Wgd, dgd = surf_interp(body, Pg, Wb)
f0, f1 = C.get("glove_cuff_mm", [4, 12])
t = np.ones(len(Pg)) if f1 <= 0 else np.clip((dgd * 1000 - f0) / (f1 - f0), 0, 1); t = t * t * (3 - 2 * t)   # 1 far from the body ([0, 0] = civilian weights only)
Wg = t[:, None] * Wciv + (1 - t[:, None]) * Wgd
gs = C.get("glove_smooth", None)     # {"iters", "z_min"}: edge-Laplacian on the glove weights around the wrist band
if gs:
    me = glv.data; E = np.empty(len(me.edges) * 2, np.int64); me.edges.foreach_get("vertices", E); E = E.reshape(-1, 2)
    msk = Pg[:, 2] >= gs["z_min"]
    for _ in range(gs["iters"]):
        S_ = np.zeros_like(Wg); deg = np.bincount(E.ravel(), minlength=len(Pg)).astype(float)
        np.add.at(S_, E[:, 0], Wg[E[:, 1]]); np.add.at(S_, E[:, 1], Wg[E[:, 0]])
        Wg = np.where(msk[:, None], 0.5 * Wg + 0.5 * S_ / np.maximum(deg, 1)[:, None], Wg)
setW(glv, Wg, BN)
rep["gd_gloves"] = {"civ_surface_dist_mm": [round(float(dciv.min()) * 1000, 2), round(float(np.median(dciv)) * 1000, 2)], "verts_on_vambrace_weights": int((t < 0.5).sum()),
                    "kit_vs_civ_glove_weight_L1_median": round(float(np.median(np.abs(Wkg - Wciv).sum(1))), 3)}
# ---- rigid head pieces
for n in ("gd_helm", "gd_eyes", "gd_helm_crest"):
    o = bpy.data.objects[n]; o.vertex_groups.clear(); g = o.vertex_groups.new(name="head"); g.add(list(range(len(o.data.vertices))), 1.0, "REPLACE")
for n in ("mt_body", "mt_head", "mt_hair", "mt_hair_cap"): bpy.data.objects.remove(civ[n], do_unlink=True)
# ---- tail chain (extra bones)
tail = bpy.data.objects["gd_tail"]; Pt = V(tail); NR, NA = 44, 12
ring = Pt[:NR * NA].reshape(NR, NA, 3); cen = ring.mean(1); tip = Pt[NR * NA]; root = Pt[NR * NA + 1]
line = np.vstack([cen, tip]); seg = np.linalg.norm(np.diff(line, axis=0), axis=1); s_line = np.concatenate([[0], np.cumsum(seg)]); L = s_line[-1]
N = C.get("tail_n", 8); s0 = C.get("tail_s0", 0.08)
sk = s0 + (L - s0) * np.arange(N + 1) / N
pts = np.stack([np.interp(sk, s_line, line[:, k]) for k in range(3)], 1)
c_ = line.mean(0); _, _, vt = np.linalg.svd(line - c_); nrm = vt[2]
if nrm[0] < 0: nrm = -nrm          # plane normal toward his left (+X): the bend axis of the chain
TN = ["tail_%02d" % (k + 1) for k in range(N)]
bpy.context.view_layer.objects.active = rig
for o in sc.objects: o.select_set(o is rig)
bpy.ops.object.mode_set(mode="EDIT"); eb = rig.data.edit_bones
for k, n in enumerate(TN):
    e = eb.new(n); e.head = Vector(pts[k]); e.tail = Vector(pts[k + 1])
    d = (pts[k + 1] - pts[k]); d /= np.linalg.norm(d); z = np.cross(nrm, d)            # local X ~ plane normal: X-rotation curls in plane
    e.align_roll(Vector(z)); e.parent = eb[C.get("tail_parent", "pelvis")] if k == 0 else eb[TN[k - 1]]; e.use_connect = k > 0; e.use_deform = True
bpy.ops.object.mode_set(mode="OBJECT")
BN2 = [b.name for b in rig.data.bones]
# tail skin: per vertex arc position (ring index -> s), hats over the bone mid-points, root on the pelvis
s_ring = s_line[:NR]; sv = np.concatenate([np.repeat(s_ring, NA), [L, 0.0]])
mids = 0.5 * (sk[:-1] + sk[1:])
Wt = np.zeros((len(Pt), len(BN2)))
x = np.clip(sv, mids[0], mids[-1]); i = np.clip(np.searchsorted(mids, x, side="right") - 1, 0, N - 2); tt = (x - mids[i]) / (mids[i + 1] - mids[i])
for k in range(len(Pt)):
    Wt[k, BN2.index(TN[i[k]])] += 1 - tt[k]; Wt[k, BN2.index(TN[i[k] + 1])] += tt[k]
rb = C.get("tail_root_blend", [0.04, 0.12])          # s: pelvis below rb[0], tail from rb[1]
f = np.clip((sv - rb[0]) / (rb[1] - rb[0]), 0, 1); f = f * f * (3 - 2 * f)
Wt *= f[:, None]; Wt[:, BN2.index(C.get("tail_parent", "pelvis"))] += 1 - f
rbb = C.get("tail_root_from_body")      # [s_full, s_end]: the root follows the back surface it emerges from (nearest body vertex weights)
if rbb:
    Vb_ = V(body); kd = KDTree(len(Vb_))
    for i_, p in enumerate(Vb_): kd.insert(p, i_)
    kd.balance(); nn = np.array([kd.find(p)[1] for p in Pt])
    Wbody = np.zeros((len(Pt), len(BN2))); Wbody[:, :len(BN)] = Wb[nn]
    g_ = np.clip((sv - rbb[0]) / (rbb[1] - rbb[0]), 0, 1); g_ = (g_ * g_ * (3 - 2 * g_))[:, None]
    Wt = (1 - g_) * Wbody + g_ * Wt
setW(tail, Wt, BN2)
rep["tail"] = {"bones": TN, "length_m": round(float(L), 3), "s0": s0, "bone_len_mm": round(float((L - s0) / N) * 1000, 1), "plane_normal": nrm.round(3).tolist(),
               "points": pts.round(4).tolist(), "root_vert": root.round(4).tolist()}
# ---- armature modifiers + parenting (world transforms unchanged: everything sits at identity)
for o in bpy.data.objects:
    if o.type != "MESH" or not o.name.startswith("gd_"): continue
    for m in list(o.modifiers):
        if m.type == "ARMATURE": o.modifiers.remove(m)
    m = o.modifiers.new("rig", "ARMATURE"); m.object = rig; m.use_deform_preserve_volume = False
    mw = o.matrix_world.copy(); o.parent = rig; o.matrix_parent_inverse = rig.matrix_world.inverted(); o.matrix_world = mw
    while o.modifiers.find("rig") > 0: bpy.ops.object.modifier_move_up({"object": o}, modifier="rig") if False else o.modifiers.move(o.modifiers.find("rig"), 0)
# ---- rest check + report
bpy.context.view_layer.update(); dg = bpy.context.evaluated_depsgraph_get(); merr = 0; stats = {}
for o in bpy.data.objects:
    if o.type != "MESH" or o.parent != rig: continue
    e = o.evaluated_get(dg); m = e.to_mesh(); X = np.empty(len(m.vertices) * 3); m.vertices.foreach_get("co", X); e.to_mesh_clear()
    X0 = np.empty(len(o.data.vertices) * 3); o.data.vertices.foreach_get("co", X0); merr = max(merr, float(np.abs(X - X0).max()))
    nw = np.array([len(v.groups) for v in o.data.vertices]); o.data.calc_loop_triangles()
    stats[o.name] = {"verts": len(o.data.vertices), "tris": len(o.data.loop_triangles), "max_influences": int(nw.max()), "unweighted": int((nw == 0).sum()), "groups": len(o.vertex_groups)}
rep["rest_mesh_err_m"] = merr; rep["meshes"] = stats; rep["bones_total"] = len(BN2)
bpy.ops.wm.save_as_mainfile(filepath=C["out"], compress=True)
json.dump(rep, open(C["report"], "w"), indent=1, default=str); print("BUILD", json.dumps(rep, default=str)[:3000])
