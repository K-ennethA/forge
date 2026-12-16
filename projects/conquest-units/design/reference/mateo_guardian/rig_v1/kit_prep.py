"""Guardian rig v1 step 3a (blender -b <game blend> --python kit_prep.py -- <out.blend>): adds 'kit_body' = gd_body + gd_gloves joined
(body verts first) so humanoid_rig_kit.py finds hand vertices for its palm frame (the Guardian body ends at the vambrace cuff;
the gloves are Mateo's hands). Only gd_body's share of the kit weights is kept (build_rig.py); the gloves get the civilian hand weights."""
import bpy, sys
out = sys.argv[sys.argv.index("--") + 1]
b = bpy.data.objects["gd_body"]; g = bpy.data.objects["gd_gloves"]
nb = bpy.data.objects.new("kit_body", b.data.copy()); bpy.context.scene.collection.objects.link(nb)
ng = bpy.data.objects.new("kit_g", g.data.copy()); bpy.context.scene.collection.objects.link(ng)
for o in bpy.context.scene.objects: o.select_set(o in (nb, ng))
bpy.context.view_layer.objects.active = nb; bpy.ops.object.join()
print("KP", len(nb.data.vertices), len(b.data.vertices), len(g.data.vertices))
bpy.ops.wm.save_as_mainfile(filepath=out, compress=True)
