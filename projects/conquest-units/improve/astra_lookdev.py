"""Standard hero look-dev renderer (Astra review, 2026-12-14). Read-only on the input blend.

blender -b <asset.blend> --python astra_lookdev.py -- <out_dir> [tag] [passes,csv]

Writes <out_dir>/<tag>_<pass>_<view>.png for passes:
  studio  : key/fill/rim area lights, grey world, AgX, exposure -0.5 (pale surfaces must not clip)
  game    : one sun + doubled ambient (directional stress test; replace with the Godot env when available)
  unlit   : base colour only (emission), Standard view transform -> albedo/value read
  clay    : neutral grey material, studio lights -> forms only
Cameras: front, side, back, q34, dd_close (Dungeon Diver gameplay crop), dd_full (head + torso, no clipping),
conquest_top (gameplay angle) and conquest_px (same angle at ~real on-screen size, 160 px tall character).
A grey 18% calibration sphere sits beside the character in every lit pass.
"""
import bpy, sys, os, math
from mathutils import Vector

a = sys.argv[sys.argv.index("--") + 1:]
OUT = a[0]; TAG = a[1] if len(a) > 1 else "asset"; PASSES = a[2].split(",") if len(a) > 2 else ["studio", "game", "unlit", "clay"]
os.makedirs(OUT, exist_ok=True)
RES = 900; EXPOSURE = -0.5
sc = bpy.context.scene
MESHES = [o for o in sc.objects if o.type == "MESH" and not o.hide_render]
pts = [o.matrix_world @ Vector(c) for o in MESHES for c in o.bound_box]
lo = Vector([min(p[i] for p in pts) for i in range(3)]); hi = Vector([max(p[i] for p in pts) for i in range(3)])
ctr = (lo + hi) / 2; H = hi.z - lo.z; FWD = -1.0

sc.render.engine = "BLENDER_EEVEE"; sc.render.film_transparent = False
w = bpy.data.worlds.new("lookdev_world"); sc.world = w; w.use_nodes = True
bg = w.node_tree.nodes["Background"]; bg.inputs[0].default_value = (0.18, 0.18, 0.18, 1)

def look_at(o, t): o.rotation_euler = (t - o.location).to_track_quat("-Z", "Y").to_euler()
def dirv(az, el): a_, e_ = math.radians(az), math.radians(el); return Vector((math.sin(a_) * math.cos(e_), FWD * math.cos(a_) * math.cos(e_), math.sin(e_)))
def light(name, kind, energy, az, el, size=1.0):
    d = bpy.data.lights.new(name, kind); d.energy = energy
    if kind == "AREA": d.size = size
    o = bpy.data.objects.new(name, d); sc.collection.objects.link(o); o.location = ctr + dirv(az, el) * 3.0; look_at(o, ctr); return o
RIGS = {"studio": ([light("ld_key", "AREA", 260, 35, 30, 1.5), light("ld_fill", "AREA", 55, -50, 10, 2.0), light("ld_rim", "AREA", 220, 160, 35, 1.0)], 1.0),
        "game": ([light("ld_sun", "SUN", 3.5, 30, 60)], 1.2)}

# 18% grey calibration sphere (lit passes only)
bpy.ops.mesh.primitive_uv_sphere_add(radius=H * 0.05, location=(hi.x + H * 0.12, ctr.y, lo.z + H * 0.05)); sph = bpy.context.object; sph.name = "ld_grey18"
gm = bpy.data.materials.new("ld_grey18"); gm.use_nodes = True
gb = gm.node_tree.nodes["Principled BSDF"]; gb.inputs["Base Color"].default_value = (0.18, 0.18, 0.18, 1); gb.inputs["Roughness"].default_value = 1.0
sph.data.materials.append(gm)

cd = bpy.data.cameras.new("ld_cam"); cam = bpy.data.objects.new("ld_cam", cd); sc.collection.objects.link(cam); sc.camera = cam
VIEWS = [("front", 0, 5, 1.12, 0.5, RES), ("side", 90, 5, 1.12, 0.5, RES), ("back", 180, 5, 1.12, 0.5, RES), ("q34", 35, 8, 1.12, 0.5, RES),
         ("dd_close", 30, 8, 0.55, 0.72, RES), ("dd_full", 30, 8, 0.62, 0.74, RES),
         ("conquest_top", 20, 58, 1.25, 0.45, RES), ("conquest_px", 20, 58, 1.25, 0.45, 180)]
def place(az, el, frame, tz):
    cd.lens = 85; t = Vector((ctr.x, ctr.y, lo.z + H * tz))
    if frame == 0.62: t.z = hi.z - H * 0.31  # dd_full: anchor from the crown so it never clips
    d = (H * frame / 2) / math.tan(math.atan(18 / 85)); cam.location = t + dirv(az, el) * d; look_at(cam, t)

orig = {o.name: [s.material for s in o.material_slots] for o in MESHES}
def restore():
    for o in MESHES:
        for s, m in zip(o.material_slots, orig[o.name]): s.material = m
def unlit_mat(m):
    if m is None or not m.use_nodes: return m
    u = m.copy(); nt = u.node_tree; b = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if b is None: return m
    e = nt.nodes.new("ShaderNodeEmission"); out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
    bc = b.inputs["Base Color"]
    if bc.is_linked: nt.links.new(bc.links[0].from_socket, e.inputs["Color"])
    else: e.inputs["Color"].default_value = bc.default_value
    nt.links.new(e.outputs[0], out.inputs["Surface"]); return u
clay = bpy.data.materials.new("ld_clay"); clay.use_nodes = True
clay.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.5, 0.5, 0.5, 1)
clay.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.6

def render(pass_):
    rig = "game" if pass_ == "game" else "studio"
    for k, (objs, amb) in RIGS.items():
        for o in objs: o.hide_render = (k != rig) or pass_ == "unlit"
    bg.inputs[1].default_value = 0.0 if pass_ == "unlit" else RIGS[rig][1]
    sph.hide_render = pass_ == "unlit"
    sc.view_settings.view_transform = "Standard" if pass_ == "unlit" else "AgX"
    sc.view_settings.exposure = 0.0 if pass_ == "unlit" else EXPOSURE
    restore()
    for o in MESHES:
        for s in o.material_slots:
            if pass_ == "unlit": s.material = unlit_mat(s.material)
            elif pass_ == "clay": s.material = clay
    for name, az, el, fr, tz, res in VIEWS:
        sc.render.resolution_x = sc.render.resolution_y = res
        place(az, el, fr, tz); sc.render.filepath = "%s/%s_%s_%s.png" % (OUT, TAG, pass_, name); bpy.ops.render.render(write_still=True)
    restore()

for p in PASSES: render(p)
print("LOOKDEV_DONE", OUT)
