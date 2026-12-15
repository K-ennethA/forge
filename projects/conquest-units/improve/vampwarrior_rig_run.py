"""vampwarrior_rig_run.py (venv python) -- <tag> [--from sN] [--only sN,...] : the rig_v1 runner.
s1 source copy (game frame) -> s2 joints -> s3 game mesh + bakes -> s4 normal-map clean -> s5 rig + weights -> s6 pose proof (renders) ->
s7 idle + glb + convention checks -> name map + digest. Heavy Blender stages go through heavy_lock.py.
Never writes to the artist's source blend (s1 opens it read only and checks its hash before / after)."""
import sys, os, subprocess, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vampwarrior_rig_common as C

a = sys.argv[1:]
TAG = a[0] if a and not a[0].startswith("--") else "b1"
STAGES = ["s1", "s2", "s3", "s4", "s5", "s6", "s7", "map", "digest"]
if "--from" in a:
    STAGES = STAGES[STAGES.index(a[a.index("--from") + 1]):]
if "--only" in a:
    STAGES = a[a.index("--only") + 1].split(",")
C.mk()
LOCK = [C.PY, C.IMPROVE + "/heavy_lock.py", "--"]
BL = [C.BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", "--python"]
CMDS = {
    "s1": LOCK + BL + [C.IMPROVE + "/vampwarrior_rig_s1_source.py"],
    "s2": [C.PY, C.IMPROVE + "/vampwarrior_rig_s2_joints.py"],
    "s3": LOCK + BL + [C.IMPROVE + "/vampwarrior_rig_s3_gamemesh.py"],
    "s4": [C.PY, C.IMPROVE + "/vampwarrior_rig_s4_despeckle.py"],
    "s5": LOCK + BL + [C.IMPROVE + "/vampwarrior_rig_s5_rig.py"],
    "s6": LOCK + BL + [C.IMPROVE + "/vampwarrior_rig_s6_poses.py", "--", TAG],
    "s7": LOCK + BL + [C.IMPROVE + "/vampwarrior_rig_s7_export.py", "--", TAG],
}

NAME_MAP = {
    "note": "rig bone -> source skeleton joint. Unlisted rig bones (cape_*, hair_*, tabard_*, sword, tassel.*, "
            "lowerarm_twist_01_*, fingers_02_*, thumb_02_*) are not driven by mocap: the clip step keys them (chains by the "
            "s6 gravity / collision solve or a spring pass; the twist bone takes ~50 % of the hand roll; fingers / thumb "
            "hold the s6 grip). Source bones mapped to null are folded into their parent. Retarget in rotation space with "
            "rest-pose (A-pose) alignment per bone; drop root motion (clips are in place, the game moves her).",
    "mixamo": {"pelvis": "mixamorig:Hips", "spine_01": "mixamorig:Spine", "spine_02": "mixamorig:Spine1",
               "spine_03": "mixamorig:Spine2", "neck_01": "mixamorig:Neck", "head": "mixamorig:Head",
               "clavicle_l": "mixamorig:LeftShoulder", "upperarm_l": "mixamorig:LeftArm", "lowerarm_l": "mixamorig:LeftForeArm",
               "hand_l": "mixamorig:LeftHand", "fingers_01_l": "mixamorig:LeftHandMiddle1", "thumb_01_l": "mixamorig:LeftHandThumb1",
               "clavicle_r": "mixamorig:RightShoulder", "upperarm_r": "mixamorig:RightArm", "lowerarm_r": "mixamorig:RightForeArm",
               "hand_r": "mixamorig:RightHand", "fingers_01_r": "mixamorig:RightHandMiddle1", "thumb_01_r": "mixamorig:RightHandThumb1",
               "thigh_l": "mixamorig:LeftUpLeg", "calf_l": "mixamorig:LeftLeg", "foot_l": "mixamorig:LeftFoot", "ball_l": "mixamorig:LeftToeBase",
               "thigh_r": "mixamorig:RightUpLeg", "calf_r": "mixamorig:RightLeg", "foot_r": "mixamorig:RightFoot", "ball_r": "mixamorig:RightToeBase"},
    "cmu_cgspeed": {"pelvis": "Hips", "spine_01": "LowerBack", "spine_02": "Spine", "spine_03": "Spine1",
                    "neck_01": "Neck", "head": "Head", "_folded": {"Neck1": "head", "LHipJoint": "pelvis", "RHipJoint": "pelvis",
                                                                    "LeftFingerBase": "hand_l", "RightFingerBase": "hand_r"},
                    "clavicle_l": "LeftShoulder", "upperarm_l": "LeftArm", "lowerarm_l": "LeftForeArm", "hand_l": "LeftHand",
                    "fingers_01_l": "LeftHandIndex1", "thumb_01_l": "LThumb",
                    "clavicle_r": "RightShoulder", "upperarm_r": "RightArm", "lowerarm_r": "RightForeArm", "hand_r": "RightHand",
                    "fingers_01_r": "RightHandIndex1", "thumb_01_r": "RThumb",
                    "thigh_l": "LeftUpLeg", "calf_l": "LeftLeg", "foot_l": "LeftFoot", "ball_l": "LeftToeBase",
                    "thigh_r": "RightUpLeg", "calf_r": "RightLeg", "foot_r": "RightFoot", "ball_r": "RightToeBase"},
    "100style": {"pelvis": "Hips", "spine_01": "Chest", "spine_02": "Chest2", "spine_03": "Chest3",
                 "_folded": {"Chest4": "spine_03"}, "neck_01": "Neck", "head": "Head",
                 "clavicle_l": "LeftCollar", "upperarm_l": "LeftShoulder", "lowerarm_l": "LeftElbow", "hand_l": "LeftWrist",
                 "clavicle_r": "RightCollar", "upperarm_r": "RightShoulder", "lowerarm_r": "RightElbow", "hand_r": "RightWrist",
                 "thigh_l": "LeftHip", "calf_l": "LeftKnee", "foot_l": "LeftAnkle", "ball_l": "LeftToe",
                 "thigh_r": "RightHip", "calf_r": "RightKnee", "foot_r": "RightAnkle", "ball_r": "RightToe"},
    "risks": "see docs/research/mocap-and-base-mesh.md 1.2: 100STYLE names a joint by the bone it ENDS (LeftShoulder = upper "
             "arm), CMU has 3 spine + 2 neck joints, Mixamo has 3 spine; her rest pose is an A-pose (arms ~25 deg out from vertical) while "
             "CMU / Mixamo T-pose -> align rest per bone before copying rotations; scale hips height 1.0 m.",
}

DIAG = {
    "white_pinpricks (Codex review 1)": "3 attempts: outlier-texel clean of the normal maps (no change), 50-60 deg tilt clamp "
        "(no change), seam-continuous custom normals on the UV-split game mesh (no change). Diagnosis: they are EEVEE "
        "specular highlights on texels where the decimated mesh's shading normal + map grazes the view; they vanish with "
        "specular 0 (flat-map and specular-off tests). Shipped: specular 0 on the game materials (roughness is ~1.0 on body / "
        "cape anyway). Codex review 2: game mesh PASS. If Godot shows sparkles, set metallic_specular 0 on her materials.",
    "cape_vs_raised_leg (Codex reviews 1-2)": "3 attempts (mid-bone joint tests, bigger leg / boot capsules, chord samples "
        "between columns): run stride improved (cape verts in body 370 -> 175), overhead-floor and jump-tuck unchanged. "
        "Diagnosis: 5 cape columns are too sparse for a boot that rises between two columns behind her, and the 65 deg "
        "chain-bend cap stops the lower segments from swinging clear; the posed chains are the s6 procedural solve, not "
        "clip keys. Clip step: key the lower cape segments of the leg side further back (or a spring pass with these "
        "capsules), or add a 6th / 7th column between cape_1 / cape_2 / cape_3 at the next rig revision.",
}
t0 = time.time()
for st in STAGES:
    if st in CMDS:
        log = os.path.join(C.LOGS, "%s_%s.log" % (st, TAG))
        with open(log, "w") as f:
            rc = subprocess.call(CMDS[st], stdout=f, stderr=subprocess.STDOUT)
        print(st, "rc", rc, "log", log, flush=True)
        if rc != 0:
            sys.exit(rc)
    elif st == "map":
        C.jsave(C.OUT + "/retarget_name_map.json", NAME_MAP)
    elif st == "digest":
        files = {}
        for p in ["vampwarrior_rig_v1.blend", "vampwarrior_rig_v1.glb", "rig.json", "poses_%s.json" % TAG,
                  "export_checks.json", "retarget_name_map.json"]:
            fp = os.path.join(C.OUT, p)
            if os.path.exists(fp):
                files[p] = C.sha(fp)
        scripts = {os.path.basename(p): C.sha(os.path.join(C.IMPROVE, p)) for p in sorted(os.listdir(C.IMPROVE))
                   if p.startswith("vampwarrior_rig_") and p.endswith(".py")}
        src = C.jload(C.WORK + "/s1_source.json")
        gm = C.jload(C.WORK + "/s3_gamemesh.json")
        C.jsave(C.OUT + "/digest.json", {"tag": TAG, "source_blend": src["source"], "source_sha256": src["sha256_before"],
                                         "source_untouched": src["source_untouched"], "outputs": files, "scripts": scripts,
                                         "tris_game": {k: v["tris_game"] for k, v in gm["parts"].items()},
                                         "builds": "b1 first complete; b2 cape contact/rim fades + hair curtain; b3 seam normals, "
                                                   "normal-map clean, specular 0, cape mid-bone collisions; b4 cape chord "
                                                   "collisions (3-build cap reached)",
                                         "diagnosis": DIAG, "seconds": round(time.time() - t0, 1)})
print("RUN_DONE", TAG, round(time.time() - t0, 1))
