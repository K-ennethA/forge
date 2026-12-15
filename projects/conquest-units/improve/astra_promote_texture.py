"""Promote an approved body base-colour texture into a blend, changing nothing else.

blender -b <target.blend> --python astra_promote_texture.py -- <source_cand.blend> <image_name>

Appends <image_name> from the candidate blend, packs it, points vw_body's Base Color texture node at it and
saves the target IN PLACE (back the target up first). Prints a verification line.
"""
import bpy, sys, numpy as np
a = sys.argv[sys.argv.index("--") + 1:]; CAND, NAME = a[0], a[1]
ob = bpy.data.objects["vw_body"]; mat = ob.material_slots[0].material
tex = next(n for n in mat.node_tree.nodes if n.type == "TEX_IMAGE" and any(l.to_socket.name == "Base Color" for l in n.outputs[0].links))
old = tex.image
with bpy.data.libraries.load(CAND, link=False) as (src, dst):
    assert NAME in src.images, NAME
    dst.images = [NAME]
new = dst.images[0]
if not new.packed_file: new.pack()
assert tuple(new.size) == tuple(old.size) and new.colorspace_settings.name == old.colorspace_settings.name
tex.image = new
a_ = np.array(old.pixels[:], np.float32); b_ = np.array(new.pixels[:], np.float32)
print("PROMOTE", bpy.data.filepath, "old", old.name, "->", new.name, "texels_changed", int((np.abs(a_ - b_).reshape(-1, 4).max(1) > 0).sum()))
bpy.ops.wm.save_mainfile()
