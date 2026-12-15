"""vampwarrior_rig_v1b_common.py : paths for rig_v1b (the axis-verified rig + 9-column cape). Inputs (joints, game mesh,
textures) are READ from rig_v1/work (never written); outputs go to rig_v1b/. Everything else as vampwarrior_rig_common."""
from vampwarrior_rig_common import *          # noqa: F401,F403
import vampwarrior_rig_common as _C

WORK_V1 = _C.OUT + "/work"                      # rig_v1 inputs, read only
OUT = _C.VW + "/rig_v1b"
WORK = OUT + "/work"
REND = OUT + "/renders"
LOGS = OUT + "/logs"
RIG_BLEND = OUT + "/vampwarrior_rig_v1b.blend"
POSES_V1 = _C.OUT + "/poses_b4.json"            # the solved carry / natural grip (rig_v1 s6 b4)


def mk():
    import os
    for d in (OUT, WORK, REND, LOGS):
        os.makedirs(d, exist_ok=True)
