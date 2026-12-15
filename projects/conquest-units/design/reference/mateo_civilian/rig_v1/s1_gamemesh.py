"""Mateo rig_v1 s1 (blender -b ../assembly_v1/mateo_asm_v1b.blend --python s1_gamemesh.py -- <out.blend>): the Dungeon Diver
master game mesh. Collapse-decimate each part on its own geometry (UVs and the baked textures are kept as they are; no remesh):
body 30k, head 16k, hair 18k, cap 2k tris (66k total, the route's 50-70k master window). Parts renamed mt_body / mt_head /
mt_hair / mt_hair_cap; applied transforms; mesh data named like the object."""
import bpy, sys
OUT = sys.argv[sys.argv.index("--") + 1]
TGT = {"mateo_body": ("mt_body", 30000), "mateo_head": ("mt_head", 16000), "mateo_hair": ("mt_hair", 18000), "mateo_hair_cap": ("mt_hair_cap", 2000)}
for src, (dst, n) in TGT.items():
    o = bpy.data.objects[src]
    for m in list(o.modifiers): o.modifiers.remove(m)
    o.data.calc_loop_triangles(); t0 = len(o.data.loop_triangles)
    m = o.modifiers.new("dec", "DECIMATE"); m.decimate_type = "COLLAPSE"; m.ratio = min(1.0, n / t0); m.use_collapse_triangulate = True
    bpy.context.view_layer.objects.active = o
    for x in bpy.data.objects: x.select_set(x is o)
    bpy.ops.object.modifier_apply(modifier="dec")
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    o.name = dst; o.data.name = dst; o.data.calc_loop_triangles()
    print("S1", dst, t0, "->", len(o.data.loop_triangles))
bpy.ops.wm.save_as_mainfile(filepath=OUT)
