"""vampwarrior_v10b_bodyref.py -- <spec.json> : the body exactly as v10's head join produced it, MINUS the join's band edits (no move, no
colour, no custom band normals): import, bmesh remove_doubles(1e-6), to_mesh, corner normals re-set, export (the same calls as
vampwarrior_v10_headjoin.py). Its normals are what v10's body has outside the band, so the restored band vertices get normals that are
continuous with the untouched v10 body around them. spec: {"body": glb, "out_glb": abs}"""
import bpy, bmesh, sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vampwarrior_v10_common import import_glb, export_glb
SP = json.load(open(sys.argv[sys.argv.index("--") + 1]))
bpy.ops.wm.read_factory_settings(use_empty=True)
body = import_glb(SP["body"]); assert len(body) == 1; body = body[0]
body.data.transform(body.matrix_world); body.matrix_world.identity()
bm = bmesh.new(); bm.from_mesh(body.data); bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
bm.to_mesh(body.data); body.data.update()
me = body.data; bn_c = [tuple(c.vector[:]) for c in me.corner_normals]
me.normals_split_custom_set(bn_c); me.update()
body.name = "vw_body"
export_glb(body, SP["out_glb"], objs=[body])
print("BODYREF", len(me.vertices))
