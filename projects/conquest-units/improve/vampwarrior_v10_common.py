"""vampwarrior_v10_common.py : helpers shared by the v10 finish scripts (Blender side)."""
import bpy, json, mathutils


def import_glb(spec):
    """'path.glb[@matrix.json]' -> list of new mesh objects (matrix applied to roots)."""
    glb, _, mf = spec.partition("@")
    before = set(bpy.context.scene.objects); bpy.ops.import_scene.gltf(filepath=glb)
    new = [o for o in set(bpy.context.scene.objects) - before]
    if mf:
        M = mathutils.Matrix(json.load(open(mf))["matrix"])
        for o in new:
            if o.parent is None:
                o.matrix_world = M @ o.matrix_world
    bpy.context.view_layer.update()
    return [o for o in new if o.type == "MESH"]


def select_only(ob):
    for o in bpy.context.scene.objects:
        o.select_set(o is ob)
    bpy.context.view_layer.objects.active = ob


def transfer_normals(target, source):
    """custom split normals of `target` <- nearest interpolated corner normals of `source` (the raw part): keeps the raw shading."""
    select_only(target)
    md = target.modifiers.new("nt", "DATA_TRANSFER"); md.object = source
    md.use_loop_data = True; md.data_types_loops = {"CUSTOM_NORMAL"}; md.loop_mapping = "POLYINTERP_NEAREST"
    md.use_object_transform = True
    bpy.ops.object.modifier_apply(modifier="nt")


def export_glb(ob, path, objs=None):
    for o in bpy.context.scene.objects:
        o.select_set(o is ob or (objs is not None and o in objs))
    bpy.context.view_layer.objects.active = ob
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_yup=True, export_apply=True, export_normals=True,
                              export_materials="EXPORT", export_image_format="AUTO", export_animations=False, export_skins=False, export_morph=False)
