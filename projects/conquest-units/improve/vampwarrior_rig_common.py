"""vampwarrior_rig_common.py : shared paths + helpers for the Vampire Warrior GAME MESH + RIG (rig_v1).
Runs in Blender's python and in the venv (no bpy at import time).

Frames: Blender z-up, the unit faces -Y (her right hand = -X). Master units: H ~ 1 (feet z = -0.4874).
Game frame (everything after s1): metres, feet on z = 0, scaled so the REST-POSE combined bounds (body + cape + head + hair +
sword) are GAME_H tall -> the game's own fit (scale combined bounds to 2.0 m) is then ~1.0.
"""
import hashlib, json, os

ROOT = "C:/Users/kenne/OneDrive/Desktop/git/forge/projects/conquest-units"
IMPROVE = ROOT + "/improve"
VW = ROOT + "/design/reference/vampwarrior"
SRC_BLEND = VW + "/v10b_finish/final/vampwarrior_v10b_master.blend"      # artist's file: READ ONLY, never saved
SHIPPED_GLB = "C:/Users/kenne/OneDrive/Desktop/git/dungeon-diver/assets/models/dark/vampwarrior_forge.glb"   # read only
OUT = VW + "/rig_v1"
WORK = OUT + "/work"
REND = OUT + "/renders"
LOGS = OUT + "/logs"
BLENDER = "C:/Program Files/Blender Foundation/Blender 5.0/blender.exe"
PY = "C:/Users/kenne/OneDrive/Desktop/git/forge/service/.venv/Scripts/python.exe"

GAME_H = 2.0
PARTS = ["vw_body", "vw_cape", "vw_head", "vw_hair", "vw_hair_cap"]
# game-mesh tri targets (decimate-collapse directly on the master geometry; no remesh)
TRI_TARGET = {"vw_body": 34000, "vw_cape": 28000, "vw_head": 13000, "vw_hair": 20000, "vw_hair_cap": 1500}
TEX_RES = 2048


def sha(p, n=None):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()[:n] if n else h.hexdigest()


def jload(p):
    with open(p) as f:
        return json.load(f)


def jsave(p, d):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f:
        json.dump(d, f, indent=1)


def mk():
    for d in (OUT, WORK, REND, LOGS):
        os.makedirs(d, exist_ok=True)
