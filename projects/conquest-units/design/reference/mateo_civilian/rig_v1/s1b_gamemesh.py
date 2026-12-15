"""Mateo rig v2 s1b (blender -b ../assembly_v1/mateo_asm_v1b.blend --python s1b_gamemesh.py -- <joints.json> <out.blend> [factor]):
the s1 game mesh made rig-ready. Same parts and budgets as s1 (body 30k, head 16k, hair 18k, cap 2k), but the BODY decimation
is weighted to keep density at the deforming joints (shoulder / armpit, elbow, wrist, hip crease, knee: a Gaussian falloff
vertex group fed to the collapse decimator's vertex-group factor) and then retriangulated by edge flips (beautify, no vertex
moves, UVs kept). Finding 2026-12-15: plain collapse left slivers / fold-overs at the joints that tore in the ROM audit, while
the full-res body with the same weights bent cleanly."""
import bpy, bmesh, sys, json, math
import numpy as np
a = sys.argv[sys.argv.index("--") + 1:]
J = {k: np.array(v) for k, v in json.load(open(a[0]))["joints"].items()}; OUT = a[1]; FAC = float(a[2]) if len(a) > 2 else 10.0
FLIP_TOL = float(a[3]) / 1000 if len(a) > 3 else 0.001   # flip an edge only if the new diagonal's midpoint stays this close to the
                                                           # full-res surface (an unguarded beautify folds curved cloth: 530 tris > 2 mm off)
from mathutils import Vector
from mathutils.bvhtree import BVHTree
BODY_TRIS = int(a[4]) if len(a) > 4 else 30000
TGT = {"mateo_body": ("mt_body", BODY_TRIS), "mateo_head": ("mt_head", 16000), "mateo_hair": ("mt_hair", 18000), "mateo_hair_cap": ("mt_hair_cap", 2000)}
PTS = []
for s, sg in (("_l", 1), ("_r", -1)):
    PTS += [(J["shoulder" + s], 0.08), (J["shoulder" + s] + np.array([-0.035 * sg, 0.01, -0.07]), 0.07),
            (J["hip" + s], 0.09), (J["hip" + s] + np.array([0, -0.06, 0.02]), 0.07)]
    # elbow / wrist / knee dense too (tried 2026-12-15): it coarsened the sleeve-cuff lip at rest and did not help the wrist
for src, (dst, n) in TGT.items():
    o = bpy.data.objects[src]
    for m in list(o.modifiers): o.modifiers.remove(m)
    bpy.context.view_layer.objects.active = o
    for x in bpy.data.objects: x.select_set(x is o)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    o.data.calc_loop_triangles(); t0 = len(o.data.loop_triangles)
    w = None
    if src == "mateo_body":
        o.data.calc_loop_triangles(); FULL = BVHTree.FromPolygons([v.co.copy() for v in o.data.vertices], [t.vertices[:] for t in o.data.loop_triangles])
    if src == "mateo_body" and FAC > 0:
        V = np.array([v.co[:] for v in o.data.vertices]); w = np.zeros(len(V))
        for p, r in PTS: w = np.maximum(w, np.exp(-(np.linalg.norm(V - p, axis=1) / r) ** 2))
        g = o.vertex_groups.new(name="joint_density")
        for val in np.unique(np.round(w, 2)):
            g.add(np.where(np.round(w, 2) == val)[0].tolist(), float(val), "REPLACE")
    ratio = min(1.0, n / t0)
    for attempt in range(6):    # the vertex-group factor makes the collapse undershoot its ratio: iterate to the budget
        m = o.modifiers.new("dec", "DECIMATE"); m.decimate_type = "COLLAPSE"; m.ratio = ratio; m.use_collapse_triangulate = True
        if w is not None: m.vertex_group = "joint_density"; m.vertex_group_factor = FAC; m.invert_vertex_group = True   # weight 0 = protected in Blender: invert so the joints keep density
        dg = bpy.context.evaluated_depsgraph_get(); e = o.evaluated_get(dg); mm = e.to_mesh(); mm.calc_loop_triangles(); got = len(mm.loop_triangles); e.to_mesh_clear()
        if abs(got - n) <= 0.02 * n or attempt == 5: break
        o.modifiers.remove(m); ratio = ratio * n / got
    bpy.ops.object.modifier_apply(modifier="dec")
    if src == "mateo_body":
        o.vertex_groups.clear()
        bm = bmesh.new(); bm.from_mesh(o.data)
        bmesh.ops.dissolve_degenerate(bm, dist=1e-6, edges=bm.edges[:]); bmesh.ops.triangulate(bm, faces=bm.faces[:])
        for rnd in range(3):     # a few rounds: flips open new candidates
            cand = []
            for e in bm.edges:
                if not e.is_manifold: continue
                f0, f1 = e.link_faces
                o0 = [v for v in f0.verts if v not in e.verts][0]; o1 = [v for v in f1.verts if v not in e.verts][0]
                if FULL.find_nearest((o0.co + o1.co) * 0.5)[3] < FLIP_TOL: cand.append(e)
            nf = len(bm.faces)
            r = bmesh.ops.beautify_fill(bm, faces=bm.faces[:], edges=cand, method="AREA")
            print("S1B flip round", rnd, "candidates", len(cand), "new edges", len(r["geom"]))
        bm.to_mesh(o.data); bm.free(); o.data.update()
    o.name = dst; o.data.name = dst; o.data.calc_loop_triangles()
    print("S1B", dst, t0, "->", len(o.data.loop_triangles))
bpy.ops.wm.save_as_mainfile(filepath=OUT)
