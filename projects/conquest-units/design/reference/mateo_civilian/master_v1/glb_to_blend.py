"""blender -b --factory-startup --python glb_to_blend.py -- <in.glb> <out.blend> [height_m=1.60]
Import a raw Pixal3D glb untouched in shape (uniform scale to the in-game height, soles on z=0, centred in x/y)."""
import bpy, sys
from mathutils import Vector
a = sys.argv[sys.argv.index("--") + 1:]; src, dst = a[0], a[1]; H = float(a[2]) if len(a) > 2 else 1.60
for o in list(bpy.data.objects): bpy.data.objects.remove(o)
bpy.ops.import_scene.gltf(filepath=src)
ms = [o for o in bpy.context.scene.objects if o.type == "MESH"]
pts = [o.matrix_world @ Vector(c) for o in ms for c in o.bound_box]
lo = Vector([min(p[i] for p in pts) for i in range(3)]); hi = Vector([max(p[i] for p in pts) for i in range(3)])
s = H / (hi.z - lo.z)
roots = [o for o in bpy.context.scene.objects if o.parent is None]
for r in roots:
    r.location = (r.location - Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z))) * s
    r.scale = r.scale * s
bpy.context.view_layer.update()
for o in ms: print("MESH", o.name, len(o.data.polygons), "tris~", sum(len(p.vertices) - 2 for p in o.data.polygons))
print("SCALE", s, "DIMS", [round(x * s, 3) for x in (hi - lo)])
bpy.ops.wm.save_as_mainfile(filepath=dst)
