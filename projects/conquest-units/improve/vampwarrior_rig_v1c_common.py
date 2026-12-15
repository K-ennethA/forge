"""vampwarrior_rig_v1c_common.py : paths for rig_v1c = rig_v1b with the hip joints moved to her true hip sockets (artist
feedback on drop 1: the thighs pivoted at the boot-top / crotch-low line). Inputs read from rig_v1/work; outputs rig_v1c/."""
from vampwarrior_rig_v1b_common import *          # noqa: F401,F403
import vampwarrior_rig_common as _C

OUT = _C.VW + "/rig_v1c"
WORK = OUT + "/work"
REND = OUT + "/renders"
LOGS = OUT + "/logs"
RIG_BLEND = OUT + "/vampwarrior_rig_v1c.blend"
# measured on the game mesh (clips_v1/work/hip_measure.json): the inner thighs stay separate up to z 1.07 (crotch apex),
# the bare-thigh leg opening runs from ~1.10 beside the loin panel to ~1.16 at the side; leg centre x ~0.105
HIP = {"_l": [0.100, -0.016, 1.12], "_r": [-0.100, -0.016, 1.12]}
OLD_HIP_Z = 0.976


def mk():
    import os
    for d in (OUT, WORK, REND, LOGS):
        os.makedirs(d, exist_ok=True)
