"""blender -b guardian_master_s11.blend --python export_tex.py -- <dir>: save s11's packed textures as PNG + the UV
triangles (for region masks)."""
import bpy, sys, os, numpy as np
D = sys.argv[sys.argv.index("--") + 1]
o = [o for o in bpy.data.objects if o.type == "MESH"][0]; m = o.active_material
for n in m.node_tree.nodes:
    if n.type == "TEX_IMAGE":
        to = n.outputs[0].links[0].to_node.type + ":" + n.outputs[0].links[0].to_socket.name if n.outputs[0].links else "-"
        print("TEX", n.image.name, n.image.size[:], n.image.colorspace_settings.name, "->", to)
        p = os.path.join(D, "s11_" + n.image.name + ".png")
        if not os.path.exists(p):
            im = n.image; im2 = im.copy(); im2.filepath_raw = p; im2.file_format = "PNG"; im2.save()
me = o.data; me.calc_loop_triangles()
uv = np.zeros(len(me.loops) * 2, np.float32); me.uv_layers.active.data.foreach_get("uv", uv); uv = uv.reshape(-1, 2)
TL = np.zeros(len(me.loop_triangles) * 3, np.int64); me.loop_triangles.foreach_get("loops", TL); TL = TL.reshape(-1, 3)
TV = np.zeros(len(me.loop_triangles) * 3, np.int64); me.loop_triangles.foreach_get("vertices", TV); TV = TV.reshape(-1, 3)
V = np.array([v.co for v in me.vertices], np.float32); Mw = np.array(o.matrix_world, np.float32)
V = V @ Mw[:3, :3].T + Mw[:3, 3]
np.savez_compressed(os.path.join(D, "s11_uvtris.npz"), uv=uv[TL], cen=V[TV].mean(1))
print("DONE")
