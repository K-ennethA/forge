"""vampwarrior_v10b_blend.py -- <spec.json> : the .blend for an assembled v10b glb (import as is, images packed). spec: {"glb", "out_blend"}"""
import bpy, sys, json
SP = json.load(open(sys.argv[sys.argv.index("--") + 1]))
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=SP["glb"])
names = sorted(o.name for o in bpy.context.scene.objects if o.type == "MESH")
bpy.ops.file.pack_all()
bpy.ops.wm.save_as_mainfile(filepath=SP["out_blend"], compress=True)
print("BLEND", names)
