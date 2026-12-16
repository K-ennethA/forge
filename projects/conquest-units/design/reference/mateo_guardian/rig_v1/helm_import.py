"""Game helm step 2 (blender -b <blend> --python helm_import.py -- <helm.obj> <out.blend> [sharp_deg]): swap the decimated helm into
gd_helm (same object, materials, modifiers, parent, 100 % head weight); materials restored from the matid UV, matid UV removed,
smooth shading (+ optional sharp edges), custom normals transferred from the full-res helm."""
import bpy, sys, math, numpy as np
a = sys.argv[sys.argv.index("--") + 1:]; IN, OUT = a[0], a[1]; SH = float(a[2]) if len(a) > 2 else 0
o = bpy.data.objects["gd_helm"]; old = o.data
bpy.ops.wm.obj_import(filepath=IN, forward_axis="Y", up_axis="Z")
imp = bpy.context.selected_objects[0]; new = imp.data
new.materials.clear()
for m in old.materials: new.materials.append(m)
uv = new.uv_layers[0]; mi = []
for p in new.polygons:
    u = np.mean([uv.data[li].uv[0] for li in p.loop_indices]); p.material_index = int(np.clip(math.floor(u * 8), 0, len(old.materials) - 1)); mi.append(p.material_index)
new.uv_layers.remove(uv); new.shade_smooth()
if SH: new.set_sharp_from_angle(angle=math.radians(SH))
new.transform(o.matrix_world.inverted() @ imp.matrix_world)
src = bpy.data.objects.new("helm_src", old); bpy.context.scene.collection.objects.link(src); src.matrix_world = o.matrix_world.copy()
o.data = new; bpy.data.objects.remove(imp)
# shading from the full-res helm: per corner, the nearest point on the full-res faces of the SAME material (pieces are layered:
# a plain nearest-face transfer pulls normals off the piece underneath), smooth normals interpolated there -> custom normals
from mathutils.bvhtree import BVHTree
from mathutils.geometry import barycentric_transform
from mathutils import Vector
old.calc_loop_triangles(); VN = [v.normal.copy() for v in old.vertices]; VO = [v.co.copy() for v in old.vertices]
bv = {}
for mi_ in range(len(old.materials)):
    T = [t.vertices[:] for t in old.loop_triangles if t.material_index == mi_]
    if T: bv[mi_] = (BVHTree.FromPolygons(VO, T), T)
cn = [None] * len(new.loops); M = o.matrix_world.inverted() @ o.matrix_world
for p in new.polygons:
    b, T = bv[p.material_index]
    for li in p.loop_indices:
        co = new.vertices[new.loops[li].vertex_index].co
        loc, nrm, ti, d = b.find_nearest(co); t = T[ti]
        w = barycentric_transform(loc, VO[t[0]], VO[t[1]], VO[t[2]], Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1)))
        w = [max(0.0, x) for x in w]; sw = sum(w) or 1.0
        n = (VN[t[0]] * w[0] + VN[t[1]] * w[1] + VN[t[2]] * w[2]) / sw; cn[li] = n.normalized()
new.normals_split_custom_set(cn)
bpy.data.objects.remove(src); bpy.data.meshes.remove(old); new.name = "gd_helm"
o.vertex_groups.clear(); g = o.vertex_groups.new(name="head"); g.add(list(range(len(new.vertices))), 1.0, "REPLACE")
new.calc_loop_triangles()
print("HELM swapped verts", len(new.vertices), "tris", len(new.loop_triangles), "mat polys", np.bincount(mi, minlength=len(o.data.materials)).tolist())
bpy.ops.wm.save_as_mainfile(filepath=OUT, compress=True)
