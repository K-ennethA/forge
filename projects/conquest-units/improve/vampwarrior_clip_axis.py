"""vampwarrior_clip_axis.py (Blender, background) -- [tag] : the AXIS-FIX PROOF by retargeting real mocap onto rig_v1b.

  1. before: rig_v1's own jump_tuck pose (the s6 action in rig_v1/work/s6_poses_b4.blend, opened read only), side + 3/4;
  2. rig_v1b, the same P_jump_tuck numbers posed about the bones' LOCAL X (hip flex +95, knee -120, foot -20);
  3. CMU 13_19 (forward jump) retargeted: crouch / takeoff / tuck-apex / landing, the source skeleton and the rig from
     the same camera; CMU 16_15 (walk): contact / passing.
  out: clips_v1/renders/axis/*.png, clips_v1/work/axis_<tag>.json (keys, knee / hip angles source vs rig)
"""
import sys, os, json, math
sys.path.insert(0, "C:/Users/kenne/OneDrive/Desktop/git/forge/projects/conquest-units/improve")
import numpy as np
import bpy
from mathutils import Quaternion
import vampwarrior_rig_v1b_common as C
import vampwarrior_clip_lib as CL
import vampwarrior_clip_bl as B

TAG = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "a1"
OUT = B.CR + "/axis"
os.makedirs(OUT, exist_ok=True); os.makedirs(B.CW, exist_ok=True)
rep = {"tag": TAG}
RES = (560, 760)

# ------------------------------------------------------------------------------------- 1. before (rig_v1 s6 action)
bpy.ops.wm.open_mainfile(filepath=C.VW + "/rig_v1/work/s6_poses_b4.blend")
rep["v1_actions"] = [a.name for a in bpy.data.actions]
rig = bpy.data.objects["vampwarrior_rig"]
act = next((a for a in bpy.data.actions if "jump_tuck" in a.name), None)
if act is not None:
    rig.animation_data_create(); rig.animation_data.action = act
    fr = int(act.frame_range[0]); bpy.context.scene.frame_set(fr)
    pel = np.array(rig.pose.bones["pelvis"].head)
    B.setup_wb(RES)
    for nm, az in (("side", 90), ("f34", 35)):
        B.set_cam((0, pel[1], 0.95), az, dist=5.2)
        B.render(OUT + "/before_v1_jump_tuck_%s.png" % nm)

# ------------------------------------------------------------------------------------- 2./3. rig_v1b
rig, rest, order = B.open_rig()
B.setup_wb(RES)
GQ = B.grip_quats()


def local_axis_pose():
    q = {}
    qx = lambda d: np.array(Quaternion((1, 0, 0), math.radians(d)))
    for s in ("_l", "_r"):
        q["thigh" + s] = qx(95); q["calf" + s] = qx(-120); q["foot" + s] = qx(-20)
    for b in ("spine_01", "spine_02", "spine_03"):
        q[b] = qx(6)
    return q


B.reset_pose(rig)
for n, qq in local_axis_pose().items():
    rig.pose.bones[n].rotation_quaternion = tuple(qq)
rig.pose.bones["pelvis"].location = (0, 0, 0)
bpy.context.view_layer.update()
for nm, az in (("side", 90), ("f34", 35)):
    B.set_cam((0, 0, 0.95), az, dist=5.2)
    B.render(OUT + "/v1b_localx_jump_tuck_%s.png" % nm)
# measured: knee direction of the posed rig (must be forward = -Y)
pb = rig.pose.bones
rep["v1b_localx_tuck"] = {s: {"knee_minus_hip": np.round(np.array(pb["calf" + s].head) - np.array(pb["thigh" + s].head), 3).tolist(),
                              "ankle_minus_knee": np.round(np.array(pb["calf" + s].tail) - np.array(pb["calf" + s].head), 3).tolist()}
                          for s in ("_l", "_r")}


def angle3(a, b, c):
    u = CL.unit(a - b); v = CL.unit(c - b)
    return 180 - np.degrees(np.arccos(np.clip(np.sum(u * v, -1), -1, 1)))


def prep(take, kind, travel_heading=True):
    bv = CL.read_bvh(B.SRC + "/" + take + ".bvh")
    rt = CL.retarget(bv, kind, rest)
    # heading: the travel direction (or the rest facing) -> -Y
    d = rt["hips"][-1] - rt["hips"][0]
    if travel_heading and np.hypot(d[0], d[1]) > 0.3:
        yaw = math.degrees(math.atan2(d[0], -d[1]))       # angle of d from -Y about +Z
        CL.apply_yaw(rt, CL.yaw_mat(-yaw))
    hips = rt["hips"].copy()
    hips[:, :2] -= hips[0, :2]
    shift = np.zeros(3); shift[:2] = -rt["hips"][0, :2]
    Mp = CL.tgt_fk(rest, order, rt["Rw"], hips)
    ballz = np.minimum(Mp["ball_l"][:, 2, 3], Mp["ball_r"][:, 2, 3])
    dz = rest["ball_l"]["head"][2] - np.percentile(ballz[:30], 50)
    hips[:, 2] += dz; shift[2] = dz
    Mp = CL.tgt_fk(rest, order, rt["Rw"], hips)
    rt["P"] = rt["P"] + shift
    return bv, rt, hips, Mp


def render_keys(name, bv, rt, hips, Mp, keys):
    loc = CL.to_local(rest, order, Mp)
    out = {}
    for kn, f in keys.items():
        c = (0.0, float(hips[f, 1]), 0.95)
        B.pose_frame(rig, loc, f, GQ)
        sk = B.skeleton_obj("skel", rt["P"], bv["parent"], f)
        for view, az in (("side", 90), ("f34", 35)):
            B.set_cam(c, az, dist=5.2)
            B.show_only([o for o in bpy.data.objects if o.type == "MESH"])
            p1 = B.render(OUT + "/%s_%s_rig_%s.png" % (name, kn, view))
            B.show_only([sk])
            p2 = B.render(OUT + "/%s_%s_src_%s.png" % (name, kn, view))
            out["%s_%s" % (kn, view)] = [p2, p1]
        bpy.data.objects.remove(sk, do_unlink=True)
        B.show_only([o for o in bpy.data.objects if o.type == "MESH"])
    return out


def leg_angles(rt, Mp, bv, kind, f):
    ix = bv["idx"]; P = rt["P"]
    J = CL.LEG_J[kind]
    res = {}
    for S, s in (("Left", "_l"), ("Right", "_r")):
        hipj, kneej, anklej = [n.replace("Left", S) for n in J]
        src_knee = angle3(P[f, ix[hipj]], P[f, ix[kneej]], P[f, ix[anklej]])
        H, K, A = Mp["thigh" + s][f, :3, 3], Mp["calf" + s][f, :3, 3], Mp["foot" + s][f, :3, 3]
        rig_knee = angle3(H, K, A)
        src_dir = CL.unit(P[f, ix[kneej]] - P[f, ix[hipj]]); rig_dir = CL.unit(K - H)
        res[s] = {"knee_flex_src": round(float(src_knee), 1), "knee_flex_rig": round(float(rig_knee), 1),
                  "thigh_dir_angle_deg": round(float(np.degrees(np.arccos(np.clip(src_dir @ rig_dir, -1, 1)))), 2),
                  "knee_fwd_of_hip_m": round(float(-(K - H)[1]), 3), "knee_lat_of_hip_m": round(float((K - H)[0]), 3)}
    return res


# jump
bv, rt, hips, Mp = prep("cmu_13_19", "cmu")
F = len(hips)
ballz = np.minimum(Mp["ball_l"][:, 2, 3], Mp["ball_r"][:, 2, 3])
air = ballz > rest["ball_l"]["head"][2] + 0.06
ai = np.where(air)[0]
seg = np.split(ai, np.where(np.diff(ai) > 1)[0] + 1)
seg = max(seg, key=len)
t0, t1 = int(seg[0]), int(seg[-1])
kneeL = angle3(Mp["thigh_l"][:, :3, 3], Mp["calf_l"][:, :3, 3], Mp["foot_l"][:, :3, 3])
kneeR = angle3(Mp["thigh_r"][:, :3, 3], Mp["calf_r"][:, :3, 3], Mp["foot_r"][:, :3, 3])
knee = np.maximum(kneeL, kneeR)
keys = {"1_crouch": int(np.argmin(hips[:t0, 2])), "2_takeoff": max(t0 - 2, 0),
        "3_tuck_apex": int(t0 + np.argmax((-(Mp["calf_l"][t0:t1 + 1, 1, 3] - Mp["thigh_l"][t0:t1 + 1, 1, 3])
                                             - (Mp["calf_r"][t0:t1 + 1, 1, 3] - Mp["thigh_r"][t0:t1 + 1, 1, 3])))), "4_landing": int(t1 + np.argmin(hips[t1:min(F, t1 + 90), 2]))}
rep["jump"] = {"take": "CMU 13_19 (forward jump)", "fps_src": bv["fps"], "frames": F, "scale": rt["scale"], "air": [t0, t1],
               "keys": keys, "angles": {k: leg_angles(rt, Mp, bv, "cmu", f) for k, f in keys.items()},
               "renders": render_keys("jump", bv, rt, hips, Mp, keys)}
# walk (CMU)
bv, rt, hips, Mp = prep("cmu_16_15", "cmu")
F = len(hips)
sep = Mp["foot_l"][:, 1, 3] - Mp["foot_r"][:, 1, 3]
mid = slice(F // 4, 3 * F // 4)
fr = np.arange(F)[mid]
kc = int(fr[np.argmax(np.abs(sep[mid]))]); kp = int(fr[np.argmin(np.abs(sep[mid]))])
keys = {"1_contact": kc, "2_passing": kp}
rep["walk_cmu"] = {"take": "CMU 16_15 (walk)", "keys": keys, "angles": {k: leg_angles(rt, Mp, bv, "cmu", f) for k, f in keys.items()},
                   "renders": render_keys("walk", bv, rt, hips, Mp, keys)}
json.dump(rep, open(B.CW + "/axis_%s.json" % TAG, "w"), indent=1)
print("AXIS_DONE", json.dumps({k: rep[k] for k in ("v1b_localx_tuck",)}), json.dumps(rep["jump"]["angles"]))
