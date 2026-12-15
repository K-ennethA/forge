"""vampwarrior_clip_digest.py (venv python) -- <walk_tag> <idle_tag> : clips_v1/digest.json + rig_v1b/digest.json
(sources for the credits, numbers, clearance, Codex verdicts, build log, hashes; checks the artist's blend is untouched)."""
import sys, os, json, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vampwarrior_rig_common as C

WT, IT = sys.argv[1], sys.argv[2]
CL = C.VW + "/clips_v1"; RB = C.VW + "/rig_v1b"
w = C.jload(CL + "/work/walk_%s.json" % WT); i = C.jload(CL + "/work/idle_%s.json" % IT)
ax = C.jload(CL + "/work/axis_a2.json"); ex = C.jload(CL + "/export_checks.json")
v1 = C.jload(C.OUT + "/digest.json")


def verdicts(p):
    t = open(p, encoding="utf-8", errors="replace").read()
    t = t.split("\ncodex\n", 1)[-1]          # the answer only (the log echoes the prompt first)
    return sorted(set(re.findall(r"(?:AXIS FIX|WALK CAPE|WALK|IDLE): (?:PASS|FAIL[^\n]*)", t)))


def clr(d):
    return {k: {kk: d["clearance"][k][kk] for kk in ("max_verts_in_body", "deepest_mm", "max_over_10mm", "max_over_30mm", "frames_with_any")}
            for k in d["clearance"]}


src_sha = C.sha(C.SRC_BLEND)
dig = {
    "source_blend_untouched": src_sha == v1["source_sha256"],
    "axis_bug": {
        "finding": "rig_v1's bone axes were already a consistent humanoid convention (local Y along every bone; local Z "
                   "forward on spine / neck / head / clavicles / arms / legs; local X = the flexion axis on every limb: "
                   "+X = hip / shoulder / elbow / wrist flexion and ankle dorsiflexion, knee flexion = -X; mirrored "
                   "semantics left / right; hands Z = palm). The sideways split came from the rig_v1 s6 pose HELPER: "
                   "knee_axis() built the knee axis as cross(thigh_dir, world_forward), which degenerates once the hip is "
                   "flexed toward 90 deg (thigh ~parallel to forward); with the 8 deg 'out' abduction the cross product "
                   "turned vertical, so the 120 deg knee bend swung both shins sideways / horizontal. elbow_axis() has the "
                   "same flaw for arms raised forward.",
        "fix": "rig_v1b keeps the verified axes (no roll change: the retarget and the game clips depend on them) and "
               "poses / retargets in bone-local or world-rest-aligned terms only: P_jump_tuck's numbers about local X "
               "(hip +95, knee -120) give knees forward (knee 0.42 m in front of the hip). Proof by real mocap: CMU 13_19 "
               "forward jump + 16_15 walk retargeted with world-space rest-aligned rotation transfer (bone directions "
               "match the source exactly: thigh direction error 0.0 deg, knee flexion equal to the source at every key).",
        "jump_keys": ax["jump"]["keys"], "jump_leg_angles": ax["jump"]["angles"], "v1b_localx_tuck": ax["v1b_localx_tuck"],
        "codex": verdicts(CL + "/renders/codex_axis_review_1.txt"),
    },
    "sources_for_credits": {
        "CMU Graphics Lab Motion Capture Database (mocap.cs.cmu.edu), cgspeed BVH conversion": {
            "used_for": "axis-fix proof renders only (not shipped in a clip)",
            "takes": ["subject 13 trial 19 (forward jump)", "subject 16 trial 15 (walk)"],
            "credit": "Motion capture data from the CMU Graphics Lab Motion Capture Database (mocap.cs.cmu.edu), funded by NSF EIA-0196217."},
        "100STYLE (Mason et al., Zenodo 8127870), CC BY 4.0": {
            "used_for": "the shipped walk + idle",
            "takes": {"walk": w["source"], "idle": i["source"],
                      "candidates_rejected": ["Strutting_FW (actor 0.69 m/s scaled -> 2.2x speed-up)",
                                              "CrossOver_FW (0.69 m/s, head down / hunched)"]},
            "credit": "Locomotion styles derived from the 100STYLE dataset (Mason et al.), CC BY 4.0."},
        "Mixamo": "not used",
    },
    "walk": {k: w[k] for k in ("style", "source", "stride_m", "N_frames", "clip_s", "cadence_steps_per_s", "speed_mps",
                               "speed_locked_mps", "src_speed_scaled_mps", "time_scale_vs_source", "cycle_info", "lock",
                               "sword_fix")},
    "walk_measures": {k: v for k, v in w["measures"].items()},
    "walk_clearance": clr(w),
    "idle": {k: i[k] for k in ("style", "source", "N_frames", "clip_s", "window_info", "lock")},
    "idle_measures": i["measures"],
    "idle_clearance": clr(i),
    "clearance_note": "cape / hair verts inside the posed body, deeper than 3 mm and not already inside at rest (rest "
                      "baseline excluded), every 2nd vertex sampled x2, inside = a majority of 8 rays hit a back face first. "
                      "The walk's remaining cape hits sit around the left elbow / upper arm (the cape side panel vs the "
                      "swinging free arm), not the legs.",
    "codex_walk": verdicts(CL + "/renders/codex_walk_review_1.txt") + verdicts(CL + "/renders/codex_walk_review_2.txt"),
    "export": {k: {"path": v["path"], "pass": v["pass"]} for k, v in ex.items()},
    "builds": {"walk": "walkprev p1 (3 candidates, no sim); w1 first complete (cape keys overwritten by the body pass: bug); "
                       "w2 chain fix; w3 pelvis drop + gaze level (knee pops found at the seam: isolated stance frame + "
                       "collinear IK pole, fixed via walkdiag d1-d3); w4 stance filter + forward pole + free arm around "
                       "the rest pose (clrdiag c1-c2) = FINAL (cap reached)",
               "idle": "i1 first complete; i2 pelvis drop + gaze; i3 free arm around rest; i4 breath / weight-shift layer "
                       "= FINAL (cap reached)"},
    "outputs": {os.path.relpath(p, C.VW): C.sha(p, 16) for p in [CL + "/vampwarrior_forge_drop1.glb", RB + "/vampwarrior_rig_v1b.glb",
                                                                   RB + "/vampwarrior_rig_v1b.blend",
                                                                   CL + "/work/walk_%s.npz" % WT, CL + "/work/idle_%s.npz" % IT]},
    "scripts": {p: C.sha(os.path.join(C.IMPROVE, p), 16) for p in sorted(os.listdir(C.IMPROVE))
                if (p.startswith("vampwarrior_clip_") or p.startswith("vampwarrior_rig_v1b_")) and p.endswith(".py")},
    "extracted_mocap_copies": "C:/forge-assets/work/vw_clips_v1/src (originals in C:/forge-assets/thirdparty untouched)",
}
C.jsave(CL + "/digest.json", dig)
C.jsave(RB + "/digest.json", {"rig": "rig_v1b = rig_v1 + 9 x 6 cape chains (was 5 x 5), same skeleton / axes / weights recipe",
                              "axis_bug": dig["axis_bug"]["finding"], "fix": dig["axis_bug"]["fix"],
                              "glb": ex["rig_v1b"]["path"], "glb_checks_pass": ex["rig_v1b"]["pass"],
                              "source_blend_untouched": dig["source_blend_untouched"], "outputs": dig["outputs"]})
print(json.dumps({"untouched": dig["source_blend_untouched"], "codex": dig["axis_bug"]["codex"] + dig["codex_walk"],
                  "walk_clr": dig["walk_clearance"], "idle_clr": dig["idle_clearance"]}))
