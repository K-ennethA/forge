"""Mateo rig v2 s1m step 1 (blender -b ../assembly_v1/mateo_asm_v1b.blend --python s1m_export.py -- <out.obj>): the full-res body as
OBJ (world coords, Blender axes kept: forward Y, up Z; UVs; triangulated) for the MeshLab decimation (s1m_decimate.py)."""
import bpy, sys
OUT = sys.argv[sys.argv.index("--") + 1]
o = bpy.data.objects["mateo_body"]
for x in bpy.data.objects: x.select_set(x is o)
bpy.context.view_layer.objects.active = o
bpy.ops.wm.obj_export(filepath=OUT, export_selected_objects=True, forward_axis="Y", up_axis="Z", export_uv=True, export_normals=False,
                      export_materials=False, apply_modifiers=True, export_triangulated_mesh=True)
print("S1M exported", len(o.data.vertices))
