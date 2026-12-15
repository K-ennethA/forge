import sys, json, numpy as np
sys.path.insert(0, "C:/Users/kenne/OneDrive/Desktop/git/forge/projects/conquest-units/improve")
import bpy, vampwarrior_clip_lib as CL
bpy.ops.wm.open_mainfile(filepath="C:/Users/kenne/OneDrive/Desktop/git/forge/projects/conquest-units/design/reference/mateo_civilian/rig_v1/mateo_rig_v2.blend")
rest, order = CL.rest_from_blender(bpy.data.objects["mateo_rig"]); CL.WORLD_UP_AXIS = True; CL.PELVIS_FROM_HIP_CENTRE = True
bv = CL.read_bvh("C:/forge-assets/work/vw_clips_v1/src/s100_Neutral_FR.bvh")
rt = CL.retarget(bv, "100style", rest, np.arange(357, min(4227, len(bv["frames"]))))
H = rt["hips"]; sp = np.linalg.norm(np.gradient(H[:, :2], axis=0), axis=1) * rt["fps"]
print("DIAG fps", rt["fps"], "scale", rt["scale"], "speed pct", np.round(np.percentile(sp, [10, 50, 90]), 2))
jx = {n: i for i, n in enumerate(rt["names"])}
z = rt["P"][:, jx["LeftAnkle"], 2]; print("DIAG ankle z pct", np.round(np.percentile(z, [5, 50, 95]), 3))
