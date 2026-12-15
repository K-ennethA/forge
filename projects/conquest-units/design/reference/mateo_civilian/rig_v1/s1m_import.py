"""Mateo rig v2 s1m step 3 (blender -b work/s1_game_mesh.blend --python s1m_import.py -- <body.obj> <out.blend>): swap the MeshLab
body into the s1 game-mesh blend (head / hair / cap untouched, the body keeps its material + baked texture)."""
import bpy, sys
a = sys.argv[sys.argv.index("--") + 1:]
bpy.ops.wm.obj_import(filepath=a[0], forward_axis="Y", up_axis="Z")
imp = bpy.context.selected_objects[0]; new = imp.data
o = bpy.data.objects["mt_body"]; old = o.data
new.materials.clear()
for m in old.materials: new.materials.append(m)
for p in new.polygons: p.material_index = 0
new.shade_smooth()     # the s1 body is smooth on every face; an OBJ without normals imports flat (looked faceted)
import math
new.set_sharp_from_angle(angle=math.radians(60))   # split normals at folds: one shared normal let tiny decimation flaps darken a neighbour
o.data = new; bpy.data.objects.remove(imp); bpy.data.meshes.remove(old); new.name = "mt_body"
new.calc_loop_triangles(); print("S1M swapped", len(new.vertices), len(new.loop_triangles), len(new.uv_layers))
bpy.ops.wm.save_as_mainfile(filepath=a[1])
