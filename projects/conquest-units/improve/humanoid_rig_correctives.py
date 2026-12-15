"""humanoid_rig_correctives.py (Blender, background) -- <rig blend> <correctives.json> <out blend>
Pose-space corrective shape keys for kit rigs (route item 2, 'correctives only where helpers are not enough').
For each corrective and side: pose the joint, take the posed (welded) mesh, build a target in POSED space
  mush  : delta mush - smooth the rest and the posed mesh, carry the rest detail (rest - smoothed rest, in per-vertex
          normal/tangent frames) onto the smoothed posed mesh; blended in by a radial falloff around the posed joint.
          Removes LBS collapse / webbing without flattening the surface (plain posed-space relax was tried: it slides
          verts on the irregular decimated mesh and tears it).
  push  : verts NOT riding the given bone that end up inside its posed capsule are pushed out to radius + margin
then invert the per-vertex linear-blend matrix to get the REST-space delta, store it as a shape key on the mesh and drive
it from the bone's local swing (SWING_TWIST_Y) angle: value = clamp((angle - a0) / (a1 - a0), 0, 1). Exports as glTF
morph targets; clips must bake the driven weights."""
import bpy, sys, json, math
import numpy as np
from mathutils import Quaternion, Vector
a = sys.argv[sys.argv.index("--") + 1:]
BLEND, CFGP, OUT = a[0], a[1], a[2]
CFG = json.load(open(CFGP))
bpy.ops.wm.open_mainfile(filepath=BLEND)
rig = bpy.data.objects[CFG["rig"]]
for pb in rig.pose.bones: pb.rotation_mode = "QUATERNION"
AX = {"X": (1, 0, 0), "Y": (0, 1, 0), "Z": (0, 0, 1)}
rep = {}

def weld(o, tol=1e-5):
    V = np.empty(len(o.data.vertices) * 3); o.data.vertices.foreach_get("co", V); V = V.reshape(-1, 3)
    key = np.round(V / tol).astype(np.int64); uk, inv = np.unique(key, axis=0, return_inverse=True); inv = inv.ravel()
    E = np.empty(len(o.data.edges) * 2, np.int64); o.data.edges.foreach_get("vertices", E); E = inv[E.reshape(-1, 2)]
    E = E[E[:, 0] != E[:, 1]]; E = np.unique(np.sort(E, 1), axis=0)
    first = np.zeros(len(uk), np.int64); first[inv[::-1]] = np.arange(len(V))[::-1]
    return V, inv, first, E

def weights(o):
    gi = {g.index: g.name for g in o.vertex_groups}; rows = []
    for v in o.data.vertices: rows.append([(gi[g.group], g.weight) for g in v.groups if g.weight > 0])
    return rows

def reset():
    for pb in rig.pose.bones: pb.rotation_quaternion = (1, 0, 0, 0)

def posed(o):
    dg = bpy.context.evaluated_depsgraph_get(); e = o.evaluated_get(dg); m = e.to_mesh()
    V = np.empty(len(m.vertices) * 3); m.vertices.foreach_get("co", V); e.to_mesh_clear(); return V.reshape(-1, 3)

def blend_mats(rows):
    S = {pb.name: np.array(pb.matrix @ rig.data.bones[pb.name].matrix_local.inverted()) for pb in rig.pose.bones}
    M = np.zeros((len(rows), 4, 4))
    for i, r in enumerate(rows):
        tw = sum(w for _, w in r)
        for b, w in r: M[i] += S[b] * (w / tw)
    return M

def smooth(P, E, n, it, lam=0.5):
    deg = np.bincount(E.ravel(), minlength=n).astype(float); deg[deg == 0] = 1
    for _ in range(it):
        acc = np.zeros_like(P); np.add.at(acc, E[:, 0], P[E[:, 1]]); np.add.at(acc, E[:, 1], P[E[:, 0]])
        P = P + lam * (acc / deg[:, None] - P)
    return P

def frames(P, TRI, NB):
    """per-vertex orthonormal frame: area-weighted normal, tangent toward a fixed neighbour"""
    fn = np.cross(P[TRI[:, 1]] - P[TRI[:, 0]], P[TRI[:, 2]] - P[TRI[:, 0]])
    N = np.zeros_like(P)
    for k in range(3): np.add.at(N, TRI[:, k], fn)
    N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)
    t = P[NB] - P; t -= (t * N).sum(1, keepdims=True) * N; t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-12)
    b = np.cross(N, t)
    return np.stack([t, b, N], 2)     # columns

def sstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1); return t * t * (3 - 2 * t)

for o_name in sorted({c["mesh"] for c in CFG["correctives"]}):
    o = bpy.data.objects[o_name]
    if o.data.shape_keys is None: o.shape_key_add(name="Basis", from_mix=False)
    V0, inv, first, E = weld(o); rows = weights(o); nU = len(first)
    U0 = V0[first]
    o.data.calc_loop_triangles(); TRI = inv[np.array([t.vertices[:] for t in o.data.loop_triangles])]
    TRI = TRI[(TRI[:, 0] != TRI[:, 1]) & (TRI[:, 1] != TRI[:, 2]) & (TRI[:, 0] != TRI[:, 2])]
    NB = np.arange(nU); NB[E[:, 0]] = E[:, 1]; NB[E[:, 1]] = E[:, 0]     # one fixed neighbour per vertex
    MUSH = {}
    for c in CFG["correctives"]:
        if c["mesh"] != o_name: continue
        for s in ("_l", "_r"):
            bone = c["bone"] + s; pb = rig.pose.bones[bone]
            # the right side mirrors the left: pick the angle sign whose tail motion mirrors the left one in x
            sign = 1.0
            if s == "_r":
                reset(); rig.pose.bones[c["bone"] + "_l"].rotation_quaternion = Quaternion(AX[c["axis"]], math.radians(c["deg"])); bpy.context.view_layer.update()
                tl = np.array(rig.pose.bones[c["bone"] + "_l"].tail) - np.array(rig.data.bones[c["bone"] + "_l"].tail_local)
                reset(); pb.rotation_quaternion = Quaternion(AX[c["axis"]], math.radians(c["deg"])); bpy.context.view_layer.update()
                tr = np.array(pb.tail) - np.array(rig.data.bones[bone].tail_local)
                sign = 1.0 if np.dot(tr * [-1, 1, 1], tl) > 0 else -1.0
            reset(); pb.rotation_quaternion = Quaternion(AX[c["axis"]], math.radians(sign * c["deg"])); bpy.context.view_layer.update()
            for kb in o.data.shape_keys.key_blocks[1:]: kb.mute = True
            Pv = posed(o); P = Pv[first]
            M = blend_mats(rows)
            chk = np.abs(np.einsum("nij,nj->ni", M[first], np.c_[U0, np.ones(nU)])[:, :3] - P).max()
            jp = np.array(pb.head); r0, r1 = c.get("r0", 0.06), c.get("r1", 0.14)
            f = 1 - sstep(r0, r1, np.linalg.norm(P - jp, axis=1))
            if c.get("z_window"): f *= ((P[:, 2] > jp[2] + c["z_window"][0]) & (P[:, 2] < jp[2] + c["z_window"][1]))
            T = P.copy()
            it = c.get("iters", 12)
            if it not in MUSH:
                S0 = smooth(U0, E, nU, it); F0 = frames(S0, TRI, NB); MUSH[it] = np.einsum("nji,nj->ni", F0, U0 - S0)
            Sp = smooth(P, E, nU, it); Fp = frames(Sp, TRI, NB); Tm = Sp + np.einsum("nij,nj->ni", Fp, MUSH[it])
            T = P + (f * c.get("mush", 1.0))[:, None] * (Tm - P)
            if "push" in c:     # out of the posed capsule of another bone
                cb = c["push"]["bone"] + s; h = np.array(rig.pose.bones[cb].head); t = np.array(rig.pose.bones[cb].tail); d = t - h
                riding = np.array([sum(w for b, w in rows[first[i]] if b.startswith((c["push"]["bone"] + s, c["push"].get("also", "@@") + s))) for i in range(nU)])
                tt = np.clip((T - h) @ d / (d @ d), 0, 1); q = h + np.outer(tt, d); rv = T - q; rn = np.linalg.norm(rv, axis=1)
                R = c["push"]["radius"] + c["push"].get("margin", 0.008)
                inside = (rn < R) & (riding < 0.3) & (tt > 0.02) & (tt < c["push"].get("t_max", 0.6))
                T[inside] = q[inside] + rv[inside] / np.maximum(rn[inside], 1e-9)[:, None] * R
                rep.setdefault(o_name, {})[c["name"] + s + "_pushed"] = int(inside.sum())
            Mi = np.linalg.inv(M[first]); R_ = np.einsum("nij,nj->ni", Mi, np.c_[T, np.ones(nU)])[:, :3]
            D = R_ - U0; D[np.linalg.norm(D, axis=1) < 1e-6] = 0
            kb = o.shape_key_add(name="corr_%s%s" % (c["name"], s), from_mix=False)
            co = V0 + D[inv]; kb.data.foreach_set("co", co.ravel()); kb.slider_min = 0; kb.slider_max = 1
            for k in o.data.shape_keys.key_blocks[1:]: k.mute = False
            fc = kb.driver_add("value"); dr = fc.driver; dr.type = "SCRIPTED"
            v = dr.variables.new(); v.name = "a"; v.type = "TRANSFORMS"; tg = v.targets[0]; tg.id = rig; tg.bone_target = bone
            tg.transform_type = "ROT_" + c["axis"]; tg.rotation_mode = "SWING_TWIST_Y"; tg.transform_space = "LOCAL_SPACE"
            a0, a1 = math.radians(c["a0"]) * sign, math.radians(c["deg"]) * sign
            dr.expression = "min(max((a - %.6f) / %.6f, 0), 1)" % (a0, a1 - a0)
            rep.setdefault(o_name, {})[kb.name] = {"lbs_check_m": float(chk), "max_delta_mm": round(float(np.linalg.norm(D, axis=1).max() * 1000), 1),
                                                   "verts_moved": int((np.linalg.norm(D, axis=1) > 1e-4).sum()), "sign": sign}
reset(); bpy.context.view_layer.update()
# driver sanity: each key's value at its own pose
for o_name in rep:
    o = bpy.data.objects[o_name]
    for c in CFG["correctives"]:
        if c["mesh"] != o_name: continue
        for s in ("_l", "_r"):
            kb = o.data.shape_keys.key_blocks["corr_%s%s" % (c["name"], s)]; sg = rep[o_name][kb.name]["sign"]
            reset(); rig.pose.bones[c["bone"] + s].rotation_quaternion = Quaternion(AX[c["axis"]], math.radians(sg * c["deg"]))
            bpy.context.view_layer.update(); dg = bpy.context.evaluated_depsgraph_get()
            fc = o.data.shape_keys.animation_data.drivers.find('key_blocks["%s"].value' % kb.name)
            rep[o_name][kb.name]["driver_at_pose"] = round(fc.evaluate(0) if False else o.data.shape_keys.key_blocks[kb.name].value, 3)
reset()
bpy.ops.wm.save_as_mainfile(filepath=OUT, compress=False)
print("CORR", json.dumps(rep))
