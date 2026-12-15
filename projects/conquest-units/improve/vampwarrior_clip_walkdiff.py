"""vampwarrior_clip_walkdiff.py (Blender, background; VW_RIG=v1d|v1e) -- <npz tag> <out npz> : evaluated vertex positions of
every mesh for every frame of a clip npz on the selected rig (for the walk-unchanged diff v1d -> v1e)."""
import sys, os
sys.path.insert(0, "C:/Users/kenne/OneDrive/Desktop/git/forge/projects/conquest-units/improve")
import numpy as np, bpy
import vampwarrior_clip_bl as B
a = sys.argv[sys.argv.index("--") + 1:]
rig, rest, order = B.open_rig()
d = np.load(B.CW + "/%s.npz" % a[0]); names = [str(n) for n in d["names"]]; pl = d["pelvis_loc"]
local = {n: (d["q"][i], pl if n == "pelvis" else np.zeros_like(pl)) for i, n in enumerate(names)}
dg = bpy.context.evaluated_depsgraph_get()
out = {}
for f in range(len(pl) - 1):
    B.pose_frame(rig, local, f); dg.update()
    for n in B.MESH_NAMES:
        out.setdefault(n, []).append(B._evaluated_verts(bpy.data.objects[n], dg).astype(np.float32))
np.savez_compressed(a[1], **{n: np.stack(v) for n, v in out.items()})
print("WALKDIFF_DONE", len(pl) - 1)
