"""vampwarrior_rig_s1_source.py (Blender, background) : copy the artist's master into the GAME FRAME, read-only on the source.

Opens SRC_BLEND (the artist's saved file; NEVER saved here), applies every part's object transform as found (the artist's
hand-edited hair placement included), moves the feet to z = 0 and scales so body + head + hair is GAME_H tall, then writes
  work/s1_master_gf.blend   (copy; the bake source, full resolution)
  work/s1_<part>.npz        (V, T tris, island stats) for the offline analysis
  work/s1_source.json       (source hash before / after, transforms found, scale, bounds)
"""
import sys, os, json
sys.path.insert(0, "C:/Users/kenne/OneDrive/Desktop/git/forge/projects/conquest-units/improve")
import numpy as np
import bpy
from mathutils import Matrix
import vampwarrior_rig_common as C

C.mk()
h0 = C.sha(C.SRC_BLEND)
bpy.ops.wm.open_mainfile(filepath=C.SRC_BLEND)
rep = {"source": C.SRC_BLEND, "sha256_before": h0, "transforms_found": {}}
objs = {n: bpy.data.objects[n] for n in C.PARTS}
for n, o in objs.items():
    rep["transforms_found"][n] = {"location": list(o.location), "rotation_euler": list(o.rotation_euler),
                                  "scale": list(o.scale), "parent": o.parent.name if o.parent else None,
                                  "modifiers": [m.type for m in o.modifiers],
                                  "matrix_world": [list(r) for r in o.matrix_world]}
    assert not o.modifiers, n
    o.data = o.data.copy() if o.data.users > 1 else o.data
    o.data.transform(o.matrix_world)          # apply as found
    o.parent = None
    o.matrix_world = Matrix.Identity(4)


def zr(o):
    co = np.empty(len(o.data.vertices) * 3); o.data.vertices.foreach_get("co", co)
    return co.reshape(-1, 3)

zmin = float(zr(objs["vw_body"])[:, 2].min())
ztop = max(float(zr(objs[n])[:, 2].max()) for n in ("vw_head", "vw_hair", "vw_hair_cap", "vw_body"))
s = C.GAME_H / (ztop - zmin)
M = Matrix.Diagonal((s, s, s, 1.0)) @ Matrix.Translation((0, 0, -zmin))
for n, o in objs.items():
    o.data.transform(M)
rep.update({"zmin_master": zmin, "ztop_master": ztop, "scale_master_to_game": s,
            "matrix_master_to_game": [list(r) for r in M]})
# remove everything else (cameras / lights the artist may have)
for o in list(bpy.data.objects):
    if o.name not in objs:
        bpy.data.objects.remove(o, do_unlink=True)
bounds = {}
for n, o in objs.items():
    V = zr(o)
    me = o.data; me.calc_loop_triangles()
    T = np.empty(len(me.loop_triangles) * 3, dtype=np.int64); me.loop_triangles.foreach_get("vertices", T)
    T = T.reshape(-1, 3)
    ev = np.empty(len(me.edges) * 2, dtype=np.int64); me.edges.foreach_get("vertices", ev)
    # loop uvs per triangle corner
    uvl = me.uv_layers.active
    LT = np.empty(len(me.loop_triangles) * 3, dtype=np.int64); me.loop_triangles.foreach_get("loops", LT)
    uv = np.empty(len(me.loops) * 2); uvl.data.foreach_get("uv", uv); uv = uv.reshape(-1, 2)[LT].reshape(-1, 3, 2)
    np.savez_compressed(C.WORK + "/s1_%s.npz" % n, V=V, T=T, E=ev.reshape(-1, 2), UV=uv)
    bounds[n] = [V.min(0).tolist(), V.max(0).tolist(), len(V), len(T)]
rep["bounds_game"] = bounds
bpy.ops.wm.save_as_mainfile(filepath=C.WORK + "/s1_master_gf.blend", copy=True, compress=False)
rep["sha256_after"] = C.sha(C.SRC_BLEND)
rep["source_untouched"] = rep["sha256_after"] == h0
C.jsave(C.WORK + "/s1_source.json", rep)
print("S1", json.dumps({"scale": s, "untouched": rep["source_untouched"], "bounds": bounds}))
