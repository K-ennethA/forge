# Lane brief: Mateo (Guardian armour) rig v1 on Mateo's skeleton (2026-12-15)

Background build lane for `projects/conquest-units` (repo root `C:\Users\kenne\OneDrive\Desktop\git\forge`).
Artist: "Approve, rig it" (Guardian assembly v1 approved before rigging). Goal: the Guardian rigged on the SAME
skeleton as civilian Mateo (so the transformation can swap forms and his locked clips play on it), plus a tail chain
with secondary motion, gated and reviewed. Then STOP and report.

## Hard rules (break none)
- NEVER open a window or app. Blender `-b` only: `"/c/Program Files/Blender Foundation/Blender 5.0/blender.exe" -b ...`.
- Astra (art review) always with `--ignore-user-config`:
  `"/c/Program Files/WindowsApps/OpenAI.Codex_26.1212.4238.0_x64__2p2nqsd0c76g0/app/resources/codex.exe" exec --ignore-user-config -m gpt-6.3-astra -s read-only -C "C:/Users/kenne/OneDrive/Desktop/git/forge" -i <img> ... -o <out.md> - < brief.txt > log 2>&1`
- Commit nothing; never stash, reset or switch branches. Do not spawn agents.
- Write only under `design/reference/mateo_guardian/rig_v1/` (scripts, configs, renders there). Shared tools in
  `improve/` may be READ and run. If a shared tool truly needs a change, make it backward compatible (new optional
  config key, default = old behaviour), keep it minimal, and list it in the report.
- LOCKED, read only: everything under `design/reference/mateo_civilian/` (rig v2b, control rig v1, clips v1 + secondary,
  style v1), and `design/reference/mateo_guardian/assembly_v1/` (approved assembly: work on COPIES).
  Never touch `design/astra/**`, `design/reference/vampwarrior/**` or other units' files.
- Python with PIL/numpy: `C:/Users/kenne/OneDrive/Desktop/git/forge/service/.venv/Scripts/python.exe -P`.
  MeshLab venv (GPL3, outside the repo): `C:/Users/kenne/.venvs/meshlab` (used by the civilian's s1m_* route).
- Motion / deformation review sheets may be Workbench/clay (established practice); LOOKS are judged with
  `improve/astra_lookdev.py` or the locked toon look, never Workbench.
- Preview budget: about 3 full rig builds; iterate on cheap probes (single poses, numbers) first.
- No face rig (heads look-only: no blink, no jaw). Gameplay motion is body-only.
- Approved geometry is not re-sculpted. Head / face / hair vertices are never moved.

## Inputs
- Approved assembly: `design/reference/mateo_guardian/assembly_v1/guardian_asm_v1.blend` (objects gd_body,
  gd_gloves, gd_tail, gd_helm, gd_eyes, gd_helm_crest, gd_head, gd_hair, gd_hair_cap), its `REPORT.md`, `fit.json`.
- Civilian rig (the shared skeleton): `design/reference/mateo_civilian/rig_v1/mateo_rig_v2.blend` (armature
  `mateo_rig`, 49 bones incl. hip helpers; meshes mt_body/mt_head/mt_hair/mt_hair_cap), config
  `rig_v1/rig_config_v2.json`, report `rig_v2.json`, how it was built: review-log sections "Mateo (civilian) rig v2"
  and "rig v2b" (`rig_v1/s1m_export.py` / `s1m_decimate.py` / `s1m_import.py`, `improve/humanoid_rig_kit.py`).
- Civilian control rig: `rig_v1/ctrl/mateo_ctrl_v1.blend` + `ctrl/ctrl_config.json`; tools
  `improve/humanoid_control_rig.py`, `improve/humanoid_control_rig_test.py`.
- Audit / metrics: `improve/humanoid_rig_audit.py` (markers + ROM close-ups), `improve/humanoid_rig_metrics.py`.
- Locked clips: `design/reference/mateo_civilian/clips_v1/locked/` (idle_v5, walk_v3, run_v5 npz/json) and
  `locked/secondary/` (idle_v5_s1, walk_v3_s1, run_v5_s2 + `sec_config_locked.json`); the `sec` mode of
  `improve/humanoid_clip_make.py` (verlet chains, `vampwarrior_clip_lib.ChainSim`).
- Toon look (locked): `design/reference/mateo_civilian/style_v1/style_v1_locked.json`; the Guardian's toon config
  `design/reference/mateo_guardian/assembly_v1/toon/style_guardian.json` (uses `emissive_materials`/`material_base`).

## Steps
1. Repose to Mateo's rest. The assembly stands in s11's pose: legs 1.4–1.8 cm and forearms 2.4 cm closer to the
   midline than Mateo's skeleton, arms less spread. Fix it by POSING (bones), never by mirroring/re-sculpting: fit a
   temporary skeleton to the Guardian's own joints, skin it, pose it to `mateo_rig`'s rest, apply. Report residuals
   per joint after (target < 5 mm). Head / hair / helm move rigidly with the head (they already sit on Mateo's head).
2. Game body: the Guardian body is ~198k raw tris. Make the Dungeon Diver game body the way the civilian v2b was made
   (UV-safe quality decimation, MeshLab route), budget similar to the civilian (~30k body; say what you chose and why).
   Keep the full-res reposed master too (`guardian_master_rest.blend`). The look-dev of the game body must match the
   master (report mean px diff).
3. Skin on `mateo_rig` (the SAME 49 bones, same rest, same names) with `humanoid_rig_kit.py` and a Guardian config
   (start from `rig_config_v2.json`; drop the hood region; add regions for the armour as needed: pauldrons ride the
   upperarm/clavicle, knee guards the calf/thigh blend, the collar spine_03/neck). Hard armour should stay rigid-ish
   (no rubber pauldrons); gloves copy the civilian hand weights; head + hair copies take the civilian weights
   (transfer by nearest; the copies' vertices are the civilian ones minus deleted faces); helm, eyes, crest = 100 % head.
4. Tail chain: add bones `tail_01..tail_N` (N ≈ 6–8, along gd_tail's 44 loops), parented to pelvis (or spine_01 if
   the root is there), as EXTRA bones: the 49 Mateo bones stay identical, so his clips play unchanged. Skin gd_tail to
   the chain (smooth falloff; the root blends into the pelvis).
5. Control rig: build with `humanoid_control_rig.py` from a Guardian config (copy of the civilian `ctrl_config.json`)
   + FK controls for the tail chain. Run `humanoid_control_rig_test.py` gates.
6. Clips: play Mateo's LOCKED idle_v5 / walk_v3 / run_v5 (body bones byte-identical) on the Guardian; add the tail's
   secondary motion with the `sec` mode (a new Guardian sec config in rig_v1/; the hair chains from the civilian sec
   config apply to the hair copy; drop the hood and drawstrings, which the Guardian does not have). Tail: weighty,
   follows the hips with lag, never passes through the body or legs (collision vs pelvis/spine/thighs). Write
   idle/walk/run `_g1` npz/json in rig_v1/clips/.

## Gate before reporting
- Joint audit first (`humanoid_rig_audit.py` markers + ROM, front AND side), before any clip work.
- Rig metrics vs the civilian v2b (`humanoid_rig_metrics.py`): same ROM poses; flag anything worse by > 25 %.
- Armour check: pauldrons / knee guards / collar / gloves at ROM: no shell passing through another, no gap at the
  glove cuffs; helm never intersects the collar at neck flex ±30.
- Clips: body bones max diff 0.0 vs locked; tail never inside the body (report min clearance); seams 0°.
- Renders: per-loop MP4s in the LOCKED toon look (front 3/4 full body + side; walk reviewed front AND side), via the
  civilian's render route or `improve/frames_to_video.py` (sequencer, no ffmpeg), and a clay ROM sheet.
- Astra review (≤ 3 rounds) of the ROM sheet + clip contact sheets: BLOCKER / FIX / NIT, READY TO SHOW YES/NO. Fix
  BLOCKERs and FIXes you can first.
- Deliverables in `design/reference/mateo_guardian/rig_v1/`: `guardian_rig_v1.blend` (armature `mateo_rig` + tail chain,
  skinned game meshes), `ctrl/guardian_ctrl_v1.blend`, `clips/`, renders, `mateo_guardian_rig_v1_show.png`, `REPORT.md`.

## Report (final message, short)
What was built and how; repose residuals; game body tris + look diff; metrics vs civilian; tail clearance; Astra
verdict + remaining defects; any shared-tool change; anything the artist must decide. STOP there.
