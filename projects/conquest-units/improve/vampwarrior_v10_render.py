"""vampwarrior_v10_render.py -- <spec.json> : rawlook_parts.py's cameras / lighting (workbench STUDIO, lens 70, cam at ctr + d*R*2.05,
d = (sin az, -cos az, el)), for raw vs finished scenes, with the frame fixed from the RAW assembly so every scene shares cameras.
spec: {"out": abs dir, "res": 1000,
       "frame_from": ["body.glb", "cape.glb@matrix.json"]   (raw assembly; full views use its bbox centre + diagonal, like rawlook_parts),
       "scenes": {"raw": [...glb specs...], "fin": [...]},
       "modes": ["single", "texture", "vertex"],
       "views": [{"name", "az", "el"?=0.05, "region"?: {"c": [fx, fy, fz] (fractions of the BODY bbox lo..hi), "r": fraction of body H}}]}
Output: <out>/<scene>_<mode>_<view>.png"""
import bpy, sys, json, math, mathutils, os
SP = json.load(open(sys.argv[sys.argv.index("--") + 1]))
OUT = SP["out"]; os.makedirs(OUT, exist_ok=True)


def load(specs):
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for spec in specs:
        glb, _, mfile = spec.partition("@")
        before = set(bpy.context.scene.objects)
        bpy.ops.import_scene.gltf(filepath=glb)
        if mfile:
            M = mathutils.Matrix(json.load(open(mfile))["matrix"])
            for o in set(bpy.context.scene.objects) - before:
                if o.parent is None:
                    o.matrix_world = M @ o.matrix_world
    bpy.context.view_layer.update()
    return [o for o in bpy.context.scene.objects if o.type == "MESH"]


def bbox(objs):
    pts = [o.matrix_world @ mathutils.Vector(c) for o in objs for c in o.bound_box]
    lo = mathutils.Vector([min(p[i] for p in pts) for i in range(3)]); hi = mathutils.Vector([max(p[i] for p in pts) for i in range(3)])
    return lo, hi


bpy.ops.wm.read_factory_settings(use_empty=True)
objs = load(SP["frame_from"])
lo, hi = bbox(objs); CTR = (lo + hi) / 2; RR = (hi - lo).length
blo, bhi = bbox(objs[:1]); H = bhi.z - blo.z
FRAME = {"ctr": list(CTR), "R": RR, "body_lo": list(blo), "body_hi": list(bhi)}
json.dump(FRAME, open(os.path.join(OUT, "frame.json"), "w"), indent=1)
for scene_name, specs in SP["scenes"].items():
    objs = load(specs)
    sc = bpy.context.scene; sc.render.engine = "BLENDER_WORKBENCH"; sc.render.resolution_x = sc.render.resolution_y = int(SP.get("res", 1000))
    sh = sc.display.shading; sh.light = "STUDIO"; sh.show_cavity = False
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
    cam.data.lens = 70; cam.data.clip_start = 0.001
    for mode in SP.get("modes", ["single", "texture"]):
        sh.color_type = mode.upper()
        if mode == "single":
            sh.single_color = (0.7, 0.7, 0.7)
        for v in SP["views"]:
            a = math.radians(v["az"]); d = mathutils.Vector((math.sin(a), -math.cos(a), v.get("el", 0.05)))
            if "region" in v:
                c = mathutils.Vector([blo[i] + v["region"]["c"][i] * (bhi[i] - blo[i]) for i in range(3)]); R = v["region"]["r"] * H
            else:
                c = CTR; R = RR
            cam.location = c + d * R * 2.05
            cam.rotation_euler = (c - cam.location).to_track_quat("-Z", "Y").to_euler()
            sc.render.filepath = os.path.join(OUT, "%s_%s_%s.png" % (scene_name, mode, v["name"]))
            bpy.ops.render.render(write_still=True)
print("RENDER_DONE", OUT)
