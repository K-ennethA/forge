"""blender -b --factory-startup --python hair_dump.py -- <hair.glb> <out.npz> : world-space verts + tris of the raw hair (transforms baked)."""
import bpy, sys, numpy as np
a = sys.argv[sys.argv.index("--") + 1:]
for o in list(bpy.data.objects): bpy.data.objects.remove(o)
bpy.ops.import_scene.gltf(filepath=a[0])
V, F, off = [], [], 0
for o in [o for o in bpy.context.scene.objects if o.type == "MESH"]:
    M = o.matrix_world; me = o.data; me.calc_loop_triangles()
    V.append(np.array([(M @ v.co)[:] for v in me.vertices])); F.append(np.array([t.vertices[:] for t in me.loop_triangles]) + off); off += len(me.vertices)
V = np.concatenate(V); F = np.concatenate(F); np.savez(a[1], V=V, F=F); print("DUMP", V.shape, F.shape, V.min(0).round(3), V.max(0).round(3))
