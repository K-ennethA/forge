"""vampwarrior_hair_render.py -- <spec.json>
Ortho / persp renders for the hair pass (EEVEE, soft 3-light studio, flat grey background, Standard view transform).
spec: {"out": abs dir, "res": [w, h], "bg": [r, g, b] 0..1,
       "objects": ["a.glb", "b.glb@matrix.json", ...],   (matrix.json: {"matrix": 4x4} applied to the imported roots)
       "hide": ["name substr", ...]?,                     (objects whose name contains one of these are skipped)
       "modes": ["tex", "clay"],
       "views": [{"name", "az" (deg; 0 = front camera at -Y, 90 = camera at +X = the character's left), "el"? deg,
                  "c": [x, y, z], "ortho": scale | "lens": mm + "dist": d}]}
Output: <out>/<mode>_<view>.png ; <out>/views.json (the camera of every view)."""
import bpy, sys, json, math, mathutils, os

SP = json.load(open(sys.argv[sys.argv.index("--") + 1]))
OUT = SP["out"]; os.makedirs(OUT, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
for spec in SP["objects"]:
    glb, _, mfile = spec.partition("@")
    before = set(sc.objects)
    bpy.ops.import_scene.gltf(filepath=glb)
    new = set(sc.objects) - before
    if mfile:
        M = mathutils.Matrix(json.load(open(mfile))["matrix"])
        for o in new:
            if o.parent is None:
                o.matrix_world = M @ o.matrix_world
for o in list(sc.objects):
    if o.type != "MESH" or any(h in o.name for h in SP.get("hide", [])):
        if o.type == "MESH":
            bpy.data.objects.remove(o, do_unlink=True)
bpy.context.view_layer.update()
meshes = [o for o in sc.objects if o.type == "MESH"]

W, H = SP.get("res", [1024, 1536])
sc.render.engine = "BLENDER_EEVEE"
sc.render.resolution_x, sc.render.resolution_y = W, H
sc.render.film_transparent = False
sc.view_settings.view_transform = "Standard"
sc.view_settings.look = "None"
bg = SP.get("bg", [0.16, 0.16, 0.16])
world = bpy.data.worlds.new("w"); sc.world = world; world.use_nodes = True
bgn = world.node_tree.nodes["Background"]; bgn.inputs[0].default_value = (*bg, 1); bgn.inputs[1].default_value = 1.0
try:
    sc.eevee.taa_render_samples = 32
except Exception:
    pass

cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
cam.data.clip_start = 0.001; cam.data.clip_end = 100
lights = []
SUN = SP.get("sun", [2.6, 1.0, 1.6])  # (the sheet underlays were rendered with the earlier dim area lights)
for nm, energy, d, size in (("key", SUN[0], (-0.6, -1.0, 0.9), 3.0), ("fill", SUN[1], (1.0, -0.6, 0.2), 4.0), ("rim", SUN[2], (0.3, 1.0, 0.8), 3.0)):
    L = bpy.data.lights.new(nm, "SUN"); L.energy = energy; L.angle = math.radians(8)
    lo = bpy.data.objects.new(nm, L); sc.collection.objects.link(lo); lights.append((lo, mathutils.Vector(d).normalized()))

clay = bpy.data.materials.new("clay"); clay.use_nodes = True
bsdf = clay.node_tree.nodes["Principled BSDF"]; bsdf.inputs["Base Color"].default_value = (0.62, 0.62, 0.62, 1); bsdf.inputs["Roughness"].default_value = 0.7
orig = {o.name: [s.material for s in o.material_slots] for o in meshes}
for o in meshes:  # no metallic sheen from the generator's PBR: matte look
    for s in o.material_slots:
        m = s.material
        if m and m.use_nodes:
            for n in m.node_tree.nodes:
                if n.type == "BSDF_PRINCIPLED":
                    try:
                        n.inputs["Metallic"].default_value = 0.0
                        for l in list(n.inputs["Metallic"].links):
                            m.node_tree.links.remove(l)
                    except Exception:
                        pass

VIEWS = {}
for mode in SP.get("modes", ["tex"]):
    for o in meshes:
        for i, s in enumerate(o.material_slots):
            s.material = clay if mode == "clay" else orig[o.name][i]
    for v in SP["views"]:
        a = math.radians(v["az"]); e = math.radians(v.get("el", 0.0))
        d = mathutils.Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))
        c = mathutils.Vector(v["c"])
        if "ortho" in v:
            cam.data.type = "ORTHO"; cam.data.ortho_scale = v["ortho"]; dist = 5.0
        else:
            cam.data.type = "PERSP"; cam.data.lens = v.get("lens", 85); dist = v["dist"]
        cam.location = c + d * dist
        q = (c - cam.location).to_track_quat("-Z", "Y"); cam.rotation_euler = q.to_euler()
        R = q.to_matrix()
        for lo, ld in lights:  # lights follow the camera (camera-relative studio)
            wd = R @ mathutils.Vector((ld.x, ld.z, -ld.y))  # (right, up, toward-camera) -> world
            lo.location = c + wd * 6.0
            lo.rotation_euler = (c - lo.location).to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = os.path.join(OUT, "%s_%s.png" % (mode, v["name"]))
        bpy.ops.render.render(write_still=True)
        VIEWS[v["name"]] = dict(v, cam_loc=list(cam.location), cam_rot=[list(r) for r in R], res=[W, H])
json.dump(VIEWS, open(os.path.join(OUT, "views.json"), "w"), indent=1)
print("RENDER_DONE", OUT)
