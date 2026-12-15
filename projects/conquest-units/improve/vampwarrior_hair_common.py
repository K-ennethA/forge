"""vampwarrior_hair_common.py: shared paths / frame / mesh helpers for the hair pass (Blender side and plain-Python side)."""
import os, json

REPO = r"C:/Users/kenne/OneDrive/Desktop/git/forge"
UNIT = REPO + "/projects/conquest-units"
VW = UNIT + "/design/reference/vampwarrior"
OUT = VW + "/hair_v1"
V10 = VW + "/v10_finish/final/vampwarrior_v10_master.glb"
HEAD_MASTER = VW + "/rawhead_v1/vampwarrior_head_master.glb"
HEAD_PLACE = VW + "/v10_finish/config/head_placement.json"
SHEET = UNIT + "/design/reference/vampwarrior-character-sheet.png"
# the sheet cameras (vampwarrior_hair_render.py underlay spec): 1024 x 1536, ortho 0.60 vertical, centre z 0.25;
# front: image x -> +X, back: image x -> -X, side_left (camera at +X): image x -> +Y (side centre y 0.03)
IMG_W, IMG_H, ORTHO, CZ, SIDE_CY = 1024, 1536, 0.60, 0.25, 0.03
PPU = IMG_H / ORTHO  # px per world unit


def row_to_z(r):
    return CZ + (IMG_H / 2.0 - r) / PPU


def col_to_x_front(c):
    return (c - IMG_W / 2.0) / PPU


def col_to_y_side(c):
    return SIDE_CY + (c - IMG_W / 2.0) / PPU


def jdump(obj, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    json.dump(obj, open(path, "w"), indent=1)


# ---------------- Blender helpers (import lazily) ----------------
def bl_import(glb, M=None):
    import bpy, mathutils
    before = set(bpy.context.scene.objects)
    bpy.ops.import_scene.gltf(filepath=glb)
    new = [o for o in set(bpy.context.scene.objects) - before]
    if M is not None:
        M = mathutils.Matrix(M)
        for o in new:
            if o.parent is None:
                o.matrix_world = M @ o.matrix_world
    bpy.context.view_layer.update()
    return [o for o in new if o.type == "MESH"]


def bl_bake_world(o):
    """apply the object's world transform into its mesh, unparent; returns o"""
    import bpy, mathutils
    M = o.matrix_world.copy()
    o.parent = None
    o.data.transform(M)
    o.matrix_world = mathutils.Matrix.Identity(4)
    return o


def bl_bvh(objs):
    import bmesh, bpy
    from mathutils.bvhtree import BVHTree
    bm = bmesh.new()
    for o in objs:
        t = bmesh.new(); t.from_mesh(o.data); t.transform(o.matrix_world)
        me = bpy.data.meshes.new("_t"); t.to_mesh(me); bm.from_mesh(me); t.free(); bpy.data.meshes.remove(me)
    bm.normal_update()
    return BVHTree.FromBMesh(bm), bm
