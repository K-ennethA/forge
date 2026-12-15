"""vampwarrior_hair_run.py [--from STEP] [--dry]  : the Vampire Warrior hair v1 pipeline (approach A, generated hair part), STATIC stage.
Steps (outputs under design/reference/vampwarrior/hair_v1/):
  underlay : the assembled v10 model + the bald head rendered from the sheet cameras (sheets/underlay*, vampwarrior_hair_render.py)
  (sheets  : Codex image_gen rounds r1-r3 are manual; prompts + logs in sheets/r*/; r3 = the hair-only sheets used)
  align    : r3 hair-only sheets -> aligned_hair_* + imgreg.json (vampwarrior_hair_align.py)
  pixal    : Pixal3D multi-view, seeds 7 / 11 / 56 (parts_v1/scripts/run_part_seeds.py; ComfyUI is launched as a child)
  fit      : seed 56 registered onto the LOCKED head in the v10 frame (vampwarrior_hair_fit.py)
  finish   : weld, rest clearance (head nearest push; body + cape front / back exit push), hidden-face drop, colour grade,
             inner cap, direct decimation -> final/vampwarrior_hair_{master,conquest}.glb (vampwarrior_hair_finish.py)
  measure  : rest numbers (vampwarrior_hair_measure.py)
  look     : renders on the assembled model + the review sheets (vampwarrior_hair_look.sh)
  digest   : sha256 of the inputs / outputs -> digest.json
The motion stage (lock groups, chains, sway: vampwarrior_hair_rig.py) is PARKED until the artist approves the static look."""
import sys, os, subprocess, hashlib, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vampwarrior_hair_common import *

BL = r"C:/Program Files/Blender Foundation/Blender 5.0/blender.exe"
PY = REPO + "/service/.venv/Scripts/python.exe"
IMP = UNIT + "/improve"
SEED = 56
STEPS = ["underlay", "align", "pixal", "fit", "finish", "measure", "look", "digest"]
args = sys.argv[1:]; dry = "--dry" in args
start = args[args.index("--from") + 1] if "--from" in args else "underlay"


def run(cmd, log, env=None):
    print(">>", " ".join(cmd), flush=True)
    if dry:
        return
    e = dict(os.environ); e.update(env or {})
    with open(log, "w") as f:
        rc = subprocess.call(cmd, stdout=f, stderr=subprocess.STDOUT, env=e)
    if rc:
        sys.exit("step failed (%d), see %s" % (rc, log))


def heavy(cmd):
    return [PY, "-P", IMP + "/heavy_lock.py", "--"] + cmd


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()[:16] if os.path.exists(p) else None


L = OUT + "/logs"
for step in STEPS[STEPS.index(start):]:
    if step == "underlay":
        for s in ("underlay", "underlay_head"):
            run([BL, "--background", "--python", IMP + "/vampwarrior_hair_render.py", "--", OUT + "/sheets/%s/spec.json" % s], L + "/run_%s.txt" % s)
    elif step == "align":
        run([PY, "-P", IMP + "/vampwarrior_hair_align.py", OUT + "/sheets/r3"], L + "/run_align.txt")
    elif step == "pixal":
        run([PY, "-P", VW + "/parts_v1/scripts/run_part_seeds.py", OUT + "/sheets/r3", "hair", OUT + "/raw", "hair_r3", "7", "11", "56"], L + "/run_pixal.txt")
    elif step == "fit":
        run([BL, "--background", "--python", IMP + "/vampwarrior_hair_fit.py", "--", OUT + "/raw/hair_r3_s%d.glb" % SEED,
             OUT + "/sheets/r3/imgreg.json", OUT + "/work/r3/s%d" % SEED], L + "/run_fit.txt")
    elif step == "finish":
        run(heavy([BL, "--background", "--python", IMP + "/vampwarrior_hair_finish.py", "--", OUT + "/work/r3/s%d_reg.glb" % SEED,
                   OUT + "/final", "60000", "12000"]), L + "/run_finish.txt", env={"VW_HAIR_SHOULDER_RADIAL": "0"})
    elif step == "measure":
        for k in ("master", "conquest"):
            run([BL, "--background", "--python", IMP + "/vampwarrior_hair_measure.py", "--", OUT + "/final/vampwarrior_hair_%s.glb" % k,
                 OUT + "/final/measure_%s.json" % k], L + "/run_measure_%s.txt" % k)
    elif step == "look":
        for k in ("master", "conquest"):
            run(["bash", IMP + "/vampwarrior_hair_look.sh", OUT + "/final/vampwarrior_hair_%s.glb" % k, OUT + "/renders/%s" % k,
                 "hair v1 %s on v10" % k], L + "/run_look_%s.txt" % k)
    elif step == "digest":
        D = {"inputs": {p: sha(p) for p in (SHEET, HEAD_MASTER, V10, VW + "/rawhead_v1/LOCKED.md",
                                            OUT + "/sheets/r3/aligned_hair_front.png", OUT + "/sheets/r3/aligned_hair_side_left.png",
                                            OUT + "/sheets/r3/aligned_hair_side_right.png", OUT + "/sheets/r3/aligned_hair_back.png",
                                            OUT + "/raw/hair_r3_s%d.glb" % SEED, OUT + "/work/r3/s%d_reg.glb" % SEED)},
             "outputs": {p: sha(p) for p in (OUT + "/final/vampwarrior_hair_master.glb", OUT + "/final/vampwarrior_hair_conquest.glb",
                                             OUT + "/final/hair_basecolor_graded.png")},
             "scripts": {p: sha(IMP + "/" + p) for p in sorted(os.listdir(IMP)) if p.startswith("vampwarrior_hair_")},
             "config": {"seed": SEED, "sheet_round": "r3", "master_tris": 60000, "conquest_tris": 12000, "shoulder_radial": 0}}
        if not dry:
            jdump(D, OUT + "/digest.json")
        print(json.dumps(D, indent=1))
