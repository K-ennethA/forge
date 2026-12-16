"""Guardian clips in the LOCKED toon look (blender -b toon/guardian_toon_rig_v1.blend --python clips/toon_clip_render.py --
<clip.npz> <out dir> <views csv> [res_h] [sheet_n]): one loop per view, every frame posed straight from the npz (body bones = the
locked clip, tail + hair = the g1 secondary), EEVEE toon + Line Art as built by humanoid_toon.py, plus a head mask per frame
for humanoid_toon_post.py (open-seam head ink). Views: f34 (front 3/4, his left, tail side), side (his left), front.
The clip is in place (travel removed): a thin ground line under the feet. Frames -> <out>/<view>/f####.png (+ _mask)."""
import bpy, sys, os, json, math, numpy as np
from mathutils import Vector
a = sys.argv[sys.argv.index("--") + 1:]
d = np.load(a[0]); OUT = a[1]; VIEWS = a[2].split(","); RH = int(a[3]) if len(a) > 3 else 720
sc = bpy.context.scene; rig = bpy.data.objects["mateo_rig"]
for pb in rig.pose.bones: pb.rotation_mode = "QUATERNION"
names = [str(n) for n in d["names"]]; Q = d["q"]; PL = d["pelvis_loc"]; N = Q.shape[1] - 1
MESHES = [o for o in sc.objects if o.type == "MESH" and not o.hide_render]
MASK = ["gd_head"]
sc.render.resolution_x = int(RH * 0.75); sc.render.resolution_y = RH; sc.render.resolution_percentage = 100
cam = bpy.data.objects.new("clip_cam", bpy.data.cameras.new("clip_cam")); sc.collection.objects.link(cam); sc.camera = cam
cam.data.lens = 85; cam.data.clip_start = 0.05
AZ = {"f34": 35, "side": 90, "front": 0, "b34": 150}
# ground line (ink colour disc edge): a flat thin ellipse shadow under the feet, toon-neutral
bpy.ops.mesh.primitive_circle_add(vertices=48, radius=0.32, fill_type="NGON", location=(0, 0.0, 0.0005)); g = bpy.context.active_object; g.name = "ground_shadow"
gm = bpy.data.materials.new("ground_shadow_m"); gm.use_nodes = True; nt = gm.node_tree; nt.nodes.clear()
e = nt.nodes.new("ShaderNodeEmission"); e.inputs["Color"].default_value = (0.45, 0.39, 0.30, 1); nt.links.new(e.outputs[0], nt.nodes.new("ShaderNodeOutputMaterial").inputs["Surface"])
g.data.materials.append(gm); g.scale = (1.0, 0.55, 1); g.lineart.usage = "EXCLUDE"
def flat(name, c):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; nt.nodes.clear()
    e = nt.nodes.new("ShaderNodeEmission"); e.inputs["Color"].default_value = c; nt.links.new(e.outputs[0], nt.nodes.new("ShaderNodeOutputMaterial").inputs["Surface"]); return m
W_, K_ = flat("mask_white", (1, 1, 1, 1)), flat("mask_black", (0, 0, 0, 1))
saved = {o.name: [s.material for s in o.material_slots] for o in MESHES + [g]}
gp = [o for o in sc.objects if o.type == "GREASEPENCIL"]
def pose(f):
    for i, n in enumerate(names):
        if n in rig.pose.bones: rig.pose.bones[n].rotation_quaternion = Q[i, f]
    rig.pose.bones["pelvis"].location = PL[f]
    sc.frame_set(0); bpy.context.view_layer.update()
def render(path, mask=False):
    if mask:
        for o in gp: o.hide_render = True
        for o in MESHES + [g]:
            for s in o.material_slots: s.material = W_ if o.name in MASK else K_
        wc = sc.world; sc.world = None
    sc.render.filepath = path; bpy.ops.render.render(write_still=True)
    if mask:
        sc.world = wc
        for o in MESHES + [g]:
            for s, m in zip(o.material_slots, saved[o.name]): s.material = m
        for o in gp: o.hide_render = False
for v in VIEWS:
    D = OUT + "/" + v; os.makedirs(D, exist_ok=True)
    az = math.radians(AZ[v]); tgt = Vector((0, 0, 0.84)); dist = 4.6
    cam.location = tgt + Vector((math.sin(az), -math.cos(az), 0.10)).normalized() * dist; cam.rotation_euler = (tgt - cam.location).to_track_quat("-Z", "Y").to_euler()
    for f in range(N):
        pose(f); render(D + "/f%04d.png" % f); render(D + "/f%04d_mask.png" % f, mask=True)
    print("VIEW_DONE", v, N)
json.dump({"frames": N, "views": VIEWS, "res": [sc.render.resolution_x, RH]}, open(OUT + "/meta.json", "w"))
print("TOONCLIP_DONE")
