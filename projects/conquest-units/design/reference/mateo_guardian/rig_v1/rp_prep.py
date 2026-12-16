"""Guardian rig v1 step 1c (blender -b ../assembly_v1/guardian_asm_v1.blend --python rp_prep.py -- <out.blend>): a working copy of
the approved assembly + 'rp_body' = gd_body + gd_gloves joined (body verts first, then gloves) for the temporary skeleton's skin.
The assembly file itself is never written."""
import bpy, sys
out = sys.argv[sys.argv.index("--") + 1]
b = bpy.data.objects["gd_body"]; g = bpy.data.objects["gd_gloves"]
nb = bpy.data.objects.new("rp_body", b.data.copy()); bpy.context.scene.collection.objects.link(nb)
ng = bpy.data.objects.new("rp_g", g.data.copy()); bpy.context.scene.collection.objects.link(ng)
for o in bpy.context.scene.objects: o.select_set(o in (nb, ng))
bpy.context.view_layer.objects.active = nb
bpy.ops.object.join()
print("RP joined", len(nb.data.vertices), len(b.data.vertices), len(g.data.vertices))
bpy.ops.wm.save_as_mainfile(filepath=out, copy=True)
