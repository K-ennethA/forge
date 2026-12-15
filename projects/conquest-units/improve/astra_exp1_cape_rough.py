"""Astra experiment 1: cape roughness only, judged in a neutral look-dev scene.

Opens the artist's master blend READ-ONLY (never saved over), builds a look-dev scene
(grey world, studio + gameplay lighting, fixed cameras incl. Conquest top-down), renders
BEFORE, remaps ONLY the cape's roughness channel, renders AFTER, renders a cape mask,
then writes the candidate blend, renders and validation.json into OUT.

blender -b <master.blend> --python astra_exp1_cape_rough.py -- <OUT> [floor]
"""
import bpy, sys, os, json, math, hashlib
import numpy as np
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
OUT = argv[0]
FLOOR = float(argv[1]) if len(argv) > 1 else 0.72
os.makedirs(OUT + "/r", exist_ok=True)
SRC = bpy.data.filepath
RES = 900

def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()

src_hash = sha(SRC)
sc = bpy.context.scene
MESHES = [o for o in sc.objects if o.type == "MESH"]
CAPE = bpy.data.objects["vw_cape"]

# ---------- look-dev scene ----------
sc.render.engine = "BLENDER_EEVEE"
sc.render.resolution_x = sc.render.resolution_y = RES
sc.render.film_transparent = False
sc.view_settings.view_transform = "AgX"
sc.view_settings.look = "None"
sc.view_settings.exposure = 0.0
w = bpy.data.worlds.new("lookdev_world"); sc.world = w
w.use_nodes = True
bg = w.node_tree.nodes["Background"]; bg.inputs[0].default_value = (0.18, 0.18, 0.18, 1); bg.inputs[1].default_value = 1.0

# bounds of the whole character
pts = [o.matrix_world @ Vector(c) for o in MESHES for c in o.bound_box]
lo = Vector([min(p[i] for p in pts) for i in range(3)]); hi = Vector([max(p[i] for p in pts) for i in range(3)])
ctr = (lo + hi) / 2; H = hi.z - lo.z
FWD = -1.0  # character faces -Y (glTF import convention); verified by front render

def look_at(obj, target):
    obj.rotation_euler = (target - obj.location).to_track_quat("-Z", "Y").to_euler()

def add_light(name, kind, energy, az, el, dist, size=1.0, color=(1, 1, 1)):
    d = bpy.data.lights.new(name, kind); d.energy = energy; d.color = color
    if kind == "AREA": d.size = size
    o = bpy.data.objects.new(name, d); sc.collection.objects.link(o)
    a, e = math.radians(az), math.radians(el)
    o.location = ctr + Vector((math.sin(a) * math.cos(e), FWD * math.cos(a) * math.cos(e), math.sin(e))) * dist
    look_at(o, ctr); return o

RIGS = {
    "studio": [("key", "AREA", 260, 35, 30, 3.0, 1.5), ("fill", "AREA", 90, -50, 10, 3.0, 2.0), ("rim", "AREA", 220, 160, 35, 3.0, 1.0)],
    "game": [("sun", "SUN", 3.5, 30, 60, 3.0, 0)],
}
lights = {k: [add_light(*a) for a in v] for k, v in RIGS.items()}

def set_rig(name):
    for k, objs in lights.items():
        for o in objs: o.hide_render = (k != name)
    bg.inputs[1].default_value = 1.0 if name == "studio" else 0.6

cam_d = bpy.data.cameras.new("lookdev_cam"); cam = bpy.data.objects.new("lookdev_cam", cam_d); sc.collection.objects.link(cam); sc.camera = cam
VIEWS = [  # name, azimuth (0 = front), elevation, focal, framing (fraction of H), target z (fraction)
    ("front", 0, 5, 85, 1.12, 0.5), ("side", 90, 5, 85, 1.12, 0.5), ("back", 180, 5, 85, 1.12, 0.5), ("q34", 35, 8, 85, 1.12, 0.5),
    ("dd_close", 30, 8, 85, 0.55, 0.72),      # Dungeon Diver close camera (upper body)
    ("conquest_top", 20, 58, 85, 1.25, 0.45),  # Conquest top-down gameplay camera
]

def place_cam(az, el, focal, frame, tz):
    cam_d.lens = focal
    tgt = Vector((ctr.x, ctr.y, lo.z + H * tz))
    fov = 2 * math.atan(36 / 2 / focal)
    dist = (H * frame / 2) / math.tan(fov / 2)
    a, e = math.radians(az), math.radians(el)
    cam.location = tgt + Vector((math.sin(a) * math.cos(e), FWD * math.cos(a) * math.cos(e), math.sin(e))) * dist
    look_at(cam, tgt)

def render_all(tag, rigs=("studio", "game")):
    for rig in rigs:
        set_rig(rig)
        for v in VIEWS:
            place_cam(*v[1:])
            sc.render.filepath = "%s/r/%s_%s_%s.png" % (OUT, tag, rig, v[0])
            bpy.ops.render.render(write_still=True)

# ---------- BEFORE ----------
render_all("before")

# ---------- cape mask (same geometry for both) ----------
orig = {o.name: [s.material for s in o.material_slots] for o in MESHES}
white = bpy.data.materials.new("mask_w"); black = bpy.data.materials.new("mask_k")
for m, c in ((white, 1.0), (black, 0.0)):
    m.use_nodes = True; nt = m.node_tree; nt.nodes.clear()
    e = nt.nodes.new("ShaderNodeEmission"); e.inputs[0].default_value = (c, c, c, 1)
    o_ = nt.nodes.new("ShaderNodeOutputMaterial"); nt.links.new(e.outputs[0], o_.inputs[0])
for o in MESHES:
    for s in o.material_slots: s.material = white if o is CAPE else black
vt = sc.view_settings.view_transform; sc.view_settings.view_transform = "Standard"; bg.inputs[1].default_value = 0.0
for v in VIEWS:
    place_cam(*v[1:]); sc.render.filepath = "%s/r/mask_%s.png" % (OUT, v[0]); bpy.ops.render.render(write_still=True)
sc.view_settings.view_transform = vt
for o in MESHES:
    for s, m in zip(o.material_slots, orig[o.name]): s.material = m

# ---------- the ONE change: cape roughness remap ----------
mat = CAPE.material_slots[0].material
nt = mat.node_tree
bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
link = bsdf.inputs["Roughness"].links[0]
src_sock = link.from_socket
mr = nt.nodes.new("ShaderNodeMapRange"); mr.name = mr.label = "astra_cape_rough_remap"
mr.inputs["To Min"].default_value = FLOOR; mr.inputs["To Max"].default_value = 1.0
nt.links.remove(link); nt.links.new(src_sock, mr.inputs["Value"]); nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])

render_all("after")

# ---------- measure: specular hot pixels on the cape ----------
def load(p):
    im = bpy.data.images.load(p); a = np.array(im.pixels[:], dtype=np.float32).reshape(im.size[1], im.size[0], 4); bpy.data.images.remove(im); return a

metrics = {}
for rig in RIGS:
    for v in VIEWS:
        m = load("%s/r/mask_%s.png" % (OUT, v[0]))[..., 0] > 0.5
        if m.sum() < 50: continue
        rec = {"cape_px": int(m.sum())}
        for tag in ("before", "after"):
            im = load("%s/r/%s_%s_%s.png" % (OUT, tag, rig, v[0]))
            lum = (0.2126 * im[..., 0] + 0.7152 * im[..., 1] + 0.0722 * im[..., 2])[m]
            rec[tag] = {"p50": round(float(np.percentile(lum, 50)), 4), "p99": round(float(np.percentile(lum, 99)), 4),
                        "hot_frac": round(float((lum > 0.35).mean()), 5)}
        b, a = rec["before"]["hot_frac"], rec["after"]["hot_frac"]
        rec["hot_reduction"] = round(1 - a / b, 3) if b > 0 else None
        metrics["%s_%s" % (rig, v[0])] = rec

# non-cape pixels must be unchanged (one-variable check)
nc = {}
for v in VIEWS:
    m = load("%s/r/mask_%s.png" % (OUT, v[0]))[..., 0] > 0.5
    b = load("%s/r/before_studio_%s.png" % (OUT, v[0])); a = load("%s/r/after_studio_%s.png" % (OUT, v[0]))
    d = np.abs(a - b)[..., :3].max(axis=2)
    # dilate the mask a few px: shadows/reflections from the cape land just outside it
    from numpy.lib.stride_tricks import sliding_window_view as sw
    pad = np.pad(m, 6); dil = sw(pad, (13, 13)).max(axis=(2, 3))
    nc[v[0]] = {"max_diff_outside_cape": round(float(d[~dil].max()), 4), "px_over_2pct": int((d[~dil] > 0.02).sum())}

# ---------- save candidate (never over the source) ----------
for o in list(sc.objects):
    if o.name.startswith(("lookdev_", "key", "fill", "rim", "sun")): pass
cand = OUT + "/cape_roughness_v1.blend"
bpy.ops.wm.save_as_mainfile(filepath=cand, copy=True)

json.dump({"source_blend": SRC, "source_sha256_before": src_hash, "source_sha256_after": sha(SRC),
           "change": {"object": "vw_cape", "material": mat.name, "roughness_remap": [0.0, 1.0, FLOOR, 1.0]},
           "views": [v[0] for v in VIEWS], "cape_specular": metrics, "non_cape_unchanged": nc},
          open(OUT + "/validation.json", "w"), indent=1)
print("ASTRA_EXP1_DONE", OUT)
