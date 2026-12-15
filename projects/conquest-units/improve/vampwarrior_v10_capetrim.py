"""vampwarrior_v10_capetrim.py -- <spec.json> : resolve the cape-in-body overlap WITHOUT changing the visible look.
Why not a push (vampwarrior_v10_capepush.py, kept for reference): the cape's side sheet slices lengthwise through the A-pose upper arms
and dips into the shoulders (probe: vampwarrior_v10_capeprobe.py). The arm passes THROUGH the sheet, so no continuous push can clear
it without covering the arm / forearm, and every push tried exposes cape surface that was hidden inside the body, whose texture is
unpainted lining smear (renders work/pt2). The game-standard fix for clothing poke-through is used instead: delete the hidden geometry
under the outer layer (here: the cape faces inside the body = armholes / shoulder cut-outs, invisible at rest) and give the cape
near the cut the weights of the body part that fills it (rig stage).
Steps: method "boolean" (default): Blender EXACT boolean difference cape - body (hole tolerant), which cuts every straddling face
exactly on the body surface with interpolated UVs (an earlier vertex clip moved UVs with the verts and left a jagged rim: work/tt);
then a cleanup on the welded result (robust signed distance per vert: nearest-face winding sign confirmed by a 7-ray
parity majority): delete faces whose verts are ALL inside; verts of the remaining straddling faces that are inside are clipped along
their edges onto the body surface (+ clearance); repeat; drop loose verts and tiny cape islands left inside.
spec: {"body": glb, "cape": glb, "out_glb": abs, "report": abs json, "H": .., "z0": .., "method": "knife" | "boolean" | "clip", "clearance": 0.0003 (x H), "rounds": 4,
       "island_max_faces": 60, "heat": {...} | null (renders the cut rims red on the cape over the body)}"""
import bpy, bmesh, sys, os, json, math, time, numpy as np, mathutils
from mathutils.bvhtree import BVHTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vampwarrior_v10_common import import_glb, export_glb, transfer_normals
SP = json.load(open(sys.argv[sys.argv.index("--") + 1]))
H = SP["H"]; Z0 = SP["z0"]; C = SP.get("clearance", 0.002) * H
T0 = time.time()
bpy.ops.wm.read_factory_settings(use_empty=True)
bodies = import_glb(SP["body"])
bb = bmesh.new()
for o in bodies:
    t = bmesh.new(); t.from_mesh(o.data); t.transform(o.matrix_world); m = bpy.data.meshes.new("t"); t.to_mesh(m); bb.from_mesh(m); t.free()
bmesh.ops.remove_doubles(bb, verts=bb.verts, dist=1e-6); bb.normal_update()
BT = BVHTree.FromBMesh(bb)
cape = import_glb(SP["cape"])[0]
cape.data.transform(cape.matrix_world); cape.matrix_world.identity()
PAR = [mathutils.Vector(d).normalized() for d in ((0, 0, 1), (0.3, 0.2, 1), (1, 0.1, 0.05), (-1, 0.1, 0.05), (0.1, 1, 0.05), (0.1, -1, 0.05), (0.2, 0.1, -1))]


def parity_inside(p):
    odd = 0
    for d in PAR:
        o = p.copy(); n = 0
        for _ in range(64):
            h = BT.ray_cast(o, d, 10.0)
            if h[0] is None:
                break
            n += 1; o = h[0] + d * 1e-6
        odd += n % 2
    return odd * 2 > len(PAR)


def sdist(p):
    """robust signed distance + the nearest point and normal"""
    p = mathutils.Vector(p); loc, n, i, d = BT.find_nearest(p)
    if (p - loc).dot(n) >= 0 or not parity_inside(p):
        return d, loc, n
    return -d, loc, n


# normal source: an untouched copy of the input cape (its corner normals are the raw ones; transferred back after the edit, as clean.py)
nref = cape.copy(); nref.data = cape.data.copy(); nref.name = "nref"; bpy.context.scene.collection.objects.link(nref)


def boundary_edges(b):
    return sum(1 for e in b.edges if e.is_boundary)


def comps(b):
    seen = set(); out = []
    for f in b.faces:
        if f in seen:
            continue
        st = [f]; seen.add(f); c = []
        while st:
            g = st.pop(); c.append(g)
            for e in g.edges:
                for h in e.link_faces:
                    if h not in seen:
                        seen.add(h); st.append(h)
        out.append(c)
    return out


# rest state (the input cape)
bm = bmesh.new(); bm.from_mesh(cape.data); bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
REP = {"method": SP.get("method", "boolean"), "clearance_over_H": SP.get("clearance", 0.002), "faces_in": len(bm.faces), "boundary_edges_in": boundary_edges(bm)}
sdr = np.array([sdist(v.co)[0] for v in bm.verts])
REP["rest"] = {"verts": len(bm.verts), "inside": int((sdr < 0).sum()), "below_clearance": int((sdr < C).sum()), "min_sd_over_H": float(sdr.min() / H),
               "intersecting_face_pairs": len(BT.overlap(BVHTree.FromBMesh(bm)))}
bm.free(); print("REST", REP["rest"], flush=True)
if REP["method"] == "boolean":
    # EXACT boolean difference (hole tolerant: the Pixal3D body is not watertight): every straddling cape face is cut exactly on the
    # body surface with interpolated UVs, so the visible part of the cape and its intersection line with the body stay as they are
    tb = time.time()
    for o in bodies:
        md = cape.modifiers.new("cut", "BOOLEAN"); md.operation = "DIFFERENCE"; md.object = o; md.solver = "EXACT"; md.use_hole_tolerant = True
        for x in bpy.context.scene.objects:
            x.select_set(x is cape)
        bpy.context.view_layer.objects.active = cape
        bpy.ops.object.modifier_apply(modifier="cut")
    REP["boolean_seconds"] = round(time.time() - tb, 1)
elif REP["method"] == "knife":
    # EXACT knife intersect (cut only, nothing deleted by winding numbers -- the hole-tolerant boolean deleted visible cape faces near
    # the open neck, work/tt round 3): every straddling cape face is split exactly on the body surface with interpolated UVs; then
    # each cape face whose CENTROID is robustly inside the body is deleted
    tb = time.time()
    cps = []
    for o in bodies:
        c_ = o.copy(); c_.data = o.data.copy(); bpy.context.scene.collection.objects.link(c_)
        c_.data.transform(c_.matrix_world); c_.matrix_world.identity(); cps.append(c_)
    for o, v in [(x, 0) for x in cps] + [(cape, 1)]:
        at = o.data.attributes.new("is_cape", "INT", "FACE"); at.data.foreach_set("value", [v] * len(o.data.polygons))
    for x in bpy.context.scene.objects:
        x.select_set(x is cape or x in cps)
    bpy.context.view_layer.objects.active = cape
    bpy.ops.object.join()
    bpy.ops.object.mode_set(mode="EDIT")
    ebm = bmesh.from_edit_mesh(cape.data); lay = ebm.faces.layers.int.get("is_cape")
    for f in ebm.faces:
        f.select_set(f[lay] == 1)
    bmesh.update_edit_mesh(cape.data)
    bpy.ops.mesh.intersect(mode="SELECT_UNSELECT", separate_mode="CUT", solver="EXACT")
    ebm = bmesh.from_edit_mesh(cape.data); lay = ebm.faces.layers.int.get("is_cape")
    bmesh.ops.delete(ebm, geom=[f for f in ebm.faces if f[lay] != 1], context="FACES")
    ebm.faces.ensure_lookup_table()
    tolc = SP.get("centroid_tol", 1e-5) * H
    dead = [f for f in ebm.faces if sdist(f.calc_center_median())[0] < -tolc]
    REP["knife_deleted_inside_faces"] = len(dead)
    bmesh.ops.delete(ebm, geom=dead, context="FACES")
    bmesh.ops.delete(ebm, geom=[v for v in ebm.verts if not v.link_faces], context="VERTS")
    bmesh.update_edit_mesh(cape.data); bpy.ops.object.mode_set(mode="OBJECT")
    cape.data.attributes.remove(cape.data.attributes["is_cape"])
    for x in bpy.context.scene.objects:
        x.select_set(x is cape)
    bpy.ops.object.material_slot_remove_unused()
    REP["knife_seconds"] = round(time.time() - tb, 1)
bm = bmesh.new(); bm.from_mesh(cape.data)
bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
bm.verts.ensure_lookup_table(); bm.faces.ensure_lookup_table()
REP["faces_after_cut"] = len(bm.faces)
sd0 = np.array([sdist(v.co)[0] for v in bm.verts])
REP["after_cut"] = {"verts": len(bm.verts), "inside": int((sd0 < 0).sum()), "inside_deeper_than_0.001H": int((sd0 < -0.001 * H).sum()), "min_sd_over_H": float(sd0.min() / H)}
print("AFTER_CUT", REP["after_cut"], flush=True)
co0 = {v: v.co.copy() for v in bm.verts}
hist = []; deleted = 0; moved = {}
for rd in range(int(SP.get("rounds", 4))):
    bm.verts.ensure_lookup_table()
    sdv = {}
    for v in bm.verts:
        sdv[v] = sdist(v.co)
    ins = {v for v, s in sdv.items() if s[0] < 0}
    rec = {"round": rd, "inside": len(ins)}
    if not ins:
        hist.append(rec); break
    deep = {v for v, s_ in sdv.items() if s_[0] < -SP.get("delete_tol", 0.001) * H}   # rim verts the cut left ON the surface are only nudged
    dead = [f for f in bm.faces if all(v in deep for v in f.verts)]
    bmesh.ops.delete(bm, geom=dead, context="FACES"); deleted += len(dead)
    loose = [v for v in bm.verts if not v.link_faces]
    bmesh.ops.delete(bm, geom=loose, context="VERTS")
    # straddling faces: their inside verts go to the surface + clearance
    # each inside vert of a straddling face is CLIPPED onto the body surface along its edges to outside neighbours (the mean of the
    # edge / surface crossing points, then onto the nearest surface point + clearance): the visible part of the face stays in place
    nmv = 0; newco = {}
    for v in list(bm.verts):
        if v not in ins:
            continue
        hits = []
        for e in v.link_edges:
            u = e.other_vert(v)
            if u in ins or not e.link_faces:
                continue
            dv = v.co - u.co; L = dv.length
            if L < 1e-9:
                continue
            h = BT.ray_cast(u.co + dv / L * 1e-7, dv / L, L)
            hits.append(h[0] if h[0] is not None else v.co)
        q = sum(hits, mathutils.Vector()) / len(hits) if hits else v.co.copy()
        s, loc, n = sdist(q)
        newco[v] = q if s >= C else loc + n * C
    for v, q in newco.items():
        v.co = q; nmv += 1
    rec.update({"deleted_faces": len(dead), "loose_verts": len(loose), "snapped": nmv}); hist.append(rec); print("ROUND", rec, flush=True)
# persistent stragglers (clipping went round in circles): drop the faces that use them (a handful at most; reported)
bm.verts.ensure_lookup_table()
strag = [v for v in bm.verts if sdist(v.co)[0] < 0]
REP["straggler_verts_dropped"] = len(strag)
if strag:
    bmesh.ops.delete(bm, geom=list({f for v in strag for f in v.link_faces}), context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
# tiny islands that were mostly inside at rest (fragments left between the arm walls)
cs = comps(bm); isl = []
idx0 = {v: i for i, v in enumerate(co0)}
for c in cs:
    if len(c) <= SP.get("island_max_faces", 60):
        vs = {v for f in c for v in f.verts}
        if np.mean([sd0[idx0[v]] < C for v in vs]) > 0.5:
            isl += c
if isl:
    bmesh.ops.delete(bm, geom=list(set(isl)), context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
bm.verts.ensure_lookup_table()
sdF = np.array([sdist(v.co)[0] for v in bm.verts])
mv = np.array([(v.co - co0[v]).length for v in bm.verts])
REP.update({"rounds": hist, "deleted_faces": deleted, "deleted_island_faces": len(set(isl)), "faces_out": len(bm.faces),
            "boundary_edges_out": boundary_edges(bm),
            "final": {"verts": len(bm.verts), "inside": int((sdF < 0).sum()), "below_clearance": int((sdF < C * 0.999).sum()),
                      "min_clearance_over_H": float(sdF.min() / H)},
            "snapped_verts": int((mv > 1e-7).sum()), "snap_max_over_H": float(mv.max() / H),
            "snap_p95_over_H": float(np.percentile(mv[mv > 1e-7], 95) / H) if (mv > 1e-7).any() else 0.0})
bm.to_mesh(cape.data); bm.free(); cape.data.update()
cape.data.polygons.foreach_set("use_smooth", np.ones(len(cape.data.polygons), bool)); cape.data.update()
transfer_normals(cape, nref)
nref.hide_render = True
cb = bmesh.new(); cb.from_mesh(cape.data)
REP["final"]["intersecting_face_pairs"] = len(BT.overlap(BVHTree.FromBMesh(cb))); cb.free()
cape.data.calc_loop_triangles(); REP["final"]["tris"] = len(cape.data.loop_triangles)
os.makedirs(os.path.dirname(SP["out_glb"]), exist_ok=True)
export_glb(cape, SP["out_glb"])
REP["seconds"] = round(time.time() - T0, 1)
json.dump(REP, open(SP["report"], "w"), indent=1)
print("TRIM", json.dumps(REP))

hs = SP.get("heat")
if hs:
    me = cape.data
    V = np.empty(len(me.vertices) * 3); me.vertices.foreach_get("co", V); V = V.reshape(-1, 3)
    bnd = np.zeros(len(me.vertices), bool)
    me2 = bmesh.new(); me2.from_mesh(me); me2.verts.ensure_lookup_table()
    for e in me2.edges:
        if e.is_boundary:
            for v in e.verts:
                bnd[v.index] = True
    me2.free()
    col = np.tile([0.6, 0.6, 0.6, 1.0], (len(V), 1)); col[bnd, :3] = (1, 0, 0)
    at = me.color_attributes.new("heat", "FLOAT_COLOR", "POINT"); at.data.foreach_set("color", col.astype(np.float32).ravel()); me.color_attributes.active_color = at
    for o in bodies:
        ca = o.data.color_attributes.new("heat", "FLOAT_COLOR", "POINT")
        ca.data.foreach_set("color", np.tile([0.2, 0.25, 0.4, 1.0], len(o.data.vertices)).astype(np.float32)); o.data.color_attributes.active_color = ca
    FR = json.load(open(hs["frame"])); sc = bpy.context.scene; sc.render.engine = "BLENDER_WORKBENCH"; sc.render.resolution_x = sc.render.resolution_y = 900
    shd = sc.display.shading; shd.light = "STUDIO"; shd.color_type = "VERTEX"
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam; cam.data.lens = 70; cam.data.clip_start = 0.001
    blo, bhi = FR["body_lo"], FR["body_hi"]; BH = bhi[2] - blo[2]
    for mode in ("cape", "both"):
        for o in bodies:
            o.hide_render = (mode == "cape")
        for name, az, el, c, rr in hs["views"]:
            a = math.radians(az); d = mathutils.Vector((math.sin(a), -math.cos(a), el))
            ctr = mathutils.Vector([blo[i] + c[i] * (bhi[i] - blo[i]) for i in range(3)]); R = rr * BH
            cam.location = ctr + d.normalized() * R * 2.4; cam.rotation_euler = (ctr - cam.location).to_track_quat("-Z", "Y").to_euler()
            sc.render.filepath = "%s_%s_%s.png" % (hs["out_prefix"], mode, name); bpy.ops.render.render(write_still=True)
print("TRIM_DONE")
