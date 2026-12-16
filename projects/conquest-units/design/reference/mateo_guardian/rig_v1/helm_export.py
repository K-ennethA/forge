"""Game helm step 1 (blender -b guardian_rig_v1.blend --python helm_export.py -- <out.obj> [cull_m]): gd_helm (rest = rig rest) as OBJ for
the MeshLab texture-aware decimation. The helm has no UVs and 6 flat materials: each face's material index is written as a constant
UV (u = (index + 0.5) / 8) so the material borders become UV seams the decimator keeps (helm_import.py reads the index back)."""
import bpy, bmesh, sys
OUT = sys.argv[sys.argv.index("--") + 1]
o = bpy.data.objects["gd_helm"]; c = bpy.data.objects.new("helm_x", o.data.copy()); bpy.context.scene.collection.objects.link(c)
c.matrix_world = o.matrix_world.copy()
me = c.data
import numpy as np, sys as _s
from mathutils.bvhtree import BVHTree
_a = _s.argv[_s.argv.index("--") + 1:]; CULL = float(_a[1]) if len(_a) > 1 else 0.0
if CULL:      # drop faces hidden under another piece (the band under the insets / mask): every vertex has another piece within CULL along its normal
    bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table(); bm.faces.ensure_lookup_table()
    lab = {}; cur = 0
    for v in bm.verts:
        if v.index in lab: continue
        st = [v]; lab[v.index] = cur
        while st:
            x = st.pop()
            for e in x.link_edges:
                y = e.other_vert(x)
                if y.index not in lab: lab[y.index] = cur; st.append(y)
        cur += 1
    P = [v.co.copy() for v in bm.verts]; cov = np.zeros(len(P), bool)
    for k in range(cur):
        fo = [[v.index for v in f.verts] for f in bm.faces if lab[f.verts[0].index] != k]
        bvh = BVHTree.FromPolygons(P, fo)
        for v in bm.verts:
            if lab[v.index] != k: continue
            hit = bvh.ray_cast(v.co + v.normal * 1e-5, v.normal, CULL)
            if hit[0] is not None: cov[v.index] = True
    dead = [f for f in bm.faces if all(cov[v.index] for v in f.verts)]
    print("HELM culled hidden faces", len(dead), "of", len(bm.faces))
    bmesh.ops.delete(bm, geom=dead, context="FACES"); bm.to_mesh(me); bm.free()
uv = me.uv_layers.new(name="matid")
for p in me.polygons:
    for li in p.loop_indices: uv.data[li].uv = ((p.material_index + 0.5) / 8, 0.5)
for x in bpy.data.objects: x.select_set(x is c)
bpy.context.view_layer.objects.active = c
bpy.ops.wm.obj_export(filepath=OUT, export_selected_objects=True, forward_axis="Y", up_axis="Z", export_uv=True, export_normals=False,
                      export_materials=False, apply_modifiers=False, export_triangulated_mesh=True)
print("HELM exported", len(me.vertices), len(me.polygons))
