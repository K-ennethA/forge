"""Guardian rig v1 step 2a (blender -b guardian_master_rest.blend --python gm_export.py -- <out.obj> <collar.blend>): the reposed
full-res s11 suit faces (material 0) as OBJ for the MeshLab decimation (civilian s1m_export route); the collar (materials 1-3, new
clean procedural geometry, already light) is kept as is and saved aside."""
import bpy, bmesh, sys
a = sys.argv[sys.argv.index("--") + 1:]
o = bpy.data.objects["gd_body"]
me = o.data; me.calc_loop_triangles()
shared = set()
mat = [p.material_index for p in me.polygons]
vm = {}
for p in me.polygons:
    for v in p.vertices: vm.setdefault(v, set()).add(mat[p.index] == 0)
print("GM collar tris", sum(1 for t in me.loop_triangles if mat[t.polygon_index] > 0), "shared verts", sum(1 for s in vm.values() if len(s) == 2))
for (name, keep0) in (("suit", True), ("collar", False)):
    c = bpy.data.objects.new("gm_" + name, me.copy()); bpy.context.scene.collection.objects.link(c)
    bm = bmesh.new(); bm.from_mesh(c.data)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if (f.material_index == 0) != keep0], context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bm.to_mesh(c.data); bm.free()
for x in bpy.data.objects: x.select_set(x.name == "gm_suit")
bpy.context.view_layer.objects.active = bpy.data.objects["gm_suit"]
bpy.ops.wm.obj_export(filepath=a[0], export_selected_objects=True, forward_axis="Y", up_axis="Z", export_uv=True, export_normals=False,
                      export_materials=False, apply_modifiers=True, export_triangulated_mesh=True)
for x in list(bpy.data.objects):
    if x.name != "gm_collar": bpy.data.objects.remove(x, do_unlink=True)
bpy.ops.wm.save_as_mainfile(filepath=a[1], compress=True)
print("GM exported")
