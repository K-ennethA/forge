# vampwarrior v8 step 2 (Blender + the MPFB2 extension; NOT --factory-startup-free: the extension must load):
#   blender -b --factory-startup --python vampwarrior_v8_mpfb.py
# The MPFB2 human built exactly the elias way (HumanService.create_human with macros + targets,
# add_builtin_rig(hb, "game_engine", import_weights=True)), in MPFB's own A-pose (the BIND pose: no arm drop, no elbow
# change). Writes work/mpfb_rest.npz (metres, Blender frame, MPFB vertex order == hm08 base.obj order):
#   V (19158,3) all verts evaluated; BODY (bool: 'body' group); F (quads of the body); W (19158, nb) skin weights;
#   bones: BN names, BPAR parent index, BHEAD, BTAIL, BMAT (4x4 armature-space rest matrices); groups of interest.
import bpy, addon_utils, sys, os, json, time
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vampwarrior_v8_cfg as C

t0 = time.time()
bpy.ops.wm.read_factory_settings(use_empty=True)
assert addon_utils.enable("bl_ext.user_default.mpfb", default_set=True, handle_error=None) is not None
from bl_ext.user_default.mpfb.services.humanservice import HumanService      # noqa: E402
from bl_ext.user_default.mpfb.services.targetservice import TargetService    # noqa: E402
from bl_ext.user_default.mpfb.services.locationservice import LocationService  # noqa: E402

macro = TargetService.get_default_macro_info_dict()
macro.update(C.CFG["macro"])
macro["race"] = dict(C.CFG["race"])
hb = HumanService.create_human(macro_detail_dict=macro)
tdir = LocationService.get_mpfb_data("targets")
for rel, w in C.CFG["targets"].items():
    p_ = os.path.join(tdir, rel + ".target.gz")
    assert os.path.exists(p_), p_
    TargetService.load_target(hb, p_, weight=w)
rig = HumanService.add_builtin_rig(hb, "game_engine", import_weights=True)
for m in hb.modifiers:
    if m.type == "MASK":
        m.show_viewport = False; m.show_render = False
bpy.context.view_layer.update()
dg = bpy.context.evaluated_depsgraph_get()
ev = hb.evaluated_get(dg)
me_ = ev.to_mesh()
V = np.empty(len(me_.vertices) * 3); me_.vertices.foreach_get("co", V); V = V.reshape(-1, 3)
ev.to_mesh_clear()
mw = np.array(hb.matrix_world); V = V @ mw[:3, :3].T + mw[:3, 3]
me = hb.data
NV = len(me.vertices)
GRP = {g.index: g.name for g in hb.vertex_groups}
BN = [b.name for b in rig.data.bones]
BI = {n: i for i, n in enumerate(BN)}
W = np.zeros((NV, len(BN)), np.float32)
BODY = np.zeros(NV, bool)
groups = {k: [] for k in ("helper-l-eye", "helper-r-eye", "nipple", "ears", "scalp", "lips", "fingernails", "toenails")}
for v in me.vertices:
    for g in v.groups:
        nm = GRP[g.group]
        if nm in BI:
            W[v.index, BI[nm]] = g.weight
        elif nm == "body" and g.weight > 0.5:
            BODY[v.index] = True
        elif nm in groups and g.weight > 0.5:
            groups[nm].append(v.index)
F = [list(p.vertices) for p in me.polygons if all(BODY[list(p.vertices)])]
F = np.array([f if len(f) == 4 else f + [f[-1]] for f in F], np.int64)
rmw = np.array(rig.matrix_world)
BHEAD = np.array([rmw[:3, :3] @ np.array(b.head_local) + rmw[:3, 3] for b in rig.data.bones])
BTAIL = np.array([rmw[:3, :3] @ np.array(b.tail_local) + rmw[:3, 3] for b in rig.data.bones])
BMAT = np.array([rmw @ np.array(b.matrix_local) for b in rig.data.bones])
BPAR = np.array([BI[b.parent.name] if b.parent else -1 for b in rig.data.bones])
np.savez_compressed(os.path.join(C.WORK, "mpfb_rest.npz"), V=V, BODY=BODY, F=F, W=W, BN=np.array(BN), BPAR=BPAR,
                    BHEAD=BHEAD, BTAIL=BTAIL, BMAT=BMAT,
                    **{"g_" + k.replace("-", "_"): np.array(v, np.int64) for k, v in groups.items()})
arm = {}
for s in "lr":
    h_, w_ = BHEAD[BI["upperarm_" + s]], BHEAD[BI["hand_" + s]]
    arm[s] = float(np.degrees(np.arctan2(h_[2] - w_[2], abs(w_[0] - h_[0]))))
rep = {"macro": macro, "targets": C.CFG["targets"], "verts": NV, "body_verts": int(BODY.sum()), "body_quads": int(len(F)),
       "bones": len(BN), "height_m": float(V[BODY, 2].max() - V[BODY, 2].min()), "arm_below_horizontal_deg": arm,
       "seconds": round(time.time() - t0, 1)}
json.dump(rep, open(os.path.join(C.WORK, "mpfb_rest.json"), "w"), indent=1)
print("MPFB", json.dumps(rep))
