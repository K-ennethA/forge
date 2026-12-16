"""Guardian rig v1 step 1d (blender -b work/rp_kit.blend --python repose.py -- <out master blend> <report.json>): pose the temporary
skeleton (rp_rig, at the Guardian's own s11 joints, skinned by humanoid_rig_kit.py on gd_body + gd_gloves) to mateo_rig's rest and
apply it to the meshes. Limb bones: head onto Mateo's joint, minimal rotation so the bone points at Mateo's next joint (thigh /
calf, upperarm / lowerarm; the forearm twist follows the forearm); hands, fingers, feet, balls keep their world orientation
(gloves = Mateo's hands; boot soles stay flat), feet translate with the ankle; spine / neck / head / clavicles do not move, so
head, hair, helm, eyes, crest, collar and tail are untouched. Writes the full-res reposed master (no rig)."""
import bpy, sys, json, numpy as np
from mathutils import Vector, Matrix
a = sys.argv[sys.argv.index("--") + 1:]
OUT, REP = a[0], a[1]
JM = {k: Vector(v) for k, v in json.load(open("C:/Users/kenne/OneDrive/Desktop/git/forge/projects/conquest-units/design/reference/mateo_civilian/rig_v1/work/joints.json"))["joints"].items()}
rig = bpy.data.objects["rp_rig"]; B = rig.data.bones; P = rig.pose.bones
TGT = {}
for s in ("_l", "_r"):
    TGT["upperarm" + s] = (JM["shoulder" + s], JM["elbow" + s]); TGT["lowerarm" + s] = (JM["elbow" + s], JM["wrist" + s])
    TGT["thigh" + s] = (JM["hip" + s], JM["knee" + s]); TGT["calf" + s] = (JM["knee" + s], JM["ankle" + s])
def rot_between(u, v):
    return u.normalized().rotation_difference(v.normalized()).to_matrix().to_4x4()
W = {}; rep = {}
for b in B:   # kit creates parents first
    Mr = b.matrix_local.copy(); n = b.name
    if n in TGT:
        h, t = TGT[n]; R = rot_between(b.tail_local - b.head_local, t - h)
        M = R @ Matrix.Translation(-b.head_local) @ Mr; M.translation = h
        rep[n] = {"rot_deg": round(np.degrees(R.to_quaternion().angle), 2), "move_mm": round((h - b.head_local).length * 1000, 1)}
    elif n.startswith("lowerarm_twist"):
        s = n[-2:]; R = rot_between(B["lowerarm" + s].tail_local - B["lowerarm" + s].head_local, JM["wrist" + s] - JM["elbow" + s])
        M = R @ Matrix.Translation(-b.head_local) @ Mr; M.translation = 0.5 * (JM["elbow" + s] + JM["wrist" + s])
    elif n.startswith(("foot", "ball")):
        s = n[-2:]; M = Matrix.Translation(JM["ankle" + s] - B["foot" + s].head_local) @ Mr
    else:
        M = Mr
    W[n] = M
for b in B:
    P[b.name].matrix = W[b.name]; bpy.context.view_layer.update()
err = max((P[n].matrix.translation - W[n].translation).length for n in W)
dg = bpy.context.evaluated_depsgraph_get(); rb = bpy.data.objects["rp_body"]; e = rb.evaluated_get(dg); m = e.to_mesh()
X = np.empty(len(m.vertices) * 3); m.vertices.foreach_get("co", X); X = X.reshape(-1, 3); e.to_mesh_clear()
V0 = np.empty(len(rb.data.vertices) * 3); rb.data.vertices.foreach_get("co", V0); V0 = V0.reshape(-1, 3)
body = bpy.data.objects["gd_body"]; glv = bpy.data.objects["gd_gloves"]; nb = len(body.data.vertices)
for o, sl in ((body, slice(0, nb)), (glv, slice(nb, None))):
    Vo = np.empty(len(o.data.vertices) * 3); o.data.vertices.foreach_get("co", Vo)
    assert np.abs(Vo.reshape(-1, 3) - V0[sl]).max() < 1e-6, o.name    # same vertex order as the join
    o.data.vertices.foreach_set("co", X[sl].ravel()); o.data.update()
    d = np.linalg.norm(X[sl] - V0[sl], axis=1); rep["moved_" + o.name] = {"max_mm": round(float(d.max()) * 1000, 1), "mean_mm": round(float(d.mean()) * 1000, 2)}
rep["pose_set_err_m"] = err
bpy.data.objects.remove(rb, do_unlink=True); bpy.data.objects.remove(rig, do_unlink=True)
np.save(REP.replace(".json", "_body_V.npy"), X[:nb]); np.save(REP.replace(".json", "_gloves_V.npy"), X[nb:])
bpy.ops.wm.save_as_mainfile(filepath=OUT, compress=True)
json.dump(rep, open(REP, "w"), indent=1); print("REPOSE", json.dumps(rep))
