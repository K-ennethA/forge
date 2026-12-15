import bpy, numpy as np, mathutils
from mathutils.bvhtree import BVHTree
import bmesh
objs = {o.name: o for o in bpy.data.objects if o.type == "MESH"}
def bvh(names):
    bm = bmesh.new()
    for n in names:
        o = objs[n]; t = bmesh.new(); t.from_mesh(o.data); t.transform(o.matrix_world); me = bpy.data.meshes.new("t"); t.to_mesh(me); t.free(); bm.from_mesh(me)
    return BVHTree.FromBMesh(bm)
occ = bvh(["mateo_hair", "mateo_hair_cap"]); head = objs["mateo_head"]
vis = []
for p in head.data.polygons:
    c = head.matrix_world @ p.center
    if c.y < 0.0 or c.z < 0.10: continue
    hit = occ.ray_cast(c + mathutils.Vector((0, 1e-4, 0)), mathutils.Vector((0, 1, 0)), 1.0)
    if hit[0] is None: vis.append((c.x, c.y, c.z, p.normal.y))
v = np.array(vis); m = (np.abs(v[:, 0]) < 0.075) & (v[:, 2] > 0.12)
print("GAP visible-from-back head faces", len(v), "in skull zone", m.sum())
if m.sum(): print("GAP x", np.percentile(v[m, 0], [5, 50, 95]).round(3), "z", np.percentile(v[m, 2], [5, 50, 95]).round(3), "ny", np.percentile(v[m, 3], [5, 50, 95]).round(2))
