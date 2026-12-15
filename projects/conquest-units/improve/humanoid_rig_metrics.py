"""humanoid_rig_metrics.py (Blender, background) -- <rig blend> <rig name> <out.json> [mesh ...]
Numeric deformation check over the audit's ROM poses (same pose table as humanoid_rig_audit.py): per pose, triangles of
the posed mesh that are crushed (area < 0.3x rest), stretched (> 3x) or flipped (normal turned > 120 deg vs its rest
normal after removing the nearest bone's rotation is NOT attempted: flips are counted against the rest normal rotated by
the dominant bone's pose rotation). Workbench-free: judge shape defects by count + location, not looks."""
import bpy, sys, math, json
import numpy as np
from mathutils import Quaternion
a = sys.argv[sys.argv.index("--") + 1:]
BLEND, RIG, OUT = a[0], a[1], a[2]; MESHES = a[3:] or None
bpy.ops.wm.open_mainfile(filepath=BLEND)
rig = bpy.data.objects[RIG]
for pb in rig.pose.bones: pb.rotation_mode = "QUATERNION"
q = lambda ax, d: Quaternion(ax, math.radians(d)); X, Y, Z = (1, 0, 0), (0, 1, 0), (0, 0, 1)
P = {"shoulder_fwd90": {"upperarm_l": q(X, 90)}, "shoulder_back40": {"upperarm_l": q(X, -40)}, "shoulder_raise80": {"upperarm_l": q(Z, 80)},
     "elbow130": {"lowerarm_l": q(X, 130)}, "wrist_flex60": {"hand_l": q(X, 60)}, "wrist_ext50": {"hand_l": q(X, -50)},
     "hip_flex100": {"thigh_l": q(X, 100)}, "hip_ext25": {"thigh_l": q(X, -25)}, "hip_abd40": {"thigh_l": q(Z, 40)}, "knee120": {"calf_l": q(X, -120)},
     "spine_twist40": {"spine_01": q(Y, 13), "spine_02": q(Y, 13), "spine_03": q(Y, 14)}, "spine_bend40": {"spine_01": q(X, 13), "spine_02": q(X, 13), "spine_03": q(X, 14)},
     "neck_turn60": {"neck_01": q(Y, 25), "head": q(Y, 35)}, "neck_nod30": {"neck_01": q(X, 12), "head": q(X, 18)}}
objs = [o for o in bpy.data.objects if o.type == "MESH" and o.parent == rig and (MESHES is None or o.name in MESHES)]
def tri(o):
    me = o.data; me.calc_loop_triangles(); return np.array([t.vertices[:] for t in me.loop_triangles])
def posed(o):
    dg = bpy.context.evaluated_depsgraph_get(); e = o.evaluated_get(dg); m = e.to_mesh()
    V = np.empty(len(m.vertices) * 3); m.vertices.foreach_get("co", V); e.to_mesh_clear(); return V.reshape(-1, 3)
def an(V, T):
    c = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]]); A = np.linalg.norm(c, axis=1); return A, c / np.maximum(A, 1e-12)[:, None]
def domq(o):   # per-vertex dominant bone
    gi = {g.index: g.name for g in o.vertex_groups}; d = []
    for v in o.data.vertices:
        d.append(gi[max(v.groups, key=lambda g: g.weight).group] if len(v.groups) else "root")
    return np.array(d)
REST = {}
for o in objs:
    T = tri(o); V0 = np.empty(len(o.data.vertices) * 3); o.data.vertices.foreach_get("co", V0); V0 = V0.reshape(-1, 3)
    A0, N0 = an(V0, T); REST[o.name] = (T, V0, A0, N0, domq(o)[T[:, 0]])
res = {}
for pn, qs in P.items():
    for pb in rig.pose.bones: pb.rotation_quaternion = (1, 0, 0, 0)
    for b, qq in qs.items(): rig.pose.bones[b].rotation_quaternion = qq
    bpy.context.view_layer.update()
    R = {}
    for o in objs:
        T, V0, A0, N0, dom = REST[o.name]; V1 = posed(o); A1, N1 = an(V1, T); r = A1 / np.maximum(A0, 1e-12)
        ok = A0 > 1e-9
        # rest normal carried by the dominant bone's pose rotation
        Nr = N0.copy()
        for bn in np.unique(dom):
            if bn not in rig.pose.bones: continue
            M = np.array((rig.pose.bones[bn].matrix @ rig.data.bones[bn].matrix_local.inverted()).to_3x3())
            k = dom == bn; Nr[k] = N0[k] @ M.T
        crushed = ok & (r < 0.3); stretched = ok & (r > 3.0); flipped = ok & ((N1 * Nr).sum(1) < -0.5)
        moved = np.linalg.norm(V1 - V0, axis=1) > 1e-4; act = ok & moved[T].any(1)
        bad = crushed | stretched | flipped
        C = V0[T[bad]].mean(1) if bad.any() else np.zeros((0, 3))
        R[o.name] = {"moving_tris": int(act.sum()), "crushed": int(crushed.sum()), "stretched": int(stretched.sum()), "flipped": int(flipped.sum()),
                     "bad_area_mm2": round(float(A0[bad].sum() * 0.5e6), 1),
                     "bad_z_range": [round(float(C[:, 2].min()), 3), round(float(C[:, 2].max()), 3)] if len(C) else None}
    res[pn] = R
json.dump(res, open(OUT, "w"), indent=1)
print("METRICS_DONE")
