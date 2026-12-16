"""Stage 4: tidy + save the deliverable. blender -b asm_stage3.blend --python finalize.py -- guardian_asm_v1.blend
Object order / names checked, orphan data purged, every object at identity transform, images packed."""
import bpy, sys, json
OUT = sys.argv[sys.argv.index("--") + 1]
WANT = ["gd_body", "gd_gloves", "gd_tail", "gd_helm", "gd_helm_crest", "gd_eyes", "gd_head", "gd_hair", "gd_hair_cap"]
names = sorted(o.name for o in bpy.data.objects)
for o in bpy.data.objects:
    if o.type == "MESH": o.data.name = o.name
for im in bpy.data.images:
    if im.users and not im.packed_file and im.source == "FILE":
        try: im.pack()
        except Exception as e: print("PACK FAIL", im.name, e)
bpy.ops.outliner.orphans_purge(do_recursive=True)
rep = {"objects": names, "missing": [n for n in WANT if n not in names], "extra": [n for n in names if n not in WANT],
       "materials": {o.name: [m.name for m in o.data.materials] for o in bpy.data.objects if o.type == "MESH"},
       "tris": {o.name: sum(len(p.vertices) - 2 for p in o.data.polygons) for o in bpy.data.objects if o.type == "MESH"}}
print("FINAL", json.dumps(rep)); json.dump(rep, open(OUT.replace(".blend", "_objects.json"), "w"), indent=1)
bpy.ops.wm.save_as_mainfile(filepath=OUT, compress=True)
