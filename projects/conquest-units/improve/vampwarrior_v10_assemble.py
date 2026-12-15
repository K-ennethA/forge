"""vampwarrior_v10_assemble.py -- <spec.json> : the final assembled character, one glb + one blend per game tier.
Inputs: the joined body + head glb (vampwarrior_v10_headjoin.py: objects body, head) and the trimmed cape glb. Objects are renamed
vw_body / vw_head / vw_cape (materials and textures as they come: the locked parts' own UVs and textures; images packed in the blend).
Nothing is moved, merged or re-shaded; the head is the locked head as placed (rigid on the head bone in the rig stage).
spec: {"body_head": glb, "cape": glb, "out_glb": abs, "out_blend": abs, "report": abs json}"""
import bpy, sys, os, json, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vampwarrior_v10_common import import_glb
SP = json.load(open(sys.argv[sys.argv.index("--") + 1]))
bpy.ops.wm.read_factory_settings(use_empty=True)
bh = import_glb(SP["body_head"]); cp = import_glb(SP["cape"])
assert len(bh) == 2 and len(cp) == 1, (len(bh), len(cp))


def tris(o):
    o.data.calc_loop_triangles(); return len(o.data.loop_triangles)


# the head is the object whose material is the head's (the join exports body first); identify by the bbox top
bh.sort(key=lambda o: max((o.matrix_world @ v.co).z for v in o.data.vertices))
body, head = bh[0], bh[1]
REP = {"objects": {}}
for o, n in ((body, "vw_body"), (head, "vw_head"), (cp[0], "vw_cape")):
    o.name = n; o.data.name = n
    REP["objects"][n] = {"tris": tris(o), "verts": len(o.data.vertices), "materials": [m.name for m in o.data.materials if m]}
for o in list(bpy.context.scene.objects):
    if o.type != "MESH":
        for c in o.children:
            mw = c.matrix_world.copy(); c.parent = None; c.matrix_world = mw
        bpy.data.objects.remove(o, do_unlink=True)
REP["total_tris"] = sum(v["tris"] for v in REP["objects"].values())
objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
for o in objs:
    o.select_set(True)
bpy.context.view_layer.objects.active = body
os.makedirs(os.path.dirname(SP["out_glb"]), exist_ok=True)
bpy.ops.export_scene.gltf(filepath=SP["out_glb"], export_format="GLB", use_selection=True, export_yup=True, export_apply=True, export_normals=True,
                          export_materials="EXPORT", export_image_format="AUTO", export_animations=False, export_skins=False, export_morph=False)
try:
    bpy.ops.file.pack_all()
except Exception as e:
    REP["pack_warning"] = str(e)
bpy.ops.wm.save_as_mainfile(filepath=SP["out_blend"], compress=True)
json.dump(REP, open(SP["report"], "w"), indent=1)
print("ASSEMBLE", json.dumps(REP))
