"""Guardian rig v1 step 2c (blender -b guardian_master_rest.blend --python gm_import.py -- <suit.obj> <collar.blend> <out.blend>):
swap the MeshLab suit + the untouched collar into gd_body (civilian s1m_import route: smooth, sharp edges at 60 deg on the suit;
materials and the baked texture kept). Every other object untouched."""
import bpy, sys, math
a = sys.argv[sys.argv.index("--") + 1:]
o = bpy.data.objects["gd_body"]; old = o.data
smooth_master = sum(p.use_smooth for p in old.polygons) / len(old.polygons)
bpy.ops.wm.obj_import(filepath=a[0], forward_axis="Y", up_axis="Z")
imp = bpy.context.selected_objects[0]; new = imp.data
new.materials.clear()
for m in old.materials: new.materials.append(m)
for p in new.polygons: p.material_index = 0
new.shade_smooth(); new.set_sharp_from_angle(angle=math.radians(60))
with bpy.data.libraries.load(a[1]) as (src, dst): dst.objects = ["gm_collar"]
col = dst.objects[0]; bpy.context.scene.collection.objects.link(col)
for x in bpy.data.objects: x.select_set(x in (imp, col))
bpy.context.view_layer.objects.active = imp; bpy.ops.object.join()
new = imp.data
base = [m.name for m in old.materials]            # the collar came in with its own (library) copies of the 4 materials: map back
remap = [base.index(m.name.split(".")[0]) if m.name.split(".")[0] in base else i for i, m in enumerate(new.materials)]
for p in new.polygons: p.material_index = remap[p.material_index]
while len(new.materials) > len(base): new.materials.pop(index=len(new.materials) - 1)
for i, m in enumerate(old.materials): new.materials[i] = m
o.data = new; bpy.data.objects.remove(imp); bpy.data.meshes.remove(old); new.name = "gd_body"
new.calc_loop_triangles()
import numpy as np
pm = np.array([p.material_index for p in new.polygons])
print("GM swapped verts", len(new.vertices), "tris", len(new.loop_triangles), "mat polys", np.bincount(pm).tolist(), "uv", len(new.uv_layers), "master smooth share", round(smooth_master, 3))
bpy.ops.wm.save_as_mainfile(filepath=a[2], compress=True)
