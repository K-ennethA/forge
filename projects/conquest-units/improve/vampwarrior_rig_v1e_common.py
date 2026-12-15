"""vampwarrior_rig_v1e_common.py : rig_v1e = rig_v1d (LOCKED, approved drop 1) + hip_helper_l / _r half-rotation helper
bones for the hip crease at high flex. Built by vampwarrior_rig_v1e_helper.py from the v1d blend (never written)."""
from vampwarrior_rig_v1d_common import *          # noqa: F401,F403
import vampwarrior_rig_common as _C

V1D_BLEND = _C.VW + "/rig_v1d/vampwarrior_rig_v1d.blend"
OUT = _C.VW + "/rig_v1e"
WORK = OUT + "/work"
REND = OUT + "/renders"
LOGS = OUT + "/logs"
RIG_BLEND = OUT + "/vampwarrior_rig_v1e.blend"
HELPER_FLEX = (35.0, 75.0, 0.5)    # helper share of the thigh rotation: 0 below 35 deg hip flex, ramps to 50 % at 75 deg
HELPER_RING_M = 0.07               # pelvis-only skin within this distance of the crease blend also shares the helper


def mk():
    import os
    for d in (OUT, WORK, REND, LOGS):
        os.makedirs(d, exist_ok=True)
