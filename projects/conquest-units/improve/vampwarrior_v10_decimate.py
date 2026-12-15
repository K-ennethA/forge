"""vampwarrior_v10_decimate.py -- <spec.json> : decimate a cleaned part DIRECTLY (quadric collapse, Blender), original UVs + textures carried,
then the cleaned part's (= raw) corner normals transferred back (keeps the raw shading). No remesh, no wrap.
spec: {"src": clean glb, "out": abs dir, "name": str,
       "levels": [tris, ...], "normals": transfer | smooth | keep, "seam_weight": 0 (optional vertex-group weight on UV-seam / boundary verts, 0 = off)}
Writes <out>/<name>_t<tris>.glb per level + <name>_decimate.json."""
import bpy, bmesh, sys, os, json, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vampwarrior_v10_common import import_glb, transfer_normals, export_glb, select_only
SP = json.load(open(sys.argv[sys.argv.index("--") + 1]))
OUT = SP["out"]; os.makedirs(OUT, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
src = import_glb(SP["src"])[0]
src.data.transform(src.matrix_world); src.matrix_world.identity()
bm = bmesh.new(); bm.from_mesh(src.data); bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6); bm.to_mesh(src.data); bm.free()
# normal source: the cleaned full-res part (its corner normals ARE the raw ones; inner walls gone, so no wrong-side picks)
raw = src.copy(); raw.data = src.data.copy(); raw.name = "nsrc"; bpy.context.scene.collection.objects.link(raw)
REP = {"src": SP["src"], "src_tris": len(src.data.polygons), "levels": {}}


def seam_verts(me):
    vi = np.empty(len(me.loops), np.int64); me.loops.foreach_get("vertex_index", vi)
    uv = np.empty(len(me.loops) * 2); me.uv_layers[0].data.foreach_get("uv", uv)
    key = np.unique(np.c_[vi, np.round(uv.reshape(-1, 2) * 8192).astype(np.int64)], axis=0)
    return np.bincount(key[:, 0], minlength=len(me.vertices)) > 1


for tris in SP["levels"]:
    ob = src.copy(); ob.data = src.data.copy(); ob.name = "%s_t%d" % (SP["name"], tris); bpy.context.scene.collection.objects.link(ob)
    n0 = len(ob.data.polygons)
    if tris < n0:
        md = ob.modifiers.new("d", "DECIMATE"); md.decimate_type = "COLLAPSE"; md.ratio = tris / n0; md.use_collapse_triangulate = True
        if SP.get("seam_weight", 0) > 0:
            s = seam_verts(ob.data); vg = ob.vertex_groups.new(name="seam")
            vg.add([int(i) for i in np.nonzero(s)[0]], 1.0, "REPLACE"); md.vertex_group = "seam"; md.vertex_group_factor = float(SP["seam_weight"])
        select_only(ob); bpy.ops.object.modifier_apply(modifier="d")
    nm = SP.get("normals", "transfer")
    if nm != "keep":
        ob.data.polygons.foreach_set("use_smooth", np.ones(len(ob.data.polygons), bool)); ob.data.update()
    if nm == "smooth":
        with bpy.context.temp_override(object=ob, active_object=ob, selected_objects=[ob]):
            select_only(ob); bpy.ops.mesh.customdata_custom_splitnormals_clear()
    elif nm == "transfer":
        transfer_normals(ob, raw)
    gp = os.path.join(OUT, "%s_t%d.glb" % (SP["name"], tris)); export_glb(ob, gp)
    ob.data.calc_loop_triangles()
    REP["levels"][str(tris)] = {"tris": len(ob.data.loop_triangles), "verts": len(ob.data.vertices), "glb": gp}
    print("LEVEL", tris, REP["levels"][str(tris)], flush=True)
    bpy.data.objects.remove(ob, do_unlink=True)
json.dump(REP, open(os.path.join(OUT, SP["name"] + "_decimate.json"), "w"), indent=1)
print("DECIMATE_DONE")
