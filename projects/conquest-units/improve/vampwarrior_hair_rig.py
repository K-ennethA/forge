"""vampwarrior_hair_rig.py -- <hair_master.glb> <out_dir> [n_back_columns=4]
Motion prep for the generated hair (one connected surface, so the lock groups are WEIGHT regions on bone chains):
- groups: crown (rigid on the head bone), front.L / front.R (the face-framing locks in front of the shoulders),
  back.0..N-1 (the back curtain in columns, left to right as seen from behind);
- one chain per group, rooted at the scalp, segment joints at the group's centroid in equal-height bands (the chain follows
  the hair); weights: head near the scalp, falling off smoothly down the chain; neighbouring back columns blend across their
  border (Gaussian in x) so a column swinging alone stretches the border instead of tearing it;
- sway test: every chain bone rotated +-20 deg (front-back, then sideways, then columns alternating) -> edge stretch stats and
  hair-in-head share while posed;
writes chain_plan.json, sway.json, hair_rigged.blend, hair_rigged.glb (armature + skinned hair) under out_dir."""
import bpy, bmesh, sys, os, json, math
import numpy as np, mathutils
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vampwarrior_hair_common import *

a = sys.argv[sys.argv.index("--") + 1:]
src, out = a[0], a[1]; NCOL = int(a[2]) if len(a) > 2 else 4
os.makedirs(out, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
v10 = bl_import(V10)
head = [o for o in v10 if "head" in o.name][0]
for o in v10:
    if o is not head:
        bpy.data.objects.remove(o, do_unlink=True)
_parts = bl_import(src)
hair = [o for o in _parts if "cap" not in o.name][0]; bl_bake_world(hair); hair.name = "vw_hair"
caps = [o for o in _parts if "cap" in o.name]   # the inner cap: rigid on the head bone
for c in caps:
    bl_bake_world(c)
me = hair.data
P = np.array([v.co[:] for v in me.vertices]); NV = len(P)
HW = np.array([head.matrix_world @ v.co for v in head.data.vertices])
h_lo, h_hi = HW.min(0), HW.max(0)
hbvh, _ = bl_bvh([head])
head_c = (h_lo + h_hi) / 2
Z_TOP = h_hi[2]
Z_NAPE = h_lo[2] + 0.30 * (h_hi[2] - h_lo[2])        # below this the hair hangs free
Z_ROOT_BACK = h_lo[2] + 0.55 * (h_hi[2] - h_lo[2])   # back chains start here (behind the occiput)
Z_ROOT_FRONT = h_lo[2] + 0.62 * (h_hi[2] - h_lo[2])  # face-framing chains start at the temple
dist_head = np.array([hbvh.find_nearest(mathutils.Vector(p))[3] for p in P])

# ---- groups
front = (P[:, 1] < head_c[1] - 0.012) & (P[:, 2] < Z_ROOT_FRONT) & (np.abs(P[:, 0]) > 0.02)
crown = (~front) & (P[:, 2] > Z_NAPE) & (dist_head < 0.012)
back = ~(front | crown)
bx = P[back, 0]
edges = np.linspace(np.percentile(bx, 1), np.percentile(bx, 99), NCOL + 1)
col_c = (edges[:-1] + edges[1:]) / 2
groups = {"crown": np.nonzero(crown)[0], "front.L": np.nonzero(front & (P[:, 0] > 0))[0], "front.R": np.nonzero(front & (P[:, 0] < 0))[0]}
bidx = np.nonzero(back)[0]
cid = np.clip(np.searchsorted(edges, P[bidx, 0]) - 1, 0, NCOL - 1)
# back.<i>: i = 0 is the column at -X (the character's right), as seen from behind it is on the viewer's right
for i in range(NCOL):
    groups["back.%d" % i] = bidx[cid == i]


# ---- chains
def chain_for(idx, z_root, nseg, root_xy):
    Q = P[idx]; z_bot = Q[:, 2].min()
    zs = np.linspace(z_root, z_bot, nseg + 1)
    joints = []
    for k, z in enumerate(zs):
        band = Q[np.abs(Q[:, 2] - z) < max(0.01, (z_root - z_bot) / nseg / 2)]
        if k == 0 or len(band) < 5:
            xy = root_xy if k == 0 else joints[-1][:2]
        else:
            xy = band[:, :2].mean(0)
            if k == 1:
                xy = 0.5 * (xy + np.array(root_xy))
        joints.append(np.array([xy[0], xy[1], z]))
    return joints


plan = {"frame": "v10 assembled frame (Blender Z-up, character faces -Y, units = v10 glb units, body height 0.986)",
        "head_bone": "the body rig's head bone; the crown group is rigid on it", "chains": {}}
CH = {}
for g, idx in groups.items():
    if g == "crown" or len(idx) < 20:
        continue
    Q = P[idx]
    if g.startswith("front"):
        sx = 1 if g.endswith("L") else -1
        root = (sx * 0.85 * h_hi[0] if sx > 0 else 0.85 * h_lo[0], h_lo[1] + 0.45 * (h_hi[1] - h_lo[1]))
        js = chain_for(idx, Z_ROOT_FRONT, 4, root)
    else:
        i = int(g.split(".")[1])
        root = (float(np.clip(col_c[i], h_lo[0] * 0.8, h_hi[0] * 0.8)), h_hi[1] - 0.006)
        js = chain_for(idx, Z_ROOT_BACK, 5, root)
    CH[g] = js
    plan["chains"][g] = dict(parent="head", segments=len(js) - 1, joints=[j.round(5).tolist() for j in js], verts=int(len(idx)),
                             tip_z=float(Q[:, 2].min()), length=float(sum(np.linalg.norm(js[k + 1] - js[k]) for k in range(len(js) - 1))))

# ---- armature
arm_d = bpy.data.armatures.new("hair_rig"); arm = bpy.data.objects.new("hair_rig", arm_d); bpy.context.scene.collection.objects.link(arm)
bpy.context.view_layer.objects.active = arm; bpy.ops.object.mode_set(mode="EDIT")
hb = arm_d.edit_bones.new("head"); hb.head = mathutils.Vector((0, head_c[1], h_lo[2])); hb.tail = mathutils.Vector((0, head_c[1], Z_TOP))
names = {}
for g, js in CH.items():
    prev = hb; names[g] = []
    for k in range(len(js) - 1):
        b = arm_d.edit_bones.new("hair.%s.%d" % (g, k)); b.head = mathutils.Vector(js[k].tolist()); b.tail = mathutils.Vector(js[k + 1].tolist())
        b.parent = prev; b.use_connect = k > 0; prev = b; names[g].append(b.name)
bpy.ops.object.mode_set(mode="OBJECT")

# ---- weights
W = {"head": np.zeros(NV)}
for g in CH:
    for n in names[g]:
        W[n] = np.zeros(NV)
W["head"][groups["crown"]] = 1.0


def chain_weights(js, Z, idx_w, factor):
    """per vert: the chain parameter by height -> linear blend of the two nearest segment bones; head near the root"""
    zs = np.array([j[2] for j in js]); nseg = len(js) - 1
    tpar = np.clip((zs[0] - Z) / (zs[0] - zs[-1]) * nseg, 0, nseg - 1e-6)
    seg = np.floor(tpar).astype(int); f = tpar - seg
    return tpar, seg, f


for g, js in CH.items():
    if g.startswith("front"):
        idx = groups[g]; members = [(idx, np.ones(len(idx)))]
    else:
        # back columns: every back vert gets a Gaussian share of each column chain by x distance to the column centre
        i = int(g.split(".")[1]); sig = (edges[1] - edges[0]) * 0.45
        wx_all = np.exp(-0.5 * ((P[bidx, 0] - col_c[i]) / sig) ** 2)
        den = sum(np.exp(-0.5 * ((P[bidx, 0] - c) / sig) ** 2) for c in col_c)
        members = [(bidx, wx_all / den)]
    for idx, share in members:
        Z = P[idx, 2]
        tpar, seg, f = chain_weights(js, Z, idx, share)
        # falloff from the scalp: the head keeps the hair above the root and blends out over the first segment
        root_blend = np.clip((js[0][2] - Z) / max(1e-4, (js[0][2] - js[1][2])), 0, 1) ** 1.5
        for k, n in enumerate(names[g]):
            wk = np.where(seg == k, 1 - f, 0) + np.where(seg == k - 1, f, 0)
            # the bone that ends at the tip also takes the last joint's share
            if k == len(names[g]) - 1:
                wk = wk + np.where(seg == k, f, 0)
            W[n][idx] += share * root_blend * wk
        W["head"][idx] += share * (1 - root_blend)
# smooth the weight field over the (welded) surface so group borders (front / back / columns / crown) blend instead of
# switching bones between neighbouring verts; verts lying on the scalp stay fully on the head bone
SMOOTH_IT = 25
keys = {}; wid = np.zeros(NV, dtype=int)
for i, p in enumerate(P):
    k = (round(p[0], 6), round(p[1], 6), round(p[2], 6)); wid[i] = keys.setdefault(k, len(keys))
NU = len(keys)
nb = [set() for _ in range(NU)]
for e in me.edges:
    a_, b_ = wid[e.vertices[0]], wid[e.vertices[1]]
    if a_ != b_:
        nb[a_].add(b_); nb[b_].add(a_)
names_all = list(W.keys())
M = np.zeros((NU, len(names_all)))
for c, n in enumerate(names_all):
    np.maximum.at(M[:, c], wid, W[n])
fixed = np.zeros(NU, dtype=bool); fixed[wid[(dist_head < 0.004) & (P[:, 2] > Z_NAPE)]] = True
hcol = names_all.index("head")
M[fixed] = 0; M[fixed, hcol] = 1
nb_idx = [np.fromiter(x, dtype=int) if x else np.zeros(0, dtype=int) for x in nb]
for _ in range(SMOOTH_IT):
    avg = np.array([M[ix].mean(0) if len(ix) else M[i] for i, ix in enumerate(nb_idx)])
    M = np.where(fixed[:, None], M, 0.5 * M + 0.5 * avg)
for c, n in enumerate(names_all):
    W[n] = M[wid, c]
tot = sum(W.values()); tot[tot == 0] = 1
for n in W:
    W[n] = W[n] / tot
for n, w in W.items():
    vg = hair.vertex_groups.new(name=n)
    nz = np.nonzero(w > 1e-4)[0]
    for i in nz:
        vg.add([int(i)], float(w[i]), "REPLACE")
hair.parent = arm
mod = hair.modifiers.new("arm", "ARMATURE"); mod.object = arm
for c in caps:
    vg = c.vertex_groups.new(name="head"); vg.add(list(range(len(c.data.vertices))), 1.0, "REPLACE")
    c.parent = arm; m_ = c.modifiers.new("arm", "ARMATURE"); m_.object = arm
plan["groups"] = {g: int(len(i)) for g, i in groups.items()}
plan["weights"] = "head near the scalp falling off over the first segment (^1.5); linear blend between neighbouring segment bones; back columns share a Gaussian x-blend (sigma 0.45 column width)"
plan["back_column_x_edges"] = edges.round(5).tolist()

# ---- sway test
E = np.array([e.vertices[:] for e in me.edges])
L0 = np.linalg.norm(P[E[:, 0]] - P[E[:, 1]], axis=1); L0[L0 == 0] = 1e-9


def posed():
    dg = bpy.context.evaluated_depsgraph_get(); ev = hair.evaluated_get(dg)
    return np.array([v.co[:] for v in ev.data.vertices])


def set_pose(fn):
    for pb in arm.pose.bones:
        pb.rotation_mode = "XYZ"; pb.rotation_euler = (0, 0, 0)
    for g, ns in names.items():
        for k, n in enumerate(ns):
            arm.pose.bones[n].rotation_euler = fn(g, k)
    bpy.context.view_layer.update()


R20 = math.radians(20)
tests = {
    "all_back_+20": lambda g, k: (R20 if k == 0 else R20 / 3, 0, 0),
    "all_fwd_-20": lambda g, k: (-R20 if k == 0 else -R20 / 3, 0, 0),
    "all_side_+20": lambda g, k: (0, 0, R20 if k == 0 else R20 / 3),
    "all_side_-20": lambda g, k: (0, 0, -R20 if k == 0 else -R20 / 3),
    "cols_alternate_+-20 (stress)": lambda g, k: ((R20 if (sum(map(ord, g)) % 2) else -R20) if k == 0 else 0, 0, 0),
    "each_seg_+20": lambda g, k: (R20, 0, 0),
}
for g0 in list(names.keys()):
    tests["solo_%s_+20" % g0] = (lambda gg: (lambda g, k: (R20 if (g == gg and k == 0) else (R20 / 3 if g == gg else 0), 0, 0)))(g0)
plan_sway = {}
for nm, fn in tests.items():
    set_pose(fn); Q = posed()
    L = np.linalg.norm(Q[E[:, 0]] - Q[E[:, 1]], axis=1); r = L / L0
    sub = Q[::15]
    hin = sum(1 for p in sub if (lambda rr: rr[0] is not None and rr[3] < 0.03 and (mathutils.Vector(p) - rr[0]).dot(rr[1]) < -0.001)(hbvh.find_nearest(mathutils.Vector(p))))
    plan_sway[nm] = dict(stretch_max=float(r.max()), stretch_p999=float(np.percentile(r, 99.9)), stretch_p99=float(np.percentile(r, 99)),
                         compress_min=float(r.min()), edges_over_2x=int((r > 2).sum()), hair_in_head_share=hin / len(sub))
    print("SWAY", nm, plan_sway[nm], flush=True)
set_pose(lambda g, k: (0, 0, 0))
jdump(plan, os.path.join(out, "chain_plan.json")); jdump(plan_sway, os.path.join(out, "sway.json"))
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "hair_rigged.blend"))
bpy.data.objects.remove(head, do_unlink=True)
bpy.ops.export_scene.gltf(filepath=os.path.join(out, "hair_rigged.glb"), export_format="GLB")
print("RIG", json.dumps({g: c["segments"] for g, c in plan["chains"].items()}), json.dumps(plan["groups"]))
