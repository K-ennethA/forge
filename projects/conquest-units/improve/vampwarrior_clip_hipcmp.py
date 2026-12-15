"""vampwarrior_clip_hipcmp.py (Blender, background; VW_RIG=v1b|v1c) -- <npz tag> <phase> : one walk frame from the 3/4
front sheet camera for the hip-joint before / after, + the projected screen heights of the posed hip joints (this rig's
and the other rig's height offset) -> clips_v1/renders/hipfix/<rig>.png / .json"""
import sys, os, json
sys.path.insert(0, "C:/Users/kenne/OneDrive/Desktop/git/forge/projects/conquest-units/improve")
import numpy as np, bpy
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view
import vampwarrior_clip_bl as B
a = sys.argv[sys.argv.index("--") + 1:]
tag, phase = a[0], float(a[1])
RIGN = os.environ.get("VW_RIG", "v1b")
rig, rest, order = B.open_rig()
d = np.load(B.CW + "/walk_%s.npz" % tag); names = [str(n) for n in d["names"]]; pl = d["pelvis_loc"]
local = {n: (d["q"][i], pl if n == "pelvis" else np.zeros_like(pl)) for i, n in enumerate(names)}
N = len(pl) - 1; f = int(round(phase * N)) % N
out = B.CR + "/hipfix"; os.makedirs(out, exist_ok=True)
grid, ground = B.floor_obj(size=5.0, step=0.25)
B.setup_wb((900, 1100), "TEXTURE")
B.pose_frame(rig, local, f)
cam = B.set_cam((0, 0, 0.95), 35, dist=4.2)
sc = bpy.context.scene
B.render(out + "/%s_p%02d.png" % (RIGN, int(phase * 100)))
OLD, NEW = 0.976, 1.12
proj = {}
for s in ("_l", "_r"):
    h = rig.matrix_world @ rig.pose.bones["thigh" + s].head
    other = h + Vector((0, 0, (NEW - OLD) if RIGN == "v1b" else (OLD - NEW)))
    for nm, p in (("this", h), ("other", other)):
        v = world_to_camera_view(sc, cam, p)
        proj[nm + s] = [float(v.x), float(1 - v.y)]
json.dump({"rig": RIGN, "frame": f, "N": N, "proj": proj, "res": [900, 1100]}, open(out + "/%s_p%02d.json" % (RIGN, int(phase * 100)), "w"))
print("HIPCMP", RIGN, f, proj)
