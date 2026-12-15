"""vampwarrior_rig_v1d_common.py : paths + the joint corrections for rig_v1d (joint + weight audit after the artist's
drop-1 feedback: free arm 'only pivots at the elbow', hips / upper thighs pinched). Inputs from rig_v1/work; outputs rig_v1d/.
Joint corrections (left side; right = mirror), measured by vampwarrior_rig_v1d_audit.py on rig_v1c (rig_v1d/renders/audit_*):
  shoulder 0.164, 0.028, 1.530 -> 0.182, 0.047, 1.537  (on the upper-arm mesh axis; was 2.8 cm off it, bone 9.6 deg off)
  elbow    0.258, 0.072, 1.312 -> 0.251, 0.057, 1.306  (elbow section centroid; was 1.5 cm behind it)
  hip      0.100,-0.016, 1.120 -> 0.105,-0.020, 1.150  (the leg opening / crease runs 1.10 front .. 1.16-1.20 side)
  ball     0.150,-0.105, 0.025 -> 0.186,-0.105, 0.025  (boot long axis points straight ahead; the bone was toed in 10 deg)
  toe      0.150,-0.175, 0.012 -> 0.190,-0.175, 0.012
"""
from vampwarrior_rig_v1b_common import *          # noqa: F401,F403
import vampwarrior_rig_common as _C

OUT = _C.VW + "/rig_v1d"
WORK = OUT + "/work"
REND = OUT + "/renders"
LOGS = OUT + "/logs"
RIG_BLEND = OUT + "/vampwarrior_rig_v1d.blend"
FIX_L = {"shoulder": [0.182, 0.047, 1.537], "elbow": [0.251, 0.057, 1.306], "hip": [0.105, -0.020, 1.150],
         "ball": [0.186, -0.105, 0.025], "toe": [0.190, -0.175, 0.012]}
HIP = {"_l": FIX_L["hip"], "_r": [-FIX_L["hip"][0]] + FIX_L["hip"][1:]}


def mk():
    import os
    for d in (OUT, WORK, REND, LOGS):
        os.makedirs(d, exist_ok=True)
