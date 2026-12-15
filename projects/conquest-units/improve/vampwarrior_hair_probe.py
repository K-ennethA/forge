# vampwarrior_hair_probe.py: bboxes of the assembled v10 master objects + the locked head (glTF import, Blender frame Z-up)
import bpy, sys, json
from mathutils import Vector
R = r"C:/Users/kenne/OneDrive/Desktop/git/forge/projects/conquest-units/design/reference/vampwarrior/"
out = {}
for tag, p in (("v10", R + "v10_finish/final/vampwarrior_v10_master.glb"), ("head", R + "rawhead_v1/vampwarrior_head_master.glb")):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=p)
    for o in bpy.data.objects:
        if o.type != 'MESH': continue
        ws = [o.matrix_world @ v.co for v in o.data.vertices]
        mn = [min(w[i] for w in ws) for i in range(3)]; mx = [max(w[i] for w in ws) for i in range(3)]
        out["%s/%s" % (tag, o.name)] = dict(min=[round(x, 4) for x in mn], max=[round(x, 4) for x in mx], n=len(ws), parent=o.parent.name if o.parent else None, mat=[list(r) for r in o.matrix_world])
print("PROBE", json.dumps(out))
