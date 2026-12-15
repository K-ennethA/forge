"""vampwarrior_rig_v1e_helper.py (Blender, background) : rig_v1e = rig_v1d + hip_helper_l / _r.

Each helper sits on the hip socket with the thigh's rest frame, parent pelvis. On vw_body the PELVIS share of the hip-crease
skin moves to the helper (verts that carry thigh weight: all of it; pelvis-only skin within HELPER_RING_M of them: fading).
With the helper unkeyed (identity) it moves exactly like the pelvis, so the approved idle / walk deform identically; clips
with high hip flex key it to a share of the thigh rotation (HELPER_FLEX), spreading the crease squash / stretch."""
import sys, os, json, shutil
sys.path.insert(0, "C:/Users/kenne/OneDrive/Desktop/git/forge/projects/conquest-units/improve")
import numpy as np
import bpy
from mathutils import Vector
from mathutils.kdtree import KDTree
import vampwarrior_rig_v1e_common as C

C.mk()
bpy.ops.wm.open_mainfile(filepath=C.V1D_BLEND)
rig = bpy.data.objects["vampwarrior_rig"]
bpy.context.view_layer.objects.active = rig
for o in bpy.context.scene.objects:
    o.select_set(o is rig)
bpy.ops.object.mode_set(mode="EDIT")
eb = rig.data.edit_bones
for s in ("_l", "_r"):
    th = eb["thigh" + s]
    h = eb.new("hip_helper" + s)
    h.head = th.head.copy(); h.tail = th.head + (th.tail - th.head).normalized() * 0.15; h.roll = th.roll
    h.parent = eb["pelvis"]; h.use_connect = False; h.use_deform = True
bpy.ops.object.mode_set(mode="OBJECT")

body = bpy.data.objects["vw_body"]; me = body.data
V = np.array([v.co for v in me.vertices])
vg = {g.name: g for g in body.vertex_groups}
nV = len(V)
def col(name):
    w = np.zeros(nV)
    if name in vg:
        gi = vg[name].index
        for v in me.vertices:
            for g in v.groups:
                if g.group == gi:
                    w[v.index] = g.weight
    return w
Wp = col("pelvis")
rep = {}
for s, sg in (("_l", 1.0), ("_r", -1.0)):
    Wt = col("thigh" + s)
    blend = (Wt > 0.01) & (Wp > 0.0) & (V[:, 0] * sg > 0.0)
    kd = KDTree(int(blend.sum()))
    for k, i in enumerate(np.where(blend)[0]):
        kd.insert(Vector(V[i]), k)
    kd.balance()
    g = np.zeros(nV); g[blend] = 1.0
    hip_z = rig.data.bones["thigh" + s].head_local[2]
    cand = np.where((Wp > 0) & (Wt <= 0.01) & (V[:, 0] * sg > 0.03) & (np.abs(V[:, 2] - hip_z) < 0.18))[0]
    for i in cand:
        _, _, d = kd.find(Vector(V[i]))
        if d < C.HELPER_RING_M:
            x = 1 - d / C.HELPER_RING_M
            g[i] = x * x * (3 - 2 * x)
    # glTF keeps 4 influences: where splitting pelvis -> pelvis + helper would make a 5th, the whole pelvis share goes to
    # the helper (identical motion while the helper is unkeyed)
    ninf = np.array([sum(1 for gg in v.groups if gg.weight > 1e-5) for v in me.vertices])
    g[(g > 0) & (g < 1) & (ninf >= 4)] = 1.0
    share = Wp * g
    hv = body.vertex_groups.new(name="hip_helper" + s)
    for i in np.where(share > 1e-4)[0]:
        hv.add([int(i)], float(share[i]), "REPLACE")
        nw = Wp[i] - share[i]
        if nw > 1e-5:
            vg["pelvis"].add([int(i)], float(nw), "REPLACE")
        else:
            vg["pelvis"].remove([int(i)])
    Wp = Wp - share
    rep["hip_helper" + s] = {"blend_verts": int(blend.sum()), "ring_verts": int(((g > 0) & ~blend).sum()),
                             "helper_weight_sum": round(float(share.sum()), 2)}
bpy.ops.wm.save_as_mainfile(filepath=C.RIG_BLEND, compress=False)
rj = json.load(open(C.VW + "/rig_v1d/rig.json"))
rj["hip_helper"] = {"bones": ["hip_helper_l", "hip_helper_r"], "parent": "pelvis", "rest": "the thigh's rest frame at the hip socket",
                    "clip_rule": "local rotation = slerp(I, thigh local rotation, share), share = %.2f * smoothstep(%g, %g, hip flex deg)"
                                 % (C.HELPER_FLEX[2], C.HELPER_FLEX[0], C.HELPER_FLEX[1]), "weights": rep}
json.dump(rj, open(C.OUT + "/rig.json", "w"), indent=1)
print("V1E", json.dumps(rep))
